import unittest
from datetime import date

from app.buscador_supermercados.dia_flyer import adapt_dia_flyer_report


def sample_report():
    return {
        "store_id": "1671",
        "store_address": "Av. de l'Oest, 19, Valencia 46001",
        "flyer_id": "21548",
        "flyer_page": "https://example.test/flyer",
        "expected_validity": "2026-12-23/2026-12-29",
        "store_binding_verified": False,
        "stock_verified": False,
        "structured_offers": [
            {
                "page": 1,
                "product_name_candidate": "Pechuga de pollo 450 g",
                "price_eur": "3.15",
                "unit_size": "0.45 kg",
                "price_per_unit": 7.0,
                "price_per_unit_unit": "kg",
                "price_type": "flyer_promotion",
                "source_url": "https://example.test/page/1",
                "review_required": True,
            },
            {
                "page": 2,
                "product_name_candidate": "Aceitunas 150 g",
                "price_eur": "1.15",
                "unit_size": "0.15 kg",
                "price_per_unit": 7.6667,
                "price_per_unit_unit": "kg",
                "price_type": "listed_price_review_required",
                "review_required": True,
            },
            {
                "page": 3,
                "product_name_candidate": "Fanta de limón",
                "price_eur": "1.75",
                "unit_size": None,
                "price_per_unit": None,
                "price_per_unit_unit": None,
                "price_type": "flyer_promotion",
                "review_required": True,
            },
        ],
    }


class DiaFlyerAdapterTests(unittest.TestCase):
    def test_only_explicit_promotions_with_comparable_units_are_candidates(self):
        result = adapt_dia_flyer_report(
            sample_report(), as_of=date(2026, 12, 23)
        )
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["price_per_unit"], 7.0)
        self.assertEqual(result["candidates"][0]["price_per_unit_unit"], "kg")
        self.assertFalse(result["production_ready"])

    def test_approximate_package_size_is_not_comparable(self):
        report = sample_report()
        report["structured_offers"][0]["unit_size_is_approximate"] = True
        result = adapt_dia_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertEqual(result["candidates"], [])
        self.assertEqual(
            result["rejected"][0]["reason"],
            "approximate_pack_size_not_comparable",
        )

    def test_unverified_store_and_stock_cannot_win(self):
        result = adapt_dia_flyer_report(
            sample_report(), as_of=date(2026, 12, 23)
        )
        candidate = result["candidates"][0]
        self.assertFalse(candidate["eligible_for_winner"])
        self.assertEqual(result["winner_eligible_candidates"], [])

    def test_official_store_binding_without_stock_still_cannot_win(self):
        report = sample_report()
        report["store_binding_verified"] = True
        report["stock_verified"] = False
        result = adapt_dia_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertTrue(result["store_binding_verified"])
        self.assertFalse(result["stock_verified"])
        self.assertFalse(result["production_ready"])
        self.assertEqual(result["winner_eligible_candidates"], [])

    def test_verified_store_and_stock_unlock_candidate(self):
        report = sample_report()
        report["store_binding_verified"] = True
        report["stock_verified"] = True
        result = adapt_dia_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertTrue(result["production_ready"])
        self.assertEqual(len(result["winner_eligible_candidates"]), 1)

    def test_expired_flyer_is_rejected(self):
        result = adapt_dia_flyer_report(
            sample_report(), as_of=date(2027, 1, 1)
        )
        self.assertEqual(result["candidates"], [])
        self.assertEqual(
            result["rejected"][0]["reason"],
            "flyer_outside_validity_or_invalid_period",
        )

    def test_multiple_offers_on_same_page_get_unique_external_ids(self):
        report = sample_report()
        second = dict(report["structured_offers"][0])
        second["product_name_candidate"] = "Otra promoción 500 g"
        report["structured_offers"].append(second)
        result = adapt_dia_flyer_report(
            report, as_of=date(2026, 12, 23)
        )
        ids = [item["external_id"] for item in result["candidates"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_wrong_store_id_is_rejected(self):
        report = sample_report()
        report["store_id"] = "9999"
        result = adapt_dia_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertEqual(result["candidates"], [])
        self.assertFalse(result["store_matches_target"])


if __name__ == "__main__":
    unittest.main()
