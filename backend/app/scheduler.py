import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.scraper_runner import run_full_scrape

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone="Europe/Madrid")
    _scheduler.add_job(
        run_full_scrape,
        "interval",
        minutes=settings.scrape_interval_minutes,
        next_run_time=None,  # se lanza manualmente al arrancar, ver main.py
        id="full_scrape",
    )
    _scheduler.start()
    logger.info(
        "Scheduler iniciado: scraping completo cada %s minutos",
        settings.scrape_interval_minutes,
    )


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
