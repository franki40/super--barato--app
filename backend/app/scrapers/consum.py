"""
Scraper de consum.es (tienda online). Mismo patrón que carrefour.py/eroski.py:
selectores "best effort" (no verificados contra el HTML real, ver TODO) más
diagnóstico honesto cuando no se encuentra ningún producto o la petición
falla, en vez de devolver una lista vacía en silencio.

No se encontró un endpoint JSON documentado de forma fiable y reutilizable
para Consum (el repo Pablixtico/supermercados, MIT, menciona que usan "una
API REST de tienda.consum.es" pero sin publicar la ruta exacta), así que se
empieza por el HTML de su página de búsqueda, igual que con Carrefour/Dia/
Lidl/Eroski. Si en producción esto falla con un error claro (403, timeout,
cambio de estructura), se decide entonces si merece la pena invertir más
(inspeccionar peticiones de red con un navegador real).
"""
from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from app.scrapers.base import BaseScraper, ScrapedProduct, diagnose_empty_result

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://tienda.consum.es/es/search"


class ConsumScraper(BaseScraper):
    code = "consum"
    display_name = "Consum"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(_SEARCH_URL, params={"q": query})
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Fallo al consultar Consum para %r", query)
            raise RuntimeError(f"fallo de red/HTTP consultando Consum: {exc!r}") from exc

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[ScrapedProduct] = []

        # TODO: ajustar selector tras inspeccionar el HTML real de consum.es
        for card in soup.select(".product-tile, .product-card, [data-product-id]"):
            try:
                name_el = card.select_one(".product-name, .product-tile__name, [data-product-name]")
                price_el = card.select_one(".price, .product-tile__price, [data-product-price]")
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
                logger.exception("Tarjeta de producto de Consum con formato inesperado")
                continue

        if not results:
            raise RuntimeError(diagnose_empty_result(resp))
        return results


def _abs_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return f"https://tienda.consum.es{href}"
