"""Prueba de integración en vivo del scraper Lidl, sin base de datos.

Ejecutar desde la raíz:
    PYTHONPATH=backend python backend/scripts/lidl_live_test.py
"""
from __future__ import annotations

import sys

from app.scrapers.lidl import LidlScraper


def main() -> int:
    scraper = LidlScraper()
    try:
        products = scraper.search("cafe molido")
    finally:
        scraper.close()

    if not products:
        print("ERROR: Lidl no devolvió productos para 'cafe molido'.")
        return 1

    invalid = [
        product
        for product in products
        if not product.external_id or not product.name or product.price <= 0
    ]
    if invalid:
        print(f"ERROR: {len(invalid)} productos tienen campos obligatorios incorrectos.")
        return 1

    print(f"OK: Lidl devolvió {len(products)} productos válidos.")
    print("Muestra de hasta 5 productos:")
    for product in products[:5]:
        print(
            f"- id={product.external_id} | nombre={product.name} | "
            f"precio={product.price:.2f} € | marca={product.brand or '—'} | "
            f"imagen={'sí' if product.image_url else 'no'}"
        )
    print("Prueba completada. No se ha conectado ni escrito en ninguna base de datos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
