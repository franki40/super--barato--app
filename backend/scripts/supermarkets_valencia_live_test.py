"""Prueba en vivo aislada de Mercadona y Consum para Valencia (46001)."""
from __future__ import annotations

import json
import logging

from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.consum import ConsumScraper
from app.buscador_supermercados import service

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# Esta prueba excluye Lidl deliberadamente: aún no tiene precio por unidad.
# No se modifican los scrapers de Mercadona ni Consum.
service.SEARCHERS = (MercadonaScraper, ConsumScraper)

EXPECTED_UNITS = {
    "leche entera": "L",
    "arroz": "kg",
    "pasta": "kg",
    "yogur natural": "kg",
    "aceite oliva": "L",
    "huevos": "docena",
    "leche semidesnatada": "L",
    "arroz integral": "kg",
    "pasta integral": "kg",
    "yogur natural desnatado": "kg",
    "aceite girasol": "L",
    "huevos camperos": "docena",
}

no_match = []

for query, expected_unit in EXPECTED_UNITS.items():
    result = service.search_supermarkets(query, postal_code="46001")
    print("RESULTADO_PRUEBA=" + json.dumps(result, ensure_ascii=False, default=str))
    if result["supermarkets_checked"] != 2 or result["postal_code"] != "46001":
        raise SystemExit("La prueba no ha utilizado las dos fuentes y el código postal esperados.")

    winner = result.get("cheapest")
    if winner is None:
        # Una búsqueda sin coincidencias no debe impedir probar las siguientes.
        no_match.append(query)
        print(f"SIN_RESULTADO_COMPARABLE={query}")
        continue

    if result["comparison_basis"] != f"€/{expected_unit}":
        raise SystemExit(
            f"Unidad de comparación incorrecta para {query!r}: "
            f"{result['comparison_basis']!r}"
        )
    if winner.get("price_per_unit_unit") != expected_unit:
        raise SystemExit(f"El ganador de {query!r} no conserva la unidad esperada.")
    winner_name = winner["name"].casefold()
    if query == "aceite oliva" and not winner_name.lstrip().startswith("aceite"):
        raise SystemExit(f"Resultado irrelevante para aceite de oliva: {winner['name']}")
    if query == "huevos" and any(
        term in winner_name
        for term in ("codorniz", "cocido", "chocolate", "sorpresa", "claras")
    ):
        raise SystemExit(f"Resultado irrelevante para huevos frescos: {winner['name']}")

print("BUSQUEDAS_SIN_RESULTADO=" + json.dumps(no_match, ensure_ascii=False))
print(f"TOTAL_CONSULTAS={len(EXPECTED_UNITS)}")
