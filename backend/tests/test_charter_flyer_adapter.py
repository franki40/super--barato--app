import unittest
from datetime import date

from backend.app.buscador_supermercados.charter_flyer import adapt_charter_flyer_report


class CharterFlyerAdapterTests(unittest.TestCase):
    def report(self):
        return {
            "flyer_code": "CHARTER.3.V.06",
            "region": "V",
            "flyer_url": "https://www.consum.es/content/docs/20261217/folleto/CHARTER.3.V.0.pdf",
            "expected_validity": "2026-12-17/2027-01-06",
            "store_id": "alfafar-gomez-ferrer-46910",
            "store_address": "Gómez Ferrer, 69, 46910 Alfafar",
            "store_flyer_link_verified": False,
            "stock_verified": False,
            "structured_offers": [
                {
                    "page": 3, "product_name_candidate": "Almendras Borges",
                    "price_eur": 2.95, "unit_size": "0.15 kg",
                    "price_per_unit": 19.67, "price_per_unit_unit": "kg",
                },
                {
                    "page": 3, "product_name_candidate": "Pasta Garofalo",
                    "price_eur": 2.99, "unit_size": "0.5 kg",
                    "price_per_unit": 5.98, "price_per_unit_unit": "kg",
                    "deferred_benefit": True,
                },
            ],
        }

    def test_official_regional_flyer_is_candidate_but_not_store_winner(self):
        result = adapt_charter_flyer_report(self.report(), as_of=date(2026, 12, 23))
        self.assertTrue(result["official_valencia_charter_flyer"])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertFalse(result["candidates"][0]["eligible_for_winner"])
        self.assertFalse(result["production_ready"])

    def test_verified_store_and_stock_allow_winner_candidate(self):
        report = self.report()
        report["store_flyer_link_verified"] = True
        report["stock_verified"] = True
        result = adapt_charter_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertTrue(result["production_ready"])
        self.assertEqual(len(result["winner_eligible_candidates"]), 1)

    def test_expired_flyer_is_rejected(self):
        result = adapt_charter_flyer_report(self.report(), as_of=date(2027, 1, 7))
        self.assertFalse(result["period_valid"])
        self.assertEqual(result["candidates"], [])

    def test_wrong_region_or_nonofficial_url_is_rejected(self):
        report = self.report()
        report["region"] = "E"
        result = adapt_charter_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertFalse(result["official_valencia_charter_flyer"])
        self.assertEqual(result["candidates"], [])

    def test_external_mirror_cannot_masquerade_as_official_flyer(self):
        report = self.report()
        report["flyer_url"] = "https://radarsuper.com/charter/valencia.pdf"
        result = adapt_charter_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertFalse(result["official_valencia_charter_flyer"])
        self.assertEqual(result["candidates"], [])

    def test_deferred_loyalty_benefit_is_not_discounted(self):
        report = self.report()
        report["structured_offers"][0]["deferred_benefit"] = True
        result = adapt_charter_flyer_report(report, as_of=date(2026, 12, 23))
        self.assertEqual(len(result["candidates"]), 0)
        self.assertEqual(
            result["rejected"][0]["reason"],
            "deferred_loyalty_benefit_is_not_immediate_discount",
        )


if __name__ == "__main__":
    unittest.main()
