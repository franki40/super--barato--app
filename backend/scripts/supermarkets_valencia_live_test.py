"""Prueba en vivo aislada de Mercadona y Consum para Valencia (46001)."""
from __future__ import annotations

import json
import logging

from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.consum import ConsumScraper
from app.buscador_supermercados import service

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# Esta prueba excluye Lidl deliberadamente: aún no tiene precio por unidad.
service.SEARCHERS = (MercadonaScraper, ConsumScraper)

result = service.search_supermarkets("leche entera", postal_code="46001")
print("RESULTADO_PRUEBA=" + json.dumps(result, ensure_ascii=False, default=str))

if result["supermarkets_checked"] != 2 or result["postal_code"] != "46001":
    raise SystemExit("La prueba no ha utilizado las dos fuentes y el código postal esperados.")
