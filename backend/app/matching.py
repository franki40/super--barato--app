"""
Normalización y comparación de nombres de producto entre supermercados.

Cada super describe el mismo producto de forma distinta:
  Mercadona: "Leche entera Hacendado 1 L"
  Carrefour: "Leche entera Carrefour brik 1l"
  Dia:       "Leche entera Dia 1L"

Para encontrar "el más barato" primero buscamos candidatos por similitud de
texto sobre el nombre normalizado, y dentro de ese conjunto nos quedamos con
el de menor precio. Esto es una heurística razonable para un MVP; en una
versión más avanzada se recomienda además comparar por EAN/código de barras
cuando el supermercado lo exponga.
"""
import re
import unicodedata

from rapidfuzz import fuzz

# Palabras/ruido que no aportan a la comparación semántica
_STOPWORDS = {
    "de", "la", "el", "los", "las", "con", "sin", "pack", "ud", "uds",
    "unidad", "unidades", "brik", "bote", "botella", "lata", "paquete",
}

_BRAND_NOISE = {"hacendado", "carrefour", "dia", "lidl", "eroski", "basic", "deluxe"}


def normalize_product_name(raw_name: str, strip_brand_noise: bool = True) -> str:
    """Limpia un nombre de producto para poder compararlo entre tiendas."""
    text = raw_name.lower()
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9%\s]", " ", text)
    tokens = [t for t in text.split() if t not in _STOPWORDS]
    if strip_brand_noise:
        tokens = [t for t in tokens if t not in _BRAND_NOISE]
    return " ".join(sorted(tokens))  # orden alfabético: hace la comparación más robusta


def similarity(a: str, b: str) -> float:
    """Devuelve 0-100 de parecido entre dos nombres ya normalizados."""
    return fuzz.token_sort_ratio(a, b)
