import unittest

from experiments.carrefour_flyer_alfafar import (
    KIMBINO_FALLBACK_IMAGES,
    attach_image_promotions,
    extract_page,
    verify_official_store_route,
)


class CarrefourFlyerExtractorTests(unittest.TestCase):

    def test_official_alfafar_store_page_links_to_its_flyer_route(self):
        class FakeResponse:
            status_code = 200
            url = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
            text = """
                <html><body>
                  <a href="/0001/folletos.e">Ver los folletos disponibles</a>
                </body></html>
            """
            def raise_for_status(self):
                return None

        class FakeSession:
            def get(self, url, timeout):
                self.requested_url = url
                return FakeResponse()

        result = verify_official_store_route(FakeSession())
        self.assertTrue(result["route_link_verified"])
        self.assertEqual(result["linked_flyer_path"], "/0001/folletos.e")
        self.assertEqual(result["expected_flyer_path"], "/0001/folletos.e")

    def test_official_alfafar_store_page_rejects_different_flyer_route(self):
        class FakeResponse:
            status_code = 200
            url = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
            text = """
                <html><body>
                  <a href="/9999/folletos.e">Ver los folletos disponibles</a>
                </body></html>
            """
            def raise_for_status(self):
                return None

        class FakeSession:
            def get(self, url, timeout):
                return FakeResponse()

        result = verify_official_store_route(FakeSession())
        self.assertFalse(result["route_link_verified"])
        self.assertEqual(result["linked_flyer_path"], "/9999/folletos.e")
    def test_public_image_fallback_only_covers_reviewed_non_alcohol_pages(self):
        for page in (6, 9, 11, 22, 38, 40):
            self.assertIn(page, KIMBINO_FALLBACK_IMAGES)
        # No se incorpora OCR de las páginas de cerveza ni de devolución diferida.
        self.assertNotIn(42, KIMBINO_FALLBACK_IMAGES)
        self.assertNotIn(43, KIMBINO_FALLBACK_IMAGES)


    def test_rejects_html_block_with_multiple_products_and_ambiguous_prices(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 9 del folleto.</p>
          <p>Naranja de mesa granel Carrefour El Mercado Categoría I</p>
          <p>1,29 €</p>
          <p>Pomelo Carrefour El Mercado</p>
          <p>1,69 €</p>
          <p>Mandarina Carrefour El Mercado Categoría I</p>
          <p>En folleto 1,79 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        # Una tarjeta con varios productos no permite asignar con seguridad
        # el último precio al primer nombre detectado.
        self.assertEqual(extract_page(html, 9, "https://example.test/page/9"), [])

    def test_rejects_banana_block_when_artichoke_price_is_also_present(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 11 del folleto.</p>
          <p>Plátano de Canarias Variedad Cavendish 1,99 €</p>
          <p>Alcachofa Carrefour El Mercado 3,35 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        self.assertEqual(extract_page(html, 11, "https://example.test/page/11"), [])

    def test_extracts_flyer_price_and_keeps_online_price_separate(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 1 del folleto.</p>
          <p>Turrón SUCHARD 230 g</p>
          <p>Mismo precio que en tienda (4,29 € ahora mismo)</p>
          <p>4,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 1, "https://example.test/page/1")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["price_eur"], 4.90)
        self.assertEqual(offers[0]["online_price_reported"], 4.29)
        self.assertEqual(offers[0]["unit_size"], "0.23 kg")
        self.assertFalse(offers[0]["store_price_verified"])

    def test_extracts_unit_price_for_loose_product_sold_per_kg(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 2 del folleto.</p>
          <p>Cochinillo por medios o enteros El kg</p>
          <p>9,89 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 2, "https://example.test/page/2")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["price_per_unit"], 9.89)
        self.assertEqual(offers[0]["price_per_unit_unit"], "kg")


    def test_explicit_price_per_kg_overrides_box_weight(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 1 del folleto.</p>
          <p>Gambón 20/30 piezas por kg Caja de 2 kg</p>
          <p>8,89 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 1, "https://example.test/page/1")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["price_per_unit"], 8.89)
        self.assertEqual(offers[0]["unit_size"], "1 kg")


    def test_pack_count_after_volume_is_included_in_unit_price(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 48 del folleto.</p>
          <p>Cerveza MAHOU Clásica Lata 33 cl Pack 12 unidades</p>
          <p>9,72 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 48, "https://example.test/page/48")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["unit_size"], "3.96 L")
        self.assertEqual(offers[0]["price_per_unit"], 2.4545)
        self.assertEqual(offers[0]["price_per_unit_unit"], "L")

    def test_pack_count_before_volume_is_included_in_unit_price(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 34 del folleto.</p>
          <p>Atún en aceite Carrefour Classic Pack 8 unidades 52 g</p>
          <p>6,59 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 34, "https://example.test/page/34")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["unit_size"], "0.416 kg")
        self.assertEqual(offers[0]["price_per_unit"], 15.8413)
        self.assertEqual(offers[0]["price_per_unit_unit"], "kg")

    def test_pack_count_without_weight_is_compared_per_item(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 19 del folleto.</p>
          <p>Queso en porciones LA VACA QUE RIE Pack 24 unidades</p>
          <p>3,79 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 19, "https://example.test/page/19")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["unit_size"], "24 unidades")
        self.assertEqual(offers[0]["price_per_unit"], 0.1579)
        self.assertEqual(offers[0]["price_per_unit_unit"], "unidad")

    def test_rejects_card_with_multiple_products_and_prices(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 72 del folleto.</p>
          <p>Paquete 500 hojas A4 SIMPL DIN A4 75 g</p>
          <p>3,59 €</p>
          <p>Cuaderno espiral A4 OXFORD 80 hojas 3,99 €</p>
          <p>Mesa resina plegable 180x70x74 cm 29,99 €</p>
          <p>Taladro sin cable TC-CD 18/35 Li Batería litio 49,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        self.assertEqual(extract_page(html, 72, "https://example.test/page/72"), [])

    def test_rejects_smartphone_card_with_nearby_accessory_prices(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 83 del folleto.</p>
          <p>Smartphone Redmi Note 17 Pro 5G Cámara frontal 16 mpx Carga rápida 45W 359,00 €</p>
          <p>Portátil Megabook Procesador Intel Core i5-1235U TECNO 579,00 €</p>
          <p>Micro SD Verbatim 9,90 €</p>
          <p>Disco duro Verbatim 95,00 €</p>
          <p>Batería externa Cosmic 29,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        self.assertEqual(extract_page(html, 83, "https://example.test/page/83"), [])

    def test_phone_network_generation_is_not_a_five_gram_pack(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 83 del folleto.</p>
          <p>Smartphone Redmi Note 17 Pro 5G Cámara frontal 16 mpx Carga rápida 45W</p>
          <p>29,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 83, "https://example.test/page/83")
        self.assertEqual(len(offers), 1)
        self.assertIsNone(offers[0]["unit_size"])
        self.assertIsNone(offers[0]["price_per_unit"])

    def test_paper_grammage_is_not_treated_as_food_weight(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 72 del folleto.</p>
          <p>Paquete 500 hojas A4 SIMPL DIN A4 75 g</p>
          <p>49,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 72, "https://example.test/page/72")
        self.assertEqual(len(offers), 1)
        self.assertIsNone(offers[0]["unit_size"])
        self.assertIsNone(offers[0]["price_per_unit"])

    def test_ocr_letter_i_is_normalized_to_litre(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 22 del folleto.</p>
          <p>Leche semidesnatada CENTRAL LECHERA ASTURIANA 1I</p>
          <p>1,09 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 22, "https://example.test/page/22")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["unit_size"], "1 L")
        self.assertEqual(offers[0]["price_per_unit"], 1.09)
        self.assertEqual(offers[0]["price_per_unit_unit"], "L")

    def test_image_ocr_attaches_three_for_two_to_nearest_product(self):
        offers = [{
            "product_name_candidate": "Turrón SUCHARD 230 g",
            "price_eur": 4.90,
            "price_per_unit": 21.3043,
            "price_per_unit_unit": "kg",
        }, {
            "product_name_candidate": "Gambón 20/30 piezas por kg",
            "price_eur": 8.89,
            "price_per_unit": 8.89,
            "price_per_unit_unit": "kg",
        }]
        lines = [
            {"text": "Turron SUCHARD 230 g", "top": 340, "left": 580},
            {"text": "3 x 2", "top": 430, "left": 600},
            {"text": "Comprando 3 la unidad sale a 3,27 euros", "top": 475, "left": 520},
            {"text": "Gambon 20 30 piezas por kg", "top": 680, "left": 560},
            {"text": "-25 por ciento", "top": 760, "left": 590},
        ]
        attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "3x2")
        self.assertEqual(offers[0]["promotion"]["minimum_quantity"], 3)
        self.assertEqual(offers[0]["effective_price"], 3.27)
        self.assertEqual(offers[0]["effective_price_per_unit"], 14.2029)
        self.assertTrue(offers[0]["effective_price_requires_basket"])
        self.assertEqual(offers[0]["promotion"]["discount_rule"], "lowest_price_free")
        self.assertAlmostEqual(offers[0]["promotion"]["effective_unit_factor"], 2 / 3)
        self.assertNotIn("promotion", offers[1])

    def test_detects_three_for_two_from_explicit_three_unit_total_in_flyer(self):
        offers = [{
            "product_name_candidate": "Turrón SUCHARD 230 g",
            "price_eur": 4.90,
            "price_per_unit": 21.3043,
            "price_per_unit_unit": "kg",
        }]
        # Formato real del folleto: "Comprando 3..." y "3 unidades 9,80€",
        # sin imprimir literalmente el distintivo "3x2".
        lines = [
            {"text": "Turron SUCHARD 230 g", "top": 565, "left": 456},
            {"text": "Comprando 3, la unidad sale a", "top": 774, "left": 95},
            {"text": "3 unidades 9,80€", "top": 922, "left": 376},
            {"text": "El kg sale a 14,20€", "top": 939, "left": 439},
        ]
        diagnostics = attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "3x2")
        self.assertEqual(offers[0]["promotion"]["minimum_quantity"], 3)
        self.assertEqual(offers[0]["effective_price"], 3.27)
        self.assertEqual(offers[0]["effective_price_per_unit"], 14.2029)
        self.assertTrue(offers[0]["effective_price_requires_basket"])
        self.assertEqual(offers[0]["promotion"]["discount_rule"], "lowest_price_free")
        self.assertAlmostEqual(offers[0]["promotion"]["effective_unit_factor"], 2 / 3)
        self.assertEqual(diagnostics["promotion_count_attached"], 1)

    def test_does_not_infer_three_for_two_when_total_does_not_match_two_units(self):
        offers = [{
            "product_name_candidate": "Turrón SUCHARD 230 g",
            "price_eur": 4.90,
        }]
        lines = [
            {"text": "Turron SUCHARD 230 g", "top": 565, "left": 456},
            {"text": "Comprando 3, la unidad sale a", "top": 774, "left": 95},
            {"text": "3 unidades 12,00€", "top": 922, "left": 376},
        ]
        attach_image_promotions(offers, lines)
        self.assertNotIn("promotion", offers[0])

    def test_image_ocr_does_not_attach_distant_promotion(self):
        offers = [{
            "product_name_candidate": "Turrón SUCHARD 230 g",
            "price_eur": 4.90,
        }]
        lines = [
            {"text": "Turron SUCHARD 230 g", "top": 120, "left": 100},
            {"text": "3 x 2", "top": 700, "left": 100},
        ]
        attach_image_promotions(offers, lines)
        self.assertNotIn("promotion", offers[0])

    def test_ignores_page_navigation_and_global_promotion_prompt(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 67 del folleto.</p>
          <p>Silla plegable Carrefour Home 14,99 €</p>
          <p>Pack 8 platos decorados Smart 23 cm 3,69 €</p>
          <p>Pregunta sobre este folleto de Carrefour</p>
          <p>Ofertas de carne y pescado</p>
          <p>Fruta, verdura y lácteos</p>
          <p>¿Hay 3x2 o 2x1?</p>
          <p>Compáralo con otro súper</p>
        </body></html>
        """
        offers = extract_page(html, 67, "https://example.test/page/67")
        self.assertEqual(offers, [])

    def test_keeps_three_for_two_minimum_quantity(self):
        html = """
        <html><body>
          <p>Productos y precios leídos automáticamente de la página 4 del folleto.</p>
          <p>Turrón Suchard 230 g promoción 3x2</p>
          <p>4,90 €</p>
          <a>Ver ficha e histórico →</a>
        </body></html>
        """
        offers = extract_page(html, 4, "https://example.test/page/4")
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]["promotion"]["type"], "3x2")
        self.assertEqual(offers[0]["promotion"]["minimum_quantity"], 3)
        self.assertIsNone(offers[0]["effective_price"])
        self.assertIsNone(offers[0]["effective_price_per_unit"])
        self.assertTrue(offers[0]["effective_price_requires_basket"])


    def test_promotion_in_other_column_is_not_attached(self):
        offers = [{
            "product_name_candidate": "Turrón SUCHARD 230 g",
            "price_eur": 4.90,
        }, {
            "product_name_candidate": "Gambón 20/30 piezas por kg",
            "price_eur": 8.89,
        }]
        lines = [
            {"text": "Turron SUCHARD 230 g", "top": 340, "left": 100},
            {"text": "3 x 2", "top": 350, "left": 120},
            {"text": "Gambon 20 30 piezas por kg", "top": 345, "left": 650},
        ]
        attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "3x2")
        self.assertNotIn("promotion", offers[1])

    def test_distant_promotion_badge_is_not_attached(self):
        offers = [{
            "product_name_candidate": "Queso tierno en lonchas Carrefour Classic 250 g",
            "price_eur": 2.45,
        }]
        lines = [
            {"text": "Queso tierno", "top": 1189, "left": 133},
            {"text": "También en 3x2", "top": 1189, "left": 355},
        ]
        diagnostics = attach_image_promotions(offers, lines)
        self.assertNotIn("promotion", offers[0])
        self.assertEqual(diagnostics["assignments"][0]["status"], "badge_too_far")

    def test_one_promotion_badge_cannot_be_reused_by_two_offers(self):
        offers = [{
            "product_name_candidate": "Vino Ribera del Duero EMINA Roble 75 cl",
            "price_eur": 9.90,
        }, {
            "product_name_candidate": "Vino Ribera del Duero PROTOS Crianza 75 cl",
            "price_eur": 30.95,
        }]
        lines = [
            {"text": "EMINA Roble 75 cl", "top": 300, "left": 180},
            {"text": "PROTOS Crianza 75 cl", "top": 520, "left": 180},
            {"text": "3x2", "top": 350, "left": 190},
        ]
        attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "3x2")
        self.assertNotIn("promotion", offers[1])

    def test_second_unit_discount_survives_accent_normalization(self):
        offers = [{
            "product_name_candidate": "Aceite de oliva virgen extra COOSUR 1 L",
            "price_eur": 7.39,
            "price_per_unit": 7.39,
            "price_per_unit_unit": "L",
        }]
        lines = [
            {"text": "Aceite de oliva virgen extra COOSUR 1 L", "top": 300, "left": 180},
            {"text": "2ª unidad -70%", "top": 350, "left": 190},
        ]
        diagnostics = attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "second_unit_70_percent")
        self.assertEqual(offers[0]["effective_price"], 4.80)
        self.assertEqual(offers[0]["effective_price_per_unit"], 4.8035)
        self.assertTrue(offers[0]["effective_price_requires_basket"])
        self.assertEqual(
            offers[0]["promotion"]["discount_rule"],
            "discount_on_lower_priced_second_unit",
        )
        self.assertAlmostEqual(offers[0]["promotion"]["effective_unit_factor"], 0.65)
        self.assertEqual(diagnostics["promotion_count_attached"], 1)

    def test_two_for_one_calculates_effective_price_for_same_item(self):
        offers = [{
            "product_name_candidate": "Caldo casero Gallina Blanca 1 L",
            "price_eur": 3.60,
            "price_per_unit": 3.60,
            "price_per_unit_unit": "L",
        }]
        lines = [
            {"text": "Caldo casero Gallina Blanca 1 L", "top": 340, "left": 100},
            {"text": "2 x 1", "top": 365, "left": 120},
        ]
        attach_image_promotions(offers, lines)
        self.assertEqual(offers[0]["promotion"]["type"], "2x1")
        self.assertEqual(offers[0]["effective_price"], 1.80)
        self.assertEqual(offers[0]["effective_price_per_unit"], 1.80)
        self.assertEqual(offers[0]["promotion"]["effective_unit_factor"], 0.5)
        self.assertTrue(offers[0]["effective_price_requires_basket"])

    def test_deferred_chequeahorro_is_not_an_immediate_discount(self):
        offers = [{
            "product_name_candidate": "Cerveza ALHAMBRA Tradicional Lata 33 cl",
            "price_eur": 8.89,
        }]
        lines = [
            {"text": "Cerveza ALHAMBRA Tradicional Lata 33 cl", "top": 340, "left": 100},
            {"text": "2 x 1", "top": 350, "left": 120},
            {"text": "Acumulación en tu próximo ChequeAhorro", "top": 365, "left": 125},
        ]
        attach_image_promotions(offers, lines)
        self.assertNotIn("promotion", offers[0])


if __name__ == "__main__":
    unittest.main()
