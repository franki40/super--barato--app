"""Evaluación aislada de supermercapy contra CP 46001; no toca el backend."""
from __future__ import annotations

import json
import time
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path

from supermercapy import Consum, Lidl, Mercadona, RetryPolicy
from supermercapy.lidl import ProductFamily

POSTAL_CODE = "46001"
QUERIES = (
    "leche entera",
    "huevos",
    "aceite de oliva",
    "arroz",
    "pasta",
    "café molido",
)
OUT = Path("supermercapy-46001-report.json")
RETRY = RetryPolicy(max_attempts=1)


def plain(value):
    if is_dataclass(value):
        return {field.name: plain(getattr(value, field.name)) for field in fields(value)}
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


def compact_product(product):
    price = product.price
    reference = price.reference
    return {
        "id": product.id,
        "name": product.name,
        "brand": product.brand,
        "pack_size_text": product.pack_size_text,
        "price_eur": plain(price.amount),
        "previous_price_eur": plain(price.previous),
        "unit_price": plain(price.unit_price),
        "unit_price_unit": price.unit_price_unit,
        "unit_price_text": price.unit_price_text,
        "reference_price": plain(reference),
        "discounted": price.is_discounted,
        "discount_percentage": plain(price.discount_percentage),
        "price_valid_from": plain(price.valid_from),
        "price_valid_until": plain(price.valid_until),
        "promotions": plain(product.promotions),
        "availability": plain(product.availability),
        "url": product.url,
    }


def run_store(name, factory):
    report = {"store": name, "postal_code": POSTAL_CODE, "status": "started"}
    client = None
    try:
        client = factory()
        report["binding"] = {
            "store_id": plain(client.store_id),
            "warehouse": plain(getattr(client, "warehouse", None)),
            "zone": plain(getattr(client, "zone", None)),
            "region": plain(getattr(client, "region", None)),
        }
        report["queries"] = []
        for query in QUERIES:
            try:
                page = client.search_products(query, page_size=12)
                report["queries"].append({
                    "query": query,
                    "total_hits": plain(page.total_hits),
                    "returned": len(page.products),
                    "truncated": plain(getattr(page, "truncated", False)),
                    "products": [compact_product(p) for p in page.products[:12]],
                })
            except Exception as exc:
                report["queries"].append({
                    "query": query,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                })
            time.sleep(0.35)

        if hasattr(client, "get_offers"):
            try:
                offers = client.get_offers()
                report["offers"] = plain(offers)
                report["offers_count"] = len(offers) if hasattr(offers, "__len__") else None
            except Exception as exc:
                report["offers_error"] = {
                    "type": type(exc).__name__, "message": str(exc)[:500]
                }
        report["status"] = "completed"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:1000]
    finally:
        if client is not None:
            client.close()
    return report


def main():
    reports = [
        run_store("mercadona", lambda: Mercadona.from_postal_code(
            POSTAL_CODE, timeout=20, retry_policy=RETRY, min_request_interval=0.25
        )),
        run_store("consum", lambda: Consum.from_postal_code(
            POSTAL_CODE, timeout=20, retry_policy=RETRY, min_request_interval=0.25
        )),
        run_store("lidl", lambda: Lidl.from_postal_code(
            POSTAL_CODE, family=ProductFamily.GROCERY, timeout=20,
            retry_policy=RETRY, min_request_interval=0.25
        )),
    ]
    OUT.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    for report in reports:
        print(f"{report['store']}: {report['status']} — binding={report.get('binding')}")
        if report.get("error"):
            print(f"  ERROR: {report['error_type']}: {report['error']}")
        for result in report.get("queries", []):
            if "error" in result:
                print(f"  {result['query']}: ERROR {result['error_type']}: {result['error']}")
            else:
                print(f"  {result['query']}: {result['returned']} rows / total={result['total_hits']}")
        if "offers_count" in report:
            print(f"  offers: {report['offers_count']}")
        elif "offers_error" in report:
            print(f"  offers: ERROR {report['offers_error']}")
    print(f"Report written to {OUT}")


if __name__ == "__main__":
    main()
