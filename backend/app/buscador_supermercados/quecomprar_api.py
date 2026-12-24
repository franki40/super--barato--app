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



def _parse_euro_amount(value: str) -> float | None:
    cleaned = value.strip().replace(".", "").replace(",", ".") if "," in value else value.strip()
    try:
        amount = float(cleaned)
    except (TypeError, ValueError):
        return None
    return amount if amount > 0 else None


def _promotion_factor(conditions: str | None) -> tuple[float, bool, str | None]:
    """Devuelve factor de precio inmediato; no descuenta puntos ni cheques futuros."""
    if not conditions:
        return 1.0, False, None
    text = _normalise_text(conditions)
    text = re.sub(
        r"\b(?:chequeahorro|cheque ahorro|\d+\s+puntos? extra|puntos? extra|acumula|proximo cheque|cashback|saldo futuro)\b.*?(?=,\s*(?:el\s*(?:kg|kilo|litro|l)|la unidad sale)\b|$)",
        " ", text,
    )
    rules: list[tuple[float, str]] = []
    if re.search(r"\b3\s*x\s*2\b|\b3\s*por\s*2\b", text):
        rules.append((2 / 3, "3x2"))
    if re.search(r"\b2\s*x\s*1\b|\b2\s*por\s*1\b", text):
        rules.append((1 / 2, "2x1"))
    second = re.search(r"(?:2\s*(?:ª|a|da)?\s*unidad|segunda unidad)\s*[-–:]?\s*(\d{1,2})\s*%", text)
    if second:
        discount = int(second.group(1))
        if discount > 100:
            return 1.0, True, None
        rules.append(((2 - discount / 100) / 2, f"segunda unidad -{discount}%"))
    if len(rules) > 1:
        return 1.0, True, None
    if rules:
        remainder = text
        for pattern in (
            r"\b3\s*x\s*2\b", r"\b3\s*por\s*2\b",
            r"\b2\s*x\s*1\b", r"\b2\s*por\s*1\b",
            r"(?:2\s*(?:ª|a|da)?\s*unidad|segunda unidad)\s*[-–:]?\s*\d{1,2}\s*%",
            r"comprando\s*\d+\s*(?:unidades?|packs?)?",
            r"la unidad sale a\s*[\d,.]+\s*€?",
            r"(?:el\s*)?(?:kg|kilo|litro|l)\s+(?:sale\s+a|sale\s+por|a)\s*[\d,.]+\s*€?",
            r"\d+\s*(?:uds?|unidades?)\s*[:=]?\s*[\d,.]+\s*€?\s*/\s*(?:kg|kilo|l|litro)\b",

            r"descuento", r"combina", r"unidades?", r"pack", r"\bde\b", r"\bdel\b",
        ):
            remainder = re.sub(pattern, " ", remainder)
        if re.sub(r"[\s,;.€-]", "", remainder):
            return 1.0, True, None
        return rules[0][0], False, rules[0][1]
    unit_statement = re.search(
        r"(?:el\s*)?(?:kg|kilo|litro|l)\s+(?:sale\s+a|sale\s+por|a)\s*([\d.,]+)\s*€?",
        text,
    )
    if unit_statement:
        return 1.0, False, f"precio unitario anunciado: {unit_statement.group(1)}"
    compact_statement = re.search(
        r"\d+\s*(?:uds?|unidades?)\s*[:=]?\s*([\d.,]+)\s*€?\s*/\s*(?:kg|kilo|l|litro)\b",
        text,
    )
    if compact_statement:
        return 1.0, False, f"precio unitario anunciado: {compact_statement.group(1)}"
    if re.sub(r"[\s,;.€-]", "", text):
        return 1.0, True, None
    return 1.0, False, None


def _announced_unit_price(conditions: str | None) -> float | None:
    if not conditions:
        return None
    text = _normalise_text(conditions)
    match = re.search(
        r"(?:el\s*)?(?:kg|kilo|litro|l)\s+(?:sale\s+a|sale\s+por|a)\s*([\d.,]+)\s*€?",
        text,
    )
    if match:
        return _parse_euro_amount(match.group(1))
    compact_statement = re.search(
        r"\d+\s*(?:uds?|unidades?)\s*[:=]?\s*([\d.,]+)\s*€?\s*/\s*(?:kg|kilo|l|litro)\b",
        text,
    )
    return _parse_euro_amount(compact_statement.group(1)) if compact_statement else None



