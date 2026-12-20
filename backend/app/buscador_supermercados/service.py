"""Agregador de búsquedas en vivo; no escribe en la base de datos."""
from __future__ import annotations
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any
from app.scrapers.base import BaseScraper
from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.consum import ConsumScraper
from app.buscador_supermercados.lidl_api import LidlApiSearch

logger = logging.getLogger(__name__)
# Fuentes con consultas API/JSON probadas. No se llama a Carrefour, DIA ni Eroski,
# que dieron bloqueos o respuestas sin fichas válidas en las pruebas anteriores.
SEARCHERS: tuple[type[BaseScraper], ...] = (MercadonaScraper, ConsumScraper, LidlApiSearch)

def search_supermarkets(query: str) -> dict[str, Any]:
    """Busca en vivo, devuelve todos los resultados por precio y no guarda datos."""
    cleaned = " ".join(query.split()) if isinstance(query, str) else ""
    if len(cleaned) < 2:
        raise ValueError("Escribe al menos dos caracteres para buscar un producto.")
    if len(cleaned) > 100:
        raise ValueError("La búsqueda no puede superar los 100 caracteres.")
    products: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_one(searcher_type: type[BaseScraper]):
        scraper = searcher_type()
        try:
            return scraper.code, scraper.search(cleaned)
        finally:
            scraper.close()

    with ThreadPoolExecutor(max_workers=len(SEARCHERS)) as executor:
        futures = {executor.submit(run_one, cls): cls for cls in SEARCHERS}
        for future in as_completed(futures):
            cls = futures[future]
            try:
                code, found = future.result()
                for item in found:
                    products.append({
                        "supermarket_code": code, "supermarket": cls.display_name,
                        "external_id": item.external_id, "name": item.name,
                        "brand": item.brand, "unit_size": item.unit_size,
                        "price": item.price, "price_per_unit": item.price_per_unit,
                        "url": item.url, "image_url": item.image_url,
                    })
            except Exception as exc:
                logger.warning("Búsqueda en %s fallida: %s", cls.code, exc)
                errors.append({"supermarket_code": cls.code, "supermarket": cls.display_name, "error": str(exc)[:500]})
    products.sort(key=lambda product: product["price"])
    return {
        "query": cleaned, "products_found": len(products),
        "supermarkets_checked": len(SEARCHERS), "products": products,
        "errors": errors,
        "note": "Precios obtenidos en vivo; confirma disponibilidad y precio final en la web de cada supermercado.",
    }
