"""Scraper de Lidl España mediante su API JSON de búsqueda.

La web es una SPA y el HTML inicial no contiene las tarjetas de producto.
La API /q/api/search devuelve los resultados en items[].gridbox.data.
"""
from __future__ import annotations

import logging
from typing import Any

from app.scrapers.base import BaseScraper, ScrapedProduct

logger = logging.getLogger(__name__)

_SEARCH_URL = "https://www.lidl.es/q/api/search"
_ASSORTMENT = "ES"
_LOCALE = "es_ES"
_API_VERSION = "v2.0.0"
_PAGE_SIZE = 1000  # Lidl anuncia maxfetchsize=1000.
_MAX_PAGES = 10


class LidlScraper(BaseScraper):
    code = "lidl"
    display_name = "Lidl"

    def search(self, query: str) -> list[ScrapedProduct]:
        results: list[ScrapedProduct] = []
        seen_ids: set[str] = set()
        offset = 0
        total_found: int | None = None

        for page in range(1, _MAX_PAGES + 1):
            try:
                resp = self._client.get(
                    _SEARCH_URL,
                    params={
                        "q": query,
                        "assortment": _ASSORTMENT,
                        "locale": _LOCALE,
                        "version": _API_VERSION,
                        "offset": offset,
                        "fetchsize": _PAGE_SIZE,
                    },
                    headers={
                        # Lidl devuelve JSON con Accept */*; no forzar
                        # application/json, que no es el valor observado.
                        "Accept": "*/*",
                        "Accept-Language": "es-ES,es;q=0.9",
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                logger.exception(
                    "Fallo al consultar la API de Lidl para %r (offset %d)",
                    query,
                    offset,
                )
                raise RuntimeError(
                    f"fallo de red/HTTP/JSON consultando Lidl para "
                    f"{query!r}, offset {offset}: {exc!r}"
                ) from exc

            if not isinstance(payload, dict):
                raise RuntimeError(
                    f"respuesta inesperada de Lidl para {query!r}: "
                    "la raíz JSON no es un objeto"
                )

            items = payload.get("items", [])
            if not isinstance(items, list):
                raise RuntimeError(
                    f"respuesta inesperada de Lidl para {query!r}: "
                    "'items' no es una lista"
                )

            raw_total = payload.get("numFound")
            try:
                total_found = int(raw_total) if raw_total is not None else None
            except (TypeError, ValueError):
                total_found = None

            raw_fetchsize = payload.get("fetchsize")
            try:
                actual_page_size = int(raw_fetchsize) if raw_fetchsize is not None else _PAGE_SIZE
            except (TypeError, ValueError):
                actual_page_size = _PAGE_SIZE
            if actual_page_size <= 0:
                actual_page_size = _PAGE_SIZE

            page_products = 0
            for item in items:
                try:
                    product = self._parse_product(item)
                    if product is None or product.external_id in seen_ids:
                        continue
                    seen_ids.add(product.external_id)
                    results.append(product)
                    page_products += 1
                except (KeyError, TypeError, ValueError, IndexError):
                    logger.exception(
                        "Producto de Lidl con formato inesperado; se omite"
                    )

            logger.info(
                "Lidl: consulta %r, página %d, offset=%d, recibidos=%d, "
                "válidos=%d, acumulados=%d, numFound=%s, fetchsize=%d",
                query,
                page,
                offset,
                len(items),
                page_products,
                len(results),
                total_found,
                actual_page_size,
            )

            if not items:
                break

            next_offset = offset + len(items)
            if total_found is not None:
                if next_offset >= total_found:
                    break
            elif len(items) < actual_page_size:
                break

            offset = next_offset
        else:
            if total_found is not None and offset < total_found:
                logger.warning(
                    "Lidl: se alcanzó el límite de %d páginas para %r; "
                    "numFound=%d y pueden quedar resultados",
                    _MAX_PAGES,
                    query,
                    total_found,
                )

        return results

    @staticmethod
    def _parse_product(item: Any) -> ScrapedProduct | None:
        if not isinstance(item, dict):
            return None

        gridbox = item.get("gridbox") or {}
        data = gridbox.get("data") or {}
        if not isinstance(data, dict):
            return None

        keyfacts = data.get("keyfacts") or {}
        title = (
            data.get("title")
            or (keyfacts.get("title") if isinstance(keyfacts, dict) else None)
            or data.get("fullTitle")
        )
        product_id = (
            item.get("productId")
            or data.get("variantId")
            or data.get("productId")
            or data.get("erpNumber")
        )
        if not title or product_id is None:
            return None

        price_data = data.get("price") or {}
        price_value = price_data.get("price") if isinstance(price_data, dict) else None

        # Como alternativa, usar el precio de Península si la respuesta
        # no incluye el precio principal. No se inventa precio por unidad.
        if price_value is None:
            zones = data.get("zones") or {}
            peninsula = zones.get("PEN") or {}
            current_price = peninsula.get("currentPrice") or {}
            price_value = current_price.get("price")

        if price_value is None:
            return None
        price = float(price_value)
        if price <= 0:
            return None

        brand_data = data.get("brand") or {}
        brand = brand_data.get("name") if isinstance(brand_data, dict) else brand_data

        image_url = data.get("image")
        if not image_url:
            image_v1 = data.get("image_V1") or {}
            image_url = image_v1.get("image") if isinstance(image_v1, dict) else None
        if not image_url:
            image_list = data.get("imageList") or []
            if image_list:
                first_image = image_list[0]
                image_url = (
                    first_image.get("image")
                    if isinstance(first_image, dict)
                    else first_image
                )

        product_url = data.get("canonicalUrl") or data.get("canonicalPath")

        return ScrapedProduct(
            external_id=str(product_id),
            name=str(title).strip(),
            price=price,
            brand=str(brand).strip() if brand else None,
            url=_abs_url(product_url) if product_url else None,
            image_url=str(image_url) if image_url else None,
        )


def _abs_url(path: str) -> str:
    if path.startswith(("http://", "https://")):
        return path
    if path.startswith("/"):
        return f"https://www.lidl.es{path}"
    return f"https://www.lidl.es/{path}"
