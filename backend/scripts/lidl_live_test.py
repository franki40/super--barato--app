"""Diagnóstico en vivo de categorías de Lidl para las 16 búsquedas.

Consulta directamente la API JSON para conservar el objeto original y descubrir
la estructura de categoría. No importa ni modifica el scraper de producción y
no utiliza base de datos.

Ejecutar desde la raíz:
    python backend/scripts/lidl_live_test.py
"""
from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from typing import Any

import httpx


SEARCH_URL = "https://www.lidl.es/q/api/search"
PARAMS_BASE = {
    "assortment": "ES",
    "locale": "es_ES",
    "version": "v2.0.0",
    "fetchsize": 1000,
}
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
}
MAX_PAGES = 10
SEED_QUERIES = [
    "leche entera", "huevos", "aceite de oliva", "pan de molde",
    "pasta", "arroz", "tomate frito", "pollo", "platano", "manzana",
    "yogur natural", "queso", "atun en lata", "cafe molido", "azucar",
    "agua mineral",
]


def compact(value: Any, limit: int = 180) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return rendered if len(rendered) <= limit else rendered[:limit - 3] + "..."


def find_category_fields(value: Any, path: str = "item") -> list[tuple[str, Any]]:
    """Devuelve todos los campos cuyo nombre sugiera categoría, con su ruta."""
    found: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            normalized = str(key).casefold().replace("_", "")
            if "categor" in normalized:
                found.append((child_path, child))
            found.extend(find_category_fields(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(find_category_fields(child, f"{path}[{index}]"))
    return found


def product_name(item: dict[str, Any]) -> str:
    data = ((item.get("gridbox") or {}).get("data") or {})
    return str(data.get("title") or data.get("fullTitle") or item.get("productId") or "Sin nombre")


def fetch_query(client: httpx.Client, query: str) -> list[dict[str, Any]]:
    items_all: list[dict[str, Any]] = []
    offset = 0
    total: int | None = None
    for page in range(1, MAX_PAGES + 1):
        params = dict(PARAMS_BASE, q=query, offset=offset)
        response = client.get(SEARCH_URL, params=params, headers=HEADERS)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
            raise RuntimeError("Respuesta JSON inesperada: no contiene items como lista")
        items = payload.get("items", [])
        try:
            total = int(payload.get("numFound")) if payload.get("numFound") is not None else None
        except (TypeError, ValueError):
            total = None
        items_all.extend(item for item in items if isinstance(item, dict))
        print(
            f"  página {page}: recibidos={len(items)}, offset={offset}, "
            f"numFound={total}, fetchsize={payload.get('fetchsize')}",
            flush=True,
        )
        if not items:
            break
        offset += len(items)
        if total is not None and offset >= total:
            break
        if total is None and len(items) < int(payload.get("fetchsize") or 60):
            break
    return items_all


def main() -> int:
    errors = 0
    total_items = 0
    path_counts: dict[str, Counter[str]] = defaultdict(Counter)
    path_examples: dict[str, dict[str, str]] = defaultdict(dict)

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for index, query in enumerate(SEED_QUERIES, start=1):
            print(f"\n[{index}/{len(SEED_QUERIES)}] Búsqueda: {query}", flush=True)
            try:
                items = fetch_query(client, query)
            except Exception as exc:
                errors += 1
                print(f"  ERROR: {type(exc).__name__}: {exc}", flush=True)
                continue

            total_items += len(items)
            print(f"  Productos JSON analizados: {len(items)}", flush=True)
            if not items:
                print("  AVISO: sin productos.", flush=True)
                continue

            query_paths: dict[str, Counter[str]] = defaultdict(Counter)
            query_examples: dict[str, dict[str, str]] = defaultdict(dict)
            for item in items:
                name = product_name(item)
                for path, value in find_category_fields(item):
                    rendered = compact(value)
                    query_paths[path][rendered] += 1
                    query_examples[path].setdefault(rendered, name)
                    path_counts[path][rendered] += 1
                    path_examples[path].setdefault(rendered, name)

            if not query_paths:
                print("  No se encontró ningún campo cuyo nombre contenga 'categor'.")
            else:
                for path in sorted(query_paths):
                    print(f"  Campo {path}:")
                    for value, count in query_paths[path].most_common(8):
                        print(f"    {count:>3} × {value} | ejemplo: {query_examples[path][value]}")

            if index < len(SEED_QUERIES):
                time.sleep(0.5)

    print("\n========== RESUMEN GLOBAL DE CATEGORÍAS ==========")
    print(f"Búsquedas: {len(SEED_QUERIES)} | productos JSON analizados: {total_items} | errores: {errors}")
    for path in sorted(path_counts):
        print(f"\n{path}")
        for value, count in path_counts[path].most_common(30):
            print(f"  {count:>4} × {value} | ejemplo: {path_examples[path][value]}")
    print("\nNo se ha conectado ni escrito en ninguna base de datos.")
    print("Esta prueba solo diagnostica los campos de categoría; todavía no filtra ni modifica el scraper.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
