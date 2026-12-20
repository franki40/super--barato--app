"""Diagnóstico aislado de unidades y precios originales en Valencia."""
from __future__ import annotations

import json
import re
import httpx

from app.scrapers.mercadona import (
    MercadonaScraper, _ALGOLIA_URL, _ALGOLIA_APP_ID, _ALGOLIA_API_KEY,
)
from app.scrapers.consum import ConsumScraper, _API_URL, _PAGE_SIZE

QUERIES = (
    "leche entera", "arroz", "pasta", "yogur natural", "aceite oliva", "huevos",
    "pasta integral", "pasta de trigo integral", "espagueti integral",
    "macarrones integrales", "integral", "espaguetis integrales",
    "macarron integral", "yogur natural desnatado", "yogur natural 0% MG",
)


def mercadona_rows(scraper: MercadonaScraper, query: str) -> list[dict]:
    index = f"products_prod_{scraper.warehouse}_es"
    response = scraper._client.post(
        f"{_ALGOLIA_URL}/1/indexes/{index}/query",
        headers={
            "x-algolia-application-id": _ALGOLIA_APP_ID,
            "x-algolia-api-key": _ALGOLIA_API_KEY,
        },
        json={"params": f"query={query}&hitsPerPage=50"},
    )
    response.raise_for_status()
    rows = []
    for hit in response.json().get("hits", []):
        info = hit.get("price_instructions") or {}
        name = hit.get("display_name", "")
        if query == "integral":
            if not any(term in name.casefold() for term in ("pasta", "espaguet", "macarron", "fideo")):
                continue
        elif query.split()[0].casefold() not in name.casefold():
            continue
        rows.append({
            "name": name,
            "package_size": info.get("unit_size"),
            "package_format": info.get("size_format"),
            "pack_size": info.get("pack_size"),
            "pack_unit": info.get("unit_name"),
            "price": info.get("unit_price"),
            "reference_price": info.get("reference_price"),
            "reference_unit": info.get("reference_format"),
        })
    return rows


def consum_rows(scraper: ConsumScraper, query: str) -> list[dict]:
    response = scraper._client.get(
        _API_URL,
        params={"q": query, "page": 1, "limit": _PAGE_SIZE},
        headers={"Accept": "application/json", "Accept-Language": "es-ES,es;q=0.9"},
    )
    response.raise_for_status()
    catalog = response.json().get("catalog") or {}
    rows = []
    for product in catalog.get("products", []):
        data = product.get("productData") or {}
        prices = (product.get("priceData") or {}).get("prices") or []
        value = (prices[0].get("value") or {}) if prices else {}
        name = data.get("name", "")
        if query == "integral":
            if not any(term in name.casefold() for term in ("pasta", "espaguet", "macarron", "fideo")):
                continue
        elif query.split()[0].casefold() not in name.casefold():
            continue
        rows.append({
            "name": name,
            "description": data.get("description"),
            "format": data.get("format"),
            "price": value.get("centAmount"),
            "unit_price": value.get("centUnitAmount"),
            "product_data_keys": sorted(data.keys()),
            "price_value_keys": sorted(value.keys()),
        })
    return rows


def lidl_rows(query: str) -> list[dict]:
    """Inspecciona campos de formato/unidad de la API JSON, sin activar el comparador."""
    response = httpx.get(
        "https://www.lidl.es/q/api/search",
        params={
            "q": query, "assortment": "ES", "locale": "es_ES",
            "version": "v2.0.0", "offset": 0, "fetchsize": 60,
        },
        headers={"Accept": "*/*", "Accept-Language": "es-ES,es;q=0.9"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    rows = []
    pattern = re.compile(r"(unit|size|weight|volume|quantity|format|pack|measure|reference|price|title|name)", re.I)

    def collect(value, prefix="", depth=0):
        found = {}
        if depth > 4 or not isinstance(value, dict):
            return found
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else key
            if pattern.search(key):
                found[path] = child if not isinstance(child, (dict, list)) else (
                    list(child.keys()) if isinstance(child, dict) else f"list[{len(child)}]"
                )
            if isinstance(child, dict):
                found.update(collect(child, path, depth + 1))
        return found

    for item in payload.get("items", []):
        gridbox = item.get("gridbox") or {}
        data = gridbox.get("data") or {}
        title = data.get("title") or data.get("fullTitle") or ""
        if not title:
            continue
        rows.append({
            "title": title,
            "price": ((data.get("price") or {}).get("price")
                      or (((data.get("zones") or {}).get("PEN") or {}).get("currentPrice") or {}).get("price")),
            "fields": collect(data),
            "meta_fields": collect(gridbox.get("meta") or {}),
        })
    return rows


def main() -> None:
    mercadona = MercadonaScraper(postal_code="46001")
    consum = ConsumScraper()
    try:
        for query in QUERIES:
            result = {"query": query, "postal_code": "46001"}
            for code, fetch_rows, scraper in (
                ("mercadona", mercadona_rows, mercadona),
                ("consum", consum_rows, consum),
            ):
                try:
                    result[code] = fetch_rows(scraper, query)
                except Exception as exc:
                    # Un fallo puntual no debe impedir diagnosticar las demás búsquedas.
                    result[code] = []
                    result.setdefault("errors", {})[code] = (
                        f"{type(exc).__name__}: {str(exc)[:300]}"
                    )
            print("UNIDADES_ORIGINALES=" + json.dumps(result, ensure_ascii=False, default=str))
        for query in ("leche entera", "pasta integral", "yogur natural"):
            try:
                print("LIDL_CAMPOS=" + json.dumps({
                    "query": query, "products": lidl_rows(query)
                }, ensure_ascii=False, default=str))
            except Exception as exc:
                print("LIDL_ERROR=" + json.dumps({
                    "query": query, "error": f"{type(exc).__name__}: {str(exc)[:300]}"
                }, ensure_ascii=False))
    finally:
        mercadona.close()
        consum.close()


if __name__ == "__main__":
    main()
