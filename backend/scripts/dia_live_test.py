"""Prueba aislada de la API JSON de Dia, sin visitar la web HTML."""
from __future__ import annotations

import json
import time

import httpx

BASE = "https://www.dia.es"
API = BASE + "/api/v1"
HEADERS = {
    "User-Agent": "supermercapy/0.1 (diagnostic test)",
    "Accept": "application/json",
    "Accept-Language": "es",
}
QUERIES = ["leche entera", "aceite de oliva", "huevos", "pollo"]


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
        # El menú y el catálogo son endpoints JSON. No solicitamos la página HTML,
        # que en las pruebas anteriores devolvió el bloqueo de Akamai.
        try:
            response = client.get(API + "/common-aggregator/menu-data")
            print(
                f"MENU HTTP={response.status_code} bytes={len(response.content)} "
                f"cookies={len(client.cookies)}"
            )
            if response.status_code == 200:
                payload = response.json()
                print("  MENU_KEYS=" + str(list(payload.keys())))
                menu = payload.get("menu_analytics") or payload
                if isinstance(menu, dict):
                    print("  MENU_SAMPLE=" + json.dumps(
                        list(menu.items())[:3], ensure_ascii=False
                    )[:1800])
            else:
                print("  MENU_BODY=" + response.text[:300].replace("\\n", " "))
                errors += 1
        except Exception as exc:
            errors += 1
            print(f"MENU_ERROR={type(exc).__name__}: {exc}")

        # Endpoint JSON de búsqueda; la cookie de sesión, si Dia la establece,
        # se conserva automáticamente en este mismo cliente.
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

        # Prueba de catálogo por categoría con una ruta conocida del árbol de Dia.
        try:
            response = client.get(
                API + "/plp-back/reduced/"
                "huevos-leche-y-mantequilla/leche/c/L2051"
            )
            print(
                f"CATEGORY_L2051_HTTP={response.status_code} "
                f"bytes={len(response.content)} cookies={len(client.cookies)}"
            )
            if response.status_code == 200:
                payload = response.json()
                items = payload.get("plp_items") or []
                total += len(items)
                print(
                    f"  CATEGORY_ITEMS={len(items)} "
                    f"KEYS={list(payload.keys())}"
                )
                show_products(items)
            else:
                print("  CATEGORY_BODY=" + response.text[:300].replace("\\n", " "))
                errors += 1
        except Exception as exc:
            errors += 1
            print(f"CATEGORY_ERROR={type(exc).__name__}: {exc}")

    print(f"TOTAL_ITEMS={total}")
    print(f"ERRORES_TECNICOS={errors}")
    print("PRUEBA AISLADA: sin base de datos, cookies manuales ni cambios en el scraper principal.")


if __name__ == "__main__":
    main()
