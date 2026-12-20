"""Diagnóstico aislado de la respuesta cruda de la API de búsqueda de Lidl.

No modifica app.scrapers ni el adaptador experimental. Solo imprime, para
cada resultado, las claves de nivel superior de `data` y de `price`/
`keyfacts`, para localizar dónde viene el tamaño de envase o el precio
por kg/litro/unidad (si es que viene).
"""
from __future__ import annotations

import json

import httpx

_API_URL = "https://www.lidl.es/q/api/search"
QUERIES = ("aceite de oliva", "leche entera", "huevos", "arroz", "yogur natural")


def main() -> None:
    client = httpx.Client(
        timeout=httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0),
        headers={
            "User-Agent": "SuperBarato/0.1 (source-evaluation)",
            "Accept": "*/*",
            "Accept-Language": "es-ES,es;q=0.9",
        },
        follow_redirects=True,
    )
    try:
        for query in QUERIES:
            response = client.get(
                _API_URL,
                params={"q": query, "assortment": "ES", "locale": "es_ES", "version": "v2.0.0", "offset": 0, "fetchsize": 10},
            )
            print(json.dumps({
                "query": query,
                "status": response.status_code,
                "url": str(response.url),
            }, ensure_ascii=False))
            response.raise_for_status()
            payload = response.json()
            items = payload.get("items", []) if isinstance(payload, dict) else []
            for item in items[:6]:
                gridbox = (item or {}).get("gridbox") or {}
                data = gridbox.get("data") or {}
                if not isinstance(data, dict):
                    continue
                price_data = data.get("price") or {}
                keyfacts = data.get("keyfacts") or {}
                print("LIDL_RAW=" + json.dumps({
                    "query": query,
                    "title": data.get("title"),
                    "data_keys": sorted(data.keys()),
                    "price_data": price_data,
                    "keyfacts": keyfacts,
                    "basePrice": data.get("basePrice"),
                    "packagingUnit": data.get("packagingUnit") or data.get("unit") or data.get("packaging"),
                }, ensure_ascii=False, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    main()
