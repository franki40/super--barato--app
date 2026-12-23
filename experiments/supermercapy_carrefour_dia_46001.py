"""Evaluación aislada de Carrefour y DIA para Valencia; solo rutas públicas permitidas."""
from __future__ import annotations

import json
import time
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path

from supermercapy import Carrefour, Dia, RetryPolicy

CARREFOUR_POSTAL_CODE = "46910"  # Carrefour Alfafar; official leaflet store code 0001
DIA_POSTAL_CODE = "46001"       # DIA Av. de l'Oest, 19; physical store ID 1671
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido")
RETRY = RetryPolicy(max_attempts=1)
OUT = Path("supermercapy-carrefour-dia-46001.json")


def plain(value):
    if is_dataclass(value):
        return {f.name: plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    if isinstance(value, (Decimal, datetime, date)):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def compact(product):
    price = product.price
    return {
        "id": product.id,
        "name": product.name,
        "brand": getattr(product, "brand", None),
        "pack_size_text": getattr(product, "pack_size_text", None),
        "price": plain(price),
        "promotions": plain(getattr(product, "promotions", ())),
        "availability": plain(getattr(product, "availability", None)),
        "url": getattr(product, "url", None),
        "is_sponsored": getattr(product, "is_sponsored", None),
    }


def terms_match(name, query):
    name = (name or "").casefold()
    # Ignore common modifiers; require the main product words.
    terms = [t for t in query.casefold().split() if len(t) > 2]
    return bool(terms) and all(t in name for t in terms)


def run_carrefour():
    result = {"store": "carrefour", "postal_code": CARREFOUR_POSTAL_CODE}
    client = None
    try:
        client = Carrefour.from_postal_code(
            CARREFOUR_POSTAL_CODE, timeout=20, retry_policy=RETRY, min_request_interval=0.5
        )
        result["status"] = "bound"
        result["sale_point"] = plain(getattr(client, "sale_point", None))
        result["requested_store"] = {
            "name": "Carrefour Alfafar",
            "address": "Avenida de la Albufera, s/n, 46910 Alfafar, Valencia",
            "official_store_url": "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx",
            "official_leaflet_store_code": "0001",
        }
        result["sale_point_matches_official_leaflet_code"] = str(result["sale_point"]).zfill(4) == "0001"
        # Carrefour's flyer code and supermercapy sale_point are different identifiers.
        # Do not equate them without an explicit crosswalk from Carrefour.
        result["store_binding_verified"] = False
        result["store_binding_status"] = "awaiting_official_crosswalk"
        result["products_store_verified"] = False
        result["queries"] = {}
        for query in QUERIES:
            try:
                page = client.search_products(query, page_size=20, sort="price asc")
                result["queries"][query] = {
                    "total_hits": plain(page.total_hits),
                    "truncated": plain(getattr(page, "truncated", False)),
                    "products": [compact(p) for p in page.products[:20]],
                }
            except Exception as exc:
                result["queries"][query] = {
                    "error_type": type(exc).__name__, "error": str(exc)[:500]
                }
            time.sleep(0.5)
        # Carrefour has no OFFERS feed; its public offers category is an ordinary listing.
        try:
            category = client.get_category("cat20968591")
            result["offers_category"] = {
                "id": plain(getattr(category, "id", None)),
                "name": plain(getattr(category, "name", None)),
                "products": [compact(p) for p in getattr(category, "products", ())],
            }
        except Exception as exc:
            result["offers_category_error"] = {
                "type": type(exc).__name__, "message": str(exc)[:500]
            }
    except Exception as exc:
        result["status"] = "failed"
        result["error_type"] = type(exc).__name__
        result["error"] = str(exc)[:1000]
    finally:
        if client is not None:
            client.close()
    return result


def run_dia():
    result = {"store": "dia", "postal_code": DIA_POSTAL_CODE}
    client = None
    try:
        client = Dia.from_postal_code(
            DIA_POSTAL_CODE, timeout=20, retry_policy=RETRY, min_request_interval=0.5
        )
        result["status"] = "bound"
        result["physical_store_id"] = plain(getattr(client, "physical_store_id", None))
        # The official DIA directory identifies store 1671 as Av. de l'Oest, 19 (46001).
        # Store 1029 belongs to Alboraya (46120), so offers bound to it must not be
        # represented as prices for the requested 46001 shop.
        result["requested_physical_store"] = {
            "store_id": "1671",
            "address": "Av. de l'Oest, 19, Valencia 46001",
            "official_store_url": "https://www.dia.es/tiendas/buscador-tiendas/valencia/valencia/46001/1671",
        }
        result["store_binding_verified"] = str(result["physical_store_id"]) == "1671"
        result["store_binding_status"] = "verified" if result["store_binding_verified"] else "mismatch"
        # DIA's robots.txt disallows its reduced-search endpoint. Do not call search_products.
        # Its public category/offer listings are separate permitted routes. Preserve raw
        # results for diagnosis, but never mark them as local offers after a store mismatch.
        offers = client.get_offers()
        result["offers_count"] = len(offers)
        result["offers_store_verified"] = result["store_binding_verified"]
        result["offers"] = [compact(p) for p in offers]
        result["relevant_offers"] = {
            query: [compact(p) for p in offers if terms_match(p.name, query)][:30]
            for query in QUERIES
        }
    except Exception as exc:
        result["status"] = "failed"
        result["error_type"] = type(exc).__name__
        result["error"] = str(exc)[:1000]
    finally:
        if client is not None:
            client.close()
    return result


def main():
    report = {
        "postal_codes": {"carrefour_alfafar": CARREFOUR_POSTAL_CODE, "dia_valencia": DIA_POSTAL_CODE},
        "generated_at": datetime.now().astimezone().isoformat(),
        "carrefour": run_carrefour(),
        "dia": run_dia(),
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for store in ("carrefour", "dia"):
        item = report[store]
        print(f"{store}: {item.get('status')} — binding={item.get('sale_point', item.get('physical_store_id'))} — verified={item.get('store_binding_verified', item.get('store_binding_status'))}")
        if item.get("error"):
            print(f"  ERROR {item.get('error_type')}: {item['error']}")
        if store == "carrefour":
            for query, data in item.get("queries", {}).items():
                if "error" in data:
                    print(f"  {query}: ERROR {data['error_type']}: {data['error']}")
                else:
                    print(f"  {query}: {len(data['products'])} products / total={data['total_hits']}")
            if "offers_category" in item:
                print("  offers category:", len(item["offers_category"]["products"]))
            elif "offers_category_error" in item:
                print("  offers category error:", item["offers_category_error"])
        else:
            print("  offers:", item.get("offers_count", "unavailable"))
            for query, products in item.get("relevant_offers", {}).items():
                print(f"  {query}: {len(products)} matching offers")
    print("Report written to", OUT)


if __name__ == "__main__":
    main()
