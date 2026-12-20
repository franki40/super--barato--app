"""Segunda prueba aislada de Dia: sesión web y cabeceras de navegador."""
from __future__ import annotations

import json
import httpx

BASE = "https://www.dia.es"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "Origin": BASE,
    "Referer": BASE + "/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "X-Requested-With": "XMLHttpRequest",
}
QUERIES = ["leche entera", "aceite de oliva", "huevos", "pollo"]

def main() -> None:
    errors = 0
    total = 0
    with httpx.Client(headers=HEADERS, timeout=30, follow_redirects=True) as client:
        try:
            home = client.get(BASE + "/")
            print(
                f"HOME HTTP={home.status_code} bytes={len(home.content)} "
                f"cookies={len(client.cookies)} final={home.url}"
            )
            if home.status_code >= 400:
                print("HOME_BODY=" + home.text[:300].replace("\n", " "))
        except Exception as exc:
            errors += 1
            print(f"HOME_ERROR={type(exc).__name__}: {exc}")

        for query in QUERIES:
            try:
                response = client.get(
                    BASE + "/api/v1/search-back/search/reduced",
                    params={"q": query, "page": 1, "page_size": 100},
                )
                print(
                    f"QUERY={query!r} HTTP={response.status_code} "
                    f"bytes={len(response.content)} cookies={len(client.cookies)}"
                )
                if response.status_code >= 400:
                    print("  BODY=" + response.text[:300].replace("\n", " "))
                    continue
                payload = response.json()
                items = payload.get("search_items") or []
                total += len(items)
                print(f"  ITEMS={len(items)} KEYS={list(payload.keys())}")
                for item in items[:5]:
                    prices = item.get("prices") or {}
                    print("  PRODUCT=" + json.dumps({
                        "name": item.get("display_name"),
                        "brand": item.get("brand"),
                        "price": prices.get("price"),
                        "unit_price": prices.get("price_per_unit"),
                        "category": (
                            str(item.get("l1_category_description") or "")
                            + " / "
                            + str(item.get("l2_category_description") or "")
                        ),
                        "sku_id": item.get("sku_id"),
                    }, ensure_ascii=False))
            except Exception as exc:
                errors += 1
                print(f"  ERROR={type(exc).__name__}: {exc}")
    print(f"TOTAL_ITEMS={total}")
    print(f"ERRORES_TECNICOS={errors}")
    print("PRUEBA AISLADA: sin base de datos ni cambios en el scraper de Dia.")

if __name__ == "__main__":
    main()
