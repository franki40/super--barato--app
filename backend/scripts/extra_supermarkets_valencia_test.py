"""Pruebas aisladas de supermercados adicionales con clientes públicos tipados.

No usa ni modifica los scrapers de Mercadona o Consum.
Respeta bloqueos HTTP 403/202: no resuelve desafíos ni reintenta bloqueos.
"""
from __future__ import annotations

import json
from typing import Any

from supermercapy import (
    Aldi,
    Alcampo,
    Bonarea,
    Carrefour,
    Condis,
    Dia,
    Lidl,
    OutOfCoverageError,
    SupermercapyError,
)

POSTAL_CODE = "46001"
QUERIES = ("leche entera", "huevos", "aceite de oliva")


def value(obj: Any, name: str, default: Any = None) -> Any:
    return getattr(obj, name, default)


def price_data(product: Any) -> dict[str, Any]:
    price = value(product, "price")
    return {
        "amount": value(price, "amount"),
        "reference": value(price, "reference"),
        "reference_unit": value(price, "reference_unit"),
        "unit_price": value(price, "unit_price"),
        "unit": value(price, "unit"),
    }


def emit(store: str, query: str, product: Any) -> None:
    print("EXTRA_STORE_RESULT=" + json.dumps({
        "store": store,
        "query": query,
        "name": value(product, "name"),
        "id": value(product, "id"),
        "price": price_data(product),
        "pack_size": value(product, "pack_size"),
        "url": value(product, "url"),
    }, ensure_ascii=False, default=str))


def run_store(store: str, factory: Any) -> None:
    try:
        with factory() as client:
            for query in QUERIES:
                try:
                    page = client.search_products(query, page_size=8)
                    products = list(value(page, "products", ()) or ())
                    if not products:
                        print("EXTRA_STORE_EMPTY=" + json.dumps({
                            "store": store, "query": query,
                            "postal_code": POSTAL_CODE,
                        }, ensure_ascii=False))
                    for product in products[:5]:
                        emit(store, query, product)
                except Exception as exc:
                    print("EXTRA_STORE_QUERY_ERROR=" + json.dumps({
                        "store": store, "query": query,
                        "error_type": type(exc).__name__,
                        "error": str(exc)[:300],
                    }, ensure_ascii=False))
    except OutOfCoverageError as exc:
        print("EXTRA_STORE_OUT_OF_COVERAGE=" + json.dumps({
            "store": store, "postal_code": POSTAL_CODE,
            "error": str(exc)[:300],
        }, ensure_ascii=False))
    except SupermercapyError as exc:
        print("EXTRA_STORE_ERROR=" + json.dumps({
            "store": store, "error_type": type(exc).__name__,
            "error": str(exc)[:300],
        }, ensure_ascii=False))
    except Exception as exc:
        print("EXTRA_STORE_ERROR=" + json.dumps({
            "store": store, "error_type": type(exc).__name__,
            "error": str(exc)[:300],
        }, ensure_ascii=False))


