"""Precios de folleto Carrefour Alfafar con igualdad explícita tienda/online.

Snapshot recogido el 01/01/2027. Solo se incluyen tarjetas que muestran
"Mismo precio que en tienda" y cuyo importe coincide con el precio extraído.
No se afirma stock. El snapshot caduca al terminar la vigencia del folleto.
"""
from __future__ import annotations

import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Any

STORE_NAME = "Carrefour Alfafar"
STORE_ADDRESS = "Avenida de la Albufera, s/n, 46910 Alfafar, Valencia"
STORE_POSTAL_CODE = "46910"
VALID_FROM = date(2026, 12, 29)
VALID_UNTIL = date(2027, 1, 13)
CAPTURED_ON = date(2027, 1, 1)
STORE_PAGE_URL = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
FLYER_STORE_URL = "https://radarsuper.com/c/valencia/alfafar/carrefour-alfafar-valencia"
FLYER_URL = "https://radarsuper.com/folletos/carrefour/8151-3x2"

# Precios incluidos únicamente cuando la ficha del folleto indica literalmente
# "Mismo precio que en tienda" y ese importe coincide con el precio del folleto.
# Se excluyen productos sin tamaño legible o sin esa evidencia.
OFFERS: tuple[dict[str, Any], ...] = (
    {
        "name": "Yogur griego OIKOS 110 g Pack 4 unidades",
        "brand": "OIKOS",
        "unit_size": "0.44 kg",
        "price": 2.95,
        "price_per_unit": 6.7045,
        "unit": "kg",
        "page": 20,
        "promotion_factor": 1.0,
        "minimum_quantity": 1,
    },
    {
        "name": "Yogur griego Proteína DANONE 110 g Pack 4 unidades",
        "brand": "DANONE",
        "unit_size": "0.44 kg",
        "price": 1.99,
        "price_per_unit": 4.5227,
        "unit": "kg",
        "page": 24,
        "promotion_factor": 2 / 3,
        "minimum_quantity": 3,
        "promotion": "3x2",
    },
)


def _normalise_search_text(value: str) -> str:
    """Compara términos ignorando mayúsculas y tildes."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )


def fetch_carrefour_alfafar_offers(
    query: str,
    *,
    as_of: date | None = None,
    store: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Devuelve solo ofertas comparables del snapshot aún vigente.

    Para GPS exige que Places identifique la sucursal de Alfafar.
    Para CP, el llamador debe haber comprobado el CP 46910.
    """
    today = as_of or datetime.now(ZoneInfo("Europe/Madrid")).date()
    if not (VALID_FROM <= today <= VALID_UNTIL):
        return []
    if store is not None:
        name = str(store.get("name") or "").casefold()
        address = str(store.get("address") or "").casefold()
        # Places puede devolver el nombre genérico "Carrefour"; la dirección
        # exacta de Alfafar es suficiente para identificar la sucursal.
        if "carrefour" not in name:
            return []
        if "albufera" not in address or "alfafar" not in address:
            return []

    terms = [term for term in _normalise_search_text(query).split() if term]
    if not terms:
        return []
    results = []
    for offer in OFFERS:
        searchable = _normalise_search_text(
            f"{offer['name']} {offer.get('brand') or ''}"
        )
        if not all(term in searchable for term in terms):
            continue
        factor = float(offer["promotion_factor"])
        results.append({
            **offer,
            "supermarket_code": "carrefour",
            "supermarket": STORE_NAME,
            "store_address": STORE_ADDRESS,
            "store_flyer_association_verified": True,
            "store_specific_stock_verified": False,
            "availability_note": "Precio anunciado como igual al de tienda para Carrefour Alfafar; existencias no verificadas.",
            "valid_from": VALID_FROM.isoformat(),
            "valid_until": VALID_UNTIL.isoformat(),
            "effective_price": round(float(offer["price"]) * factor, 2),
            "effective_price_per_unit": round(float(offer["price_per_unit"]) * factor, 4),
            "effective_price_requires_basket": factor < 1,
            "source": "Carrefour flyer via RadarSuper store listing",
            "source_url": FLYER_STORE_URL,
            "flyer_url": FLYER_URL,
            "official_store_url": STORE_PAGE_URL,
            "price_evidence": "Mismo precio que en tienda; importe idéntico al precio impreso en la tarjeta del folleto.",
            "review_required": False,
        })
    return results
