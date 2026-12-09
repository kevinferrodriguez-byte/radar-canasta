"""Carga un anexo diario del SIPSA a Cloud Storage (bronce) y BigQuery (plata).

Ejemplos (desde la raíz del repositorio, en Cloud Shell):
    python scripts/cargar_boletin.py --proyecto MI_PROYECTO tests/fixtures/anex-SIPSADiario-30oct2026.xlsx
    python scripts/cargar_boletin.py --proyecto MI_PROYECTO gs://MI_PROYECTO-bronce/sipsa/diario/2026/2026-10-30.xlsx
    python scripts/cargar_boletin.py --proyecto MI_PROYECTO --solo-validar archivo.xlsx
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_canasta.sipsa_diario import leer_boletin  # noqa: E402


def leer_bytes(ruta: str, proyecto: str) -> bytes:
    if ruta.startswith("gs://"):
        from google.cloud import storage
        bucket, _, nombre = ruta[5:].partition("/")
        return storage.Client(project=proyecto).bucket(bucket).blob(nombre).download_as_bytes()
    return Path(ruta).read_bytes()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("archivo", help="Ruta local o gs:// del anexo diario (.xlsx)")
    p.add_argument("--proyecto", required=True)
    p.add_argument("--dataset", default="radar_plata")
    p.add_argument("--solo-validar", action="store_true", help="Solo lee y valida; no escribe en la nube")
    a = p.parse_args()

    contenido = leer_bytes(a.archivo, a.proyecto)
    registros, resumen = leer_boletin(contenido)
    print(json.dumps(resumen.a_dict(), ensure_ascii=False, indent=2))
    if a.solo_validar:
        return

    # 1. Zona bronce: copia original, nombrada por la fecha del boletín.
    archivo = a.archivo
    if not a.archivo.startswith("gs://"):
        from google.cloud import storage
        anio = resumen.fecha[:4]
        archivo = f"gs://{a.proyecto}-bronce/sipsa/diario/{anio}/{resumen.fecha}.xlsx"
        bucket, _, nombre = archivo[5:].partition("/")
        storage.Client(project=a.proyecto).bucket(bucket).blob(nombre).upload_from_string(
            contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        print(f"Copia cruda guardada en {archivo}")

    # 2. Zona plata: MERGE idempotente.
    from google.cloud import bigquery
    from radar_canasta.carga_bq import cargar_registros
    lote = f"diario_{resumen.fecha}_{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
    filas = cargar_registros(bigquery.Client(project=a.proyecto), a.proyecto, a.dataset,
                             registros, archivo=archivo, lote_id=lote)
    print(f"Filas insertadas o actualizadas en {a.dataset}.precios_diarios: {filas}")


if __name__ == "__main__":
    main()
