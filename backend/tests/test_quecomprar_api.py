from datetime import date

from app.buscador_supermercados.quecomprar_api import fetch_flyer_offers


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {
            "source": "Qué Comprar",
            "updated_at": "2026-12-23T12:58:00+01:00",
            "offers": [
                {
                    "name": "Leche entera 1 l", "store": "Dia",
                    "price_eur": 0.95, "unit_price_eur": 0.95,
                    "unit_price_per": "l", "size": "1 l",
                    "valid_until": "2026-12-29",
                    "url": "https://quecomprar.org/oferta/123",
                    "availability": "verified_nearby",
                },
                {
                    "name": "Leche entera oferta futura", "store": "Dia",
                    "price_eur": 0.8, "unit_price_eur": 0.8,
                    "unit_price_per": "l", "size": "1 l",
                    "valid_from": "2026-12-24", "valid_until": "2026-12-29",
                    "url": "https://quecomprar.org/oferta/future",
                },
                {
                    "name": "Leche corporal", "store": "Carrefour",
                    "price_eur": 1.2, "unit_price_eur": 1.2,
                    "unit_price_per": "l", "size": "1 l",
                    "valid_until": "2026-12-29",
                    "url": "https://quecomprar.org/oferta/456",
                },
                {
                    "name": "Leche entera 1 l", "store": "Eroski",
                    "price_eur": 1.1, "unit_price_eur": 1.1,
                    "unit_price_per": "l", "size": "1 l",
                    "valid_until": "2026-12-20",
                    "url": "https://quecomprar.org/oferta/789",
                },
            ],
            "nearest_stores": [
                {"store": "Dia", "name": "DIA Valencia", "address": "Valencia"}
            ],
            "attribution": {"required": True, "url": "https://quecomprar.org/"},
        }


class FakeSession:
    def __init__(self):
        self.kwargs = None

    def get(self, url, **kwargs):
        self.kwargs = kwargs
        return FakeResponse()


def test_fetch_maps_current_flyer_offers_and_keeps_attribution():
    session = FakeSession()
    result = fetch_flyer_offers("leche entera", city="Valencia", session=session, as_of=date(2026, 12, 23))

    assert len(result["offers"]) == 1
    offer = result["offers"][0]
    assert offer["supermarket_code"] == "dia"
    assert offer["price_per_unit"] == 0.95
    assert offer["price_per_unit_unit"] == "l"
    assert offer["store_specific_stock_verified"] is False
    assert offer["nearby_store_verified"] is True
    assert offer["distance_km"] is None
    assert offer["review_required"] is False
    assert offer["availability_note"].startswith("La tienda cercana")
    assert offer["attribution_url"] == "https://quecomprar.org/oferta/123"
    assert result["attribution"]["required"] is True
    assert session.kwargs["params"]["city"] == "Valencia"


def test_rejects_unselected_chain_and_expired_flyer():
    result = fetch_flyer_offers(
        "leche entera", chains=("Dia",), session=FakeSession(), as_of=date(2026, 12, 23)
    )
    assert all(offer["supermarket"] == "Dia" for offer in result["offers"])


def test_simple_three_for_two_promotion_is_calculated_without_manual_review():
    class ConditionalResponse(FakeResponse):
        def json(self):
            payload = super().json()
            payload["offers"][0]["conditions"] = "3x2"
            return payload

    class ConditionalSession(FakeSession):
        def get(self, url, **kwargs):
            self.kwargs = kwargs
            return ConditionalResponse()

    result = fetch_flyer_offers(
        "leche entera", city="Valencia", session=ConditionalSession(),
        as_of=date(2026, 12, 23),
    )
    assert result["offers"][0]["review_required"] is False
    assert round(result["offers"][0]["price_per_unit"], 2) == 0.63


def _offer_with_conditions(conditions, price=4.99, unit_price=4.99, name="Leche entera 1 l", size="1 l", unit="l"):
    class Response(FakeResponse):
        def json(self):
            payload = super().json()
            offer = payload["offers"][0]
            offer.update({
                "name": name,
                "size": size,
                "price_eur": price,
                "unit_price_eur": unit_price,
                "unit_price_per": unit,
                "conditions": conditions,
            })
            return payload

    class Session(FakeSession):
        def get(self, url, **kwargs):
            self.kwargs = kwargs
            return Response()

    result = fetch_flyer_offers(
        "", session=Session(), as_of=date(2026, 12, 23)
    )
    return result["offers"][0]


def test_two_for_one_is_calculated_and_future_cheque_is_ignored():
    offer = _offer_with_conditions(
        "2x1 Comprando 2 unidades, Acumula En tu próximo ChequeAhorro",
        price=5.49, unit_price=5.49,
    )
    assert offer["price"] == 2.745
    assert offer["price_per_unit"] == 2.745
    assert offer["promotion_type"] == "2x1"
    assert offer["promotion_min_quantity"] == 2
    assert offer["review_required"] is False


