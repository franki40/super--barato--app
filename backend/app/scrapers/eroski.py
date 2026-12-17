"""Scraper de eroski.es (tienda online) — mismo patrón y salvedades que carrefour.py."""
from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper, ScrapedProduct, diagnose_empty_result

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://supermercado.eroski.es/es/search/"


class EroskiScraper(BaseScraper):
    code = "eroski"
    display_name = "Eroski"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(_SEARCH_URL, params={"text": query})
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Fallo al consultar Eroski para %r", query)
            raise RuntimeError(f"fallo de red/HTTP consultando Eroski: {exc!r}") from exc

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[ScrapedProduct] = []

        # TODO: ajustar selector tras inspeccionar el HTML real de eroski.es
        for card in soup.select(".product-tile"):
            try:
                name_el = card.select_one(".product-tile__name")
                price_el = card.select_one(".product-tile__price")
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
                logger.exception("Tarjeta de producto de Eroski con formato inesperado")
                continue

        if not results:
            raise RuntimeError(diagnose_empty_result(resp))
        return results


def _abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return f"https://supermercado.eroski.es{href}"
