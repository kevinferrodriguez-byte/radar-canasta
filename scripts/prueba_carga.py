"""Prueba de carga de la API (a través de API Gateway).

    python scripts/prueba_carga.py --url https://... --solicitudes 600 --concurrencia 30
Usa el token de la variable de entorno TOKEN (ver scripts/token_firebase.py).
Reporta solicitudes por segundo, latencias p50/p95/p99, códigos HTTP y uso de caché.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests

RUTAS = ["/v1/alertas", "/v1/productos",
         "/v1/pronosticos?producto=Papa%20criolla&ciudad=Cali", "/v1/pronosticos?producto=Tomate&ciudad=Bogot%C3%A1",
         "/v1/pronosticos?producto=Banano", "/v1/pronosticos?producto=Cebolla%20cabezona%20blanca"]


def percentil(valores: list[float], p: float) -> float:
    v = sorted(valores)
    return v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--solicitudes", type=int, default=600)
    ap.add_argument("--concurrencia", type=int, default=30)
    a = ap.parse_args()
    token = os.environ.get("TOKEN") or exit("Falta la variable de entorno TOKEN")
    sesion = requests.Session()
    sesion.headers["Authorization"] = f"Bearer {token}"
    adaptador = requests.adapters.HTTPAdapter(pool_maxsize=a.concurrencia)
    sesion.mount("https://", adaptador)

    def una(i: int):
        inicio = time.perf_counter()
        try:
            r = sesion.get(a.url.rstrip("/") + RUTAS[i % len(RUTAS)], timeout=60)
            return r.status_code, (time.perf_counter() - inicio) * 1000, r.headers.get("X-Origen-Datos", "-")
        except requests.RequestException:
            return "error de red", (time.perf_counter() - inicio) * 1000, "-"

    # Calentamiento: despierta instancias y llena la caché (no se cuenta).
    for i in range(len(RUTAS)):
        una(i)
    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.concurrencia) as ex:
        resultados = list(ex.map(una, range(a.solicitudes)))
    total = time.perf_counter() - inicio
    lat = [r[1] for r in resultados]
    codigos = Counter(str(r[0]) for r in resultados)
    ok = codigos.get("200", 0)
    print(json.dumps({
        "solicitudes": a.solicitudes, "concurrencia": a.concurrencia, "segundos": round(total, 1),
        "solicitudes_por_segundo": round(a.solicitudes / total, 1),
        "exito_pct": round(100 * ok / a.solicitudes, 2),
        "latencia_ms": {"p50": round(percentil(lat, 50)), "p95": round(percentil(lat, 95)),
                        "p99": round(percentil(lat, 99)), "promedio": round(statistics.mean(lat))},
        "codigos_http": dict(codigos), "origen_datos": dict(Counter(r[2] for r in resultados)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
