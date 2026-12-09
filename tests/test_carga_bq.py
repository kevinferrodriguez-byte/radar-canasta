from pathlib import Path
from unittest.mock import MagicMock

from radar_canasta.carga_bq import cargar_registros
from radar_canasta.sipsa_diario import leer_boletin

FIXTURE = Path(__file__).parent / "fixtures" / "anex-SIPSADiario-30oct2026.xlsx"


def test_merge_idempotente_con_cliente_simulado():
    registros, _ = leer_boletin(FIXTURE.read_bytes())
    cliente = MagicMock()
    cliente.query.return_value.num_dml_affected_rows = 576
    n = cargar_registros(cliente, "proy", "radar_plata", registros, archivo="gs://b/x.xlsx", lote_id="diario_2026-10-30_1")
    assert n == 576
    filas, staging = cliente.load_table_from_json.call_args.args[:2]
    assert staging == "proy.radar_plata._staging_diario_2026_10_30_1"
    assert len(filas) == 576 and filas[0]["lote_id"] == "diario_2026-10-30_1"
    sql = cliente.query.call_args.args[0]
    assert "MERGE `proy.radar_plata.precios_diarios`" in sql and "WHEN NOT MATCHED THEN INSERT ROW" in sql
    cfg = cliente.query.call_args.kwargs["job_config"]
    assert cfg.maximum_bytes_billed == 200 * 1024 * 1024
    assert [str(v) for v in cfg.query_parameters[0].values] == ["2026-10-30"]
    cliente.delete_table.assert_called_once_with(staging, not_found_ok=True)


def test_sin_registros_no_toca_bigquery():
    cliente = MagicMock()
    assert cargar_registros(cliente, "p", "d", [], archivo="a", lote_id="l") == 0
    cliente.load_table_from_json.assert_not_called()
