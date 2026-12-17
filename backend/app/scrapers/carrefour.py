"""
Carrefour no ofrece una API pública estable y documentada, así que este
scraper parsea el HTML de resultados de búsqueda de carrefour.es.

ATENCIÓN: los selectores CSS de abajo son un punto de partida razonable
según la estructura habitual de su web, pero DEBEN verificarse/ajustarse
contra la web real antes de usarse en producción (abra la página de
búsqueda, inspeccione el HTML y corrija los selectores si hace falta).
Este patrón (buscar, parsear tarjetas de producto) se repite en
dia.py, lidl.py y eroski.py.
"""
from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper, ScrapedProduct, diagnose_empty_result

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://www.carrefour.es/search"


class CarrefourScraper(BaseScraper):
    code = "carrefour"
    display_name = "Carrefour"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(_SEARCH_URL, params={"q": query})
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Fallo al consultar Carrefour para %r", query)
            raise RuntimeError(f"fallo de red/HTTP consultando Carrefour: {exc!r}") from exc

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[ScrapedProduct] = []

        # TODO: ajustar selector tras inspeccionar el HTML real de carrefour.es
        for card in soup.select("[data-testid='product-card']"):
            try:
                name_el = card.select_one("[data-testid='product-card-title']")
                price_el = card.select_one("[data-testid='product-price']")
                link_el = card.select_one("a[href]")
                img_el = card.select_one("img")
                if not (name_el and price_el):
                    continue

                price = _parse_price(price_el.get_text())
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
                logger.exception("Tarjeta de producto de Carrefour con formato inesperado")
                continue

        if not results:
            raise RuntimeError(diagnose_empty_result(resp))
        return results


def _parse_price(text: str) -> float:
    match = re.search(r"(\d+[.,]\d+)", text.replace("\xa0", " "))
    if not match:
        return 0.0
    return float(match.group(1).replace(",", "."))


def _abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return f"https://www.carrefour.es{href}"
