"""Extracción de folletos vinculados a tiendas físicas (prueba aislada)."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import fitz
import requests
from bs4 import BeautifulSoup

POSTAL_CODE = "46001"
DIA_STORE_URL = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
CARREFOUR_STORE_URL = "https://milloo.me/es/tienda/carrefour/F0MstifV7o-carrefour-alfafar-avenida-de-la-albufera"
OUT = Path("supermercados-folletos-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido",
           "pollo", "tomate", "plátano", "manzana", "yogur", "queso", "atún", "agua", "azúcar")


def get(url):
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response


def clean(text):
    return re.sub(r"\\s+", " ", text or "").strip()


def match_queries(text):
    low = text.casefold()
    return [q for q in QUERIES if all(t in low for t in q.split())]


def extract_dia():
    result = {
        "chain": "DIA",
        "store": {"address": "Av. de l'Oest, 19, Valencia 46001", "store_id": "1671",
                  "postal_code": POSTAL_CODE, "source": DIA_STORE_URL},
        "source_type": "folleto oficial de tienda",
    }
    try:
        page = get(DIA_STORE_URL)
        soup = BeautifulSoup(page.text, "html.parser")
        pdf_link = next((a for a in soup.select("a[href]") if "download-resources/folleto-pdf" in a.get("href", "")), None)
        if not pdf_link:
            raise RuntimeError("No aparece enlace PDF del folleto actual en la ficha de tienda")
        pdf_url = urljoin(DIA_STORE_URL, pdf_link["href"])
        pdf_response = get(pdf_url)
        doc = fitz.open(stream=pdf_response.content, filetype="pdf")
        pages = []
        products = []
        for index, page_obj in enumerate(doc):
            text = clean(page_obj.get_text("text"))
            pages.append({"page": index + 1, "text_chars": len(text)})
            for line in page_obj.get_text("text").splitlines():
                line = clean(line)
                if "€" not in line and not re.search(r"\\d+[,.]\\d{2}\\s*€", line):
                    continue
                if len(line) < 5:
                    continue
                products.append({
                    "page": index + 1, "text": line,
                    "matched_queries": match_queries(line),
                    "price_mentions": re.findall(r"\\d+[,.]\\d{2}\\s*€", line),
                    "promotion_markers": [m for m in ("3x2", "2ª", "segunda unidad", "50%", "70%", "30%", "20%") if m in line.casefold()],
                })
        result.update({
            "status": "extracted" if products else "pdf_downloaded_no_text_prices",
            "flyer_url": pdf_url, "pdf_bytes": len(pdf_response.content),
            "pages": pages, "products_with_price_text": products,
            "extraction_method": "PDF text layer; no OCR or guessed prices",
        })
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result


def extract_carrefour():
    result = {
        "chain": "Carrefour",
        "store": {"address": "Av. de la Albufera, s/n, Alfafar 46910",
                  "postal_code": "46910", "source": "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"},
        "source_type": "folleto asociado a la ficha de tienda; índice público Milloo",
    }
    try:
        page = get(CARREFOUR_STORE_URL)
        soup = BeautifulSoup(page.text, "html.parser")
        flyer_links = []
        for a in soup.select("a[href]"):
            href = urljoin(CARREFOUR_STORE_URL, a.get("href", ""))
            title = clean(a.get_text(" ", strip=True))
            if "/es/folleto/carrefour/" in href and title:
                flyer_links.append({"title": title, "url": href})
        # The store page orders current flyers first. Extract all linked product offers from the first/current flyer.
        if not flyer_links:
            raise RuntimeError("No se encontraron enlaces de folletos vinculados a la tienda")
        current = flyer_links[0]
        flyer_response = get(current["url"])
        flyer_soup = BeautifulSoup(flyer_response.text, "html.parser")
        products = []
        for a in flyer_soup.select("a[href]"):
            title = clean(a.get_text(" ", strip=True))
            if not title or "€" not in title:
                continue
            prices = re.findall(r"\\d+[,.]\\d{2}\\s*€", title)
            if not prices:
                continue
            products.append({
                "text": title, "url": urljoin(current["url"], a["href"]),
                "matched_queries": match_queries(title), "price_mentions": prices,
                "promotion_markers": [m for m in ("3x2", "2ª", "segunda unidad", "50%", "70%", "30%", "20%") if m in title.casefold()],
            })
        result.update({
            "status": "extracted" if products else "flyer_found_no_product_prices",
            "flyer_title": current["title"], "flyer_url": current["url"],
            "available_flyers": flyer_links, "products_with_price_text": products,
            "extraction_method": "structured public flyer page text; prices remain attributed to flyer, not online catalogue",
        })
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result


def main():
    report = {
        "postal_code": POSTAL_CODE,
        "generated_at": datetime.now().astimezone().isoformat(),
        "carrefour": extract_carrefour(),
        "dia": extract_dia(),
        "policy": "Flyer offers are store-linked evidence, not proof of shelf stock. Club-only and online-only offers must be excluded from general physical prices. No OCR guesses.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for chain in ("carrefour", "dia"):
        item = report[chain]
        print(f"{chain}: {item['status']}; flyer={item.get('flyer_title', item.get('flyer_url', 'n/a'))}")
        print("  products with price text:", len(item.get("products_with_price_text", [])))
        print("  relevant query matches:", sum(bool(p.get("matched_queries")) for p in item.get("products_with_price_text", [])))
        if item.get("error"):
            print("  ERROR:", item["error"])
    print("Report written to", OUT)


if __name__ == "__main__":
    main()
