import csv
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def test_equivalencias_apuntan_a_productos_del_catalogo():
    catalogo = {f["producto"] for f in csv.DictReader(open(DATA / "catalogo_productos.csv", encoding="utf-8"))}
    equiv = list(csv.DictReader(open(DATA / "equivalencias_productos.csv", encoding="utf-8")))
    assert len(equiv) == 13
    assert {e["producto"] for e in equiv} <= catalogo
    assert len({e["producto"] for e in equiv}) == len(equiv)      # sin repetidos
    tomate = next(e for e in equiv if e["producto"] == "Tomate")
    assert tomate["producto_historico"] == "Tomate chonto"         # no "Tomate de árbol"
