"""
Función que hace el scraping real de un supermercado, pensada para
ejecutarse en su propio HILO (ver app/scraper_runner.py). Importa
deliberadamente lo mínimo posible: nada de base de datos, modelos ni
rapidfuzz, que el hilo que la llama no necesita aquí.

Es importante que esta función NUNCA abra una sesión de BD ni importe
nada que lo haga: si el hilo se cuelga (p.ej. una resolución DNS que
nunca responde) y hay que abandonarlo porque Python no puede matar un
hilo de verdad, el hilo abandonado no debe poder dejar ninguna conexión
a BD colgada — ver el historial en scraper_runner.py para el porqué.

Acepta cualquier objeto con `.put(dict)` (queue.Queue o
multiprocessing.Queue sirven igual), para poder reutilizarla también en
un proceso aparte si en el futuro conviniera.
"""
from __future__ import annotations

from typing import Any
import logging
import time

from app.config import settings
from app.scrapers import ALL_SCRAPERS
from app.seed_queries import SEED_QUERIES

logger = logging.getLogger(__name__)


def scrape_worker(scraper_code: str, result_queue: Any) -> None:
    """
    Hace las búsquedas de un supermercado y pone el resultado en
    `result_queue` (cualquier objeto con `.put(dict)`). Nunca toca la base
    de datos.
    """
    scraper_cls = next((c for c in ALL_SCRAPERS if c.code == scraper_code), None)
    if scraper_cls is None:
        result_queue.put({"results": [], "errors": [f"código de scraper desconocido: {scraper_code}"]})
        return

    if settings.use_sample_data:
        from app.sample_data import get_sample_scraped_products

        sample = get_sample_scraped_products(scraper_code)
        result_queue.put({"results": [(q, sample) for q in SEED_QUERIES], "errors": []})
        return

    results: list[tuple[str, list]] = []
    errors: list[str] = []
    logger.info("SCRAPE [%s]: iniciando %d búsquedas", scraper_code, len(SEED_QUERIES))
    scraper = scraper_cls()
    try:
        for query in SEED_QUERIES:
            started = time.monotonic()
            logger.info("SCRAPE [%s]: buscando %r", scraper_code, query)
            try:
                found = scraper.search(query)
                results.append((query, found))
                logger.info(
                    "SCRAPE [%s]: búsqueda %r completada; productos=%d; duración=%.1fs",
                    scraper_code, query, len(found), time.monotonic() - started,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{query!r}: {exc}")
                logger.exception(
                    "SCRAPE [%s]: error en búsqueda %r tras %.1fs",
                    scraper_code, query, time.monotonic() - started,
                )
    finally:
        scraper.close()

    total_products = sum(len(products) for _, products in results)
    logger.info(
        "SCRAPE [%s]: trabajador terminado; productos=%d; búsquedas_con_error=%d",
        scraper_code, total_products, len(errors),
    )
    result_queue.put({"results": results, "errors": errors})
