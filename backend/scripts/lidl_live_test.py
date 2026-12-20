"""Prueba aislada de parámetros de categoría en la API de búsqueda Lidl."""
from __future__ import annotations

import time
from typing import Any

import httpx

URL = "https://www.lidl.es/q/api/search"
BASE = {
    "assortment": "ES",
    "locale": "es_ES",
    "version": "v2.0.0",
    "fetchsize": 60,
    "offset": 0,
}
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
}
# Valores observados en la respuesta real de Lidl: Food y F+V.
TESTS = [
    ("category", "Food"),
    ("category", "F+V"),
    ("categoryId", "Food"),
    ("categoryId", "F+V"),
    ("categoryIds", "Food"),
    ("categoryIds", "F+V"),
    ("worldOfNeeds", "17"),
    ("worldOfNeeds", "1742"),
    ("category", "1742"),
    ("category", "174210"),
]
QUERIES = ["pollo", "platano", "aceite de oliva"]


def get_title(item: dict[str, Any]) -> str:
    data = (item.get("gridbox") or {}).get("data") or {}
    return str(data.get("title") or data.get("fullTitle") or "(sin título)")


def main() -> int:
    errors = 0
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for query in QUERIES:
            for param, value in TESTS:
                params = dict(BASE, q=query)
                params[param] = value
                try:
                    response = client.get(URL, params=params, headers=HEADERS)
                    response.raise_for_status()
                    payload = response.json()
                    items = payload.get("items") or []
                    titles = " | ".join(get_title(x) for x in items[:4])
                    print(
                        f"QUERY={query!r} PARAM={param} VALUE={value!r} "
                        f"HTTP={response.status_code} numFound={payload.get('numFound')} "
                        f"items={len(items)} EJEMPLOS={titles}",
                        flush=True,
                    )
                except Exception as exc:
                    errors += 1
                    print(
                        f"ERROR query={query!r} {param}={value!r}: "
                        f"{type(exc).__name__}: {exc}",
                        flush=True,
                    )
                time.sleep(0.2)
    print(f"ERRORES TÉCNICOS={errors}", flush=True)
    print("PRUEBA AISLADA: sin DB ni cambios en el scraper principal.", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
