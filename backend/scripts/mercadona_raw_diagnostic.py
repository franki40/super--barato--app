"""Diagnóstico aislado de resultados crudos de Algolia para Mercadona."""
from __future__ import annotations

import json

from app.scrapers.mercadona import (
    MercadonaScraper,
    _ALGOLIA_URL,
    _ALGOLIA_APP_ID,
    _ALGOLIA_API_KEY,
)


def main() -> None:
    scraper = MercadonaScraper(postal_code="46001")
    try:
        index = f"products_prod_{scraper.warehouse}_es"
        for query in ("aceite oliva", "huevos"):
            response = scraper._client.post(
                f"{_ALGOLIA_URL}/1/indexes/{index}/query",
                headers={
                    "x-algolia-application-id": _ALGOLIA_APP_ID,
                    "x-algolia-api-key": _ALGOLIA_API_KEY,
                },
                json={"params": f"query={query}&hitsPerPage=20"},
            )
            response.raise_for_status()
            payload = response.json()
            hits = payload.get("hits", [])
            rows = []
            for hit in hits:
                instructions = hit.get("price_instructions") or {}
                rows.append({
                    "name": hit.get("display_name"),
                    "price_instructions": instructions,
                    "has_unit_price": instructions.get("unit_price") is not None,
                    "reference_price": instructions.get("reference_price"),
                    "unit_name": instructions.get("unit_name"),
                })
            print("DIAGNOSTICO_MERCADONA=" + json.dumps({
                "query": query,
                "warehouse": scraper.warehouse,
                "nbHits": payload.get("nbHits"),
                "hits_returned": len(hits),
                "hits": rows,
            }, ensure_ascii=False, default=str))
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
