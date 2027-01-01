from datetime import date

from app.buscador_supermercados.carrefour_alfafar import (
    fetch_carrefour_alfafar_offers,
)


def test_alfafar_flyer_returns_only_supported_yogurt_offers():
    offers = fetch_carrefour_alfafar_offers("yogur griego", as_of=date(2027, 1, 1))
    assert {offer["name"] for offer in offers} == {
        "Yogur griego OIKOS 110 g Pack 4 unidades",
        "Yogur griego Proteína DANONE 110 g Pack 4 unidades",
    }


def test_danone_three_for_two_uses_effective_unit_price_and_minimum():
    offers = fetch_carrefour_alfafar_offers(
        "yogur griego proteína danone", as_of=date(2027, 1, 1)
    )
    assert len(offers) == 1
    offer = offers[0]
    assert offer["price"] == 1.99
    assert offer["effective_price"] == 1.33
    assert offer["effective_price_per_unit"] == 3.0151
    assert offer["minimum_quantity"] == 3
    assert offer["effective_price_requires_basket"] is True


def test_flyer_snapshot_expires_after_validity():
    assert fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 14)
    ) == []


def test_gps_requires_exact_alfafar_store():
    wrong_store = {
        "name": "Carrefour Xirivella",
        "address": "Plaza Europa, Xirivella, Valencia",
    }
    assert fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 1), store=wrong_store
    ) == []


def test_gps_accepts_alfafar_store_address():
    store = {
        "name": "Carrefour Alfafar",
        "address": "Avenida de la Albufera, s/n, Alfafar, Valencia",
    }
    offers = fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 1), store=store
    )
    assert len(offers) == 2
    assert all(offer["store_flyer_association_verified"] is True for offer in offers)
    assert all(offer["store_specific_stock_verified"] is False for offer in offers)
def test_gps_accepts_generic_carrefour_name_with_exact_alfafar_address():
    store = {
        "name": "Carrefour",
        "address": "Avenida de la Albufera, s/n, Alfafar, Valencia",
    }
    offers = fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 1), store=store
    )
    assert len(offers) == 2


def test_gps_rejects_carrefour_with_different_address():
    store = {
        "name": "Carrefour",
        "address": "Avenida del Puerto, Valencia",
    }
    assert fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 1), store=store
    ) == []
