"""Diagnóstico aislado de categorías en las 16 búsquedas base de Lidl.

Consulta la API pública y cuenta las categorías devueltas. No usa DB,
no modifica el scraper principal y no aplica filtros a los resultados.
"""
from __future__ import annotations

import time
from collections import Counter
from typing import Any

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
SEED_QUERIES = [
    "leche entera", "huevos", "aceite de oliva", "pan de molde",
    "pasta", "arroz", "tomate frito", "pollo", "platano",
    "manzana", "yogur natural", "queso", "atun en lata",
    "cafe molido", "azucar", "agua mineral",
]


def short(value: Any, limit: int = 500) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def product_fields(item: dict[str, Any]) -> tuple[str, str, str]:
    grid = item.get("gridbox") or {}
    data = grid.get("data") or {}
    title = str(data.get("title") or data.get("fullTitle") or "")
    price_obj = data.get("price") or {}
    price = price_obj.get("price") if isinstance(price_obj, dict) else None
    category = data.get("category")
    if isinstance(category, dict):
        category = category.get("name") or category.get("title") or short(category)
    return title, str(price), str(category or "(sin categoría directa)")


def main() -> int:
    errors = 0
    total = 0
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for query in SEED_QUERIES:
            try:
                response = client.get(
                    SEARCH_URL, params=dict(BASE_PARAMS, q=query), headers=HEADERS
                )
                response.raise_for_status()
                payload = response.json()
                items = payload.get("items") or []
                total += len(items)
                counts: Counter[str] = Counter()
                food_count = 0
                print(
                    f"\nCONSULTA: {query!r} | HTTP {response.status_code} "
                    f"| numFound={payload.get('numFound')} | items={len(items)}",
                    flush=True,
                )
                for item in items:
                    title, price, category = product_fields(item)
                    counts[category] += 1
                    if category.lower() == "food":
                        food_count += 1
                print(f"RESUMEN CATEGORÍAS: {dict(counts.most_common())}", flush=True)
                print(f"MARCADOS FOOD: {food_count}/{len(items)}", flush=True)
                for item in items[:5]:
                    title, price, category = product_fields(item)
                    print(
                        f"  PRODUCTO: {title} | precio={price} | categoría={category}",
                        flush=True,
                    )
                if items:
                    first = items[0]
                    grid = first.get("gridbox") or {}
                    data = grid.get("data") or {}
                    meta = grid.get("meta") or {}
                    keyfacts = data.get("keyfacts") or {}
                    print(
                        "  CAMPOS DIAGNÓSTICO: "
                        f"data={sorted(data.keys())}; "
                        f"meta={sorted(meta.keys())}; "
                        f"keyfacts={short(keyfacts)}",
                        flush=True,
                    )
            except Exception as exc:
                errors += 1
                print(f"ERROR en {query!r}: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.35)

    print(f"\nTOTAL PRODUCTOS (incluye duplicados): {total}", flush=True)
    print(f"ERRORES TÉCNICOS: {errors}", flush=True)
    print("PRUEBA AISLADA: sin DB y sin cambios en el scraper principal.", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
