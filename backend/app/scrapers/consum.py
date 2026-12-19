"""
Scraper de Consum mediante su API JSON pública de catálogo (Aktios).

La respuesta contiene el catálogo dentro de "catalog", con paginación
mediante los parámetros page/limit y el indicador catalog.hasMore.
Los precios centAmount y centUnitAmount ya vienen expresados en euros.
"""
from __future__ import annotations

import logging
from typing import Any

from app.scrapers.base import BaseScraper, ScrapedProduct

logger = logging.getLogger(__name__)

_API_URL = "https://tienda.consum.es/api/rest/V1.0/catalog/searcher/products"
_PAGE_SIZE = 50
_MAX_PAGES = 10


class ConsumScraper(BaseScraper):
    code = "consum"
    display_name = "Consum"

    def search(self, query: str) -> list[ScrapedProduct]:
        results: list[ScrapedProduct] = []
        seen_ids: set[str] = set()

        for page in range(1, _MAX_PAGES + 1):
            try:
                resp = self._client.get(
                    _API_URL,
                    params={"q": query, "page": page, "limit": _PAGE_SIZE},
                    headers={
                        "Accept": "application/json",
                        "Accept-Language": "es-ES,es;q=0.9",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:
                logger.exception(
                    "Fallo al consultar la API de Consum para %r (página %d)",
                    query, page,
                )
                raise RuntimeError(
                    f"fallo de red/HTTP/JSON consultando Consum "
                    f"para {query!r}, página {page}: {exc!r}"
                ) from exc

            catalog = data.get("catalog") if isinstance(data, dict) else None
            if not isinstance(catalog, dict):
                raise RuntimeError(
                    f"respuesta inesperada de la API de Consum para {query!r}: "
                    "falta el objeto 'catalog'"
                )

            products = catalog.get("products", [])
            if not isinstance(products, list):
                raise RuntimeError(
                    f"respuesta inesperada de la API de Consum para {query!r}: "
                    "'catalog.products' no es una lista"
                )

            for product in products:
                try:
                    item = self._parse_product(product)
                    if item is None or item.external_id in seen_ids:
                        continue
                    seen_ids.add(item.external_id)
                    results.append(item)
                except (KeyError, TypeError, ValueError, IndexError):
                    logger.exception(
                        "Producto de Consum con formato inesperado; se omite"
                    )

            has_more = bool(catalog.get("hasMore", False))
            logger.info(
                "Consum: consulta %r, página %d, recibidos=%d, acumulados=%d, "
                "hasMore=%s",
                query, page, len(products), len(results), has_more,
            )
            if not has_more:
                break
        else:
            logger.warning(
                "Consum: se alcanzó el límite de %d páginas para %r; "
                "pueden quedar más resultados",
                _MAX_PAGES, query,
            )

        return results

    @staticmethod
    def _parse_product(product: dict[str, Any]) -> ScrapedProduct | None:
        if not isinstance(product, dict):
            return None

        product_data = product.get("productData") or {}
        price_data = product.get("priceData") or {}
        prices = price_data.get("prices") or []
        if not prices:
            return None

        value = (prices[0].get("value") or {})
        price = value.get("centAmount")
        if price is None:
            return None

        product_id = product.get("id") or product.get("code") or product.get("ean")
        name = product_data.get("name")
        if product_id is None or not name:
            return None

        brand_data = product_data.get("brand") or {}
        brand = brand_data.get("name")
        unit_price = value.get("centUnitAmount")
        image_url = product_data.get("imageURL")
        url = product_data.get("url")

        return ScrapedProduct(
            external_id=str(product_id),
            name=str(name).strip(),
            price=float(price),
            brand=str(brand).strip() if brand else None,
            unit_size=product_data.get("description") or product_data.get("format") or None,
            price_per_unit=float(unit_price) if unit_price is not None else None,
            url=url or None,
            image_url=image_url or None,
        )
