#!/usr/bin/env python3
"""Sondeo limitado de la API Aktios de Masymas (Juan Fornés, Comunidad Valenciana)."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://tienda.masymas.com/api/rest/V1.0/catalog/product"
HEADERS = {"User-Agent": "SuperBaratoResearch/1.0", "Accept": "application/json"}
TERMS = {
    "leche": ("leche entera", "leche"),
    "huevos": ("huevos", "huevo"),
    "aceite": ("aceite de oliva", "aceite"),
    "arroz": ("arroz",),
    "pasta": ("pasta",),
    "yogur": ("yogur natural", "yogur"),
}

def get_page(offset):
    query = urllib.parse.urlencode({
        "limit": 100, "offset": offset, "showRecommendations": "false"
    })
    req = urllib.request.Request(f"{BASE}?{query}", headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def main():
    found = {key: [] for key in TERMS}
    offset = 0
    pages = 0
    try:
        while pages < 100:
            payload = get_page(offset)
            products = payload.get("products") or []
            if not products:
                break
            for product in products:
                data = product.get("productData") or {}
                name = str(data.get("name") or "")
                normal = name.casefold()
                prices = {p.get("id"): (p.get("value") or {}) for p in (product.get("priceData") or {}).get("prices", [])}
                price = prices.get("OFFER_PRICE") or prices.get("PRICE") or {}
                unit = (product.get("priceData") or {}).get("unitPriceUnitType")
                item = {
                    "name": name,
                    "price": price.get("centAmount"),
                    "price_per_unit": price.get("centUnitAmount"),
                    "unit": unit,
                    "category": ((product.get("categories") or [{}])[0]).get("name"),
                    "ean": product.get("ean"),
                    "url": data.get("url"),
                }
                for key, terms in TERMS.items():
                    if len(found[key]) < 8 and any(term in normal for term in terms):
                        found[key].append(item)
            pages += 1
            offset += 100
            if not payload.get("hasMore"):
                break
            time.sleep(0.25)
        print(json.dumps({"status": "ok", "pages": pages, "has_more": bool(payload.get("hasMore")), "results": found}, ensure_ascii=False))
        with open("masymas-fornes-results.json", "w", encoding="utf-8") as f:
            json.dump({"pages": pages, "results": found}, f, ensure_ascii=False, indent=2)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc)}, ensure_ascii=False))
        raise

if __name__ == "__main__":
    main()
