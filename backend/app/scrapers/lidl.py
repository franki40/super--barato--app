"""Scraper de lidl.es — mismo patrón y mismas salvedades que carrefour.py.

Lidl España renueva buena parte de su catálogo "de folleto" cada semana,
por lo que conviene un intervalo de scraping más corto para esta tienda
si se quiere reflejar bien sus ofertas puntuales.
"""
from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper, ScrapedProduct, diagnose_empty_result

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://www.lidl.es/q/search"


class LidlScraper(BaseScraper):
    code = "lidl"
    display_name = "Lidl"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(_SEARCH_URL, params={"query": query})
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Fallo al consultar Lidl para %r", query)
            raise RuntimeError(f"fallo de red/HTTP consultando Lidl: {exc!r}") from exc

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[ScrapedProduct] = []

        # TODO: ajustar selector tras inspeccionar el HTML real de lidl.es
        for card in soup.select("[data-grid-item]"):
            try:
                name_el = card.select_one("[data-test='product-title']")
                price_el = card.select_one("[data-test='product-price']")
                link_el = card.select_one("a[href]")
                img_el = card.select_one("img")
                if not (name_el and price_el):
                    continue

                match = re.search(r"(\d+[.,]\d+)", price_el.get_text())
                if not match:
                    continue
                price = float(match.group(1).replace(",", "."))

                results.append(
                    ScrapedProduct(
                        external_id=card.get("data-product-id", name_el.get_text(strip=True)),
                        name=name_el.get_text(strip=True),
                        price=price,
                        url=_abs_url(link_el["href"]) if link_el else None,
                        image_url=img_el.get("src") if img_el else None,
                    )
                )
            except Exception:
                logger.exception("Tarjeta de producto de Lidl con formato inesperado")
                continue

        if not results:
            raise RuntimeError(diagnose_empty_result(resp))
        return results


def _abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return f"https://www.lidl.es{href}"
