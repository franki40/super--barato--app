"""
Orquesta la ejecución de todos los scrapers y guarda los resultados en BD.
Se ejecuta periódicamente en background (ver scheduler.py), NO en cada
petición de búsqueda del usuario: así la app responde al instante con los
últimos precios conocidos, en vez de esperar a que se scrapee en vivo.
"""
from __future__ import annotations

import datetime as dt
import logging
import traceback

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.matching import normalize_product_name
from app.models import Product, ScraperStatus, Supermarket
from app.scrapers import ALL_SCRAPERS
from app.sample_data import get_sample_scraped_products

logger = logging.getLogger(__name__)

# Catálogo de búsquedas "semilla" que mantenemos actualizadas en background.
# En una versión más avanzada esta lista puede alimentarse también de las
# búsquedas reales que hacen los usuarios en la app (ver endpoint /search).
SEED_QUERIES = [
    "leche entera", "huevos", "aceite de oliva", "pan de molde", "pasta",
    "arroz", "tomate frito", "pollo", "platano", "manzana", "yogur natural",
    "queso", "atun en lata", "cafe molido", "azucar", "agua mineral",
]

_last_run: dt.datetime | None = None


def get_last_run() -> dt.datetime | None:
    return _last_run


def run_full_scrape() -> None:
    """Lanza todos los scrapers para todas las queries semilla y guarda en BD."""
    global _last_run
    db = SessionLocal()
    try:
        for scraper_cls in ALL_SCRAPERS:
            # Cada supermercado está aislado: si uno falla con una excepción
            # que no se esperaba (o incluso se queda colgado más allá de lo
            # razonable), NO debe impedir que se sigan actualizando los
            # demás. Esto fue justamente lo que ocurrió el 17/12/2026: un
            # fallo no capturado en un scraper dejó el ciclo entero a medias,
            # sin que ni siquiera Mercadona (que sí funcionaba) se volviera
            # a actualizar.
            try:
                _run_one_scraper(db, scraper_cls)
            except Exception as exc:
                logger.exception(
                    "Fallo no controlado en el scraper de %s; se continúa "
                    "con el resto de supermercados", scraper_cls.code,
                )
                # El 17-18/12/2026 un fallo justo aquí dejaba el estado de
                # Dia y Lidl sin actualizar indefinidamente (la excepción se
                # registraba en el log del servidor, pero no en algo visible
                # desde la app). Ahora se intenta dejar constancia del fallo
                # en ScraperStatus igualmente, en una transacción nueva y de
                # forma resiliente a que esto mismo vuelva a fallar.
                db.rollback()
                _record_failure(db, scraper_cls, exc)
        _last_run = dt.datetime.utcnow()
        logger.info("Scrape completo finalizado a las %s", _last_run.isoformat())
    finally:
        db.close()


def _run_one_scraper(db: Session, scraper_cls) -> None:
    supermarket = _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)

    if settings.use_sample_data:
        for query in SEED_QUERIES:
            for sp in get_sample_scraped_products(scraper_cls.code):
                _upsert_product(db, supermarket.id, sp)
        db.commit()
        _record_status(db, supermarket.id, total_found=len(SEED_QUERIES), error=None)
        return

    total_found = 0
    last_error: str | None = None
    scraper = scraper_cls()
    try:
        for query in SEED_QUERIES:
            try:
                found = scraper.search(query)
            except Exception as exc:
                logger.exception(
                    "Error scrapeando %s para la query %r", scraper_cls.code, query
                )
                last_error = f"{query!r}: {exc}"
                continue
            total_found += len(found)
            for sp in found:
                _upsert_product(db, supermarket.id, sp)
            db.commit()
    finally:
        scraper.close()

    _record_status(db, supermarket.id, total_found=total_found, error=last_error)


def _record_status(db: Session, supermarket_id: int, total_found: int, error: str | None) -> None:
    """
    Guarda el resultado de esta ejecución y decide si hay indicios de que la
    web ha cambiado: si tras varias ejecuciones seguidas (por defecto 2, ver
    SCRAPER_FAILURE_THRESHOLD) un scraper no encuentra NINGÚN producto para
    ninguna de las búsquedas semilla, o falla con una excepción, se marca
    `likely_site_changed=True` para que la app pueda avisar al usuario.
    """
    status = db.query(ScraperStatus).filter_by(supermarket_id=supermarket_id).first()
    if status is None:
        status = ScraperStatus(supermarket_id=supermarket_id)
        db.add(status)

    now = dt.datetime.utcnow()
    status.last_run_at = now
    status.last_products_found = total_found
    status.last_error = error

    if total_found > 0 and error is None:
        status.last_success_at = now
        status.consecutive_failures = 0
        status.likely_site_changed = 0
    else:
        status.consecutive_failures = (status.consecutive_failures or 0) + 1
        if status.consecutive_failures >= settings.scraper_failure_threshold:
            status.likely_site_changed = 1
            logger.warning(
                "Posible cambio de estructura detectado en %s: %s ejecuciones "
                "seguidas sin resultados/con error",
                supermarket_id, status.consecutive_failures,
            )

    db.commit()


def _record_failure(db: Session, scraper_cls, exc: Exception) -> None:
    """
    Red de seguridad para cuando _run_one_scraper falla de una forma tan
    inesperada que ni siquiera llegó a su propio _record_status (por
    ejemplo, un fallo al construir el scraper, o al guardar en BD). Se
    intenta dejar constancia igualmente, en su propia transacción corta y
    sin dejar que un segundo fallo aquí vuelva a quedar en silencio.
    """
    try:
        supermarket = _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)
        detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
        _record_status(
            db,
            supermarket.id,
            total_found=0,
            error=f"excepción no controlada fuera del bucle de búsquedas: {detail}",
        )
    except Exception:
        logger.exception(
            "También falló al intentar registrar el fallo de %s; "
            "esta vuelta se pierde sin dejar rastro en /api/v1/health",
            scraper_cls.code,
        )
        db.rollback()


def _get_or_create_supermarket(db: Session, code: str, name: str) -> Supermarket:
    sm = db.query(Supermarket).filter_by(code=code).first()
    if sm is None:
        sm = Supermarket(code=code, name=name)
        db.add(sm)
        db.commit()
        db.refresh(sm)
    return sm


def _upsert_product(db: Session, supermarket_id: int, sp) -> None:
    normalized = normalize_product_name(sp.name)
    existing = (
        db.query(Product)
        .filter_by(supermarket_id=supermarket_id, external_id=sp.external_id)
        .first()
    )
    if existing:
        existing.name = sp.name
        existing.normalized_name = normalized
        existing.brand = sp.brand
        existing.unit_size = sp.unit_size
        existing.price = sp.price
        existing.price_per_unit = sp.price_per_unit
        existing.url = sp.url
        existing.image_url = sp.image_url
        existing.last_updated = dt.datetime.utcnow()
    else:
        db.add(
            Product(
                supermarket_id=supermarket_id,
                external_id=sp.external_id,
                name=sp.name,
                normalized_name=normalized,
                brand=sp.brand,
                unit_size=sp.unit_size,
                price=sp.price,
                price_per_unit=sp.price_per_unit,
                url=sp.url,
                image_url=sp.image_url,
            )
        )
