"""
Datos de ejemplo para poder levantar la API y la app Android sin depender
de la red ni de que los scrapers reales estén ajustados. Se activa con
USE_SAMPLE_DATA=true (ver .env.example). Útil para desarrollo del cliente
Android en paralelo a que se afinan los scrapers reales.
"""
import datetime as dt

SAMPLE_PRODUCTS = [
    # (supermercado, nombre, marca, formato, precio)
    ("mercadona", "Leche entera Hacendado", "Hacendado", "1L", 0.95),
    ("carrefour", "Leche entera Carrefour", "Carrefour", "1L", 1.02),
    ("dia", "Leche entera Dia", "Dia", "1L", 0.89),
    ("lidl", "Leche entera Milbona", "Milbona", "1L", 0.92),
    ("eroski", "Leche entera Eroski", "Eroski", "1L", 0.99),

    ("mercadona", "Aceite de oliva virgen extra Hacendado", "Hacendado", "1L", 5.95),
    ("carrefour", "Aceite de oliva virgen extra Carrefour", "Carrefour", "1L", 6.20),
    ("dia", "Aceite de oliva virgen extra Dia", "Dia", "1L", 5.75),
    ("lidl", "Aceite de oliva virgen extra Cirio", "Cirio", "1L", 6.05),
    ("eroski", "Aceite de oliva virgen extra Eroski", "Eroski", "1L", 6.10),

    ("mercadona", "Huevos camperos L Hacendado", "Hacendado", "12 ud", 2.55),
    ("carrefour", "Huevos camperos L Carrefour", "Carrefour", "12 ud", 2.70),
    ("dia", "Huevos camperos L Dia", "Dia", "12 ud", 2.40),
    ("lidl", "Huevos camperos L", "Fridur", "12 ud", 2.65),
    ("eroski", "Huevos camperos L Eroski", "Eroski", "12 ud", 2.60),

    ("consum", "Leche entera Consum", "Consum", "1L", 0.97),
    ("consum", "Aceite de oliva virgen extra Consum", "Consum", "1L", 6.15),
    ("consum", "Huevos camperos L Consum", "Consum", "12 ud", 2.58),
]


def get_sample_scraped_products(supermarket_code: str):
    from app.scrapers.base import ScrapedProduct

    out = []
    for i, (code, name, brand, unit, price) in enumerate(SAMPLE_PRODUCTS):
        if code != supermarket_code:
            continue
        out.append(
            ScrapedProduct(
                external_id=f"sample-{i}",
                name=name,
                brand=brand,
                unit_size=unit,
                price=price,
                url="https://example.com/producto-de-ejemplo",
                image_url=None,
            )
        )
    return out


SAMPLE_LAST_UPDATED = dt.datetime.utcnow()
