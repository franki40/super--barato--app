"""Prueba aislada del comparador público Superfudis; no usa BD ni modifica producción."""
from __future__ import annotations

import json
import httpx

URL = "https://supercomparador-i9tw.onrender.com/api/v1/compare-basket"

# EAN obtenidos previamente de la respuesta real del catálogo JSON de Consum.
TEST_ITEMS = [
    {
        "query": "Dulce de Membrillo 0% Azúcar Añadido CONSUM 300 g",
        "quantity": 1,
        "expected_ean": "8414807561459",
    },
    {
        "query": "Muesli Crujiente 0% Azúcar Añadido CONSUM 500 g",
        "quantity": 1,
        "expected_ean": "8414807561763",
    },
    {
        "query": "Tomate Frito 0% Azúcar Añadido Frasco CONSUM 560 g",
        "quantity": 1,
        "expected_ean": "8414807534217",
    },
]

PAYLOAD = {
    "items": [
        {"query": item["query"], "quantity": item["quantity"]}
        for item in TEST_ITEMS
    ],
    "retailers": [
        "Mercadona", "Carrefour", "Dia", "Consum", "Eroski",
        "El Corte Inglés", "Ahorramás", "BM", "Alcampo",
    ],
    "include_delivery": False,
}
HEADERS = {
    "User-Agent": "SuperBarato-Research/1.0",
    "Accept": "application/json",
    "Content-Type": "application/json",
}


def main() -> None:
    print("PRUEBA SUPERFUDIS: 3 productos con EAN previamente verificados en Consum.")
    for item in TEST_ITEMS:
        print(
            f"PRODUCTO_PRUEBA={item['query']} | "
            f"EAN_CONSUM_ESPERADO={item['expected_ean']}"
        )

    try:
        response = httpx.post(URL, json=PAYLOAD, headers=HEADERS, timeout=60.0)
    except httpx.HTTPError as exc:
        print(f"ERROR_CONEXION={type(exc).__name__}: {exc}")
        return

    print(f"HTTP={response.status_code}")
    print(f"CONTENT_TYPE={response.headers.get('content-type', '')}")
    if response.status_code != 200:
        print("RESPUESTA=" + response.text[:4000])
        return

    try:
        data = response.json()
    except ValueError:
        print("ERROR: la respuesta no es JSON.")
        print("RESPUESTA=" + response.text[:4000])
        return

    print("TOP_LEVEL_KEYS=" + json.dumps(list(data) if isinstance(data, dict) else type(data).__name__))
    if isinstance(data, dict):
        for result in data.get("items", []):
            product = result.get("product") or {}
            returned_ean = str(product.get("ean") or "")
            expected = next(
                (x["expected_ean"] for x in TEST_ITEMS if x["query"] == result.get("query")),
                "",
            )
            print(
                "COMPROBACION_EAN="
                + json.dumps({
                    "query": result.get("query"),
                    "expected_ean_consum": expected,
                    "returned_ean": returned_ean,
                    "ean_coincide": bool(expected and returned_ean == expected),
                    "offers": result.get("offers", []),
                    "unavailable_retailers": result.get("unavailable_retailers", []),
                }, ensure_ascii=False)
            )
        print("RESUMEN=" + json.dumps({
            "best_total_eur": data.get("best_total_eur"),
            "best_retailers": data.get("best_retailers"),
        }, ensure_ascii=False))
    rendered = json.dumps(data, ensure_ascii=False, indent=2)
    print("RESULTADO_JSON=" + rendered[:18000])
    if len(rendered) > 18000:
        print("AVISO=respuesta recortada en el registro.")


if __name__ == "__main__":
    main()
