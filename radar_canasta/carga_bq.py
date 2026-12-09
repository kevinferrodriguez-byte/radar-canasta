"""Carga idempotente de precios diarios a BigQuery (zona plata).

Patrón: los registros se cargan primero en una tabla temporal (la carga es
gratuita) y luego se aplica un MERGE sobre `precios_diarios`. Si el mismo
boletín llega dos veces, el MERGE actualiza en lugar de duplicar.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from google.cloud import bigquery

ESQUEMA = [
    bigquery.SchemaField("fecha", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("grupo", "STRING"),
    bigquery.SchemaField("producto", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("variedad_predominante", "BOOL"),
    bigquery.SchemaField("mercado", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("ciudad", "STRING"),
    bigquery.SchemaField("precio_kg", "INT64"),
    bigquery.SchemaField("var_pct", "FLOAT64"),
    bigquery.SchemaField("fuente", "STRING"),
    bigquery.SchemaField("archivo", "STRING"),
    bigquery.SchemaField("lote_id", "STRING"),
    bigquery.SchemaField("cargado_en", "TIMESTAMP"),
]

MERGE_SQL = """
MERGE `{destino}` AS t
USING `{staging}` AS s
ON t.fecha = s.fecha AND t.producto = s.producto AND t.mercado = s.mercado
   AND t.fecha IN UNNEST(@fechas)
WHEN MATCHED THEN UPDATE SET
  grupo = s.grupo, variedad_predominante = s.variedad_predominante, ciudad = s.ciudad,
  precio_kg = s.precio_kg, var_pct = s.var_pct, fuente = s.fuente, archivo = s.archivo,
  lote_id = s.lote_id, cargado_en = s.cargado_en
WHEN NOT MATCHED THEN INSERT ROW
"""


def cargar_registros(cliente: bigquery.Client, proyecto: str, dataset: str, registros: list,
                     archivo: str, lote_id: str, tabla: str = "precios_diarios",
                     max_bytes: int = 200 * 1024 * 1024) -> int:
    """Carga los registros con MERGE. Devuelve el número de filas insertadas o actualizadas."""
    if not registros:
        return 0
    ahora = datetime.now(timezone.utc).isoformat()
    filas = [dict(r.a_dict(), archivo=archivo, lote_id=lote_id, cargado_en=ahora) for r in registros]
    fechas = sorted({f["fecha"] for f in filas})

    sufijo = re.sub(r"[^A-Za-z0-9_]", "_", lote_id)[:60]
    staging = f"{proyecto}.{dataset}._staging_{sufijo}"
    destino = f"{proyecto}.{dataset}.{tabla}"

    carga = bigquery.LoadJobConfig(
        schema=ESQUEMA,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    cliente.load_table_from_json(filas, staging, job_config=carga).result()
    try:
        consulta = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ArrayQueryParameter("fechas", "DATE", fechas)],
            maximum_bytes_billed=max_bytes,   # tope de costo por consulta
        )
        job = cliente.query(MERGE_SQL.format(destino=destino, staging=staging), job_config=consulta)
        job.result()
        return job.num_dml_affected_rows or 0
    finally:
        cliente.delete_table(staging, not_found_ok=True)


# ---------------------------------------------------------------------------
# Histórico mensual (series del DANE 2013–2026)
# ---------------------------------------------------------------------------

ESQUEMA_MENSUAL = [
    bigquery.SchemaField("fecha", "DATE", mode="REQUIRED"),
    bigquery.SchemaField("grupo", "STRING"),
    bigquery.SchemaField("producto", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("cod_cpc", "STRING"),
    bigquery.SchemaField("mercado", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("ciudad", "STRING"),
    bigquery.SchemaField("departamento", "STRING"),
    bigquery.SchemaField("cod_municipio", "STRING"),
    bigquery.SchemaField("precio_kg", "INT64"),
    bigquery.SchemaField("archivo", "STRING"),
    bigquery.SchemaField("lote_id", "STRING"),
    bigquery.SchemaField("cargado_en", "TIMESTAMP"),
]

# El histórico puede repetir una misma (fecha, producto, mercado); el MERGE
# exige una sola fila de origen por clave, así que se deduplica en SQL.
MERGE_MENSUAL_SQL = """
MERGE `{destino}` AS t
USING (
  SELECT * EXCEPT(rn) FROM (
    SELECT *, ROW_NUMBER() OVER (
      PARTITION BY fecha, producto, mercado
      ORDER BY precio_kg IS NULL, cod_cpc IS NULL) AS rn
    FROM `{staging}`)
  WHERE rn = 1
) AS s
ON t.fecha = s.fecha AND t.producto = s.producto AND t.mercado = s.mercado
   AND t.fecha IN UNNEST(@fechas)
WHEN MATCHED THEN UPDATE SET
  grupo = s.grupo, cod_cpc = s.cod_cpc, ciudad = s.ciudad, departamento = s.departamento,
  cod_municipio = s.cod_municipio, precio_kg = s.precio_kg, archivo = s.archivo,
  lote_id = s.lote_id, cargado_en = s.cargado_en
WHEN NOT MATCHED THEN INSERT ROW
"""


def cargar_mensual(cliente: bigquery.Client, proyecto: str, dataset: str, filas,
                   archivo: str, lote_id: str, tabla: str = "precios_mensuales",
                   max_bytes: int = 1024 ** 3) -> tuple[int, int]:
    """Carga filas del histórico con MERGE, escribiéndolas antes a un archivo
    temporal para no tener cientos de miles de filas en memoria.

    Devuelve (filas_enviadas, filas_insertadas_o_actualizadas).
    """
    import json
    import tempfile

    ahora = datetime.now(timezone.utc).isoformat()
    fechas: set[str] = set()
    enviadas = 0
    with tempfile.TemporaryFile("w+b") as tmp:
        for f in filas:
            fechas.add(f["fecha"])
            fila = dict(f, archivo=archivo, lote_id=lote_id, cargado_en=ahora)
            tmp.write(json.dumps(fila, ensure_ascii=False).encode("utf-8") + b"\n")
            enviadas += 1
        if not enviadas:
            return 0, 0
        tmp.seek(0)

        sufijo = re.sub(r"[^A-Za-z0-9_]", "_", lote_id)[:60]
        staging = f"{proyecto}.{dataset}._staging_{sufijo}"
        destino = f"{proyecto}.{dataset}.{tabla}"
        carga = bigquery.LoadJobConfig(
            schema=ESQUEMA_MENSUAL,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )
        cliente.load_table_from_file(tmp, staging, job_config=carga).result()

    try:
        consulta = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ArrayQueryParameter("fechas", "DATE", sorted(fechas))],
            maximum_bytes_billed=max_bytes,
        )
        job = cliente.query(MERGE_MENSUAL_SQL.format(destino=destino, staging=staging),
                            job_config=consulta)
        job.result()
        return enviadas, job.num_dml_affected_rows or 0
    finally:
        cliente.delete_table(staging, not_found_ok=True)
