from app.buscador_supermercados import service


class DummyScraper:
    code = "dummy"
    display_name = "Dummy"

    def __init__(self):
        pass

    def search(self, query):
        return []

    def close(self):
        pass


def _carrefour_offer(**overrides):
    offer = {
        "supermarket_code": "carrefour",
        "supermarket": "Carrefour",
        "external_id": "offer-1",
        "name": "LA MASÍA Aceite de oliva Clásico 0,4°",
        "brand": "LA MASÍA",
        "unit_size": "5 l",
        "price": 17.45,
        "price_per_unit": 3.49,
        "price_per_unit_unit": "l",
        "url": "https://quecomprar.org/oferta/offer-1",
        "image_url": None,
        "nearest_store_latitude": 39.418947,
        "nearest_store_longitude": -0.379131,
        "nearest_store_name": "Carrefour Alfafar",
        "nearest_store_address": "Avenida de la Albufera s/n, Alfafar",
        "nearby_store_verified": True,
        "review_required": False,
        "valid_until": "2026-12-28",
        "conditions": None,
        "requires_loyalty_card": False,
        "attribution_url": "https://quecomprar.org/oferta/offer-1",
    }
    offer.update(overrides)
    return offer


def test_carrefour_alfafar_explicit_store_identity_is_accepted():
    assert service._is_carrefour_alfafar(_carrefour_offer())


def test_other_carrefour_store_is_rejected_even_if_nearby():
    assert not service._is_carrefour_alfafar(_carrefour_offer(
        nearest_store_name="Carrefour Llocnou de la Corona",
        nearest_store_address="Avenida Albufera 72, Llocnou de la Corona",
    ))

def test_coordinates_alone_do_not_verify_store_identity():
    offer = _carrefour_offer()
    offer.pop("nearest_store_name")
    offer.pop("nearest_store_address")
    assert not service._is_carrefour_alfafar(offer)


def test_brand_prefix_is_removed_before_product_relevance_check():
    assert service._is_relevant_flyer("aceite de oliva", _carrefour_offer())
    assert not service._is_relevant_flyer(
        "aceite de oliva",
        _carrefour_offer(
            name="HELIOS Tomate frito con aceite de oliva virgen extra 560 g",
            brand="HELIOS",
        ),
    )


def test_carrefour_unit_is_verified_for_litres():
    assert service._unit_is_verified("carrefour", "5 l", "L")
    assert not service._unit_is_verified("carrefour", "500 g", "L")
    assert service._unit_is_verified("eroski", "5 l", "L")


def test_eroski_unit_is_verified_for_litres_and_kilos():
    assert service._unit_is_verified("eroski", "1 L", "L")
    assert service._unit_is_verified("eroski", "1 Kg", "kg")
    assert service._unit_is_verified("carrefour", "1 Kg", "kg")


def test_search_can_select_carrefour_alfafar_without_touching_other_scrapers(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {"offers": [_carrefour_offer()]},
    )

    result = service.search_supermarkets("aceite de oliva", postal_code="46910")

    assert result["cheapest"]["supermarket"] == "Carrefour Alfafar"
    assert result["cheapest"]["price_per_unit"] == 3.49
    assert result["cheapest"]["price_per_unit_unit"] == "L"
    assert result["cheapest"]["store_address"].startswith("Avenida de la Albufera")
    assert result["cheapest"]["store_specific_stock_verified"] is False
    assert result["cheapest"]["attribution_url"].startswith("https://quecomprar.org/")


def test_search_rejects_carrefour_offer_if_nearest_store_is_not_alfafar(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {
            "offers": [_carrefour_offer(
                nearest_store_latitude=39.472982,
                nearest_store_longitude=-0.411716,
                nearest_store_name="Carrefour Llocnou de la Corona",
                nearest_store_address="Avenida Albufera 72, Llocnou de la Corona",
            )]
        },
    )

    result = service.search_supermarkets("aceite de oliva", postal_code="46910")

    assert result["cheapest"] is None


def test_search_rejects_carrefour_offer_with_unresolved_promotion_conditions(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {
            "offers": [_carrefour_offer(review_required=True, conditions="3x2")]
        },
    )

    result = service.search_supermarkets("aceite de oliva", postal_code="46910")

    assert result["cheapest"] is None


