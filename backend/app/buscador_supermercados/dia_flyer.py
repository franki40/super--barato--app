"""Adaptador experimental para ofertas DIA extraídas de folletos públicos.

No consulta la red ni se conecta al comparador de producción. Las ofertas solo
pueden ser ganadoras cuando tienda y disponibilidad están verificadas.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def adapt_dia_flyer_report(
    report: dict[str, Any],
    *,
    expected_store_id: str = "1671",
    as_of: date | None = None,
) -> dict[str, Any]:
    """Convierte ofertas del informe OCR en candidatos conservadores.

    Solo admite promociones explícitas del folleto y unidades kg/L calculadas.
    El estado de tienda/stock se conserva como metadato; nunca se presume.
    """
    as_of = as_of or date.today()
    period = str(report.get("expected_validity", ""))
    try:
        start_raw, end_raw = period.split("/", 1)
        start, end = date.fromisoformat(start_raw), date.fromisoformat(end_raw)
    except (ValueError, TypeError):
        start = end = None

    period_valid = bool(start and end and start <= as_of <= end)
    store_id = str(report.get("store_id", ""))
    store_match = store_id == expected_store_id
    store_binding_verified = report.get("store_binding_verified") is True
    stock_verified = report.get("stock_verified") is True

    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for offer_index, offer in enumerate(report.get("structured_offers", []), start=1):
        name = str(offer.get("product_name_candidate") or "").strip()
        price_type = offer.get("price_type")
        unit = offer.get("price_per_unit_unit")
        unit_size = offer.get("unit_size")
        price = _positive_number(offer.get("price_eur"))
        unit_price = _positive_number(offer.get("price_per_unit"))

        reason = None
        if not period_valid:
            reason = "flyer_outside_validity_or_invalid_period"
        elif not store_match:
            reason = "store_id_does_not_match_target"
        elif price_type != "flyer_promotion":
            reason = "not_an_explicit_flyer_promotion"
        elif not name or not price:
            reason = "missing_product_name_or_price"
        elif offer.get("unit_size_is_approximate") is True:
            reason = "approximate_pack_size_not_comparable"
        elif unit not in {"kg", "L"} or not unit_size or not unit_price:
            reason = "missing_verified_comparable_unit"
        elif offer.get("review_required") is not True:
            reason = "missing_review_flag"

        if reason:
            rejected.append({"product": name or "(sin nombre)", "reason": reason})
            continue

        candidates.append({
            "supermarket_code": "dia",
            "supermarket": "DIA",
            "store_id": store_id,
            "store_address": report.get("store_address"),
            "external_id": f"dia-flyer-{report.get('flyer_id')}-p{offer.get('page')}-o{offer_index}",
            "name": name,
            "unit_size": unit_size,
            "price": price,
            "price_per_unit": unit_price,
            "price_per_unit_unit": unit,
            "url": offer.get("source_url") or report.get("flyer_page"),
            "price_type": price_type,
            "valid_from": start.isoformat(),
            "valid_until": end.isoformat(),
            "store_binding_verified": store_binding_verified,
            "stock_verified": stock_verified,
            "eligible_for_winner": store_binding_verified and stock_verified,
            "verification_status": (
                "verified_for_store_and_stock"
                if store_binding_verified and stock_verified
                else "experimental_store_or_stock_unverified"
            ),
        })

    return {
        "supermarket_code": "dia",
        "store_id": store_id,
        "flyer_id": report.get("flyer_id"),
        "period_valid": period_valid,
        "store_matches_target": store_match,
        "store_binding_verified": store_binding_verified,
        "stock_verified": stock_verified,
        "candidates": candidates,
        "winner_eligible_candidates": [
            item for item in candidates if item["eligible_for_winner"]
        ],
        "rejected": rejected,
        "production_ready": bool(candidates) and all(
            item["eligible_for_winner"] for item in candidates
        ),
        "note": (
            "Adaptador experimental: no conectado al comparador ni a Android. "
            "Una oferta no puede ganar hasta verificar tienda y disponibilidad."
        ),
    }


def _positive_number(value: Any) -> float | None:
    try:
        number = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
