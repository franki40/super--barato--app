from app.scrapers.base import ScrapedProduct, BaseScraper
from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.carrefour import CarrefourScraper
from app.scrapers.dia import DiaScraper
from app.scrapers.lidl import LidlScraper
from app.scrapers.eroski import EroskiScraper
from app.scrapers.consum import ConsumScraper

ALL_SCRAPERS: list[type[BaseScraper]] = [
    MercadonaScraper,
    CarrefourScraper,
    DiaScraper,
    LidlScraper,
    EroskiScraper,
    ConsumScraper,
]

__all__ = ["ScrapedProduct", "BaseScraper", "ALL_SCRAPERS"]