def test_three_for_two_uses_two_thirds_of_regular_price():
    offer = _offer_with_conditions(
        "3x2, Comprando 3, la unidad sale a 3,33€",
        price=4.99, unit_price=4.99,
    )
    assert round(offer["price_per_unit"], 2) == 3.33
    assert offer["promotion_type"] == "3x2"
    assert offer["promotion_min_quantity"] == 3
    assert offer["review_required"] is False


def test_second_unit_seventy_percent_discount_uses_average_pair_price():
    offer = _offer_with_conditions(
        "2ª unidad -70% de descuento COMBINA",
        price=7.25, unit_price=7.25,
    )
    assert round(offer["price_per_unit"], 4) == 4.7125
    assert offer["promotion_type"] == "segunda unidad -70%"
    assert offer["promotion_min_quantity"] == 2
    assert offer["review_required"] is False


def test_inconsistent_announced_unit_price_requires_review():
    offer = _offer_with_conditions(
        "El litro sale a 3,75€", price=17.45, unit_price=3.49,
    )
    assert offer["price_per_unit"] == 3.49
    assert offer["review_required"] is True


def test_points_only_do_not_reduce_price_or_require_review():
    offer = _offer_with_conditions("4 PUNTOS EXTRA", price=1.29, unit_price=1.29)
    assert offer["price_per_unit"] == 1.29
    assert offer["promotion_factor"] == 1.0
    assert offer["review_required"] is False


def test_two_for_one_can_keep_matching_regular_unit_price_statement():
    offer = _offer_with_conditions(
        "2x1, Comprando 2, acumula 5,15€, El kg sale a 10,30€",
        price=5.15, unit_price=10.30,
    )
    assert offer["price_per_unit"] == 5.15
    assert offer["review_required"] is False


def test_multipack_unit_price_is_corrected_when_api_uses_single_piece_size():
    offer = _offer_with_conditions(
        None, price=1.99, unit_price=18.09,
        name="Danone Yogur griego Proteína 110 g Pack 4 unidades",
        size="110 g", unit="kg",
    )
    assert round(offer["price_per_unit"], 2) == 4.52
    assert offer["package_count"] == 4
    assert offer["review_required"] is False


def test_multipack_unit_price_is_not_double_corrected_when_api_already_uses_pack_size():
    offer = _offer_with_conditions(
        None, price=1.99, unit_price=4.52,
        name="Danone Yogur griego Proteína 110 g Pack 4 unidades",
        size="110 g", unit="kg",
    )
    assert offer["price_per_unit"] == 4.52
    assert offer["review_required"] is False


def test_multipack_with_no_parseable_size_requires_review():
    offer = _offer_with_conditions(
        None, price=1.99, unit_price=4.52,
        name="Yogur pack 4 unidades", size="Pack 4 unidades", unit="kg",
    )
    assert offer["review_required"] is True


def test_multipack_size_with_hyphenated_pack_notation_is_recognised():
    offer = _offer_with_conditions(
        None, price=1.79, unit_price=4.07,
        name="Danone Yogures estilo Griego",
        size="pack-4 x 110 g", unit="kg",
    )
    assert offer["package_count"] == 4
    assert round(offer["price_per_unit"], 2) == 4.07
    assert offer["review_required"] is False


def test_second_unit_discount_accepts_matching_compact_price_per_kilo():
    offer = _offer_with_conditions(
        "2ª unidad -70% de descuento COMBINA 2 uds: 7,40 €/Kg",
        price=3.99, unit_price=11.40,
        name="Philadelphia Quesos untar",
        size="350 g", unit="kg",
    )
    assert round(offer["price_per_unit"], 2) == 7.41
    assert offer["announced_unit_price"] == 7.40
    assert offer["promotion_type"] == "segunda unidad -70%"
    assert offer["promotion_min_quantity"] == 2
    assert offer["review_required"] is False


def test_gps_coordinates_replace_city_and_are_forwarded_to_provider():
    session = FakeSession()
    fetch_flyer_offers(
        "leche entera", session=session, as_of=date(2026, 12, 23),
        latitude=39.47, longitude=-0.38, radius_km=4.5,
    )
    params = session.kwargs["params"]
    assert params["latitude"] == 39.47
    assert params["longitude"] == -0.38
    assert params["radius_km"] == 4.5
    assert "city" not in params


def test_gps_requires_both_coordinates():
    import pytest
    with pytest.raises(ValueError, match="latitud y longitud"):
        fetch_flyer_offers("leche entera", session=FakeSession(), latitude=39.47)


def test_gps_rejects_radius_outside_supported_range():
    import pytest
    with pytest.raises(ValueError, match="radio"):
        fetch_flyer_offers(
            "leche entera", session=FakeSession(),
            latitude=39.47, longitude=-0.38, radius_km=50,
        )
