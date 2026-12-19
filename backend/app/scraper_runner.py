"""
Orquesta la ejecución de todos los scrapers y guarda los resultados en BD.
Se ejecuta periódicamente en background (ver scheduler.py), NO en cada
petición de búsqueda del usuario: así la app responde al instante con los
últimos precios conocidos, en vez de esperar a que se scrapee en vivo.
"""
from __future__ import annotations

import datetime as dt
import logging
import queue
import threading
import traceback

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.matching import normalize_product_name
from app.models import Product, ScraperStatus, Supermarket
from app.scrape_worker import scrape_worker
from app.scrapers import ALL_SCRAPERS

logger = logging.getLogger(__name__)

_last_run: dt.datetime | None = None

# Impide que el arranque, el programador y el endpoint administrativo ejecuten
# dos ciclos completos a la vez dentro de este proceso.
_scrape_lock = threading.Lock()
_scrape_state = {
    "in_progress": False,
    "started_at": None,
    "current_supermarket": None,
}

# Tiempo máximo que se deja a UN supermercado antes de abandonarlo y seguir
# con el resto. Historia de por qué esto existe y cómo ha ido cambiando
# (17-19/12/2026):
#
# 1) Dia (y a veces Lidl) pueden colgar una petición de red indefinidamente
#    (muy probablemente resolución DNS que no respeta ningún timeout
#    configurado en httpx).
# 2) Un primer intento con threading.Thread + join(timeout) no bastó porque
#    cada hilo abría su PROPIA sesión de BD; un hilo colgado para siempre
#    dejaba esa conexión abierta sin liberar, y cada ciclo (cada 3h) se
#    filtraba una conexión más hasta agotar el pool, momento en el que
#    hasta el código que intentaba REGISTRAR el fallo se quedaba esperando
#    una conexión libre, bloqueando el resto del bucle.
# 3) Se cambió a multiprocessing (un proceso por supermercado, que sí se
#    puede matar de verdad). Esto resolvió la fuga de conexiones, pero
#    reveló un problema nuevo: en el plan gratuito de Render (CPU/RAM muy
#    limitadas), arrancar un intérprete de Python nuevo por cada
#    supermercado es tan lento que incluso Mercadona (que siempre había
#    funcionado al instante) empezó a agotar el timeout de 90s.
# 4) Solución actual: volver a un hilo por supermercado (mucho más barato
#    que un proceso — no hay que arrancar un intérprete nuevo), pero sin
#    repetir el error de 2017-12-18: el hilo (ver app/scrape_worker.py)
#    JAMÁS abre una sesión de BD ni importa nada de la base de datos; solo
#    hace peticiones de red y deja el resultado en una queue.Queue. Si no
#    termina a tiempo, se abandona (Python no puede matar un hilo de
#    verdad) pero, al no haber tocado nunca la BD, no puede dejar ninguna
#    conexión colgada — como mucho, un hilo "zombi" consumiendo algo de
#    memoria hasta que el contenedor se reinicie en el próximo despliegue.
PER_SCRAPER_TIMEOUT_SECONDS = 90


def get_last_run() -> dt.datetime | None:
    return _last_run


def get_scrape_state() -> dict:
    """Devuelve una copia del estado del ciclo actual para el endpoint /health."""
    return dict(_scrape_state)


def run_full_scrape() -> None:
    """Lanza todos los scrapers para todas las queries semilla y guarda en BD."""
    global _last_run

    # Si otro ciclo ya está trabajando, no iniciar un segundo en paralelo.
    if not _scrape_lock.acquire(blocking=False):
        logger.warning("Se omite el ciclo de scraping: ya hay otro en ejecución")
        return

    _scrape_state["in_progress"] = True
    _scrape_state["started_at"] = dt.datetime.utcnow()
    _scrape_state["current_supermarket"] = None
    try:
        for scraper_cls in ALL_SCRAPERS:
            _scrape_state["current_supermarket"] = scraper_cls.display_name
            logger.info("SCRAPE [%s]: iniciando supermercado", scraper_cls.code)
            started = dt.datetime.utcnow()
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
            elapsed = (dt.datetime.utcnow() - started).total_seconds()
            logger.info("SCRAPE [%s]: etapa terminada en %.1fs", scraper_cls.code, elapsed)
            try:
                _record_run_attempt(scraper_cls)
            except Exception:
                logger.exception(
                    "No se pudo ni siquiera dejar constancia de que se intentó %s",
                    scraper_cls.code,
                )
        _last_run = dt.datetime.utcnow()
        logger.info("Scrape completo finalizado a las %s", _last_run.isoformat())
    finally:
        _scrape_state["current_supermarket"] = None
        _scrape_state["in_progress"] = False
        _scrape_lock.release()


