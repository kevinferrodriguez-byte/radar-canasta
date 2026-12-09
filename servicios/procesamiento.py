"""Servicio de procesamiento (Cloud Run, recibe push de Pub/Sub `precios-crudos`).

Lee el anexo diario desde la zona bronce, lo valida y lo carga con MERGE en
`radar_plata.precios_diarios`. Al terminar publica en `pronosticos` para que
el servicio de alertas evalúe el nuevo boletín. Si algo falla responde 500:
Pub/Sub reintenta y, tras 5 intentos, envía el mensaje a `dead-letter`.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from functools import lru_cache

from flask import Flask, request

from radar_canasta.sipsa_diario import leer_boletin

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("procesamiento")
app = Flask(__name__)
PROYECTO = os.environ.get("PROYECTO", "")


@lru_cache
def clientes():
    from google.cloud import bigquery, pubsub_v1, storage
    return storage.Client(project=PROYECTO), bigquery.Client(project=PROYECTO), pubsub_v1.PublisherClient()


def leer_mensaje(sobre: dict) -> tuple[dict, str]:
    msg = sobre["message"]
    return json.loads(base64.b64decode(msg["data"])), msg.get("messageId", "sin-id")


@app.post("/")
def recibir():
    from radar_canasta.carga_bq import cargar_registros

    datos, id_mensaje = leer_mensaje(request.get_json(force=True))
    gcs, bq, editor = clientes()
    contenido = gcs.bucket(datos["bucket"]).blob(datos["objeto"]).download_as_bytes()
    registros, resumen = leer_boletin(contenido)
    filas = cargar_registros(bq, PROYECTO, os.environ.get("DATASET", "radar_plata"), registros,
                             archivo=f"gs://{datos['bucket']}/{datos['objeto']}",
                             lote_id=f"diario_{resumen.fecha}_{id_mensaje}")
    salida = {"fecha": resumen.fecha, "filas": filas, "mercados": resumen.mercados,
              "no_disponibles": resumen.precios_no_disponibles}
    topico = editor.topic_path(PROYECTO, os.environ.get("TOPICO_SALIDA", "pronosticos"))
    editor.publish(topico, json.dumps(salida).encode("utf-8")).result(timeout=60)
    log.info(json.dumps({"componente": "procesamiento", **salida}))
    return ("", 204)


@app.get("/salud")
def salud():
    return {"estado": "ok"}
