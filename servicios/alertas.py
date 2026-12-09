"""Servicio de alertas (Cloud Run, recibe push de Pub/Sub `pronosticos`).

Consulta las alertas sostenidas, las agrupa por producto (una alerta es más
fuerte si aparece en varias ciudades a la vez) y envía un resumen por
Telegram. Guarda en Firestore el resumen del día: sirve de caché para la API
y evita enviar dos veces el mismo resumen.
"""
from __future__ import annotations

import html
import json
import logging
import os
from datetime import date, datetime, timezone
from functools import lru_cache

import requests
from flask import Flask, request

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("alertas")
app = Flask(__name__)
PROYECTO = os.environ.get("PROYECTO", "")
MIN_MERCADOS = int(os.environ.get("MIN_MERCADOS", "2"))
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

CONSULTA = """
SELECT producto, grupo_iva, alerta,
       COUNT(*)                                   AS mercados,
       ROUND(AVG(desviacion_promedio_pct), 1)     AS desviacion_pct,
       STRING_AGG(DISTINCT ciudad, ', ' ORDER BY ciudad LIMIT 6) AS ciudades,
       MAX(ultima_fecha)                          AS fecha
FROM `{proyecto}.radar_oro.v_alertas_persistentes`
GROUP BY producto, grupo_iva, alerta
HAVING COUNT(*) >= @min_mercados
-- Si un producto sube en unos mercados y baja en otros, se reporta solo la dirección dominante.
QUALIFY ROW_NUMBER() OVER (PARTITION BY producto ORDER BY COUNT(*) DESC, ABS(AVG(desviacion_promedio_pct)) DESC) = 1
ORDER BY alerta, mercados DESC, ABS(desviacion_pct) DESC
"""


def _fecha_texto(f: date) -> str:
    return f"{f.day} {MESES[f.month - 1]} {f.year}"


def armar_mensaje(filas: list[dict], fecha: date, max_por_tipo: int = 8) -> str | None:
    """Texto HTML para Telegram. None si no hay nada que avisar."""
    if not filas:
        return None
    partes = [f"<b>🛒 Radar Canasta · {_fecha_texto(fecha)}</b>"]
    for alerta, titulo in (("alza sostenida", "📈 <b>Subiendo más de lo esperado</b>"),
                           ("baja sostenida", "📉 <b>Bajando más de lo esperado</b>")):
        grupo = [f for f in filas if f["alerta"] == alerta][:max_por_tipo]
        if not grupo:
            continue
        partes.append("\n" + titulo)
        for f in grupo:
            etiqueta = " <i>(propuesta IVA)</i>" if f["grupo_iva"] == "propuesta" else ""
            signo = "+" if f["desviacion_pct"] > 0 else "−"
            partes.append(
                f"• <b>{html.escape(f['producto'])}</b>{etiqueta}: {signo}{abs(f['desviacion_pct']):.0f} % "
                f"en {f['mercados']} mercados ({html.escape(f['ciudades'])})")
    partes.append("\n<i>Precio mayorista de los últimos boletines frente al rango que esperaba el modelo. "
                  "Fuente: DANE-SIPSA.</i>")
    return "\n".join(partes)


@lru_cache
def clientes():
    from google.cloud import bigquery, firestore
    return bigquery.Client(project=PROYECTO), firestore.Client(project=PROYECTO)


def consultar_alertas(bq) -> list[dict]:
    from google.cloud import bigquery
    cfg = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("min_mercados", "INT64", MIN_MERCADOS)],
        maximum_bytes_billed=500 * 1024 * 1024)
    return [dict(f) for f in bq.query(CONSULTA.format(proyecto=PROYECTO), job_config=cfg).result()]


def enviar_telegram(texto: str) -> bool:
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        log.info(json.dumps({"componente": "alertas", "aviso": "Telegram sin configurar; solo se registra"}))
        return False
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                      json={"chat_id": chat, "text": texto, "parse_mode": "HTML",
                            "disable_web_page_preview": True})
    r.raise_for_status()
    return True


def procesar(forzar: bool = False) -> dict:
    bq, db = clientes()
    filas = consultar_alertas(bq)
    fecha = max((f["fecha"] for f in filas), default=datetime.now(timezone.utc).date())
    doc = db.collection("alertas").document(fecha.isoformat())
    if doc.get().exists and doc.get().to_dict().get("enviado") and not forzar:
        return {"fecha": fecha.isoformat(), "estado": "ya_enviado"}
    texto = armar_mensaje(filas, fecha)
    enviado = enviar_telegram(texto) if texto else False
    datos = {"fecha": fecha.isoformat(), "alertas": len(filas), "enviado": enviado,
             "texto": texto, "detalle": json.loads(json.dumps(filas, default=str)),
             "actualizado_en": datetime.now(timezone.utc)}
    doc.set(datos)
    db.collection("resumen").document("ultimo").set(datos)
    log.info(json.dumps({"componente": "alertas", "fecha": fecha.isoformat(),
                         "alertas": len(filas), "enviado": enviado}))
    return {"fecha": fecha.isoformat(), "alertas": len(filas), "enviado": enviado}


@app.post("/")
def recibir():
    request.get_json(silent=True)   # el contenido del mensaje no se necesita
    procesar()
    return ("", 204)


@app.get("/vista-previa")
def vista_previa():
    bq, _ = clientes()
    filas = consultar_alertas(bq)
    fecha = max((f["fecha"] for f in filas), default=datetime.now(timezone.utc).date())
    return {"texto": armar_mensaje(filas, fecha), "alertas": len(filas)}


@app.get("/salud")
def salud():
    return {"estado": "ok"}
