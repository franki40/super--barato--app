"""
Orquesta la ejecución de todos los scrapers y guarda los resultados en BD.
Se ejecuta periódicamente en background (ver scheduler.py), NO en cada
petición de búsqueda del usuario: así la app responde al instante con los
últimos precios conocidos, en vez de esperar a que se scrapee en vivo.
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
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

# Tiempo máximo que se deja a UN supermercado antes de abandonarlo y seguir
# con el resto. Esto existe porque el 17-18/12/2026 se comprobó que un
# bloqueo de red (muy probablemente una resolución DNS que se queda
# esperando para siempre) puede colgar una petición más allá de cualquier
# timeout configurado en el propio cliente HTTP — httpx/el sistema operativo
# no siempre respetan ese timeout para la fase de DNS. La única forma fiable
# de que esto no bloquee el ciclo entero es ejecutar cada supermercado en su
# propio hilo y, si no termina a tiempo, abandonarlo (el hilo colgado queda
# huérfano en segundo plano, pero no impide que el resto siga funcionando).
PER_SCRAPER_TIMEOUT_SECONDS = 90


def get_last_run() -> dt.datetime | None:
    return _last_run


def run_full_scrape() -> None:
    """Lanza todos los scrapers para todas las queries semilla y guarda en BD."""
    global _last_run
    for scraper_cls in ALL_SCRAPERS:
        _run_one_scraper_with_timeout(scraper_cls)
    _last_run = dt.datetime.utcnow()
    logger.info("Scrape completo finalizado a las %s", _last_run.isoformat())


def _run_one_scraper_with_timeout(scraper_cls) -> None:
    """
    Ejecuta `_run_one_scraper` para un supermercado en un hilo aparte, con su
    propia sesión de BD (para que un hilo abandonado no pueda interferir con
    la sesión usada para el resto de supermercados), y con un límite real de
    tiempo. Si no termina a tiempo o falla por cualquier motivo, se deja
    constancia en ScraperStatus igualmente.
    """
    outcome: dict = {}

    def _target() -> None:
        db = SessionLocal()
        try:
            _run_one_scraper(db, scraper_cls)
        except Exception as exc:  # noqa: BLE001
            outcome["exc"] = exc
        finally:
            db.close()

    thread = threading.Thread(
        target=_target, daemon=True, name=f"scraper-{scraper_cls.code}"
    )
    thread.start()
    thread.join(timeout=PER_SCRAPER_TIMEOUT_SECONDS)

    if thread.is_alive():
        logger.error(
            "El scraper de %s no terminó en %ss; se abandona (puede seguir "
            "vivo en segundo plano) y se continúa con el resto",
            scraper_cls.code, PER_SCRAPER_TIMEOUT_SECONDS,
        )
        _record_failure(
            scraper_cls,
            RuntimeError(
                f"tiempo de espera agotado tras {PER_SCRAPER_TIMEOUT_SECONDS}s "
                "sin terminar (probable cuelgue de red/DNS, no un simple "
                "rechazo HTTP); el hilo se abandonó para no bloquear el resto"
            ),
        )
        return

    exc = outcome.get("exc")
    if exc is not None:
        logger.exception(
            "Fallo no controlado en el scraper de %s; se continúa con el "
            "resto de supermercados", scraper_cls.code,
        )
        _record_failure(scraper_cls, exc)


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


def _record_failure(scraper_cls, exc: Exception) -> None:
    """
    Red de seguridad para cuando un supermercado falla de una forma tan
    inesperada que ni siquiera llegó a su propio _record_status dentro de
    _run_one_scraper (un timeout agotado, un fallo al construir el scraper,
    etc.). Abre su propia sesión de BD corta, independiente de cualquier
    otra que pueda estar en uso, y es resiliente a que esto mismo vuelva a
    fallar.
    """
    db = SessionLocal()
    try:
        supermarket = _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)
        detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
        _record_status(
            db,
            supermarket.id,
            total_found=0,
            error=f"fallo fuera del bucle de búsquedas: {detail}",
        )
    except Exception:
        logger.exception(
            "También falló al intentar registrar el fallo de %s; "
            "esta vuelta se pierde sin dejar rastro en /api/v1/health",
            scraper_cls.code,
        )
        db.rollback()
    finally:
        db.close()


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
