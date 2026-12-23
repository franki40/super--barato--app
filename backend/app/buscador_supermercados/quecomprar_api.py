"""Adaptador de la API pública de folletos Qué Comprar.

Solo lee ofertas vigentes de folletos; no intenta acceder a precios online ni
simular disponibilidad en una sucursal concreta.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Any
import unicodedata
import re

import httpx

API_URL = "https://quecomprar.org/api/v1/offers"
SUPPORTED_CHAINS = {"Carrefour", "Dia", "Eroski", "Lidl", "Consum"}
TIMEOUT_SECONDS = 12



def _normalise_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _matches_query(query: str, raw: dict[str, Any]) -> bool:
    terms = re.findall(r"[a-z0-9]+", _normalise_text(query))
    searchable = _normalise_text(" ".join(
        str(raw.get(field) or "") for field in ("name", "category", "brand")
    ))
    return all(term in searchable for term in terms)


def fetch_flyer_offers(
    query: str,
    city: str = "Valencia",
    chains: tuple[str, ...] | None = None,
    session: Any = httpx,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Consulta ofertas de folleto vigentes y conserva fuente/atribución."""
    selected = tuple(chain for chain in (chains or tuple(SUPPORTED_CHAINS))
                     if chain in SUPPORTED_CHAINS)
    if not selected:
        return {"offers": [], "source": "Qué Comprar", "error": "No hay cadenas admitidas."}

    response = session.get(
        API_URL,
        params={
            "query": query,
            "city": city,
            "stores": ",".join(selected),
            "sort": "unit_price",
            "limit": 25,
        },
        timeout=TIMEOUT_SECONDS,
        headers={"Accept": "application/json", "User-Agent": "SuperBarato/1.0"},
    )
    response.raise_for_status()
    payload = response.json()
    today = (as_of or datetime.now(ZoneInfo("Europe/Madrid")).date()).isoformat()
    offers = []

    for raw in payload.get("offers", []):
        chain = raw.get("store")
        price = raw.get("price_eur")
        unit_price = raw.get("unit_price_eur")
        valid_from = raw.get("valid_from")
        valid_until = raw.get("valid_until")
        if chain not in selected or not raw.get("name") or not raw.get("url"):
            continue
        if query and not _matches_query(query, raw):
            continue
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        if not isinstance(unit_price, (int, float)) or unit_price <= 0:
            continue
        if valid_from and valid_from > today:
            continue
        if valid_until and valid_until < today:
            continue
        # No confundir la tienda más cercana con la sucursal solicitada:
        # la API solo garantiza que hay una tienda de la cadena en la zona.
        nearest = next(
            (store for store in payload.get("nearest_stores", [])
             if store.get("store") == chain),
            {},
        )
        offers.append({
            "supermarket_code": chain.lower(),
            "supermarket": chain,
            "external_id": f"quecomprar:{chain}:{raw.get('flyer_page')}:{raw.get('name')}",
            "name": raw["name"],
            "brand": raw.get("brand"),
            "category": raw.get("category"),
            "unit_size": raw.get("size"),
            "price": float(price),
            "price_per_unit": float(unit_price),
            "price_per_unit_unit": raw.get("unit_price_per"),
            "url": raw["url"],
            "image_url": raw.get("image_url"),
            "valid_from": valid_from,
            "valid_until": valid_until,
            "flyer_edition": raw.get("flyer_edition"),
            "distance_km": nearest.get("distance_km"),
            "nearest_store_latitude": nearest.get("latitude"),
            "nearest_store_longitude": nearest.get("longitude"),
            "nearest_store_name": nearest.get("name"),
            "nearest_store_address": nearest.get("address"),
            "nearby_store_verified": raw.get("availability") == "verified_nearby" and bool(nearest),
            "review_required": bool(raw.get("price_doubt") or raw.get("conditions")),
            "availability_note": "La tienda cercana está localizada; las existencias del producto no están verificadas.",
            "conditions": raw.get("conditions"),
            "requires_loyalty_card": raw.get("requires_loyalty_card", False),
            "price_doubt": raw.get("price_doubt"),
            "availability": raw.get("availability"),
            "nearest_store": nearest or None,
            "store_specific_stock_verified": False,
            "source": "Qué Comprar",
            "attribution_url": raw["url"],
            "official_flyer_url": raw.get("official_flyer_url"),
        })

    return {
        "offers": offers,
        "source": payload.get("source", "Qué Comprar"),
        "updated_at": payload.get("updated_at"),
        "attribution": payload.get("attribution"),
        "total": payload.get("total", len(offers)),
    }
