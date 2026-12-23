import unittest

from experiments.carrefour_flyer_alfafar import extract_page


class CarrefourFlyerExtractorTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
