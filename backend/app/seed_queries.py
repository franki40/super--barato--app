"""
Catálogo de búsquedas "semilla" que mantenemos actualizadas en background.
En una versión más avanzada esta lista puede alimentarse también de las
búsquedas reales que hacen los usuarios en la app (ver endpoint /search).

Vive en su propio módulo (sin ninguna otra dependencia) para que el
proceso hijo de scraping (app/scrape_worker.py) pueda importarla sin tener
que cargar también la base de datos, los modelos o rapidfuzz: ese proceso
se crea y se destruye por cada supermercado en cada ciclo, así que cuanto
más ligero sea lo que importa, más rápido arranca y menos memoria usa
(relevante en el plan gratuito de Render, con CPU/RAM muy limitadas).
"""
SEED_QUERIES = [
    "leche entera", "huevos", "aceite de oliva", "pan de molde", "pasta",
    "arroz", "tomate frito", "pollo", "platano", "manzana", "yogur natural",
    "queso", "atun en lata", "cafe molido", "azucar", "agua mineral",
]
