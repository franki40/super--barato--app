from app import places


def test_chain_matching_normalizes_accents_and_uses_brand_or_operator():
    assert places._chain_for({"name": "Lidl"}) == "lidl"
    assert places._chain_for({"brand": "Carrefour Market"}) == "carrefour"
    assert places._chain_for({"operator": "Eroski"}) == "eroski"
    assert places._chain_for({"name": "Supermercado Consum"}) == "consum"
    assert places._chain_for({"name": "DIA"}) == "dia"
    assert places._chain_for({"name": "Supermercado de barrio"}) is None


def test_find_chains_uses_openstreetmap_nodes_and_way_centers(monkeypatch):
    elements = [
        {"type": "node", "lat": 39.47, "lon": -0.38,
         "tags": {"shop": "supermarket", "name": "Mercadona", "addr:street": "Calle X",
                  "addr:housenumber": "4", "addr:postcode": "46001", "addr:city": "Valencia"}},
        {"type": "way", "center": {"lat": 39.48, "lon": -0.37},
         "tags": {"shop": "supermarket", "brand": "Lidl", "name": "Lidl"}},
    ]
    monkeypatch.setattr(places, "_nearby_elements", lambda *args: elements)
    found = places.find_chains_in_radius(
        ["mercadona", "lidl", "carrefour"], 39.47, -0.38, 5
    )
    assert set(found) == {"mercadona", "lidl"}
    assert found["mercadona"].address == "Calle X 4, 46001, Valencia"
    assert found["lidl"].name == "Lidl"


def test_overpass_tries_next_global_endpoint_after_failure(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"elements": [{"type": "node", "lat": 39.47, "lon": -0.38}]}

    def fake_post(url, **kwargs):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("network unavailable")
        return Response()

    monkeypatch.setattr(places.httpx, "post", fake_post)
    places._query_overpass.cache_clear()
    result = places._query_overpass(39.47, -0.38, 5000, 123456)
    assert result == [{"type": "node", "lat": 39.47, "lon": -0.38}]
    assert calls == list(places._OVERPASS_URLS[:2])
    places._query_overpass.cache_clear()


def test_find_chains_returns_empty_if_all_overpass_endpoints_unavailable(monkeypatch):
    def fail(*args):
        raise RuntimeError("offline")
    monkeypatch.setattr(places, "_nearby_elements", fail)
    assert places.find_chains_in_radius(["mercadona"], 39.47, -0.38, 5) == {}
