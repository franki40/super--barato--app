from datetime import date

from app.buscador_supermercados import service
from app.buscador_supermercados.carrefour_alfafar import fetch_carrefour_alfafar_offers
from app.scrapers.base import ScrapedProduct


class DummyScraper:
    code = "dummy"
    display_name = "Dummy"

    def __init__(self):
        pass

    def search(self, query):
        return []

    def close(self):
        pass


def test_carrefour_alfafar_snapshot_contains_only_verified_yogurt_offers():
    offers = fetch_carrefour_alfafar_offers("yogur griego", as_of=date(2027, 1, 1))

    assert len(offers) == 2
    assert {offer["brand"] for offer in offers} == {"OIKOS", "DANONE"}
    danone = next(offer for offer in offers if offer["brand"] == "DANONE")
    assert danone["effective_price"] == 1.33
    assert danone["effective_price_per_unit"] == 3.0151
    assert danone["minimum_quantity"] == 3
    assert danone["promotion"] == "3x2"
    assert all(offer["store_specific_stock_verified"] is False for offer in offers)


def test_carrefour_snapshot_search_ignores_accents_in_query():
    offers = fetch_carrefour_alfafar_offers(
        "yogur griego proteina danone", as_of=date(2027, 1, 1)
    )

    assert len(offers) == 1
    assert offers[0]["brand"] == "DANONE"


def test_carrefour_alfafar_snapshot_expires_after_flyer_validity():
    assert fetch_carrefour_alfafar_offers(
        "yogur griego", as_of=date(2027, 1, 14)
    ) == []


def test_live_search_includes_carrefour_snapshot_in_unit_price_comparison(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (DummyScraper,))
    monkeypatch.setattr(
        service, "fetch_flyer_offers",
        lambda *args, **kwargs: {"offers": []},
    )

    result = service.search_supermarkets("yogur griego", postal_code="46910")

    assert result["matches_found"] == 2
    assert result["cheapest"]["supermarket_code"] == "carrefour"
    assert result["cheapest"]["name"] == "Yogur griego Proteína DANONE 110 g Pack 4 unidades"
    assert result["cheapest"]["price"] == 1.33
    assert result["cheapest"]["price_per_unit"] == 3.0151
    assert result["cheapest"]["promotion_min_quantity"] == 3
    assert result["cheapest"]["store_specific_stock_verified"] is False


class JamonScraper:
    code = "mercadona"
    display_name = "Mercadona"

    def search(self, query):
        return [
            ScrapedProduct(
                external_id="jamon-serrano-test",
                name="Jamón serrano reserva",
                price=4.99,
                unit_size="0.5 kg",
                price_per_unit=9.98,
            )
        ]

    def close(self):
        pass


def test_jamon_serrano_search_uses_price_per_kg(monkeypatch):
    monkeypatch.setattr(service, "SEARCHERS", (JamonScraper,))
    monkeypatch.setattr(
        service, "fetch_flyer_offers",
        lambda *args, **kwargs: {"offers": []},
    )
    monkeypatch.setattr(service, "fetch_carrefour_alfafar_offers", lambda *args, **kwargs: [])

    result = service.search_supermarkets("jamón serrano", postal_code="46910")

    assert result["comparison_basis"] == "€/kg"
    assert result["matches_found"] == 1
    assert result["cheapest"]["name"] == "Jamón serrano reserva"
    assert result["cheapest"]["price_per_unit"] == 9.98
