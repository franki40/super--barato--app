"""Prueba aislada de la API JSON de Dia, sin visitar la web HTML."""
from __future__ import annotations

import json
import time

import httpx

BASE = "https://www.dia.es"
API = BASE + "/api/v1"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Accept-Language": "es-ES,es;q=0.9",
    "Referer": "https://www.dia.es/",
    "Origin": "https://www.dia.es",
}
QUERIES = ["leche entera", "aceite de oliva", "huevos"]


def show_products(items: list[dict], limit: int = 5) -> None:
    for item in items[:limit]:
        prices = item.get("prices") or {}
        print("  PRODUCT=" + json.dumps({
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
            "sku": item.get("sku_id") or item.get("object_id"),
        }, ensure_ascii=False))


def main() -> None:
    errors = 0
    total = 0
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=False) as client:
        # Inicializar la sesión con el endpoint JSON público del menú.
        try:
            response = client.get(API + "/common-aggregator/menu-data")
            print(
                f"MENU HTTP={response.status_code} bytes={len(response.content)} "
                f"cookies={len(client.cookies)}"
            )
            if response.status_code == 200:
                payload = response.json()
                print("  MENU_KEYS=" + str(list(payload.keys())))
            else:
                print("  MENU_BODY=" + response.text[:300].replace("\\n", " "))
                errors += 1
        except Exception as exc:
            errors += 1
            print(f"MENU_ERROR={type(exc).__name__}: {exc}")

        # Consultas reducidas, sin guardar datos ni acceder a la base de datos.
        for query in QUERIES:
            try:
                response = client.get(
                    API + "/search-back/search/reduced",
                    params={"q": query, "page": 1, "page_size": 30},
                )
                print(
                    f"QUERY={query!r} HTTP={response.status_code} "
                    f"bytes={len(response.content)} cookies={len(client.cookies)}"
                )
                if response.status_code != 200:
                    print("  BODY=" + response.text[:300].replace("\\n", " "))
                    errors += 1
                    continue
                payload = response.json()
                items = payload.get("search_items") or []
                total += len(items)
                print(
                    f"  ITEMS={len(items)} TOTAL={payload.get('total_items')} "
                    f"KEYS={list(payload.keys())}"
                )
                show_products(items)
            except Exception as exc:
                errors += 1
                print(f"  ERROR={type(exc).__name__}: {exc}")
            time.sleep(0.5)

    print(f"TOTAL_ITEMS={total}")
    print(f"ERRORES_TECNICOS={errors}")
    print("PRUEBA AISLADA: sin base de datos ni cambios en el scraper principal.")


if __name__ == "__main__":
    main()