def _eroski_city_offer(**overrides):
    offer = {
        "supermarket_code": "eroski",
        "supermarket": "Eroski",
        "external_id": "eroski-city-1",
        "name": "EROSKI Arroz bomba",
        "brand": None,
        "unit_size": "1 Kg",
        "price": 4.50,
        "price_per_unit": 4.50,
        "price_per_unit_unit": "kg",
        "url": "https://quecomprar.org/oferta/eroski-city-1",
        "image_url": None,
        "flyer_edition": "eroski/supermercados/city",
        "valid_from": "2026-12-17",
        "valid_until": "2026-12-31",
        "nearest_store_name": "Eroski Mislata",
        "nearest_store_address": "Avinguda de Blasco Ibáñez, Mislata",
        "review_required": False,
        "conditions": None,
        "requires_loyalty_card": False,
        "attribution_url": "https://quecomprar.org/oferta/eroski-city-1",
    }
    offer.update(overrides)
    return offer


def test_eroski_city_flyer_edition_matches_marques_dos_aguas_store_format():
    assert service._is_eroski_city_marques(_eroski_city_offer())


def test_eroski_non_city_flyer_is_not_associated_with_city_branch():
    assert not service._is_eroski_city_marques(
        _eroski_city_offer(flyer_edition="eroski/supermercados/center")
    )


def test_eroski_unit_is_verified_for_litres_and_kilos():
    assert service._unit_is_verified("eroski", "1 L", "L")
    assert service._unit_is_verified("eroski", "1 Kg", "kg")
    assert not service._unit_is_verified("eroski", "Pack 4 unidades", "kg")


def test_search_can_select_eroski_city_marques_dos_aguas_from_city_flyer(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {"offers": [_eroski_city_offer()]},
    )

    result = service.search_supermarkets("arroz", postal_code="46002")

    assert result["cheapest"]["supermarket"] == "Eroski Marqués de Dos Aguas"
    assert result["cheapest"]["price_per_unit"] == 4.50
    assert result["cheapest"]["store_flyer_association_verified"] is True
    assert result["cheapest"]["store_specific_stock_verified"] is False
    assert "existencias" in result["cheapest"]["availability_note"]


def test_search_rejects_eroski_center_flyer_for_city_branch(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {
            "offers": [_eroski_city_offer(flyer_edition="eroski/supermercados/center")]
        },
    )

    result = service.search_supermarkets("arroz", postal_code="46002")

    assert result["cheapest"] is None


def test_eroski_own_brand_prefix_is_removed_before_product_relevance_check():
    offer = _eroski_city_offer()
    assert service._is_relevant_flyer("arroz", offer)


def _eroski_marques_places_store(**overrides):
    store = {
        "name": "EROSKI/city MARQUES DOS AGUAS",
        "address": "Carrer del Marques de Dos Aigues 3, Valencia",
        "distance_km": 0.18,
    }
    store.update(overrides)
    return store


def test_gps_search_uses_eroski_city_flyer_only_for_exact_marques_branch(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    captured = {}

    def fake_fetch(query, **kwargs):
        captured.update(kwargs)
        return {"offers": [_eroski_city_offer()]}

    monkeypatch.setattr(service, "fetch_flyer_offers", fake_fetch)
    result = service.search_supermarkets(
        "arroz",
        latitude=39.47210,
        longitude=-0.37660,
        radius_km=5,
        nearby_stores={"eroski": _eroski_marques_places_store()},
    )

    winner = result["cheapest"]
    assert captured == {
        "chains": ("Eroski",),
        "latitude": 39.47210,
        "longitude": -0.37660,
        "radius_km": 5,
    }
    assert winner["supermarket_code"] == "eroski"
    assert winner["nearby_store_name"] == "EROSKI/city MARQUES DOS AGUAS"
    assert winner["store_address"].startswith("Carrer del Marques")
    assert winner["store_specific_stock_verified"] is False
    assert winner["flyer_edition"] == "eroski/supermercados/city"


def test_gps_search_rejects_other_eroski_branch_for_marques_city_flyer(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    called = False

    def fake_fetch(query, **kwargs):
        nonlocal called
        called = True
        return {"offers": [_eroski_city_offer()]}

    monkeypatch.setattr(service, "fetch_flyer_offers", fake_fetch)
    result = service.search_supermarkets(
        "arroz",
        latitude=39.49000,
        longitude=-0.40000,
        radius_km=5,
        nearby_stores={"eroski": {
            "name": "Eroski Mislata",
            "address": "Avinguda de Blasco Ibanez, Mislata",
            "distance_km": 1.2,
        }},
    )

    assert not called
    assert result["cheapest"] is None


def test_gps_search_rejects_non_city_eroski_flyer_for_marques_branch(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service,
        "fetch_flyer_offers",
        lambda *args, **kwargs: {
            "offers": [_eroski_city_offer(flyer_edition="eroski/supermercados/center")]
        },
    )
    result = service.search_supermarkets(
        "arroz",
        latitude=39.47210,
        longitude=-0.37660,
        radius_km=5,
        nearby_stores={"eroski": _eroski_marques_places_store()},
    )

    assert result["cheapest"] is None
