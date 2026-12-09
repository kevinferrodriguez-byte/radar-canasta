import base64
import json
from datetime import date
from unittest.mock import MagicMock

import pytest

from servicios import alertas, ingesta, procesamiento


# ---------------- ingesta ----------------

def test_url_del_boletin_usa_dia_con_dos_digitos():
    assert ingesta.url_boletin(date(2026, 12, 1)) == \
        "https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSADiario-01dic2026.xlsx"
    assert ingesta.objeto_bronce(date(2026, 11, 11)) == "sipsa/diario/2026/2026-11-11.xlsx"


def test_solo_revisa_dias_habiles():
    # martes 8 dic 2026, 4 días atrás: sáb 5 y dom 6 se omiten
    assert ingesta.fechas_a_revisar(date(2026, 12, 8), 4) == [date(2026, 12, 7), date(2026, 12, 8)]


class _Resp:
    def __init__(self, codigo, contenido=b""):
        self.status_code, self.content = codigo, contenido

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_ingesta_descarga_lo_nuevo_y_omite_lo_existente():
    existentes = {"sipsa/diario/2026/2026-12-03.xlsx"}
    subidos = {}

    class Blob:
        def __init__(self, nombre): self.nombre = nombre
        def exists(self): return self.nombre in existentes
        def upload_from_string(self, datos, content_type): subidos[self.nombre] = datos

    bucket = MagicMock()
    bucket.name = "p-bronce"
    bucket.blob.side_effect = Blob
    sesion = MagicMock()
    sesion.get.side_effect = lambda url, timeout: _Resp(404) if "07dic" in url else _Resp(200, b"PK-excel")
    publicados = []
    r = ingesta.ejecutar(date(2026, 12, 7), 5, bucket, publicados.append, sesion)
    estados = {x["fecha"]: x["estado"] for x in r}
    assert estados == {"2026-12-03": "ya_estaba", "2026-12-04": "descargado", "2026-12-07": "no_publicado"}
    assert list(subidos) == ["sipsa/diario/2026/2026-12-04.xlsx"]
    assert json.loads(publicados[0])["objeto"] == "sipsa/diario/2026/2026-12-04.xlsx"


def test_ingesta_rechaza_respuesta_que_no_es_excel():
    sesion = MagicMock()
    sesion.get.return_value = _Resp(200, b"<html>error</html>")
    with pytest.raises(ValueError):
        ingesta.descargar("https://x", sesion)


# ---------------- procesamiento ----------------

def test_procesamiento_carga_y_publica(monkeypatch):
    from pathlib import Path
    fixture = (Path(__file__).parent / "fixtures" / "anex-SIPSADiario-30oct2026.xlsx").read_bytes()
    gcs, bq, editor = MagicMock(), MagicMock(), MagicMock()
    gcs.bucket.return_value.blob.return_value.download_as_bytes.return_value = fixture
    bq.query.return_value.num_dml_affected_rows = 576
    monkeypatch.setattr(procesamiento, "clientes", lambda: (gcs, bq, editor))
    datos = base64.b64encode(json.dumps({"bucket": "b", "objeto": "sipsa/diario/2026/2026-10-30.xlsx"}).encode()).decode()
    r = procesamiento.app.test_client().post("/", json={"message": {"data": datos, "messageId": "42"}})
    assert r.status_code == 204
    publicado = json.loads(editor.publish.call_args.args[1])
    assert publicado == {"fecha": "2026-10-30", "filas": 576, "mercados": 16, "no_disponibles": 150}


# ---------------- alertas ----------------

FILAS = [
    {"producto": "Ahuyama", "grupo_iva": "otro", "alerta": "alza sostenida", "mercados": 8,
     "desviacion_pct": 67.8, "ciudades": "Bogotá, Cali, Medellín", "fecha": date(2026, 12, 7)},
    {"producto": "Tomate", "grupo_iva": "propuesta", "alerta": "alza sostenida", "mercados": 3,
     "desviacion_pct": 25.0, "ciudades": "Cali, Pereira", "fecha": date(2026, 12, 7)},
    {"producto": "Habichuela", "grupo_iva": "otro", "alerta": "baja sostenida", "mercados": 11,
     "desviacion_pct": -50.4, "ciudades": "Cali, Cúcuta", "fecha": date(2026, 12, 7)},
]


def test_mensaje_de_telegram():
    texto = alertas.armar_mensaje(FILAS, date(2026, 12, 7))
    assert texto.startswith("<b>🛒 Radar Canasta · 7 dic 2026</b>")
    assert "• <b>Ahuyama</b>: +68 % en 8 mercados (Bogotá, Cali, Medellín)" in texto
    assert "<b>Tomate</b> <i>(propuesta IVA)</i>: +25 %" in texto
    assert "• <b>Habichuela</b>: −50 % en 11 mercados" in texto
    assert texto.index("Subiendo") < texto.index("Bajando")
    assert alertas.armar_mensaje([], date(2026, 12, 7)) is None


def test_alertas_no_reenvia_el_mismo_dia(monkeypatch):
    bq, db = MagicMock(), MagicMock()
    db.collection.return_value.document.return_value.get.return_value.exists = True
    db.collection.return_value.document.return_value.get.return_value.to_dict.return_value = {"enviado": True}
    monkeypatch.setattr(alertas, "clientes", lambda: (bq, db))
    monkeypatch.setattr(alertas, "consultar_alertas", lambda _bq: FILAS)
    enviar = MagicMock()
    monkeypatch.setattr(alertas, "enviar_telegram", enviar)
    assert alertas.procesar()["estado"] == "ya_enviado"
    enviar.assert_not_called()


def test_sin_token_solo_registra(monkeypatch):
    monkeypatch.delenv("TELEGRAM_TOKEN", raising=False)
    assert alertas.enviar_telegram("hola") is False
