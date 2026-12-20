"""Prueba aislada de la API JSON de Dia. No usa la base de datos ni el scraper."""
from __future__ import annotations

import json
import urllib.parse
import httpx

BASE = "https://www.dia.es/api/v1"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "Referer": "https://www.dia.es/",
}

QUERIES = [
    "leche entera",
    "huevos",
    "aceite de oliva",
    "pan de molde",
    "pasta",
    "arroz",
    "tomate frito",
    "pollo",
    "plátano",
    "manzana",
    "yogur natural",
    "queso",
    "atún en lata",
    "café molido",
    "azúcar",
    "agua mineral",
]

def main() -> None:
    errors = 0
    total = 0
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        for path in ("/search-back/swagger.json", "/pdp-back/swagger.json"):
            try:
                response = client.get(BASE + path)
                print(f"SWAGGER {path} HTTP={response.status_code} bytes={len(response.content)}")
                if response.is_success:
                    try:
                        doc = response.json()
                        print("SWAGGER_PATHS=" + ", ".join(list(doc.get("paths", {}).keys())[:30]))
                    except Exception:
                        print("SWAGGER_NO_JSON")
            except Exception as exc:
                errors += 1
                print(f"SWAGGER_ERROR {path}: {type(exc).__name__}: {exc}")

        for query in QUERIES:
            try:
                response = client.get(
                    BASE + "/search-back/search/reduced",
                    params={"q": query, "page": 1, "page_size": 100},
                )
                print(f"QUERY={query!r} HTTP={response.status_code} bytes={len(response.content)}")
                response.raise_for_status()
                payload = response.json()
                items = payload.get("search_items") or []
                total += len(items)
                print(
                    f"  KEYS={list(payload.keys())} "
                    f"TOTAL={payload.get('total_count', payload.get('total', 'n/d'))} "
                    f"ITEMS={len(items)}"
                )
                for item in items[:6]:
                    prices = item.get("prices") or {}
                    print(
                        "  PRODUCT="
                        + json.dumps(
                            {
                                "name": item.get("display_name"),
                                "brand": item.get("brand"),
                                "price": prices.get("price"),
                                "unit_price": prices.get("price_per_unit"),
                                "measure_unit": prices.get("measure_unit"),
                                "category": (
                                    str(item.get("l1_category_description") or "")
                                    + " / "
                                    + str(item.get("l2_category_description") or "")
                                ),
                                "sku_id": item.get("sku_id"),
                                "url": item.get("url"),
                            },
                            ensure_ascii=False,
                        )
                    )
            except Exception as exc:
                errors += 1
                print(f"  ERROR={type(exc).__name__}: {exc}")
    print(f"TOTAL_ITEMS={total}")
    print(f"ERRORES_TECNICOS={errors}")
    print("PRUEBA AISLADA: sin base de datos ni cambios en el scraper de Dia.")

if __name__ == "__main__":
    main()
