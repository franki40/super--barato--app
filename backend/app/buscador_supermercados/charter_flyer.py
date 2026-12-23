"""Adaptador experimental para folletos oficiales Charter de Valencia.

El PDF oficial regional no demuestra por sí solo el precio ni el stock de una
franquicia concreta. No consulta la red ni se conecta al comparador.
"""
from __future__ import annotations

from datetime import date
from typing import Any
from urllib.parse import urlparse


def adapt_charter_flyer_report(
    report: dict[str, Any],
    *,
    expected_store_id: str = "alfafar-gomez-ferrer-46910",
    as_of: date | None = None,
) -> dict[str, Any]:
    """Valida vigencia, procedencia Charter y vínculo con la tienda destino."""
    as_of = as_of or date.today()
    period = str(report.get("expected_validity", ""))
    try:
        start_raw, end_raw = period.split("/", 1)
        start, end = date.fromisoformat(start_raw), date.fromisoformat(end_raw)
    except (ValueError, TypeError):
        start = end = None

    period_valid = bool(start and end and start <= as_of <= end)
    flyer_url = str(report.get("flyer_url") or "")
    parsed = urlparse(flyer_url)
    official_source = (
        parsed.scheme == "https"
        and parsed.hostname == "www.consum.es"
        and "/folleto/" in parsed.path
        and str(report.get("flyer_code") or "").startswith("CHARTER.3.V.")
    )
    region_matches = report.get("region") == "V"
    store_id = str(report.get("store_id") or "")
    store_matches = store_id == expected_store_id
    store_binding_verified = report.get("store_flyer_link_verified") is True
    stock_verified = report.get("stock_verified") is True

    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for index, offer in enumerate(report.get("structured_offers", []), start=1):
        name = str(offer.get("product_name_candidate") or "").strip()
        price = _positive_number(offer.get("price_eur"))
        unit = offer.get("price_per_unit_unit")
        unit_price = _positive_number(offer.get("price_per_unit"))
        unit_size = offer.get("unit_size")
        reason = None
        if not period_valid:
            reason = "flyer_outside_validity_or_invalid_period"
        elif not official_source or not region_matches:
            reason = "not_an_official_valencia_charter_flyer"
        elif not name or not price:
            reason = "missing_product_name_or_price"
        elif unit not in {"kg", "L"} or not unit_size or not unit_price:
            reason = "missing_comparable_unit_price"
        elif offer.get("deferred_benefit") or offer.get("promotion_type") == "acumula":
            reason = "deferred_loyalty_benefit_is_not_immediate_discount"

        if reason:
            rejected.append({"product": name or "(sin nombre)", "reason": reason})
            continue

        factor = _positive_number(offer.get("immediate_price_factor")) or 1.0
        if factor > 1:
            rejected.append({"product": name, "reason": "invalid_immediate_price_factor"})
            continue
        candidates.append({
            "supermarket_code": "charter",
            "supermarket": "Charter",
            "store_id": store_id or None,
            "store_address": report.get("store_address"),
            "external_id": f"charter-{report.get('flyer_code')}-p{offer.get('page')}-o{index}",
            "name": name,
            "unit_size": unit_size,
            "price": round(price * factor, 4),
            "price_per_unit": round(unit_price * factor, 4),
            "price_per_unit_unit": unit,
            "url": flyer_url,
            "price_type": "official_regional_flyer_candidate",
            "valid_from": start.isoformat(),
            "valid_until": end.isoformat(),
            "store_binding_verified": store_binding_verified and store_matches,
            "stock_verified": stock_verified,
            "eligible_for_winner": store_binding_verified and store_matches and stock_verified,
            "verification_status": (
                "verified_for_store_and_stock"
                if store_binding_verified and store_matches and stock_verified
                else "regional_flyer_store_or_stock_unverified"
            ),
        })

    eligible = [item for item in candidates if item["eligible_for_winner"]]
    return {
        "supermarket_code": "charter",
        "store_id": store_id or None,
        "flyer_code": report.get("flyer_code"),
        "period_valid": period_valid,
        "official_valencia_charter_flyer": official_source and region_matches,
        "store_matches_target": store_matches,
        "store_binding_verified": store_binding_verified,
        "stock_verified": stock_verified,
        "candidates": candidates,
        "winner_eligible_candidates": eligible,
        "rejected": rejected,
        "production_ready": bool(eligible),
        "note": (
            "Adaptador experimental: el folleto regional oficial no prueba por sí "
            "solo precio ni disponibilidad en una franquicia concreta. No conectado "
            "al comparador ni a Android."
        ),
    }


def _positive_number(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
