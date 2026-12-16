"""
Mercadona expone una API JSON pública que usa su propia web/app
(tienda.mercadona.es). Es el scraper más estable de los cinco porque no
depende de parsear HTML, pero la ruta exacta y los nombres de campo pueden
cambiar sin aviso: verifíquelos contra la web real antes de desplegar.
"""
from __future__ import annotations

import logging

from app.scrapers.base import BaseScraper, ScrapedProduct

logger = logging.getLogger(__name__)

# Mercadona requiere un "warehouse" (almacén/código postal) para dar precios,
# ya que varían ligeramente por zona. 1 = Comunidad Valenciana por defecto;
# cámbielo o hágalo configurable por código postal de usuario.
_SEARCH_URL = "https://tienda.mercadona.es/api/search/"


class MercadonaScraper(BaseScraper):
    code = "mercadona"
    display_name = "Mercadona"

    def __init__(self, warehouse: str = "1") -> None:
        super().__init__()
        self.warehouse = warehouse

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            resp = self._client.get(
                _SEARCH_URL,
                params={"query": query, "warehouse": self.warehouse},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            logger.exception("Fallo al consultar la API de Mercadona para %r", query)
            return []

        results: list[ScrapedProduct] = []
        for item in data.get("results", []):
            try:
                products = item.get("products", [item])
                for p in products:
                    price_info = p.get("price_instructions", {})
                    unit_price = price_info.get("unit_price")
                    results.append(
                        ScrapedProduct(
                            external_id=str(p.get("id")),
                            name=p.get("display_name", ""),
                            price=float(unit_price) if unit_price else float(
                                price_info.get("bulk_price", 0)
                            ),
                            unit_size=price_info.get("unit_name"),
                            price_per_unit=price_info.get("reference_price"),
                            url=f"https://tienda.mercadona.es/product/{p.get('id')}",
                            image_url=(p.get("photos") or [{}])[0].get("regular"),
                        )
                    )
            except Exception:
                logger.exception("Producto de Mercadona con formato inesperado, se omite")
                continue
        return results
