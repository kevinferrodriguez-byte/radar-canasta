"""Parser del anexo diario del SIPSA (DANE).

El anexo en Excel trae una fila por producto y, por cada central de abasto,
dos columnas: precio por kilogramo y variación frente al día de mercado
anterior. Este módulo lo convierte a formato largo: un registro por
fecha, producto y mercado.

Uso:
    from radar_canasta.sipsa_diario import leer_boletin
    registros, resumen = leer_boletin(open("anex-SIPSADiario-30oct2026.xlsx", "rb").read())
"""
from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date

import openpyxl

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
NO_DISPONIBLE = {"n.d.", "n.d", "nd", "-", ""}
PRECIO_MIN, PRECIO_MAX = 50, 200_000  # $/kg razonables para validar


@dataclass
class Registro:
    fecha: str                 # AAAA-MM-DD
    grupo: str
    producto: str
    variedad_predominante: bool
    mercado: str
    ciudad: str
    precio_kg: int | None
    var_pct: float | None      # en porcentaje (2.0 = 2 %)
    fuente: str = "anexo_excel"

    def a_dict(self) -> dict:
        return asdict(self)


@dataclass
class Resumen:
    fecha: str | None = None
    productos: int = 0
    mercados: int = 0
    registros: int = 0
    precios_disponibles: int = 0
    precios_no_disponibles: int = 0
    precios_rechazados: list = field(default_factory=list)

    def a_dict(self) -> dict:
        return asdict(self)


def limpiar_texto(valor) -> str:
    """Quita saltos de línea y espacios repetidos."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFC", str(valor))
    return re.sub(r"\s+", " ", texto).strip()


def limpiar_producto(nombre: str) -> tuple[str, bool]:
    """'Papa  criolla' -> ('Papa criolla', False); 'Tomate*' -> ('Tomate', True)."""
    texto = limpiar_texto(nombre)
    predominante = "*" in texto
    texto = re.sub(r"\s*\*\s*", " ", texto).strip()
    return re.sub(r"\s+", " ", texto), predominante


def ciudad_de_mercado(mercado: str) -> str:
    """'Bogotá, Corabastos' -> 'Bogotá'; 'Barranquilla' -> 'Barranquilla'."""
    return mercado.split(",")[0].strip()


def leer_fecha(texto: str) -> date:
    """'Viernes 30 de octubre de 2026' -> date(2026, 10, 30)."""
    t = limpiar_texto(texto).lower()
    # Tolera espacios faltantes: el boletín del 11-nov-2026 dice "11 denoviembre de 2026".
    meses = "|".join(MESES)
    m = re.search(rf"(\d{{1,2}})\s*de\s*({meses})\s*(?:del|de)\s*(\d{{4}})", t)
    if not m or m.group(2) not in MESES:
        raise ValueError(f"No se reconoce la fecha del boletín: {texto!r}")
    return date(int(m.group(3)), MESES[m.group(2)], int(m.group(1)))


def _es_no_disponible(valor) -> bool:
    return valor is None or (isinstance(valor, str) and valor.strip().lower() in NO_DISPONIBLE)


def _a_numero(valor) -> float | None:
    if _es_no_disponible(valor):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip().replace("$", "").replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        raise ValueError(f"Valor no numérico: {valor!r}") from None


def leer_boletin(contenido: bytes) -> tuple[list[Registro], Resumen]:
    """Convierte el anexo diario (bytes del .xlsx) en registros de formato largo."""
    libro = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    hoja = libro.worksheets[0]
    filas = [list(f) for f in hoja.iter_rows(values_only=True)]
    libro.close()

    # 1. Encabezado: la fila que empieza por "Precio $/Kg" trae los mercados.
    i_enc = next((i for i, f in enumerate(filas) if limpiar_texto(f[0]).lower().startswith("precio")), None)
    if i_enc is None:
        raise ValueError("No se encontró la fila de encabezado 'Precio $/Kg'.")

    # 2. Fecha: el texto con un año que aparece antes del encabezado.
    fecha = None
    for f in filas[:i_enc]:
        if f and f[0] and re.search(r"\d{4}", str(f[0])):
            fecha = leer_fecha(str(f[0]))
    if fecha is None:
        raise ValueError("No se encontró la fecha del boletín.")

    # 3. Mercados: cada uno ocupa dos columnas (Precio, Var %).
    enc, sub = filas[i_enc], filas[i_enc + 1]
    mercados = []  # (columna_precio, nombre)
    for c, valor in enumerate(enc[1:], start=1):
        nombre = limpiar_texto(valor)
        if nombre and limpiar_texto(sub[c]).lower().startswith("precio"):
            mercados.append((c, nombre))
    if not mercados:
        raise ValueError("No se encontraron mercados en el encabezado.")

    resumen = Resumen(fecha=fecha.isoformat(), mercados=len(mercados))
    registros: list[Registro] = []
    grupo = ""
    for fila in filas[i_enc + 2:]:
        etiqueta = limpiar_texto(fila[0])
        if not etiqueta:
            continue
        if etiqueta.startswith("*") or etiqueta.lower().startswith(("var%", "var %", "n.d", "fuente")):
            continue  # notas al pie
        valores = [fila[c] for c, _ in mercados] + [fila[c + 1] for c, _ in mercados]
        if all(v is None for v in valores):
            grupo = etiqueta  # fila de grupo: "Verduras y hortalizas", etc.
            continue

        producto, predominante = limpiar_producto(etiqueta)
        resumen.productos += 1
        for c, mercado in mercados:
            precio, var = _a_numero(fila[c]), _a_numero(fila[c + 1])
            if precio is None:
                resumen.precios_no_disponibles += 1
            elif not (PRECIO_MIN <= precio <= PRECIO_MAX):
                resumen.precios_rechazados.append({"producto": producto, "mercado": mercado, "precio": precio})
                precio, var = None, None
            else:
                resumen.precios_disponibles += 1
            registros.append(Registro(
                fecha=fecha.isoformat(),
                grupo=grupo,
                producto=producto,
                variedad_predominante=predominante,
                mercado=mercado,
                ciudad=ciudad_de_mercado(mercado),
                precio_kg=int(round(precio)) if precio is not None else None,
                var_pct=round(var * 100, 2) if var is not None else None,
            ))

    resumen.registros = len(registros)
    return registros, resumen


if __name__ == "__main__":  # prueba rápida: python -m radar_canasta.sipsa_diario archivo.xlsx
    import json
    import sys

    regs, res = leer_boletin(open(sys.argv[1], "rb").read())
    print(json.dumps(res.a_dict(), ensure_ascii=False, indent=2))
    print(json.dumps(regs[0].a_dict(), ensure_ascii=False))