def _correct_multipack_unit_price(
    name: str, size: str | None, price: float, unit_price: float, unit: str | None,
) -> tuple[float, int | None, bool]:
    """Corrige el €/kg o €/L si el proveedor divide por una sola pieza del pack."""
    name_text = _normalise_text(name)
    size_text = _normalise_text(size or "")
    name_pack = re.search(r"\bpack\s*(\d+)\s*unidades?\b", name_text)
    size_pack = re.search(
        r"\bpack[-\s]*(\d+)\s*x\s*([\d.,]+)\s*(kg|g|l|ml)\b",
        size_text,
    )
    count = int(name_pack.group(1)) if name_pack else None
    if size_pack:
        size_count = int(size_pack.group(1))
        if count is not None and count != size_count:
            return unit_price, count, True
        count = size_count
        amount_text, amount_unit = size_pack.group(2), size_pack.group(3)
    else:
        amount_match = re.search(r"([\d.,]+)\s*(kg|g|l|ml)\b", size_text)
        if not amount_match:
            return unit_price, count, bool(count and unit in {"kg", "l"})
        amount_text, amount_unit = amount_match.group(1), amount_match.group(2)
    if not count or count <= 1:
        return unit_price, count, False
    amount = _parse_euro_amount(amount_text)
    if amount is None:
        return unit_price, count, True
    if unit == "kg" and amount_unit in {"g", "kg"}:
        single_size = amount / 1000 if amount_unit == "g" else amount
    elif unit == "l" and amount_unit in {"ml", "l"}:
        single_size = amount / 1000 if amount_unit == "ml" else amount
    else:
        return unit_price, count, True
    single_based = price / single_size
    pack_based = price / (single_size * count)
    tolerance_single = max(0.03, single_based * 0.02)
    tolerance_pack = max(0.03, pack_based * 0.02)
    if abs(unit_price - single_based) <= tolerance_single:
        return pack_based, count, False
    if abs(unit_price - pack_based) <= tolerance_pack:
        return unit_price, count, False
    return unit_price, count, True


def fetch_flyer_offers(
    query: str,
    city: str = "Valencia",
    chains: tuple[str, ...] | None = None,
    session: Any = httpx,
    as_of: date | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_km: float = 10.0,
) -> dict[str, Any]:
    """Consulta ofertas de folleto vigentes y conserva fuente/atribución."""
    selected = tuple(chain for chain in (chains or tuple(SUPPORTED_CHAINS))
                     if chain in SUPPORTED_CHAINS)
    if not selected:
        return {"offers": [], "source": "Qué Comprar", "error": "No hay cadenas admitidas."}

    if (latitude is None) != (longitude is None):
        raise ValueError("Hay que indicar latitud y longitud conjuntamente.")
    if latitude is not None and not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Las coordenadas GPS no son válidas.")
    if not 1 <= radius_km <= 30:
        raise ValueError("El radio de búsqueda debe estar entre 1 y 30 km.")

    params = {
        "query": query,
        "stores": ",".join(selected),
        "sort": "unit_price",
        "limit": 25,
    }
    if latitude is not None and longitude is not None:
        params.update({
            "latitude": latitude,
            "longitude": longitude,
            "radius_km": radius_km,
        })
    else:
        params["city"] = city

    response = session.get(
        API_URL,
        params=params,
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
        corrected_unit_price, package_count, pack_review = _correct_multipack_unit_price(
            str(raw.get("name") or ""), raw.get("size"), float(price),
            float(unit_price), str(raw.get("unit_price_per") or "").casefold(),
        )
        factor, promotion_review, promotion_type = _promotion_factor(raw.get("conditions"))
        effective_unit_price = corrected_unit_price * factor
        effective_price = float(price) * factor
        announced_unit_price = _announced_unit_price(raw.get("conditions"))
        promotion_min_quantity = (
            3 if promotion_type == "3x2"
            else 2 if promotion_type == "2x1" or (promotion_type or "").startswith("segunda unidad")
            else 1
        )
        if announced_unit_price is not None and not any(
            abs(announced_unit_price - reference) <= max(0.03, reference * 0.02)
            for reference in (effective_unit_price, corrected_unit_price)
        ):
            promotion_review = True
        offers.append({
            "supermarket_code": chain.lower(),
            "supermarket": chain,
            "external_id": f"quecomprar:{chain}:{raw.get('flyer_page')}:{raw.get('name')}",
            "name": raw["name"],
            "brand": raw.get("brand"),
            "category": raw.get("category"),
            "unit_size": raw.get("size"),
            "price": effective_price,
            "price_per_unit": effective_unit_price,
            "regular_price": float(price),
            "regular_price_per_unit": corrected_unit_price,
            "package_count": package_count,
            "promotion_factor": factor,
            "promotion_type": promotion_type,
            "promotion_min_quantity": promotion_min_quantity,
            "announced_unit_price": announced_unit_price,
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
            "review_required": bool(raw.get("price_doubt") or promotion_review or pack_review or raw.get("requires_loyalty_card")),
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
        "nearest_stores": payload.get("nearest_stores", []),
        "total": payload.get("total", len(offers)),
    }
