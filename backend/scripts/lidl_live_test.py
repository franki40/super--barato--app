"""Prueba en vivo de las 16 búsquedas de Lidl, sin base de datos.

Ejecutar desde la raíz:
    PYTHONPATH=backend python backend/scripts/lidl_live_test.py
"""
from __future__ import annotations

import sys
import time

from app.scrapers.lidl import LidlScraper


SEED_QUERIES = [
    "leche entera",
    "huevos",
    "aceite de oliva",
    "pan de molde",
    "pasta",
    "arroz",
    "tomate frito",
    "pollo",
    "platano",
    "manzana",
    "yogur natural",
    "queso",
    "atun en lata",
    "cafe molido",
    "azucar",
    "agua mineral",
]


def main() -> int:
    scraper = LidlScraper()
    total_products = 0
    failed_queries = 0
    invalid_products = 0

    try:
        for index, query in enumerate(SEED_QUERIES, start=1):
            print(f"\\n[{index}/{len(SEED_QUERIES)}] Buscando: {query}", flush=True)
            try:
                products = scraper.search(query)
            except Exception as exc:
                failed_queries += 1
                print(f"ERROR en '{query}': {type(exc).__name__}: {exc}", flush=True)
                continue

            total_products += len(products)
            invalid = [
                product
                for product in products
                if not product.external_id or not product.name or product.price <= 0
            ]
            invalid_products += len(invalid)

            print(
                f"Resultado: {len(products)} productos; "
                f"{len(invalid)} con campos obligatorios incorrectos.",
                flush=True,
            )
            for product in products[:3]:
                print(
                    f"- id={product.external_id} | nombre={product.name} | "
                    f"precio={product.price:.2f} € | marca={product.brand or '—'} | "
                    f"imagen={'sí' if product.image_url else 'no'}",
                    flush=True,
                )
            if not products:
                print("AVISO: búsqueda sin resultados (no se considera error por sí sola).")

            # Pausa breve para no lanzar las búsquedas seguidas sin descanso.
            if index < len(SEED_QUERIES):
                time.sleep(0.5)
    finally:
        scraper.close()

    print("\\n========== RESUMEN LIDL ==========")
    print(f"Búsquedas realizadas: {len(SEED_QUERIES)}")
    print(f"Productos recibidos en total: {total_products}")
    print(f"Búsquedas con error: {failed_queries}")
    print(f"Productos con campos obligatorios incorrectos: {invalid_products}")
    print("No se ha conectado ni escrito en ninguna base de datos.")

    if failed_queries or invalid_products:
        print("RESULTADO: prueba con errores; revisar el detalle anterior.")
        return 1

    print("RESULTADO: las 16 búsquedas se ejecutaron sin errores técnicos.")
    return 0


if __(index).name == "__main__":
    sys.exit(main())
