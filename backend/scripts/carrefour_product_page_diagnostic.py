"""Diagnóstico aislado: ¿se puede leer el precio en una página de producto
de carrefour.es directamente (no la API de búsqueda, que ya sabemos que
da 403)? El usuario observó, navegando a mano, que el precio no aparece
sin antes elegir tienda/código postal — esto comprueba si es así y si
hay algún JSON-LD, cookie o parámetro de tienda que lo revele.

No modifica ningún scraper existente. No escribe en la base de datos.
"""
from __future__ import annotations

import re

import httpx

# URL real de un producto (aceite de oliva), localizada vía un artículo
# que enlaza a carrefour.es como afiliado.
PRODUCT_URL = "https://www.carrefour.es/supermercado/aceite-de-oliva-virgen-extra-hojiblanca-carbonell-1-l/R-551303199/p"

PRICE_RE = re.compile(r"\d+[.,]\d{2}\s*€")
JSONLD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.DOTALL)


def main() -> None:
    client = httpx.Client(
        timeout=httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0),
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Accept-Language": "es-ES,es;q=0.9",
            "Accept": "text/html,application/xhtml+xml",
        },
        follow_redirects=True,
    )
    resp = client.get(PRODUCT_URL)
    print(f"STATUS={resp.status_code}")
    print(f"FINAL_URL={resp.url}")
    print(f"SET_COOKIE_KEYS={[c.split('=')[0] for c in resp.headers.get_list('set-cookie')] if hasattr(resp.headers, 'get_list') else 'n/a'}")

    html = resp.text
    print(f"HTML_LEN={len(html)}")

    precios = PRICE_RE.findall(html)
    print(f"PRECIOS_EN_HTML={precios[:10]}")

    jsonld_blocks = JSONLD_RE.findall(html)
    print(f"NUM_BLOQUES_JSONLD={len(jsonld_blocks)}")
    for i, block in enumerate(jsonld_blocks):
        has_price = '"price"' in block or '"offers"' in block
        print(f"JSONLD_{i}_TIENE_OFFERS_O_PRICE={has_price}")
        if has_price:
            snippet = " ".join(block.split())[:500]
            print(f"JSONLD_{i}_MUESTRA={snippet!r}")

    # Pistas de selección de tienda/código postal.
    pistas = ["selecciona tu tienda", "elige tu tienda", "código postal", "codigo postal",
              "selecciona una tienda", "store-selector", "pickup-point", "tienda preferida"]
    encontradas = [p for p in pistas if p.lower() in html.lower()]
    print(f"PISTAS_SELECCION_TIENDA={encontradas}")


if __name__ == "__main__":
    main()
