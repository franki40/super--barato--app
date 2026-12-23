"""Pruebas conservadoras del OCR Eroski."""

import unittest

from experiments.eroski_flyer_ocr_46002 import extract_tile_unit_price_candidates


class EroskiUnitPriceCandidateTests(unittest.TestCase):
    def tile(self):
        return {"row": 1, "column": 2}

    def test_extracts_single_category_and_unit_price(self):
        result = extract_tile_unit_price_candidates(
            "COOSUR Aceite de oliva virgen extra\n7,39 €/L",
            page=4, tile=self.tile(), source_url="https://example.test/page4",
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["query_category"], "aceite de oliva")
        self.assertEqual(result[0]["displayed_price_per_unit"], 7.39)
        self.assertEqual(result[0]["price_per_unit_unit"], "L")
        self.assertTrue(result[0]["review_required"])

    def test_banana_alias_is_detected_without_requiring_platano_word(self):
        result = extract_tile_unit_price_candidates(
            "Banana de Canarias 1,89 €/kg",
            page=6, tile=self.tile(), source_url="https://example.test/page6",
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["query_category"], "banana")
        self.assertEqual(result[0]["displayed_price_per_unit"], 1.89)

    def test_rejects_multiple_unit_prices_in_same_tile(self):
        result = extract_tile_unit_price_candidates(
            "Aceite de oliva 7,39 €/L\nAceite de girasol 2,10 €/L",
            page=4, tile=self.tile(), source_url="https://example.test/page4",
        )
        self.assertEqual(result, [])

    def test_rejects_ambiguous_product_categories(self):
        result = extract_tile_unit_price_candidates(
            "Leche entera y aceite de oliva 1,20 €/L",
            page=2, tile=self.tile(), source_url="https://example.test/page2",
        )
        self.assertEqual(result, [])

    def test_rejects_unit_price_far_from_product_name_in_same_tile(self):
        result = extract_tile_unit_price_candidates(
            "Arroz\nTexto de otro producto\n\nLa piña en rodajas 510 g\n"
            "Oferta 4,32 €\n\nMás texto\n10,62 €/kg",
            page=18, tile=self.tile(), source_url="https://example.test/page18",
        )
        self.assertEqual(result, [])

    def test_rejects_category_word_without_product_name(self):
        result = extract_tile_unit_price_candidates(
            "Arroz\nProducto diferente\n10,62 €/kg",
            page=18, tile=self.tile(), source_url="https://example.test/page18",
        )
        self.assertEqual(result, [])

    def test_rejects_price_without_comparable_unit(self):
        result = extract_tile_unit_price_candidates(
            "Huevos tamaño L 2,49 €",
            page=5, tile=self.tile(), source_url="https://example.test/page5",
        )
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