def _run_one_scraper_with_timeout(scraper_cls) -> None:
    result_queue: "queue.Queue[dict]" = queue.Queue(maxsize=1)
    thread = threading.Thread(
        target=scrape_worker,
        args=(scraper_cls.code, result_queue),
        daemon=True,
        name=f"scraper-{scraper_cls.code}",
    )
    try:
        thread.start()
    except Exception as exc:  # noqa: BLE001
        _record_failure(
            scraper_cls,
            RuntimeError(f"no se pudo arrancar el hilo de scraping: {exc!r}"),
        )
        return

    thread.join(timeout=PER_SCRAPER_TIMEOUT_SECONDS)

    if thread.is_alive():
        logger.error(
            "El scraper de %s no terminó en %ss; se abandona el hilo (sigue "
            "vivo en segundo plano, pero nunca toca la BD) y se continúa "
            "con el resto", scraper_cls.code, PER_SCRAPER_TIMEOUT_SECONDS,
        )
        _record_failure(
            scraper_cls,
            RuntimeError(
                f"tiempo de espera agotado tras {PER_SCRAPER_TIMEOUT_SECONDS}s "
                "sin terminar (probable cuelgue de red/DNS); se abandona el "
                "hilo y se sigue con el resto"
            ),
        )
        return

    try:
        payload = result_queue.get_nowait()
    except Exception as exc:  # noqa: BLE001
        _record_failure(
            scraper_cls,
            RuntimeError(f"no se pudo leer el resultado del hilo de scraping: {exc!r}"),
        )
        return

    _save_scrape_payload(scraper_cls, payload)


def _save_scrape_payload(scraper_cls, payload: dict) -> None:
    """
    Guarda en BD lo que devolvió el hilo de scraping, en una sesión corta
    propia. Cada producto se guarda y confirma UNO A UNO (no todo el lote
    en una sola transacción): así, si un producto concreto choca con algo
    que la base de datos rechaza (p.ej. un DataError de PostgreSQL por un
    valor demasiado largo para una columna), solo se pierde ESE producto,
    no los otros varios cientos ya guardados correctamente en la misma
    ejecución. Se vio un caso real con Consum el 19/12/2026: un fallo a
    mitad de guardar deshacía los 623 productos de golpe y, además, nunca
    llegaba a actualizar /api/v1/health, dejando esa cadena con pinta de
    "congelada" aunque el scraper en sí funcionara perfectamente.
    """
    db = SessionLocal()
    try:
        supermarket = _get_or_create_supermarket(db, scraper_cls.code, scraper_cls.display_name)
        total_saved = 0
        save_errors: list[str] = []
        for _query, products in payload.get("results", []):
            for sp in products:
                try:
                    _upsert_product(db, supermarket.id, sp)
                    db.commit()
                    total_saved += 1
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    logger.exception(
                        "No se pudo guardar un producto de %s (%r); se omite y "
                        "se sigue con el resto", scraper_cls.code, getattr(sp, "name", sp),
                    )
                    save_errors.append(f"producto {getattr(sp, 'external_id', '?')!r}: {exc!r}")

        scrape_errors = payload.get("errors") or []
        all_errors = scrape_errors + save_errors
        last_error = "; ".join(all_errors[-3:]) if all_errors else None
        _record_status(db, supermarket.id, total_found=total_saved, error=last_error)
    except Exception:
        logger.exception(
            "Fallo guardando en BD los resultados de %s", scraper_cls.code
        )
        db.rollback()
        # Aunque haya fallado algo inesperado por encima del guardado
        # producto a producto, se deja constancia igualmente: así
        # /api/v1/health nunca se queda con una fecha congelada en silencio.
        _record_failure(scraper_cls, RuntimeError("fallo guardando en BD los resultados"))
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
    # La columna scraper_status.last_error admite como máximo 500 caracteres.
    # Los detalles completos permanecen en los Logs de Render.
    status.last_error = error[:500] if error else None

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


# Debe coincidir con los límites reales de app/models.py. Se repiten aquí
# a propósito como red de seguridad adicional: aunque una columna tenga
# el ancho correcto, truncar antes de guardar evita que un supermercado
# futuro con un campo inesperadamente largo (como pasó con el "description"
# de Consum) vuelva a tirar un guardado por un DataError de PostgreSQL.
_MAX_LEN = {
    "name": 300,
    "normalized_name": 300,
    "brand": 150,
    "unit_size": 255,
    "url": 500,
    "image_url": 500,
    "external_id": 150,
}


def _truncate(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    limit = _MAX_LEN[field]
    return value[:limit] if len(value) > limit else value


def _upsert_product(db: Session, supermarket_id: int, sp) -> None:
    normalized = _truncate(normalize_product_name(sp.name), "normalized_name")
    name = _truncate(sp.name, "name")
    brand = _truncate(sp.brand, "brand")
    unit_size = _truncate(sp.unit_size, "unit_size")
    url = _truncate(sp.url, "url")
    image_url = _truncate(sp.image_url, "image_url")
    external_id = _truncate(sp.external_id, "external_id")

    existing = (
        db.query(Product)
        .filter_by(supermarket_id=supermarket_id, external_id=external_id)
        .first()
    )
    if existing:
        existing.name = name
        existing.normalized_name = normalized
        existing.brand = brand
        existing.unit_size = unit_size
        existing.price = sp.price
        existing.price_per_unit = sp.price_per_unit
        existing.url = url
        existing.image_url = image_url
        existing.last_updated = dt.datetime.utcnow()
    else:
        db.add(
            Product(
                supermarket_id=supermarket_id,
                external_id=external_id,
                name=name,
                normalized_name=normalized,
                brand=brand,
                unit_size=unit_size,
                price=sp.price,
                price_per_unit=sp.price_per_unit,
                url=url,
                image_url=image_url,
            )
        )
