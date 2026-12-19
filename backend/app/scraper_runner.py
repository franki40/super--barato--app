"""
Orquesta la ejecución de todos los scrapers y guarda los resultados en BD.
Se ejecuta periódicamente en background (ver scheduler.py), NO en cada
petición de búsqueda del usuario: así la app responde al instante con los
últimos precios conocidos, en vez de esperar a que se scrapee en vivo.
"""
from __future__ import annotations

import datetime as dt
import logging
import multiprocessing as mp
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

# Tiempo máximo que se deja a UN supermercado antes de matar su proceso y
# seguir con el resto. Historial de por qué esto existe: el 17-18/12/2026
# se comprobó que Dia (y a veces Lidl) pueden colgar una petición de red
# indefinidamente (muy probablemente resolución DNS que no respeta ningún
# timeout configurado en httpx). Un primer intento con threading.Thread +
# join(timeout=...) NO fue suficiente: un hilo de Python no se puede matar
# de verdad, así que el hilo colgado se queda vivo para siempre, con su
# conexión a la base de datos abierta y sin liberar — cada ciclo (cada 3h)
# se filtraba una conexión más hasta agotar el pool de conexiones, momento
# en el que incluso el intento de REGISTRAR el fallo se quedaba esperando
# una conexión libre, bloqueando el resto del bucle (así es como Dia podía
# llegar a bloquear también a Lidl, aunque Eroski, que va después en la
# lista, siguiera actualizándose con normalidad en ciclos posteriores).
#
# La solución real es ejecutar cada scraper en su propio PROCESO (no hilo):
# un proceso sí se puede matar de verdad (SIGTERM/SIGKILL), liberando todos
# sus recursos del sistema operativo (sockets, resolución DNS en curso,
# etc.) de forma garantizada. Además, el proceso hijo NUNCA toca la base de
# datos: solo hace peticiones de red y devuelve los resultados por una
# cola; es el proceso principal quien guarda en BD, con su propia sesión
# de corta duración. Así, aunque un hijo se cuelgue y haya que matarlo, no
# puede dejar ninguna conexión a BD abierta.
PER_SCRAPER_TIMEOUT_SECONDS = 90

# "spawn" en vez del "fork" por defecto en Linux: fork duplica el proceso
# tal cual está en memoria, incluyendo locks internos que puedan estar
# tomados por otros hilos (el scheduler, el logging...) en el momento exacto
# de bifurcar, lo cual puede producir cuelgues del propio hijo por un
# deadlock on-fork. spawn arranca un intérprete de Python nuevo y limpio,
# más lento (~cientos de ms) pero sin ese riesgo — irrelevante aquí porque
# esto se ejecuta en background cada varias horas, no en cada petición.
_mp_context = mp.get_context("spawn")


def get_last_run() -> dt.datetime | None:
    return _last_run


def run_full_scrape() -> None:
    """Lanza todos los scrapers para todas las queries semilla y guarda en BD."""
    global _last_run
    for scraper_cls in ALL_SCRAPERS:
        try:
            _run_one_scraper_with_timeout(scraper_cls)
        except Exception:  # noqa: BLE001
            # Red de seguridad de último recurso: pase lo que pase con un
            # supermercado (incluso un fallo al intentar registrar su propio
            # fallo), el resto de la lista debe seguir intentándose.
            logger.exception(
                "Fallo irrecuperable procesando %s; se continúa con el resto",
                scraper_cls.code,
            )
        try:
            _record_run_attempt(scraper_cls)
        except Exception:
            logger.exception(
                "No se pudo ni siquiera dejar constancia de que se intentó %s",
                scraper_cls.code,
            )
    _last_run = dt.datetime.utcnow()
    logger.info("Scrape completo finalizado a las %s", _last_run.isoformat())


def _scrape_worker(scraper_code: str, queue: "mp.Queue") -> None:
    """
    Se ejecuta en un PROCESO aparte (ver PER_SCRAPER_TIMEOUT_SECONDS arriba).
    Solo hace peticiones de red; nunca abre una sesión de BD, para que un
    proceso al que haya que matar no pueda dejar ninguna conexión colgada.
    """
    scraper_cls = next((c for c in ALL_SCRAPERS if c.code == scraper_code), None)
    if scraper_cls is None:
        queue.put({"results": [], "errors": [f"código de scraper desconocido: {scraper_code}"]})
        return

    if settings.use_sample_data:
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


def _run_one_scraper_with_timeout(scraper_cls) -> None:
    queue = _mp_context.Queue()
    process = _mp_context.Process(
        target=_scrape_worker,
        args=(scraper_cls.code, queue),
        daemon=True,
        name=f"scraper-{scraper_cls.code}",
    )
    process.start()
    process.join(timeout=PER_SCRAPER_TIMEOUT_SECONDS)

    if process.is_alive():
        logger.error(
            "El scraper de %s no terminó en %ss; se mata el proceso y se "
            "continúa con el resto", scraper_cls.code, PER_SCRAPER_TIMEOUT_SECONDS,
        )
        process.terminate()
        process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
        _record_failure(
            scraper_cls,
            RuntimeError(
                f"tiempo de espera agotado tras {PER_SCRAPER_TIMEOUT_SECONDS}s "
                "sin terminar (probable cuelgue de red/DNS); el proceso se "
                "mató para liberar sus recursos y no bloquear el resto"
            ),
        )
        return

    if process.exitcode not in (0, None):
        _record_failure(
            scraper_cls,
            RuntimeError(f"el proceso de scraping terminó con código {process.exitcode}"),
        )
        return

    try:
        payload = queue.get_nowait()
    except Exception as exc:  # noqa: BLE001
        _record_failure(
            scraper_cls,
            RuntimeError(f"no se pudo leer el resultado del proceso de scraping: {exc!r}"),
        )
        return

    _save_scrape_payload(scraper_cls, payload)


def _save_scrape_payload(scraper_cls, payload: dict) -> None:
    """Guarda en BD lo que devolvió el proceso hijo, en una sesión corta propia."""
    db = SessionLocal()
    try:
        supermarket = _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)
        total_found = 0
        for _query, products in payload.get("results", []):
            total_found += len(products)
            for sp in products:
                _upsert_product(db, supermarket.id, sp)
            db.commit()

        errors = payload.get("errors") or []
        last_error = "; ".join(errors[-3:]) if errors else None
        _record_status(db, supermarket.id, total_found=total_found, error=last_error)
    except Exception:
        logger.exception(
            "Fallo guardando en BD los resultados de %s", scraper_cls.code
        )
        db.rollback()
    finally:
        db.close()


def _record_run_attempt(scraper_cls) -> None:
    """
    Se asegura de que exista una fila de Supermarket para este scraper
    aunque todo lo demás haya fallado, para que /api/v1/health siempre
    liste las 5 cadenas (aunque sea con estado vacío).
    """
    db = SessionLocal()
    try:
        _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)
    finally:
        db.close()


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
    inesperada que ni siquiera llegó a guardar resultados normalmente (un
    timeout agotado, un proceso que murió con un código de error, etc.).
    Abre su propia sesión de BD corta e independiente, y es resiliente a
    que esto mismo vuelva a fallar.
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