def main() -> None:
    # Aldi aplica la región peninsular a Valencia; BonÀrea publica precios nacionales.
    run_store("aldi", lambda: Aldi.from_postal_code(POSTAL_CODE))
    run_store("bonarea", Bonarea)

    # Estas cadenas resuelven centro/punto a partir del código postal.
    run_store("carrefour", lambda: Carrefour.from_postal_code(POSTAL_CODE))
    run_store("condis", lambda: Condis.from_postal_code(POSTAL_CODE))
    run_store("lidl", lambda: Lidl.from_postal_code(POSTAL_CODE))
    run_store("dia", lambda: Dia.from_postal_code(POSTAL_CODE))

    # Alcampo: localizar primero un punto de recogida de la provincia de Valencia.
    try:
        with Alcampo() as client:
            stores = client.list_stores(POSTAL_CODE)
            print("EXTRA_ALCAMPO_POINTS=" + json.dumps({
                "count": len(stores),
                "points": [
                    {"id": value(s, "id"), "name": value(s, "name"),
                     "postal_code": value(s, "postal_code"),
                     "region_id": value(s, "region_id")}
                    for s in stores[:10]
                ],
            }, ensure_ascii=False, default=str))
            if stores:
                point = stores[0]
                # La búsqueda usa la región del punto devuelto por la propia tienda.
                with Alcampo(point) as bound:
                    for query in QUERIES:
                        try:
                            page = bound.search_products(query, page_size=8)
                            for product in list(value(page, "products", ()) or ())[:5]:
                                emit("alcampo", query, product)
                        except Exception as exc:
                            print("EXTRA_STORE_QUERY_ERROR=" + json.dumps({
                                "store": "alcampo", "query": query,
                                "error_type": type(exc).__name__,
                                "error": str(exc)[:300],
                            }, ensure_ascii=False))
    except Exception as exc:
        print("EXTRA_STORE_ERROR=" + json.dumps({
            "store": "alcampo", "error_type": type(exc).__name__,
            "error": str(exc)[:300],
        }, ensure_ascii=False))


def inspect_detail(store: str, factory: Any, product_id: str) -> None:
    try:
        with factory() as client:
            product = client.get_product(product_id)
            print("EXTRA_PRODUCT_DETAIL=" + json.dumps({
                "store": store,
                "id": value(product, "id"),
                "name": value(product, "name"),
                "price": price_data(product),
                "pack_size_text": value(product, "pack_size_text"),
                "size": value(product, "size"),
                "url": value(product, "url"),
            }, ensure_ascii=False, default=str))
    except Exception as exc:
        print("EXTRA_PRODUCT_DETAIL_ERROR=" + json.dumps({
            "store": store, "id": product_id,
            "error_type": type(exc).__name__, "error": str(exc)[:300],
        }, ensure_ascii=False))


def inspect_coverage() -> None:
    try:
        with Bonarea() as client:
            zones = client.delivery_zones("46")
            print("EXTRA_BONAREA_VALENCIA_COVERAGE=" + json.dumps({
                "province": "46", "postal_codes_count": len(zones),
                "postal_codes_sample": list(zones[:20]),
                "covers_46001": "46001" in zones,
            }, ensure_ascii=False, default=str))
    except Exception as exc:
        print("EXTRA_BONAREA_COVERAGE_ERROR=" + json.dumps({
            "error_type": type(exc).__name__, "error": str(exc)[:300],
        }, ensure_ascii=False))


def refine_aldi_and_alcampo() -> None:
    for store, factory, queries in (
        ("aldi", lambda: Aldi.from_postal_code(POSTAL_CODE),
         ("huevo gallina", "huevos frescos", "huevos clase M", "huevos de gallina",
          "aceite de oliva virgen extra")),
        ("alcampo", Alcampo, ("huevos de gallina",)),
    ):
        try:
            with factory() as client:
                for query in queries:
                    try:
                        page = client.search_products(query, page_size=20)
                        for product in list(value(page, "products", ()) or ())[:12]:
                            emit(store, query, product)
                    except Exception as exc:
                        print("EXTRA_REFINED_QUERY_ERROR=" + json.dumps({
                            "store": store, "query": query,
                            "error_type": type(exc).__name__,
                            "error": str(exc)[:300],
                        }, ensure_ascii=False))
        except Exception as exc:
            print("EXTRA_REFINED_STORE_ERROR=" + json.dumps({
                "store": store, "error_type": type(exc).__name__,
                "error": str(exc)[:300],
            }, ensure_ascii=False))


if __name__ == "__main__":
    main()
    inspect_coverage()
    inspect_detail("aldi", lambda: Aldi.from_postal_code(POSTAL_CODE), "80000")
    inspect_detail("alcampo", Alcampo, "53540")
    refine_aldi_and_alcampo()
