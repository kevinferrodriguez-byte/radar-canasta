import base64
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

from servicios import api


class _Doc:
    def __init__(self, datos=None):
        self._d = datos
        self.exists = datos is not None
        self.guardado = None

    def get(self, campo=None):
        return self if campo is None else self._d[campo]

    def to_dict(self):
        return self._d

    def set(self, d):
        self.guardado = d


def _cliente_con(doc):
    db = MagicMock()
    db.collection.return_value.document.return_value = doc
    return db


def test_pronostico_consulta_bigquery_y_guarda_en_cache(monkeypatch):
    doc = _Doc()
    monkeypatch.setattr(api, "clientes", lambda: (MagicMock(), _cliente_con(doc)))
    serie = [{"tipo": "real", "mes": "2026-10-01", "precio_kg": 3000, "minimo": None, "maximo": None}]
    consultas = []
    monkeypatch.setattr(api, "consultar_bq", lambda sql, p: consultas.append(p) or serie)
    info = base64.urlsafe_b64encode(json.dumps({"email": "a@b.co"}).encode()).decode().rstrip("=")
    r = api.app.test_client().get("/v1/pronosticos?producto=Tomate&ciudad=Cali",
                                  headers={"X-Apigateway-Api-Userinfo": info})
    assert r.status_code == 200 and r.headers["X-Origen-Datos"] == "bigquery"
    assert r.get_json()["serie"] == serie and consultas == [{"producto": "Tomate", "ciudad": "Cali"}]
    assert doc.guardado["clave"] == "pronostico|Tomate|Cali"


def test_pronostico_sale_de_cache_si_esta_vigente(monkeypatch):
    doc = _Doc({"datos": [{"mes": "2026-11-01"}], "expira": datetime.now(timezone.utc) + timedelta(hours=1)})
    monkeypatch.setattr(api, "clientes", lambda: (MagicMock(), _cliente_con(doc)))
    monkeypatch.setattr(api, "consultar_bq", lambda *a: (_ for _ in ()).throw(AssertionError("no debía consultar")))
    r = api.app.test_client().get("/v1/pronosticos?producto=Tomate")
    assert r.status_code == 200 and r.headers["X-Origen-Datos"] == "cache"


def test_pronostico_sin_producto_es_400():
    assert api.app.test_client().get("/v1/pronosticos").status_code == 400


def test_alertas_desde_firestore(monkeypatch):
    doc = _Doc({"fecha": "2026-12-07", "detalle": [{"producto": "Ahuyama"}], "texto": "hola"})
    monkeypatch.setattr(api, "clientes", lambda: (MagicMock(), _cliente_con(doc)))
    fechas = []
    monkeypatch.setattr(api, "precios_del_dia", lambda f: fechas.append(f) or ([{"producto": "Ahuyama", "precio_kg": 3642}], "cache"))
    r = api.app.test_client().get("/v1/alertas")
    assert r.get_json()["fecha"] == "2026-12-07" and r.headers["X-Origen-Datos"] == "firestore"
    assert r.get_json()["precios"][0]["precio_kg"] == 3642 and fechas == ["2026-12-07"]


def test_alertas_sin_precios_no_falla(monkeypatch):
    doc = _Doc({"fecha": "2026-12-07", "detalle": [], "texto": None})
    monkeypatch.setattr(api, "clientes", lambda: (MagicMock(), _cliente_con(doc)))
    monkeypatch.setattr(api, "precios_del_dia", lambda f: (_ for _ in ()).throw(RuntimeError("vista no existe")))
    r = api.app.test_client().get("/v1/alertas")
    assert r.status_code == 200 and r.get_json()["precios"] == []


def test_pagina_inyecta_configuracion(monkeypatch):
    monkeypatch.setenv("FIREBASE_API_KEY", "CLAVE123")
    monkeypatch.setattr(api, "PROYECTO", "proy")
    html = api.app.test_client().get("/").get_data(as_text=True)
    assert 'apiKey: "CLAVE123"' in html and "proy.firebaseapp.com" in html
    assert "__IMG_" not in html and "data:image/png;base64," in html
