"""Diagnóstico y simulación de filtro de categorías de Lidl.

Consulta directamente la API JSON de Lidl para conservar los datos originales,
identificar la categoría de alimentación y medir el resultado de filtrarla.
No modifica el scraper de producción ni utiliza base de datos.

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
    """Devuelve campos cuyo nombre sugiera categoría, con su ruta."""
    found: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if "categor" in str(key).casefold().replace("_", ""):
                found.append((child_path, child))
            found.extend(find_category_fields(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(find_category_fields(child, f"{path}[{index}]"))
    return found


def product_data(item: dict[str, Any]) -> dict[str, Any]:
    gridbox = item.get("gridbox") or {}
    data = gridbox.get("data") or {}
    return data if isinstance(data, dict) else {}


def product_name(item: dict[str, Any]) -> str:
    data = product_data(item)
    return str(data.get("title") or data.get("fullTitle") or item.get("productId") or "Sin nombre")


def food_category(item: dict[str, Any]) -> tuple[bool, str]:
    """Clasifica alimentación humana usando la ruta primaria de Lidl.

    La raíz 0/17 corresponde a 'Comida y cerca de la comida'. Se excluye
    expresamente 'Artículos para mascotas', que también cuelga de esa raíz.
    No se usa el texto 'Food' por sí solo porque también aparece en resultados
    de comida para animales.
    """
    data = product_data(item)
    keyfacts = data.get("keyfacts") or {}
    if not isinstance(keyfacts, dict):
        keyfacts = {}
    path_code = str(keyfacts.get("wonCategoryPrimaryPath") or "")
    path_name = str(keyfacts.get("wonCategoryPrimary") or "")
    if not path_code:
        return False, path_name or str(data.get("category") or "Sin categoría")
    is_food = path_code.startswith("0/17/") and "Artículos para mascotas" not in path_name
    return is_food, path_name or path_code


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
    total_food = 0
    category_counts: Counter[str] = Counter()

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
            accepted: list[tuple[dict[str, Any], str]] = []
            rejected_examples: list[tuple[str, str]] = []
            for item in items:
                is_food, category = food_category(item)
                category_counts[category] += 1
                if is_food:
                    accepted.append((item, category))
                elif len(rejected_examples) < 3:
                    rejected_examples.append((product_name(item), category))

            total_food += len(accepted)
            print(
                f"  Total devuelto: {len(items)} | alimentación humana: {len(accepted)} "
                f"| descartados por categoría: {len(items) - len(accepted)}",
                flush=True,
            )
            for item, category in accepted[:3]:
                data = product_data(item)
                price_data = data.get("price") or {}
                price = price_data.get("price") if isinstance(price_data, dict) else None
                print(
                    f"  + {product_name(item)} | precio={price if price is not None else '—'} "
                    f"| categoría={category}",
                    flush=True,
                )
            for name, category in rejected_examples:
                print(f"  - DESCARTADO: {name} | categoría={category}", flush=True)
            if not accepted:
                print("  AVISO: esta búsqueda no devolvió productos de alimentación humana.")

            if index < len(SEED_QUERIES):
                time.sleep(0.5)

    print("\n========== RESUMEN DEL FILTRO DE LIDL ==========")
    print(f"Búsquedas realizadas: {len(SEED_QUERIES)}")
    print(f"Productos JSON analizados: {total_items}")
    print(f"Productos de alimentación humana según ruta 0/17: {total_food}")
    print(f"Productos descartados por categoría: {total_items - total_food}")
    print(f"Errores técnicos: {errors}")
    print("\nCategorías encontradas (top 20):")
    for category, count in category_counts.most_common(20):
        print(f"  {count:>4} × {category}")
    print("\nNo se ha conectado ni escrito en ninguna base de datos.")
    print("El filtro solo se ha simulado en este script; el scraper de producción no se ha modificado.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
