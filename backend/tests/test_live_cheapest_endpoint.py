from fastapi import HTTPException

from app import main
from app.schemas import LiveCheapestResponse


def test_live_cheapest_returns_promotion_and_store_metadata(monkeypatch):
    expected = {
        "query": "arroz",
        "postal_code": "46002",
        "cheapest": {
            "supermarket_code": "eroski",
            "supermarket": "Eroski Marqués de Dos Aguas",
            "external_id": "offer-1",
            "name": "EROSKI Arroz bomba",
            "price": 3.375,
            "price_per_unit": 3.375,
            "price_per_unit_unit": "kg",
            "store_address": "Carrer del Marquès de Dos Aigües 3, 46002 Valencia, Spain",
            "source": "Qué Comprar",
            "attribution_url": "https://quecomprar.org/eroski/",
            "valid_from": "2026-12-17",
            "valid_until": "2026-12-31",
            "conditions": "2ª unidad -50% de descuento",
            "promotion_type": "segunda unidad -50%",
            "promotion_min_quantity": 2,
            "flyer_edition": "eroski/supermercados/city",
            "store_flyer_association_verified": True,
            "store_specific_stock_verified": False,
            "availability_note": "Oferta del folleto City; existencias no verificadas.",
        },
        "matches_found": 1,
        "supermarkets_checked": 1,
        "comparison_basis": "€/kg",
        "errors": [],
        "note": "Solo ganador",
    }
    monkeypatch.setattr(main, "search_supermarkets", lambda q, postal_code=None: expected)

    result = main.live_cheapest(q="arroz", postal_code="46002")
    validated = LiveCheapestResponse.model_validate(result)

    assert validated.cheapest is not None
    assert validated.cheapest.promotion_min_quantity == 2
    assert validated.cheapest.flyer_edition == "eroski/supermercados/city"
    assert validated.cheapest.store_specific_stock_verified is False


def test_live_cheapest_translates_validation_errors_to_http_400(monkeypatch):
    def fail(q, postal_code=None):
        raise ValueError("Código postal incorrecto")

    monkeypatch.setattr(main, "search_supermarkets", fail)
    try:
        main.live_cheapest(q="arroz", postal_code="abc")
    except HTTPException as exc:
        assert exc.status_code == 400
        assert exc.detail == "Código postal incorrecto"
    else:
        raise AssertionError("Se esperaba HTTP 400")
