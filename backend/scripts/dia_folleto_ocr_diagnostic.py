"""Diagnóstico aislado: ¿se puede leer el folleto PDF de DIA con OCR?

El diagnóstico anterior (dia_folleto_diagnostic.py) confirmó que el PDF
del folleto no tiene texto extraíble (es todo imagen/diseño). Este
script va un paso más allá: renderiza cada página a imagen y le pasa
Tesseract OCR, para ver si el texto reconocido es legible y si los
precios se detectan con fiabilidad.

Esto es solo un diagnóstico de viabilidad. No se integra en ningún
scraper ni en la base de datos. Si el texto reconocido viene con
errores en los números, NO se debe usar esta vía para precios: un
precio mal leído es peor que no tener precio.
"""
from __future__ import annotations

import re
import sys

import httpx

PDF_URL = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21489"
PRICE_RE = re.compile(r"\d+[.,]\d{2}\s*€")


def main() -> int:
    client = httpx.Client(
        timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0),
        headers={"User-Agent": "SuperBarato/0.1 (source-evaluation)"},
        follow_redirects=True,
    )
    try:
        resp = client.get(PDF_URL)
        resp.raise_for_status()
        with open("folleto-dia.pdf", "wb") as f:
            f.write(resp.content)
    finally:
        client.close()

    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError as exc:
        print(f"FALTA_DEPENDENCIA={exc}")
        return 1

    pages = convert_from_path("folleto-dia.pdf", dpi=200)
    print(f"PAGINAS_RENDERIZADAS={len(pages)}")

    total_prices = 0
    pages_with_prices = 0
    for i, page_image in enumerate(pages):
        page_image.save(f"folleto-pagina-{i}.png")
        text = pytesseract.image_to_string(page_image, lang="spa")
        prices = PRICE_RE.findall(text)
        words = len(text.split())
        print(f"PAGINA_{i}_PALABRAS_RECONOCIDAS={words}")
        print(f"PAGINA_{i}_PRECIOS_DETECTADOS={prices}")
        if text.strip():
            sample = " ".join(text.split())[:400]
            print(f"PAGINA_{i}_MUESTRA_TEXTO={sample!r}")
        if prices:
            pages_with_prices += 1
            total_prices += len(prices)

    print(f"TOTAL_PRECIOS_DETECTADOS={total_prices}")
    print(f"PAGINAS_CON_PRECIOS={pages_with_prices}")
    if total_prices == 0:
        print("CONCLUSION=OCR no detecta precios con el formato esperado; vía no viable")
    else:
        print(
            "CONCLUSION=OCR detecta precios; revisar manualmente PAGINA_*_MUESTRA_TEXTO "
            "para juzgar la fiabilidad real de los números antes de usarlos"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
