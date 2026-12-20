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


def _expected_unit(query: str) -> str | None:
    """Unidad común de referencia para categorías cuyo formato está verificado."""
    first = _normalise(query).split()
    if not first:
        return None
    category = first[0]
    if category in {"huevo", "huevos"}:
        return "docena"
    if category in {"leche", "aceite"}:
        return "L"
    if category in {"arroz", "pasta", "yogur"}:
        return "kg"
    return None


def _is_relevant(query: str, product_name: str) -> bool:
    """Exige que el producto principal coincida, no solo que mencione un ingrediente."""
    query_terms = _normalise(query).split()
    name_terms = _normalise(product_name).split()
    if not query_terms or not name_terms:
        return False
    if name_terms[0] != query_terms[0]:
        return False
    if not all(term in name_terms for term in query_terms):
        return False

    if query_terms[0] in {"huevo", "huevos"}:
        excluded = {
            "codorniz", "cocido", "cocidos", "chocolate", "sorpresa",
            "hilado", "flan", "claras", "bizcocho", "bizcochos",
        }
        if any(term in excluded for term in name_terms):
            return False
    if query_terms[0] == "leche" and "condensada" in name_terms:
        return False
    return True


def _to_float(value: Any) -> float | None:
    """Convierte precios numéricos o texto numérico; descarta valores inválidos."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def search_supermarkets(query: str, postal_code: str | None = None) -> dict[str, Any]:
    """Consulta fuentes en paralelo y devuelve solo el producto ganador."""
    cleaned = " ".join(query.split()) if isinstance(query, str) else ""
    if len(cleaned) < 2:
        raise ValueError("Escribe al menos dos caracteres para buscar un producto.")
    if len(cleaned) > 100:
        raise ValueError("La búsqueda no puede superar los 100 caracteres.")
    if postal_code is not None and not re.fullmatch(r"\d{5}", postal_code):
        raise ValueError("El código postal debe tener cinco cifras.")

    expected_unit = _expected_unit(cleaned)
    candidates: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_one(searcher_type: type[BaseScraper]):
        scraper = (
            searcher_type(postal_code=postal_code)
            if searcher_type is MercadonaScraper and postal_code
            else searcher_type()
        )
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
                        "price_per_unit": _to_float(item.price_per_unit),
                        "price_per_unit_unit": expected_unit,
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

    # Solo se comparan categorías con unidad de referencia conocida.
    # Si no conocemos la unidad, no declaramos un ganador.
    comparable = [
        item for item in candidates
        if expected_unit is not None
        and isinstance(item.get("price_per_unit"), (int, float))
        and item["price_per_unit"] > 0
    ]
    if comparable:
        winner = min(comparable, key=lambda item: item["price_per_unit"])
        comparison_basis = f"€/\u007bexpected_unit\u007d"
    else:
        winner = None
        comparison_basis = None

    return {
        "query": cleaned,
        "postal_code": postal_code,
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
