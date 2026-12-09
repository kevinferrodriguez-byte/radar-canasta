"""Carga las series históricas mensuales del SIPSA (zona bronce) a BigQuery.

Sin archivos, procesa todo lo que haya en gs://<proyecto>-bronce/sipsa/historico/.

Ejemplos (desde la raíz del repositorio, en Cloud Shell):
    python scripts/cargar_historico.py --proyecto MI_PROYECTO
    python scripts/cargar_historico.py --proyecto MI_PROYECTO --solo-validar /tmp/anex-SIPSA-SerieHistoricaMayorista-2026.xlsx
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar_canasta.sipsa_historico import ResumenHistorico, leer_historico  # noqa: E402


def listar_bronce(proyecto: str) -> list[str]:
    from google.cloud import storage
    bucket = f"{proyecto}-bronce"
    blobs = storage.Client(project=proyecto).list_blobs(bucket, prefix="sipsa/historico/")
    return sorted(f"gs://{bucket}/{b.name}" for b in blobs if b.name.endswith(".xlsx"))


def copia_local(ruta: str, proyecto: str) -> str:
    if not ruta.startswith("gs://"):
        return ruta
    from google.cloud import storage
    bucket, _, nombre = ruta[5:].partition("/")
    destino = Path(tempfile.gettempdir()) / Path(nombre).name
    if not destino.exists():
        storage.Client(project=proyecto).bucket(bucket).blob(nombre).download_to_filename(destino)
    return str(destino)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("archivos", nargs="*", help="Rutas locales o gs:// (por defecto, todo el histórico en bronce)")
    p.add_argument("--proyecto", required=True)
    p.add_argument("--dataset", default="radar_plata")
    p.add_argument("--solo-validar", action="store_true", help="Solo lee y resume; no escribe en BigQuery")
    a = p.parse_args()

    archivos = a.archivos or listar_bronce(a.proyecto)
    if not archivos:
        sys.exit("No encontré archivos .xlsx en la zona bronce (sipsa/historico/).")

    cliente = None
    if not a.solo_validar:
        from google.cloud import bigquery
        cliente = bigquery.Client(project=a.proyecto)

    total_enviadas = total_afectadas = 0
    for ruta in archivos:
        inicio = time.time()
        local = copia_local(ruta, a.proyecto)
        resumen = ResumenHistorico(archivo=Path(ruta).name)
        filas = leer_historico(local, resumen)
        if a.solo_validar:
            for _ in filas:
                pass
            enviadas = afectadas = 0
        else:
            from radar_canasta.carga_bq import cargar_mensual
            lote = f"hist_{Path(ruta).stem}_{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
            enviadas, afectadas = cargar_mensual(cliente, a.proyecto, a.dataset, filas,
                                                 archivo=ruta, lote_id=lote)
        total_enviadas += enviadas
        total_afectadas += afectadas
        datos = resumen.a_dict()
        datos["hojas_leidas"] = len(datos["hojas_leidas"])
        datos.update(segundos=round(time.time() - inicio, 1), filas_merge=afectadas)
        print(json.dumps(datos, ensure_ascii=False))

    if not a.solo_validar:
        print(f"\nListo: {total_enviadas} filas leídas, {total_afectadas} insertadas o actualizadas "
              f"en {a.dataset}.precios_mensuales.")


if __name__ == "__main__":
    main()
