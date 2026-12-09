"""API de consulta (Cloud Run detrás de API Gateway).

API Gateway valida el JWT de Firebase Auth antes de dejar pasar la solicitud
y reenvía los datos del usuario en el encabezado X-Apigateway-Api-Userinfo.

Patrón cache-aside (ADR-07): primero se busca en Firestore; si no está o ya
venció, se consulta BigQuery y se guarda el resultado con una vigencia.

    GET /v1/productos                          catálogo y ciudades con pronóstico
    GET /v1/alertas                            último boletín: alertas (Firestore) y precios del día en pesos
    GET /v1/pronosticos?producto=X&ciudad=Y    precio real reciente + pronóstico
    GET /                                      página web (pública; el inicio de sesión ocurre en el navegador)
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from flask import Flask, Response, jsonify, request

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("api")
app = Flask(__name__)
PROYECTO = os.environ.get("PROYECTO", "")
VIGENCIA = timedelta(hours=int(os.environ.get("CACHE_HORAS", "6")))
MAX_BYTES = 200 * 1024 * 1024

SQL_PRODUCTOS = """
SELECT producto, grupo_iva, ARRAY_AGG(DISTINCT ciudad IGNORE NULLS ORDER BY ciudad) AS ciudades
FROM `{p}.radar_oro.pronosticos` GROUP BY producto, grupo_iva ORDER BY producto
"""

SQL_PRONOSTICO = """
WITH real AS (
  SELECT fecha AS mes, ROUND(AVG(precio_kg)) AS precio_kg
  FROM `{p}.radar_oro.serie_entrenamiento`
  WHERE producto = @producto AND (@ciudad = '' OR ciudad = @ciudad)
    AND fecha >= DATE_SUB((SELECT MAX(fecha) FROM `{p}.radar_oro.serie_entrenamiento`), INTERVAL 23 MONTH)
  GROUP BY mes),
futuro AS (
  SELECT mes, ROUND(AVG(precio_esperado)) AS esperado,
         ROUND(AVG(minimo_esperado)) AS minimo, ROUND(AVG(maximo_esperado)) AS maximo
  FROM `{p}.radar_oro.pronosticos`
  WHERE producto = @producto AND (@ciudad = '' OR ciudad = @ciudad)
  GROUP BY mes)
SELECT 'real' AS tipo, CAST(mes AS STRING) AS mes, precio_kg, NULL AS minimo, NULL AS maximo FROM real
UNION ALL
SELECT 'pronostico', CAST(mes AS STRING), esperado, minimo, maximo FROM futuro
ORDER BY mes
"""


SQL_PRECIOS_HOY = """
SELECT * EXCEPT (fecha, fecha_anterior),
       CAST(fecha AS STRING) AS fecha, CAST(fecha_anterior AS STRING) AS fecha_anterior
