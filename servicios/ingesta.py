"""Job de ingesta (Cloud Run Job, lo dispara Cloud Scheduler en días hábiles).

Revisa los últimos DIAS_ATRAS días: si el DANE publicó el anexo diario y aún
no está en la zona bronce, lo descarga, lo guarda y publica un mensaje en
Pub/Sub (`precios-crudos`) para que el servicio de procesamiento lo cargue.
Es idempotente: si el archivo ya existe en bronce, no hace nada.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
URL = "https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSADiario-{dd:02d}{mes}{aaaa}.xlsx"
TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("ingesta")


def url_boletin(fecha: date) -> str:
    return URL.format(dd=fecha.day, mes=MESES[fecha.month - 1], aaaa=fecha.year)


def objeto_bronce(fecha: date) -> str:
    return f"sipsa/diario/{fecha.year}/{fecha.isoformat()}.xlsx"


def fechas_a_revisar(hoy: date, dias: int) -> list[date]:
    """Días hábiles (lunes a viernes) de los últimos `dias` días, del más antiguo al más reciente."""
    fechas = [hoy - timedelta(days=d) for d in range(dias)]
    return sorted(f for f in fechas if f.weekday() < 5)


def descargar(url: str, sesion=requests) -> bytes | None:
    """Devuelve el contenido, o None si el DANE aún no lo publica (404)."""
    r = sesion.get(url, timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    if not r.content.startswith(b"PK"):   # un .xlsx es un ZIP
        raise ValueError(f"La respuesta de {url} no es un archivo Excel")
    return r.content


def ejecutar(hoy: date, dias: int, bucket, publicar, sesion=requests) -> list[dict]:
    """Lógica principal, sin dependencias de la nube (fácil de probar)."""
    resultado = []
    for fecha in fechas_a_revisar(hoy, dias):
        objeto = objeto_bronce(fecha)
        blob = bucket.blob(objeto)
        if blob.exists():
            resultado.append({"fecha": fecha.isoformat(), "estado": "ya_estaba"})
            continue
        url = url_boletin(fecha)
        contenido = descargar(url, sesion)
        if contenido is None:
            resultado.append({"fecha": fecha.isoformat(), "estado": "no_publicado"})
            continue
        blob.upload_from_string(contenido, content_type=TIPO_XLSX)
        mensaje = {"bucket": bucket.name, "objeto": objeto, "fecha": fecha.isoformat(), "url": url}
        publicar(json.dumps(mensaje).encode("utf-8"))
        resultado.append({"fecha": fecha.isoformat(), "estado": "descargado", "bytes": len(contenido)})
    return resultado


def main() -> None:
    from google.cloud import pubsub_v1, storage

    proyecto = os.environ["PROYECTO"]
    bucket = storage.Client(project=proyecto).bucket(os.environ.get("BUCKET", f"{proyecto}-bronce"))
    editor = pubsub_v1.PublisherClient()
    topico = editor.topic_path(proyecto, os.environ.get("TOPICO", "precios-crudos"))
    hoy = (date.fromisoformat(os.environ["FECHA"]) if os.environ.get("FECHA")
           else datetime.now(ZoneInfo("America/Bogota")).date())

    def publicar(datos: bytes) -> None:
        editor.publish(topico, datos).result(timeout=60)

    for r in ejecutar(hoy, int(os.environ.get("DIAS_ATRAS", "4")), bucket, publicar):
        log.info(json.dumps({"componente": "ingesta", **r}))


if __name__ == "__main__":
    main()
