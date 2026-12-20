"""Agregador de búsquedas en vivo; no escribe en la base de datos."""
from __future__ import annotations

import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from app.scrapers.base import BaseScraper
from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.consum import ConsumScraper
from app.buscador_supermercados.lidl_api import LidlApiSearch

logger = logging.getLogger(__name__)
# No se modifican los scrapers de Mercadona ni Consum.
SEARCHERS: tuple[type[BaseScraper], ...] = (
    MercadonaScraper, ConsumScraper, LidlApiSearch
)


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _is_relevant(query: str, product_name: str) -> bool:
    """Evita elegir accesorios u otros artículos que solo se parezcan a la búsqueda."""
    query_terms = _normalise(query).split()
    name_terms = set(_normalise(product_name).split())
    return bool(query_terms) and all(term in name_terms for term in query_terms)


def search_supermarkets(query: str) -> dict[str, Any]:
    """Consulta fuentes en paralelo y devuelve solo el producto ganador."""
    cleaned = " ".join(query.split()) if isinstance(query, str) else ""
    if len(cleaned) < 2:
        raise ValueError("Escribe al menos dos caracteres para buscar un producto.")
    if len(cleaned) > 100:
        raise ValueError("La búsqueda no puede superar los 100 caracteres.")

    candidates: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_one(searcher_type: type[BaseScraper]):
        scraper = searcher_type()
        try:
            return scraper.code, scraper.display_name, scraper.search(cleaned)
        finally:
            scraper.close()

    with ThreadPoolExecutor(max_workers=len(SEARCHERS)) as executor:
        futures = {executor.submit(run_one, cls): cls for cls in SEARCHERS}
        for future in as_completed(futures):
            cls = futures[future]
            try:
                code, display_name, found = future.result()
                for item in found:
                    if not _is_relevant(cleaned, item.name):
                        continue
                    candidates.append({
                        "supermarket_code": code,
                        "supermarket": display_name,
                        "external_id": item.external_id,
                        "name": item.name,
                        "brand": item.brand,
                        "unit_size": item.unit_size,
                        "price": item.price,
                        "price_per_unit": item.price_per_unit,
                        "url": item.url,
                        "image_url": item.image_url,
                    })
            except Exception as exc:
                logger.warning("Búsqueda en %s fallida: %s", cls.code, exc)
                errors.append({
                    "supermarket_code": cls.code,
                    "supermarket": cls.display_name,
                    "error": str(exc)[:500],
                })

    # Si todas las fuentes aportan precio por unidad, se compara esa medida.
    # Si no, se usa el precio del envase y se indica expresamente en la respuesta.
    comparable_by_unit = bool(candidates) and all(
        item["price_per_unit"] is not None for item in candidates
    )
    if comparable_by_unit:
        winner = min(candidates, key=lambda item: item["price_per_unit"])
        comparison_basis = "price_per_unit"
    elif candidates:
        winner = min(candidates, key=lambda item: item["price"])
        comparison_basis = "pack_price"
    else:
        winner = None
        comparison_basis = None

    return {
        "query": cleaned,
        "cheapest": winner,
        "matches_found": len(candidates),
        "supermarkets_checked": len(SEARCHERS),
        "comparison_basis": comparison_basis,
        "errors": errors,
        "note": (
            "Se muestra únicamente el resultado ganador. "
            "Confirma disponibilidad y precio final en la web del supermercado."
        ),
    }
