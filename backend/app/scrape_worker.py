"""
Punto de entrada del PROCESO hijo que hace el scraping real de un
supermercado (ver app/scraper_runner.py, que lo lanza con
multiprocessing). Importa deliberadamente lo mínimo posible: nada de base
de datos, modelos ni rapidfuzz, que el proceso padre no necesita aquí y
que solo añaden tiempo de importación y memoria a cada proceso que se crea
y destruye en cada ciclo (el plan gratuito de Render tiene muy poca
CPU/RAM, así que esto importa de verdad: un proceso ligero arranca más
rápido y es menos probable que agote el tiempo límite solo por el coste
de importar módulos pesados).
"""
from __future__ import annotations

import multiprocessing as mp

from app.config import settings
from app.scrapers import ALL_SCRAPERS
from app.seed_queries import SEED_QUERIES


def scrape_worker(scraper_code: str, queue: "mp.Queue") -> None:
    """
    Hace las búsquedas de un supermercado y pone el resultado en `queue`.
    Nunca toca la base de datos: si hay que matar este proceso porque se
    cuelga, no puede dejar ninguna conexión a BD abierta.
    """
    scraper_cls = next((c for c in ALL_SCRAPERS if c.code == scraper_code), None)
    if scraper_cls is None:
        queue.put({"results": [], "errors": [f"código de scraper desconocido: {scraper_code}"]})
        return

    if settings.use_sample_data:
        from app.sample_data import get_sample_scraped_products

        sample = get_sample_scraped_products(scraper_code)
        queue.put({"results": [(q, sample) for q in SEED_QUERIES], "errors": []})
        return

    results: list[tuple[str, list]] = []
    errors: list[str] = []
    scraper = scraper_cls()
    try:
        for query in SEED_QUERIES:
            try:
                found = scraper.search(query)
                results.append((query, found))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{query!r}: {exc}")
    finally:
        scraper.close()

    queue.put({"results": results, "errors": errors})
