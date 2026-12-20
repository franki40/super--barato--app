"""Inspección aislada de facetas y parámetros de categoría de Lidl.

Consulta unas pocas búsquedas y muestra la estructura de facetas/URLs que
devuelve la API. No modifica el scraper de producción ni utiliza base de datos.
"""
from __future__ import annotations

import json
import time
from typing import Any
from urllib.parse import urlparse, parse_qs

import httpx

SEARCH_URL = "https://www.lidl.es/q/api/search"
BASE_PARAMS = {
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
QUERIES = ["pan de molde", "arroz", "tomate frito", "cafe molido", "aceite de oliva"]


def compact(value: Any, limit: int = 1200) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return rendered if len(rendered) <= limit else rendered[:limit - 3] + "..."


def walk_urls(value: Any, path: str = "response") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            current = f"{path}.{key}"
            if isinstance(child, str) and ("url" in key.casefold() or "href" in key.casefold()):
                found.append((current, child))
            else:
                found.extend(walk_urls(child, current))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            found.extend(walk_urls(child, f"{path}[{i}]"))
    return found


def main() -> int:
    errors = 0
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for query in QUERIES:
            print(f"\n===== CONSULTA: {query} =====", flush=True)
            try:
                response = client.get(
                    SEARCH_URL,
                    params=dict(BASE_PARAMS, q=query),
                    headers=HEADERS,
                )
                print(f"HTTP: {response.status_code}", flush=True)
                print(f"URL SOLICITADA: {response.url}", flush=True)
                response.raise_for_status()
                payload = response.json()
                print(f"CLAVES RAÍZ: {sorted(payload.keys())}", flush=True)
                print(
                    "METADATOS: " + compact({
                        key: payload.get(key)
                        for key in ("numFound", "offset", "fetchsize", "maxfetchsize", "sort", "facets")
                        if key in payload
                    }, 5000),
                    flush=True,
                )
                urls = walk_urls(payload)
                print(f"URLS EN RESPUESTA: {len(urls)}", flush=True)
                for path, url in urls[:30]:
                    parsed = urlparse(url)
                    print(f"  {path}: {url}", flush=True)
                    if parsed.query:
                        print(f"    PARAMS: {compact(parse_qs(parsed.query), 1000)}", flush=True)
                items = payload.get("items") or []
                print(f"PRODUCTOS: {len(items)}", flush=True)
                if items:
                    first = items[0]
                    grid = first.get("gridbox") or {}
                    print("PRIMER PRODUCTO / META:", compact(grid.get("meta") or {}, 1800), flush=True)
            except Exception as exc:
                errors += 1
                print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.5)

    print(f"\nErrores técnicos: {errors}")
    print("Diagnóstico sin base de datos; no se ha modificado el scraper de producción.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
