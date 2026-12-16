"""
Interfaz común que debe implementar el scraper de cada supermercado.

IMPORTANTE (léase antes de poner esto en producción):
- Cada web cambia su HTML/JSON con el tiempo: lo normal es que un selector
  se rompa en semanas o meses. Por eso cada scraper está aislado en su
  propio fichero y expone un método `search(query)` con una salida común
  (ScrapedProduct), para que un cambio en una web no afecte a las demás.
- Antes de desplegar, revise los términos de uso / robots.txt de cada
  supermercado. El scraping de precios públicos para comparación personal
  suele tolerarse, pero no todas las webs lo permiten explícitamente, y
  algunas lo prohíben en sus condiciones de uso. Esta responsabilidad legal
  es de quien opera el servicio, no se puede resolver solo con código.
- Para no ser bloqueado: respete un intervalo prudente entre peticiones
  (ver `scrape_interval_minutes` en config.py), identifíquese con un
  User-Agent honesto, y considere cachear agresivamente en vez de
  golpear la web en cada búsqueda del usuario (por eso aquí el scraping
  es un proceso periódico en background, no algo que ocurre en cada
  petición de la app).
"""
from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import settings


@dataclass
class ScrapedProduct:
    external_id: str
    name: str
    price: float
    brand: Optional[str] = None
    unit_size: Optional[str] = None
    price_per_unit: Optional[float] = None
    url: Optional[str] = None
    image_url: Optional[str] = None


class BaseScraper(abc.ABC):
    code: str = "base"
    display_name: str = "Base"

    def __init__(self) -> None:
        self._client = httpx.Client(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    @abc.abstractmethod
    def search(self, query: str) -> list[ScrapedProduct]:
        """Devuelve los productos encontrados para `query` en este supermercado."""
        raise NotImplementedError
