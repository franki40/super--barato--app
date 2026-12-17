"""Scraper de dia.es — mismo patrón y mismas salvedades que carrefour.py."""
from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper, ScrapedProduct, diagnose_empty_result

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://www.dia.es/search"


class DiaScraper(BaseScraper):
    code = "dia"
    display_name = "Dia"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(_SEARCH_URL, params={"q": query})
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Fallo al consultar Dia para %r", query)
            raise RuntimeError(f"fallo de red/HTTP consultando Dia: {exc!r}") from exc

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[ScrapedProduct] = []

        # TODO: ajustar selector tras inspeccionar el HTML real de dia.es
        for card in soup.select(".product-card"):
            try:
                name_el = card.select_one(".product-card__title")
                price_el = card.select_one(".product-card__price")
                link_el = card.select_one("a[href]")
                img_el = card.select_one("img")
                if not (name_el and price_el):
                    continue

                price_text = price_el.get_text()
                match = re.search(r"(\d+[.,]\d+)", price_text)
                if not match:
                    continue
                price = float(match.group(1).replace(",", "."))

                results.append(
                    ScrapedProduct(
                        external_id=card.get("data-sku", name_el.get_text(strip=True)),
                        name=name_el.get_text(strip=True),
                        price=price,
                        url=_abs_url(link_el["href"]) if link_el else None,
                        image_url=img_el.get("src") if img_el else None,
                    )
                )
            except Exception:
                logger.exception("Tarjeta de producto de Dia con formato inesperado")
                continue

        if not results:
            raise RuntimeError(diagnose_empty_result(resp))
        return results


def _abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return f"https://www.dia.es{href}"
