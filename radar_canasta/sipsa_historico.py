"""Parser de las series históricas de precios mayoristas del SIPSA (DANE).

El DANE publica el histórico en dos formatos, ambos con precios promedio
MENSUALES (la fecha es el día 1 de cada mes):

* 2013–2022: una hoja por año ("1.1"…"1.5" para 2013–2017, "2018") o por
  mes ("Ene 19", "Oct 20") con columnas
  Fecha | Grupo | Producto | Mercado (o "Fuente" hasta 2019) | Precio por kilogramo*
* 2023 en adelante: una hoja por año ("2026") con columnas
  Fecha | Grupo | Producto | Código CPC | Mercado | Departamento |
  Código departamento | Municipio | Código municipio | Precio promedio por kilogramo*

En lugar de depender de posiciones fijas, el parser busca en cada hoja la
fila de encabezados que empieza por "Fecha" y ubica las columnas por nombre.
Las hojas sin esa fila (índice, "Fuentes", "CPC") se ignoran.

Uso:
    from radar_canasta.sipsa_historico import leer_historico
    for fila in leer_historico("anex-SIPSA-SerieHistoricaMayorista-2026.xlsx"):
        ...
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Iterator

import openpyxl

from radar_canasta.sipsa_diario import (
    PRECIO_MIN, ciudad_de_mercado, limpiar_producto, limpiar_texto,
)

# El histórico incluye productos procesados caros por kilo (p. ej. café
# instantáneo, más de $260.000/kg en 2026), así que el tope es más alto que
# en el boletín diario.
PRECIO_MAX = 1_000_000

# Nombre normalizado del encabezado -> nombre de la columna de salida.
COLUMNAS = {
    "fecha": "fecha",
    "grupo": "grupo",
    "producto": "producto",
    "codigo cpc": "cod_cpc",
    "mercado": "mercado",
    "fuente": "mercado",          # 2013–2019 llaman "Fuente" a la central de abasto
    "departamento": "departamento",
    "codigo departamento": "cod_departamento",
    "municipio": "municipio",
    "codigo municipio": "cod_municipio",
}


def _normalizar(valor) -> str:
    """'Código  CPC' -> 'codigo cpc' (sin tildes, minúsculas, sin '*')."""
    texto = limpiar_texto(valor).lower().replace("*", "").strip()
    texto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _columna(encabezado) -> str | None:
    nombre = _normalizar(encabezado)
    if nombre.startswith("precio"):
        return "precio_kg"
    return COLUMNAS.get(nombre)


def _codigo(valor) -> str | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return limpiar_texto(valor)


def _precio(valor) -> tuple[int | None, bool]:
    """Devuelve (precio, rechazado). Texto como 'n.d.' -> (None, False)."""
    if isinstance(valor, str):
        try:
            valor = float(valor.replace(".", "").replace(",", ".").replace("$", "").strip())
        except ValueError:
            return None, False
    if not isinstance(valor, (int, float)):
        return None, False
    precio = round(valor)
    if not PRECIO_MIN <= precio <= PRECIO_MAX:
        return None, True
    return precio, False


def _fecha(valor) -> date | None:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return None


@dataclass
class ResumenHistorico:
    archivo: str = ""
    hojas_leidas: list = field(default_factory=list)
    hojas_ignoradas: list = field(default_factory=list)
    registros: int = 0
    sin_precio: int = 0
    precios_rechazados: int = 0
    fecha_min: str | None = None
    fecha_max: str | None = None
    meses: int = 0
    productos: int = 0
    mercados: int = 0

    def a_dict(self) -> dict:
        return asdict(self)


def leer_historico(ruta_o_archivo, resumen: ResumenHistorico | None = None) -> Iterator[dict]:
    """Recorre el libro y entrega un dict por fecha, producto y mercado.

    Es un generador: no carga todo el archivo en memoria. Si se pasa un
    `resumen`, se va llenando con los conteos mientras se recorre.
    """
    resumen = resumen if resumen is not None else ResumenHistorico()
    meses, productos, mercados = set(), set(), set()
    libro = openpyxl.load_workbook(ruta_o_archivo, read_only=True, data_only=True)
    try:
        for hoja in libro.worksheets:
            mapa: dict[int, str] | None = None
            for fila in hoja.iter_rows(values_only=True):
                if not fila:
                    continue
                if mapa is None:
                    if _normalizar(fila[0]) == "fecha":
                        mapa = {i: c for i, v in enumerate(fila) if (c := _columna(v))}
                        if not {"producto", "mercado", "precio_kg"} <= set(mapa.values()):
                            mapa = None   # se parecía, pero no es la tabla de precios
                    continue

                valores = {col: fila[i] for i, col in mapa.items() if i < len(fila)}
                fecha = _fecha(valores.get("fecha"))
                if fecha is None:
                    continue          # notas al pie o filas vacías
                producto, _ = limpiar_producto(valores.get("producto"))
                mercado = limpiar_texto(valores.get("mercado"))
                if not producto or not mercado:
                    continue
                precio, rechazado = _precio(valores.get("precio_kg"))
                resumen.registros += 1
                resumen.sin_precio += precio is None
                resumen.precios_rechazados += rechazado
                meses.add(fecha); productos.add(producto); mercados.add(mercado)
                yield {
                    "fecha": fecha.isoformat(),
                    "grupo": limpiar_texto(valores.get("grupo")) or None,
                    "producto": producto,
                    "cod_cpc": _codigo(valores.get("cod_cpc")),
                    "mercado": mercado,
                    "ciudad": ciudad_de_mercado(mercado),
                    "departamento": limpiar_texto(valores.get("departamento")) or None,
                    "cod_municipio": _codigo(valores.get("cod_municipio")),
                    "precio_kg": precio,
                }
            (resumen.hojas_leidas if mapa else resumen.hojas_ignoradas).append(hoja.title)
    finally:
        libro.close()
        if meses:
            resumen.fecha_min, resumen.fecha_max = min(meses).isoformat(), max(meses).isoformat()
        resumen.meses, resumen.productos, resumen.mercados = len(meses), len(productos), len(mercados)


def contar_duplicados(filas: list[dict]) -> int:
    """Cuántas filas repiten (fecha, producto, mercado). Útil en pruebas."""
    claves = Counter((f["fecha"], f["producto"], f["mercado"]) for f in filas)
    return sum(n - 1 for n in claves.values() if n > 1)
