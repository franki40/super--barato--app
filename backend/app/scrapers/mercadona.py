"""
Mercadona NO busca productos a través de su propio dominio: el buscador de
tienda.mercadona.es está delegado a un índice de Algolia, con credenciales
públicas (de solo lectura) embebidas en el bundle de su web. Esto se ha
verificado contra el proyecto de referencia jtayped/mercapy (MIT) en
diciembre de 2026; si Mercadona vuelve a cambiarlo, habrá que repetir esa
verificación.

Dos pasos:
1. Resolver un "warehouse" (código corto de almacén, ej. "mad3") a partir de
   un código postal, vía PUT a /api/postal-codes/actions/change-pc/.
2. Consultar el índice de Algolia de ese almacén: products_prod_<warehouse>_es.
"""
from __future__ import annotations

import logging

from app.scrapers.base import BaseScraper, ScrapedProduct

logger = logging.getLogger(__name__)

_API_URL = "https://tienda.mercadona.es"
_ALGOLIA_URL = "https://7uzjkl1dj0-dsn.algolia.net"
_ALGOLIA_APP_ID = "7UZJKL1DJ0"
_ALGOLIA_API_KEY = "9d8f2e39e90df472b4f2e559a116fe17"

# Código postal usado para resolver el almacén por defecto (Madrid centro).
# En una versión más avanzada, esto debería depender del código postal real
# del usuario que hace la búsqueda en la app.
_DEFAULT_POSTAL_CODE = "28001"

# Si la resolución por código postal falla, se usa este almacén conocido
# como última red de seguridad para que el scraper no se quede sin datos.
_FALLBACK_WAREHOUSE = "mad3"


class MercadonaScraper(BaseScraper):
    code = "mercadona"
    display_name = "Mercadona"

    def __init__(self, postal_code: str = _DEFAULT_POSTAL_CODE) -> None:
        super().__init__()
        self.warehouse = self._resolve_warehouse(postal_code)

    def _resolve_warehouse(self, postal_code: str) -> str:
        try:
            resp = self._client.put(
                f"{_API_URL}/api/postal-codes/actions/change-pc/",
                json={"new_postal_code": postal_code},
            )
            resp.raise_for_status()
            warehouse = resp.headers.get("X-Customer-Wh")
            if warehouse:
                return warehouse.strip().lower()
            logger.warning(
                "Mercadona no devolvió X-Customer-Wh para el CP %s, usando "
                "almacén de reserva %s", postal_code, _FALLBACK_WAREHOUSE,
            )
        except Exception:
            logger.exception(
                "Fallo resolviendo almacén de Mercadona para el CP %s, "
                "usando almacén de reserva %s", postal_code, _FALLBACK_WAREHOUSE,
            )
        return _FALLBACK_WAREHOUSE

    def search(self, query: str) -> list[ScrapedProduct]:
        index = f"products_prod_{self.warehouse}_es"
        url = f"{_ALGOLIA_URL}/1/indexes/{index}/query"

        try:
            resp = self._client.post(
                url,
                headers={
                    "x-algolia-application-id": _ALGOLIA_APP_ID,
                    "x-algolia-api-key": _ALGOLIA_API_KEY,
                },
                json={"params": f"query={query}&hitsPerPage=20"},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            logger.exception("Fallo al consultar Algolia de Mercadona para %r", query)
            return []

        results: list[ScrapedProduct] = []
        for p in data.get("hits", []):
            try:
                price_info = p.get("price_instructions", {}) or {}
                unit_price = price_info.get("unit_price") or price_info.get("bulk_price")
                if unit_price is None:
                    continue
                thumbnail = p.get("thumbnail")
                results.append(
                    ScrapedProduct(
                        external_id=str(p.get("id")),
                        name=p.get("display_name", ""),
                        brand=p.get("brand"),
                        price=float(unit_price),
                        unit_size=price_info.get("unit_name"),
                        price_per_unit=price_info.get("reference_price"),
                        url=f"https://tienda.mercadona.es/product/{p.get('id')}",
                        image_url=thumbnail if isinstance(thumbnail, str) else None,
                    )
                )
            except Exception:
                logger.exception("Producto de Mercadona con formato inesperado, se omite")
                continue
        return results
