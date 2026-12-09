import csv
from pathlib import Path

from radar_canasta.sipsa_diario import leer_boletin

RAIZ = Path(__file__).resolve().parents[1]


def test_catalogo_cubre_todos_los_productos_del_boletin():
    with open(RAIZ / "data" / "catalogo_productos.csv", encoding="utf-8") as f:
        catalogo = {fila["producto"]: fila for fila in csv.DictReader(f)}
    registros, _ = leer_boletin((RAIZ / "tests" / "fixtures" / "anex-SIPSADiario-30oct2026.xlsx").read_bytes())
    productos = {r.producto for r in registros}
    assert productos == set(catalogo)
    for r in registros:
        assert catalogo[r.producto]["grupo"] == r.grupo


def test_grupos_iva():
    with open(RAIZ / "data" / "catalogo_productos.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    conteo = {g: sum(1 for x in filas if x["grupo_iva"] == g) for g in ("propuesta", "control", "otro")}
    assert conteo == {"propuesta": 10, "control": 3, "otro": 23}
