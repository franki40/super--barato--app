"""Prueba en vivo aislada: Mercadona + Consum + Lidl para Valencia (46001).

Valida que, tras añadir el precio por kg/litro de Lidl (derivado de
`price.packaging.text` solo cuando es una cantidad única e inequívoca),
el comparador sigue devolviendo un único ganador coherente y Lidl no
cuela productos irrelevantes ni envases sin unidad verificable.

No modifica los scrapers de Mercadona o Consum. No escribe en la base
de datos ni se despliega.
"""
from __future__ import annotations

import json
import logging

from app.buscador_supermercados import service

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

QUERIES = (
    "leche entera",
    "huevos",
    "aceite de oliva",
    "arroz",
    "pasta",
    "yogur natural",
)

failures: list[str] = []

for query in QUERIES:
    result = service.search_supermarkets(query, postal_code="46001")
    print("RESULTADO_PRUEBA_LIDL=" + json.dumps(result, ensure_ascii=False, default=str))

    if result["supermarkets_checked"] != 3:
        failures.append(f"{query!r}: no se consultaron las 3 fuentes esperadas")
        continue

    winner = result.get("cheapest")
    if winner is None:
        # Puede no haber ganador legítimamente (ninguna fuente con unidad
        # verificable); no es un fallo del test en sí.
        continue

    name = (winner.get("name") or "").lower()
    query_terms = query.split()
    if not all(term in name for term in query_terms):
        failures.append(
            f"{query!r}: ganador {winner.get('name')!r} ({winner.get('supermarket')}) "
            "no contiene todos los términos de la búsqueda"
        )
    if not isinstance(winner.get("price_per_unit"), (int, float)) or winner["price_per_unit"] <= 0:
        failures.append(f"{query!r}: ganador sin price_per_unit válido")

if failures:
    raise SystemExit("Fallos en la prueba de integración de Lidl:\n- " + "\n- ".join(failures))

print("OK: prueba de integración de Lidl sin fallos de relevancia/unidad.")
