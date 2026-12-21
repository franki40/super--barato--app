"""Diagnóstico aislado: ¿el folleto PDF oficial de DIA tiene texto extraíble?

DIA bloquea su API de búsqueda de catálogo (HTTP 403, visto repetidamente
en otras pruebas), pero su buscador de folletos oficial
(dia.es/tiendas/buscador-folletos/...) no está bloqueado por robots.txt
y ofrece un PDF descargable por tienda/código postal.

Esto NO sustituye un catálogo completo: el folleto solo cubre los
productos en oferta de esa semana, no todo el surtido. Este diagnóstico
solo comprueba si el PDF trae texto seleccionable (nombre + precio) o
si es una imagen escaneada que necesitaría OCR.

No modifica ningún scraper existente. No escribe en la base de datos.
"""
from __future__ import annotations

import re
import sys

import httpx

# Ejemplo público localizado por búsqueda web (Granada/Baza); sirve solo
# para comprobar el FORMATO del PDF. La tienda/código postal de Valencia
# quedaría pendiente de resolver en un paso posterior si este formato
# resulta útil.
FLYER_PAGE_URL = "https://www.dia.es/tiendas/buscador-folletos/granada/baza/18800/7723"
PDF_URL = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21489"

PRICE_RE = re.compile(r"\d+[.,]\d{2}\s*€")


def main() -> int:
    client = httpx.Client(
        timeout=httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0),
        headers={
            "User-Agent": "SuperBarato/0.1 (source-evaluation)",
            "Accept-Language": "es-ES,es;q=0.9",
        },
        follow_redirects=True,
    )
    try:
        resp = client.get(PDF_URL)
        print(f"PDF_HTTP_STATUS={resp.status_code}")
        print(f"PDF_CONTENT_TYPE={resp.headers.get('content-type')}")
        print(f"PDF_SIZE_BYTES={len(resp.content)}")
        resp.raise_for_status()

        with open("folleto-dia.pdf", "wb") as f:
            f.write(resp.content)
    finally:
        client.close()

    try:
        from pypdf import PdfReader
    except ImportError:
        print("pypdf no instalado; instálalo con: pip install pypdf")
        return 1

    reader = PdfReader("folleto-dia.pdf")
    print(f"PDF_NUM_PAGINAS={len(reader.pages)}")

    total_chars = 0
    all_prices: list[str] = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        total_chars += len(text.strip())
        prices = PRICE_RE.findall(text)
        all_prices.extend(prices)
        if text.strip():
            sample = " ".join(text.split())[:300]
            print(f"PAGINA_{i}_TEXTO_MUESTRA={sample!r}")
        else:
            print(f"PAGINA_{i}_SIN_TEXTO_EXTRAIBLE=true")

    print(f"TOTAL_CARACTERES_EXTRAIDOS={total_chars}")
    print(f"PRECIOS_DETECTADOS={len(all_prices)}")
    print(f"MUESTRA_PRECIOS={all_prices[:15]}")

    if total_chars < 50:
        print("CONCLUSION=el PDF parece ser imagenes escaneadas, sin texto util extraible sin OCR")
    else:
        print("CONCLUSION=el PDF trae texto extraible; revisar MUESTRA_PRECIOS y PAGINA_*_TEXTO_MUESTRA")
    return 0


if __name__ == "__main__":
    sys.exit(main())
