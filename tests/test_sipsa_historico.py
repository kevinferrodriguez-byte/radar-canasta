"""Pruebas del parser del histórico con libros sintéticos que imitan los dos
formatos del DANE (vistos en Cloud Shell el 8 dic 2026)."""
import json
from datetime import datetime
from unittest.mock import MagicMock

import openpyxl
import pytest

from radar_canasta.carga_bq import cargar_mensual
from radar_canasta.sipsa_historico import ResumenHistorico, contar_duplicados, leer_historico

ENC_ANTIGUO = ["Fecha", "Grupo", "Producto", "Mercado", "Precio  por kilogramo*", None, None]
ENC_NUEVO = ["Fecha", "Grupo", "Producto", "Código CPC", "Mercado", "Departamento",
             "Código departamento", "Municipio", "Código municipio", "Precio promedio por kilogramo*"]


def _portada(ws, titulo):
    for _ in range(3):
        ws.append([None] * 7)
    ws.append(["Precios mayoristas"])
    ws.append([None])
    ws.append([titulo])


@pytest.fixture
def libro_antiguo(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "Índice"
    wb.active.append(["Contenido"])
    for mes, nombre in [(10, "Oct 20"), (11, "Nov 20")]:
        ws = wb.create_sheet(nombre)
        _portada(ws, f"Mes {mes} de 2020")
        ws.append(ENC_ANTIGUO)
        f = datetime(2020, mes, 1)
        ws.append([f, "VERDURAS Y HORTALIZAS", "Acelga", "Armenia, Mercar", 1250, None, None])
        ws.append([f, "VERDURAS Y HORTALIZAS", "Acelga", "Bogotá, D.C., Corabastos", 1008, None, None])
        ws.append([f, "TUBÉRCULOS, RAÍCES Y PLÁTANOS", "Papa  criolla*", "Bogotá, D.C., Corabastos", "n.d.", None, None])
        ws.append([f, "FRUTAS", "Mango", "Cali, Cavasa", 5_000_000, None, None])   # fuera de rango
        ws.append(["* Precio promedio por kilogramo"])
    ruta = tmp_path / "antiguo.xlsx"
    wb.save(ruta)
    return ruta


@pytest.fixture
def libro_nuevo(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2026"
    _portada(ws, "SISTEMA DE INFORMACIÓN DE PRECIOS")
    ws.append(ENC_NUEVO)
    for mes in (1, 2):
        f = datetime(2026, mes, 1)
        ws.append([f, "VERDURAS Y HORTALIZAS", "Acelga", "0121903", "Armenia, Mercar", "QUINDÍO", "63", "ARMENIA", "63001", 1451])
        ws.append([f, "VERDURAS Y HORTALIZAS", "Acelga", "0121903", "Bogotá, D.C., Corabastos", "BOGOTÁ, D.C.", "11", "BOGOTÁ, D.C.", "11001", 736.4])
    fuentes = wb.create_sheet("Fuentes")
    fuentes.append(["Fuente", "Departamento", "Código departamento", "Municipio", "Código municipio"])
    fuentes.append(["Armenia, Mercar", "QUINDÍO", "63", "ARMENIA", "63001"])
    wb.create_sheet("CPC").append(["Código", "Descripción"])
    ruta = tmp_path / "nuevo.xlsx"
    wb.save(ruta)
    return ruta


def test_formato_antiguo_una_hoja_por_mes(libro_antiguo):
    r = ResumenHistorico()
    filas = list(leer_historico(libro_antiguo, r))
    assert len(filas) == 8 and r.registros == 8
    assert r.hojas_leidas == ["Oct 20", "Nov 20"] and r.hojas_ignoradas == ["Índice"]
    assert (r.fecha_min, r.fecha_max, r.meses) == ("2020-10-01", "2020-11-01", 2)
    assert r.sin_precio == 4 and r.precios_rechazados == 2
    papa = next(f for f in filas if f["producto"] == "Papa criolla")
    assert papa["precio_kg"] is None and papa["ciudad"] == "Bogotá"
    assert filas[0] == {
        "fecha": "2020-10-01", "grupo": "VERDURAS Y HORTALIZAS", "producto": "Acelga",
        "cod_cpc": None, "mercado": "Armenia, Mercar", "ciudad": "Armenia",
        "departamento": None, "cod_municipio": None, "precio_kg": 1250,
    }
    assert contar_duplicados(filas) == 0


def test_formato_2013_2019_usa_fuente_en_vez_de_mercado(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "1.1"
    _portada(ws, "Año 2013 ")
    ws.append(["Fecha", "Grupo", "Producto", "Fuente", "Precio ", None])
    ws.append([datetime(2013, 1, 1), "CARNES", "Alas de pollo con costillar", "Barranquilla, Barranquillita", 3073, None])
    ws.append([datetime(2013, 1, 1), "PROCESADOS", "Café instantáneo", "Cali, La Floresta", 265_278, None])
    ruta = tmp_path / "2013.xlsx"
    wb.save(ruta)
    r = ResumenHistorico()
    filas = list(leer_historico(ruta, r))
    assert r.hojas_leidas == ["1.1"] and len(filas) == 2 and r.precios_rechazados == 0
    assert filas[0]["mercado"] == "Barranquilla, Barranquillita" and filas[0]["precio_kg"] == 3073
    assert filas[1]["precio_kg"] == 265_278   # café instantáneo: caro pero válido


def test_formato_nuevo_una_hoja_por_anio(libro_nuevo):
    r = ResumenHistorico()
    filas = list(leer_historico(libro_nuevo, r))
    assert len(filas) == 4
    assert r.hojas_leidas == ["2026"] and r.hojas_ignoradas == ["Fuentes", "CPC"]
    assert (r.productos, r.mercados, r.meses) == (1, 2, 2)
    bog = filas[1]
    assert bog["cod_cpc"] == "0121903" and bog["cod_municipio"] == "11001"
    assert bog["departamento"] == "BOGOTÁ, D.C." and bog["precio_kg"] == 736


def test_cargar_mensual_escribe_ndjson_y_deduplica_en_sql(libro_nuevo):
    cliente = MagicMock()
    enviados = []
    cliente.load_table_from_file.side_effect = lambda fh, *a, **k: enviados.extend(fh.read().splitlines()) or MagicMock()
    cliente.query.return_value.num_dml_affected_rows = 4
    n, afectadas = cargar_mensual(cliente, "proy", "radar_plata", leer_historico(libro_nuevo),
                                  archivo="gs://b/h.xlsx", lote_id="hist_2026_1")
    assert (n, afectadas) == (4, 4)
    assert json.loads(enviados[0])["lote_id"] == "hist_2026_1"
    sql = cliente.query.call_args.args[0]
    assert "MERGE `proy.radar_plata.precios_mensuales`" in sql and "ROW_NUMBER()" in sql
    cfg = cliente.query.call_args.kwargs["job_config"]
    assert [str(v) for v in cfg.query_parameters[0].values] == ["2026-01-01", "2026-02-01"]
    cliente.delete_table.assert_called_once()
