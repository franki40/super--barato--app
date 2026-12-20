"""Prueba aislada de variantes de búsqueda de Lidl.

Compara consultas alternativas para comprobar si la API puede encontrar
productos de alimentación sin mezclar resultados de hogar/electrodomésticos.
Solo consulta la API: no usa DB ni modifica el scraper.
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
# Variantes pensadas para comprobar búsqueda literal y términos más concretos.
QUERY_GROUPS = {
    "pan": ["pan de molde", "pan integral", "pan tostado", "pan blanco"],
    "arroz": ["arroz redondo", "arroz largo", "arroz basmati", "arroz vaporizado"],
    "tomate": ["salsa de tomate", "tomate triturado", "tomate frito", "tomate natural triturado"],
    "cafe": ["cafe molido", "cafe natural molido", "cafe molido natural", "cafe en grano"],
}


def short(value: Any, limit: int = 700) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[:limit] + "..."


def inspect_fields(item: dict[str, Any]) -> None:
    grid = item.get("gridbox") or {}
    data = grid.get("data") or {}
    meta = grid.get("meta") or {}
    item_meta = item.get("meta") or {}
    keyfacts = data.get("keyfacts") or {}
    tracking = item.get("tracking") or {}
    print(f"    CAMPOS item={sorted(item.keys())}", flush=True)
    print(f"    CAMPOS gridbox={sorted(grid.keys())} data={sorted(data.keys())}", flush=True)
    print(f"    CAMPOS gridbox.meta={sorted(meta.keys())} item.meta={sorted(item_meta.keys())}", flush=True)
    if keyfacts:
        print(f"    KEYFACTS: {short(keyfacts)}", flush=True)
    if tracking:
        print(f"    TRACKING: {short(tracking.get('xPayload') or tracking)}", flush=True)
    for key in ("category", "categories", "productType", "productGroup", "assortment", "worldOfNeeds", "wonCategoryPrimaryPath", "wonCategoryBreadcrumbs"):
        if key in data or key in meta or key in item_meta:
            print(f"    TAXONOMIA {key}: data={short(data.get(key))} gridmeta={short(meta.get(key))} itemmeta={short(item_meta.get(key))}", flush=True)


def item_info(item: dict[str, Any]) -> tuple[str, str, str, list[str]]:
    grid = item.get("gridbox") or {}
    data = grid.get("data") or {}
    meta = grid.get("meta") or {}
    title = str(data.get("title") or data.get("fullTitle") or meta.get("fullTitle") or "")
    price_obj = data.get("price") or {}
    price = price_obj.get("price") if isinstance(price_obj, dict) else None
    direct_category = str(data.get("category") or "")
    breadcrumbs = meta.get("wonCategoryBreadcrumbs") or []
    breadcrumb_text = " > ".join(str(x) for x in breadcrumbs) if isinstance(breadcrumbs, list) else str(breadcrumbs)
    worlds = meta.get("worldOfNeeds") or data.get("worldOfNeeds") or []
    categories = []
    for world in worlds:
        if isinstance(world, dict):
            categories.append(f"{world.get('code')}:{world.get('name')}")
    return title, str(price), direct_category, categories or ([breadcrumb_text] if breadcrumb_text else [])


def main() -> int:
    errors = 0
    total = 0
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        for label, variants in QUERY_GROUPS.items():
            print(f"\n===== GRUPO: {label} =====", flush=True)
            for query in variants:
                try:
                    params = dict(BASE_PARAMS, q=query)
                    response = client.get(SEARCH_URL, params=params, headers=HEADERS)
                    print(f"CONSULTA: {query!r} | HTTP {response.status_code}", flush=True)
                    response.raise_for_status()
                    payload = response.json()
                    items = payload.get("items") or []
                    total += len(items)
                    print(f"RESULTADO: numFound={payload.get('numFound')} items={len(items)}", flush=True)
                    for index, item in enumerate(items[:5]):
                        title, price, direct_category, categories = item_info(item)
                        print(f"  PRODUCTO: {title} | precio={price} | categoria_directa={direct_category!r} | categorias={categories}", flush=True)
                        if index == 0:
                            inspect_fields(item)
                except Exception as exc:
                    errors += 1
                    print(f"ERROR: {type(exc).__name__}: {exc}", flush=True)
                time.sleep(0.35)

    print(f"\nTotal de elementos devueltos (incluye duplicados entre consultas): {total}")
    print(f"Errores técnicos: {errors}")
    print("Prueba aislada: sin base de datos y sin cambios en el scraper de producción.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
