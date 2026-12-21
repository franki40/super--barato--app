"""Adaptador experimental de la API JSON pública de búsqueda de Lidl España.
Se mantiene fuera de app.scrapers para no modificar los scrapers existentes.

La respuesta de Lidl no trae un precio por kg/litro ya calculado (a
diferencia de Mercadona o Consum): solo `price.packaging.text`, un texto
libre como "1 l", "200 g" o "Aprox. 850 g". `_unit_price_from_packaging`
lo convierte a €/L o €/kg SOLO cuando el formato es inequívoco (una única
cantidad + unidad); se descarta cualquier multipack ("10x15 g") o
cantidad aproximada ("Aprox. ...") para no arriesgar una comparación de
precio incorrecta.
"""
from __future__ import annotations
import logging
import re
from typing import Any
from app.scrapers.base import BaseScraper, ScrapedProduct

logger = logging.getLogger(__name__)
_API_URL = "https://www.lidl.es/q/api/search"
_SINGLE_QUANTITY_RE = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*(l|ml|kg|g)\s*$", re.IGNORECASE
)


def _unit_price_from_packaging(price: float, packaging_text: str | None) -> float | None:
    """Convierte 'packaging.text' a €/L o €/kg; None si no es una cantidad única e inequívoca."""
    if not packaging_text:
        return None
    text = packaging_text.strip()
    if not text or "aprox" in text.lower() or "x" in text.lower():
        return None
    match = _SINGLE_QUANTITY_RE.match(text)
    if not match:
        return None
    try:
        quantity = float(match.group(1).replace(",", "."))
    except ValueError:
        return None
    if quantity <= 0:
        return None
    unit = match.group(2).lower()
    if unit == "l":
        return price / quantity
    if unit == "ml":
        return price / (quantity / 1000)
    if unit == "kg":
        return price / quantity
    if unit == "g":
        return price / (quantity / 1000)
    return None

class LidlApiSearch(BaseScraper):
    code = "lidl"
    display_name = "Lidl"

    def search(self, query: str) -> list[ScrapedProduct]:
        try:
            response = self._client.get(
                _API_URL,
                params={"q": query, "assortment": "ES", "locale": "es_ES", "version": "v2.0.0", "offset": 0, "fetchsize": 60},
                headers={"Accept": "*/*", "Accept-Language": "es-ES,es;q=0.9"},
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise RuntimeError(f"Lidl no respondió correctamente: {exc!r}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
            raise RuntimeError("Lidl devolvió una respuesta JSON inesperada")
        results: list[ScrapedProduct] = []
        seen: set[str] = set()
        for item in payload.get("items", []):
            product = self._parse_product(item)
            if product and product.external_id not in seen:
                seen.add(product.external_id)
                results.append(product)
        logger.info("Buscador en vivo Lidl: %d productos para %r", len(results), query)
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
        name = data.get("title") or (keyfacts.get("title") if isinstance(keyfacts, dict) else None) or data.get("fullTitle")
        product_id = item.get("productId") or data.get("variantId") or data.get("productId") or data.get("erpNumber")
        price_data = data.get("price") or {}
        price = price_data.get("price") if isinstance(price_data, dict) else None
        if price is None:
            zones = data.get("zones") or {}
            price = ((zones.get("PEN") or {}).get("currentPrice") or {}).get("price")
        if not name or product_id is None or price is None:
            return None
        try:
            amount = float(price)
        except (TypeError, ValueError):
            return None
        if amount <= 0:
            return None
        brand_data = data.get("brand") or {}
        brand = brand_data.get("name") if isinstance(brand_data, dict) else brand_data
        image = data.get("image")
        if not image:
            image_v1 = data.get("image_V1") or {}
            image = image_v1.get("image") if isinstance(image_v1, dict) else None
        path = data.get("canonicalUrl") or data.get("canonicalPath")
        url = path if isinstance(path, str) and path.startswith("http") else (f"https://www.lidl.es{path}" if path else None)
        packaging = price_data.get("packaging") or {}
        packaging_text = packaging.get("text") if isinstance(packaging, dict) else None
        return ScrapedProduct(external_id=str(product_id), name=str(name).strip(), price=amount,
            brand=str(brand).strip() if brand else None,
            unit_size=str(packaging_text).strip() if packaging_text else None,
            price_per_unit=_unit_price_from_packaging(amount, packaging_text),
            url=url, image_url=str(image) if image else None)
