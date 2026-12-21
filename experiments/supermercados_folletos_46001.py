"""Extracción de PDF de folletos vinculados a tiendas físicas (prueba aislada)."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import fitz
import requests

POSTAL_CODE = "46001"
DIA_STORE_URL = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
# PDF público del folleto DIA 16-22 dic 2026; la ficha oficial de la tienda 1671 confirma el mismo periodo.
DIA_FLYER_PDF = "https://folletosdia.es/FOLLETO/C-FS/AN_MLT108SIVACS_T108.pdf"
CARREFOUR_STORE_URL = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
# PDF público indexado del folleto Carrefour 3x2 11-28 dic 2026 para Valencia.
CARREFOUR_FLYER_PDF = "https://zmntypeqbdgzxdkpgdzm.supabase.co/storage/v1/object/public/chain-leaflets/carrefour/13970/folleto.pdf"
OUT = Path("supermercados-folletos-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido",
           "pollo", "tomate", "plátano", "manzana", "yogur", "queso", "atún", "agua", "azúcar")


def get(url):
    response = requests.get(url, headers=HEADERS, timeout=40)
    response.raise_for_status()
    return response


def clean(text):
    return re.sub(r"\\s+", " ", text or "").strip()


def match_queries(text):
    low = text.casefold()
    return [q for q in QUERIES if all(t in low for t in q.split())]


def extract_pdf(url, source_label):
    response = get(url)
    doc = fitz.open(stream=response.content, filetype="pdf")
    pages, products = [], []
    for index, page in enumerate(doc):
        raw = page.get_text("text")
        pages.append({"page": index + 1, "text_chars": len(raw)})
        # Keep the whole PDF text as evidence, then collect nearby text blocks containing prices.
        for block in page.get_text("blocks"):
            block_text = clean(block[4] if len(block) > 4 else "")
            prices = re.findall(r"\\d+[,.]\\d{2}\\s*€", block_text)
            if not prices:
                continue
            products.append({
                "page": index + 1,
                "text": block_text[:1200],
                "matched_queries": match_queries(block_text),
                "price_mentions": prices,
                "promotion_markers": [m for m in ("3x2", "2ª", "segunda unidad", "50%", "70%", "30%", "25%", "20%") if m in block_text.casefold()],
                "club_only": "club dia" in block_text.casefold(),
            })
    return {
        "status": "extracted" if products else "pdf_downloaded_no_text_prices",
        "flyer_url": url, "pdf_bytes": len(response.content), "pages": pages,
        "products_with_price_text": products, "source_label": source_label,
        "extraction_method": "PDF text layer and price-bearing blocks; no OCR or guessed prices",
    }


def extract_dia():
    result = {
        "chain": "DIA",
        "store": {"address": "Av. de l'Oest, 19, Valencia 46001", "store_id": "1671",
                  "postal_code": POSTAL_CODE, "source": DIA_STORE_URL},
        "source_type": "folleto de la tienda oficial; PDF público espejo",
        "validity": "2026-12-16/2026-12-22",
    }
    try:
        result.update(extract_pdf(DIA_FLYER_PDF, "PDF espejo público; periodo contrastado con ficha oficial DIA de tienda 1671"))
        result["store_linkage"] = "La ficha oficial DIA del CP 46001/tienda 1671 muestra el folleto del 16 al 22 de diciembre de 2026."
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result


def extract_carrefour():
    result = {
        "chain": "Carrefour",
        "store": {"address": "Av. de la Albufera, s/n, Alfafar 46910",
                  "postal_code": "46910", "source": CARREFOUR_STORE_URL},
        "source_type": "folleto Carrefour Valencia; tienda hipermercado Alfafar",
        "validity": "2026-12-11/2026-12-28",
    }
    try:
        result.update(extract_pdf(CARREFOUR_FLYER_PDF, "PDF público del folleto Carrefour 3x2 Valencia"))
        result["store_linkage"] = "La ficha oficial identifica Alfafar como hipermercado; el catálogo semanal de Valencia se publica para la provincia. Confirmar excepciones de producto en tienda."
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result


def main():
    report = {
        "postal_code": POSTAL_CODE,
        "generated_at": datetime.now().astimezone().isoformat(),
        "carrefour": extract_carrefour(),
        "dia": extract_dia(),
        "policy": "Las ofertas de folleto son evidencia de promoción en el ámbito indicado, no prueba de stock en estantería. Excluir precios Club Dia del precio general y marcar restricciones. No usar OCR ni precios online como sustituto.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for chain in ("carrefour", "dia"):
        item = report[chain]
        products = item.get("products_with_price_text", [])
        matched = [p for p in products if p.get("matched_queries")]
        print(f"{chain}: {item['status']}; pages={len(item.get('pages', []))}; price_blocks={len(products)}; matched_blocks={len(matched)}")
        print("  sample matches:", [(p["page"], p["matched_queries"], p["price_mentions"][:2]) for p in matched[:12]])
        if item.get("error"):
            print("  ERROR:", item["error"])
    print("Report written to", OUT)


if __name__ == "__main__":
    main()