FROM `{p}.radar_oro.v_tablero_hoy`
ORDER BY producto, ciudad, mercado
"""

IMAGENES = {"__IMG_UAO__": ("uao.png", "image/png"), "__IMG_DANE__": ("dane.png", "image/png"),
            "__IMG_CANASTA__": ("canasta.jpg", "image/jpeg"), "__IMG_CAMPUS__": ("campus.jpg", "image/jpeg")}


@lru_cache
def plantilla() -> str:
    """index.html con las imágenes incrustadas (data URI): la página es una sola respuesta
    y API Gateway no necesita rutas adicionales para archivos estáticos."""
    web = Path(__file__).parent / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    for marca, (archivo, tipo) in IMAGENES.items():
        ruta = web / "img" / archivo
        if marca in html and ruta.exists():
            html = html.replace(marca, f"data:{tipo};base64," + base64.b64encode(ruta.read_bytes()).decode())
    return html


@lru_cache
def clientes():
    from google.cloud import bigquery, firestore
    return bigquery.Client(project=PROYECTO), firestore.Client(project=PROYECTO)


def usuario() -> str | None:
    """Correo del usuario autenticado, según API Gateway (None si llega sin pasar por él)."""
    info = request.headers.get("X-Apigateway-Api-Userinfo")
    if not info:
        return None
    datos = json.loads(base64.urlsafe_b64decode(info + "=" * (-len(info) % 4)))
    return datos.get("email") or datos.get("sub")


def consultar_bq(sql: str, parametros: dict) -> list[dict]:
    from google.cloud import bigquery
    bq, _ = clientes()
    cfg = bigquery.QueryJobConfig(
        maximum_bytes_billed=MAX_BYTES,
        query_parameters=[bigquery.ScalarQueryParameter(k, "STRING", v) for k, v in parametros.items()])
    return [dict(f) for f in bq.query(sql.format(p=PROYECTO), job_config=cfg).result()]


def con_cache(clave: str, calcular) -> tuple[object, str]:
    """Devuelve (datos, origen) con origen 'cache' o 'bigquery'."""
    _, db = clientes()
    doc = db.collection("cache_api").document(hashlib.sha1(clave.encode()).hexdigest())
    guardado = doc.get()
    ahora = datetime.now(timezone.utc)
    if guardado.exists and guardado.get("expira") > ahora:
        return guardado.get("datos"), "cache"
    datos = json.loads(json.dumps(calcular(), default=str))
    doc.set({"clave": clave, "datos": datos, "expira": ahora + VIGENCIA, "creado": ahora})
    return datos, "bigquery"


def responder(datos, origen: str, inicio: float):
    r = jsonify(datos)
    r.headers["X-Origen-Datos"] = origen
    r.headers["Cache-Control"] = "private, max-age=300"
    log.info(json.dumps({"componente": "api", "ruta": request.path, "origen": origen, "usuario": usuario(),
                         "ms": round(1000 * (time.time() - inicio))}))
    return r


@app.get("/v1/productos")
def productos():
    inicio = time.time()
    datos, origen = con_cache("productos", lambda: consultar_bq(SQL_PRODUCTOS, {}))
    return responder({"productos": datos}, origen, inicio)


@app.get("/v1/pronosticos")
def pronosticos():
    inicio = time.time()
    producto = request.args.get("producto", "").strip()
    ciudad = request.args.get("ciudad", "").strip()
    if not producto:
        return jsonify({"error": "Falta el parámetro 'producto'"}), 400
    datos, origen = con_cache(f"pronostico|{producto}|{ciudad}",
                              lambda: consultar_bq(SQL_PRONOSTICO, {"producto": producto, "ciudad": ciudad}))
    if not datos:
        return jsonify({"error": f"Sin datos para '{producto}' en '{ciudad or 'todo el país'}'"}), 404
    return responder({"producto": producto, "ciudad": ciudad or "todo el país", "serie": datos}, origen, inicio)


def precios_del_dia(fecha: str) -> tuple[list, str]:
    """Precios del último boletín (vista v_tablero_hoy). La clave de caché incluye la fecha
    del boletín, así que un boletín nuevo nunca se sirve con precios del anterior."""
    return con_cache(f"precios_hoy|{fecha}", lambda: consultar_bq(SQL_PRECIOS_HOY, {}))


@app.get("/v1/alertas")
def alertas():
    inicio = time.time()
    _, db = clientes()
    doc = db.collection("resumen").document("ultimo").get()
    if not doc.exists:
        return jsonify({"error": "Aún no hay alertas"}), 404
    d = doc.to_dict()
    try:
        precios, origen = precios_del_dia(str(d.get("fecha")))
    except Exception as e:  # los precios complementan; las alertas se sirven igual
        log.warning(json.dumps({"componente": "api", "aviso": "sin precios del día", "error": str(e)[:300]}))
        precios, origen = [], "cache"
    return responder({"fecha": d.get("fecha"), "alertas": d.get("detalle", []), "texto": d.get("texto"),
                      "precios": precios},
                     "firestore" if origen == "cache" else "bigquery", inicio)


@app.get("/salud")
def salud():
    return {"estado": "ok"}


@app.get("/")
def pagina():
    html = plantilla().replace("__FIREBASE_API_KEY__", os.environ.get("FIREBASE_API_KEY", "")) \
               .replace("__PROYECTO__", PROYECTO)
    return Response(html, mimetype="text/html")
