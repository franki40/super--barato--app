"""Prueba aislada del filtro category de la API de Lidl.

Primero obtiene las facetas de cada búsqueda normal y después repite la
petición con category=Comida y cerca de la comida, valor observado en
worldOfNeeds de productos de alimentación. No usa DB ni modifica el scraper.
"""
from __future__ import annotations

import time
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
QUERIES = ["pan de molde", "arroz", "tomate frito", "cafe molido", "aceite de oliva"]
FOOD_CATEGORY = "Comida y cerca de la comida"


def product_info(item: dict[str, Any]) -> tuple[str, str]:
    grid = item.get("gridbox") or {}
    data = grid.get("data") or {}
    meta = grid.get("meta") or {}
    title = str(data.get("title") or meta.get("fullTitle") or "")
    worlds = meta.get("worldOfNeeds") or []
    world_names = [str(x.get("name")) for x in worlds if isinstance(x, dict)]
    return title, ", ".join(world_names)


def request(client: httpx.Client, query: str, category: str | None = None) -> dict[str, Any]:
    params = dict(BASE_PARAMS, q=query)
    if category is not None:
        params["category"] = category
    response = client.get(SEARCH_URL, params=params, headers=HEADERS)
    print(f"  HTTP {response.status_code} | {response.url}", flush=True)
    response.raise_for_status()
    return response.json()


def main() -> int:
    errors = 0
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for query in QUERIES:
            print(f"\n===== {query} =====", flush=True)
            try:
                base = request(client, query)
                base_items = base.get("items") or []
                category_facets = [
                    f for f in (base.get("facets") or [])
                    if str(f.get("code", "")).casefold() == "category"
                ]
                facet_values = [
                    str(v.get("label") or v.get("value") or "")
                    for facet in category_facets
                    for v in (facet.get("values") or [])
                ]
                print(
                    f"BASE: numFound={base.get('numFound')} items={len(base_items)} "
                    f"category_facets={facet_values}",
                    flush=True,
                )
                filtered = request(client, query, FOOD_CATEGORY)
                filtered_items = filtered.get("items") or []
                print(
                    f"FILTRADO: numFound={filtered.get('numFound')} "
                    f"items={len(filtered_items)}",
                    flush=True,
                )
                for item in filtered_items[:8]:
                    title, worlds = product_info(item)
                    print(f"  - {title} | worldOfNeeds={worlds}", flush=True)
                if not filtered_items:
                    print("  (sin productos en esta categoría)", flush=True)
            except Exception as exc:
                errors += 1
                print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.5)

    print(f"\nErrores técnicos: {errors}")
    print("Prueba aislada: sin base de datos y sin cambios en el scraper de producción.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
