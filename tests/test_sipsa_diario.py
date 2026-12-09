from datetime import date
from pathlib import Path

import pytest

from radar_canasta.sipsa_diario import (
    ciudad_de_mercado, leer_boletin, leer_fecha, limpiar_producto,
)

FIXTURE = Path(__file__).parent / "fixtures" / "anex-SIPSADiario-30oct2026.xlsx"


@pytest.fixture(scope="module")
def boletin():
    return leer_boletin(FIXTURE.read_bytes())


def test_fecha_del_boletin():
    assert leer_fecha("Viernes 30 de octubre de 2026") == date(2026, 10, 30)
    assert leer_fecha("Lunes 2 de marzo del 2026") == date(2026, 3, 2)


def test_limpieza_de_nombres():
    assert limpiar_producto("Papa  criolla") == ("Papa criolla", False)
    assert limpiar_producto("Tomate*") == ("Tomate", True)
    assert limpiar_producto("Aguacate *") == ("Aguacate", True)
    assert ciudad_de_mercado("Bogotá, Corabastos") == "Bogotá"
    assert ciudad_de_mercado("Barranquilla") == "Barranquilla"


def test_dimensiones(boletin):
    registros, resumen = boletin
    assert resumen.fecha == "2026-10-30"
    assert resumen.productos == 36
    assert resumen.mercados == 16
    assert resumen.registros == 36 * 16 == len(registros)


def test_disponibilidad(boletin):
    _, resumen = boletin
    assert resumen.precios_no_disponibles == 150          # 26 % del boletín
    assert resumen.precios_disponibles == 576 - 150
    assert resumen.precios_rechazados == []


def test_grupos(boletin):
    registros, _ = boletin
    grupos = {r.grupo for r in registros}
    assert grupos == {"Verduras y hortalizas", "Frutas frescas", "Tubérculos, raíces y plátanos"}


def test_valor_conocido(boletin):
    registros, _ = boletin
    tomate = next(r for r in registros if r.producto == "Tomate" and r.ciudad == "Barranquilla")
    assert tomate.precio_kg == 3931
    assert tomate.var_pct == -6.0
    assert tomate.variedad_predominante is True
    assert tomate.grupo == "Verduras y hortalizas"


def test_no_disponible_es_nulo(boletin):
    registros, _ = boletin
    r = next(r for r in registros if r.producto == "Cebolla junca" and r.ciudad == "Barranquilla")
    assert r.precio_kg is None and r.var_pct is None


def test_sin_duplicados(boletin):
    registros, _ = boletin
    llaves = {(r.fecha, r.producto, r.mercado) for r in registros}
    assert len(llaves) == len(registros)


def test_fecha_con_espacios_faltantes():
    from datetime import date
    from radar_canasta.sipsa_diario import leer_fecha
    assert leer_fecha("Miércoles 11 denoviembre de 2026") == date(2026, 11, 11)
    assert leer_fecha("Viernes 30 de octubre de 2026") == date(2026, 10, 30)
    assert leer_fecha("Lunes 1 de diciembre del 2026") == date(2026, 12, 1)
