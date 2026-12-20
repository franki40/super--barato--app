"""Prueba aislada de códigos de categoría en la API de Lidl.

Compara búsqueda normal con category=17 y códigos de subcategoría observados
en worldOfNeeds. Solo consulta la API: no usa DB ni modifica el scraper.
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
# 17 = raíz de alimentación; 1742 = aceites/especias/salsas;
# 174210 = aceites y grasas (códigos observados en worldOfNeeds).
CATEGORY_CODES = ["17", "1742", "174210"]


def item_info(item: dict[str, Any]) -> tuple[str, list[str]]:
    grid = item.get("gridbox") or {}
    data = grid.get("data") or {}
    meta = grid.get("meta") or {}
    title = str(data.get("title") or data.get("fullTitle") or meta.get("fullTitle") or "")
    worlds = meta.get("worldOfNeeds") or data.get("worldOfNeeds") or []
    categories = []
    for world in worlds:
        if isinstance(world, dict):
            categories.append(
                f"{world.get('code')}:{world.get('name')} (parent={world.get('parent')})"
            )
    return title, categories


def request(client: httpx.Client, query: str, category: str | None = None) -> dict[str, Any]:
    params = dict(BASE_PARAMS, q=query)
    if category is not None:
        params["category"] = category
    response = client.get(SEARCH_URL, params=params, headers=HEADERS)
    print(f"  HTTP {response.status_code} | category={category or '(sin filtro)'}", flush=True)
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
                print(
                    f"BASE: numFound={base.get('numFound')} items={len(base_items)}",
                    flush=True,
                )
                for item in base_items[:8]:
                    title, categories = item_info(item)
                    print(f"  BASE PRODUCTO: {title} | worldOfNeeds={categories}", flush=True)

                for code in CATEGORY_CODES:
                    filtered = request(client, query, code)
                    items = filtered.get("items") or []
                    print(
                        f"CATEGORY {code}: numFound={filtered.get('numFound')} items={len(items)}",
                        flush=True,
                    )
                    for item in items[:5]:
                        title, categories = item_info(item)
                        print(f"  FILTRADO: {title} | worldOfNeeds={categories}", flush=True)
                    time.sleep(0.25)
            except Exception as exc:
                errors += 1
                print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.5)

    print(f"\nErrores técnicos: {errors}")
    print("Prueba aislada: sin base de datos y sin cambios en el scraper de producción.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
