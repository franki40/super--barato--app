from app.buscador_supermercados.service import _canonical_query, _expected_unit, _is_relevant


def test_pata_jamon_serrano_with_weight_searches_catalogue_terms():
    assert _canonical_query("pata jamón serrano 8kg") == "jamon serrano"
    assert _expected_unit("pata jamón serrano 8kg") == "kg"


def test_jamon_serrano_with_separated_weight_searches_catalogue_terms():
    assert _canonical_query("jamón serrano 8 kg") == "jamon serrano"


def test_jamon_serrano_catalogue_name_is_relevant_to_pata_query():
    assert _is_relevant("pata jamón serrano 8kg", "Jamón serrano reserva")


def test_other_jamon_types_are_not_relevant_to_serrano_query():
    assert not _is_relevant("pata jamón serrano 8kg", "Jamón ibérico de cebo")
