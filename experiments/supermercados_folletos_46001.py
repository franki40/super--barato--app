"""Extracción de ofertas de folletos vinculados a tiendas físicas (prueba aislada)."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

POSTAL_CODE = "46001"
DIA_STORE_URL = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
DIA_PDF_URL = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21501"
CARREFOUR_STORE_URL = "https://milloo.me/es/tienda/carrefour/F0MstifV7o-carrefour-alfafar-avenida-de-la-albufera"
OUT = Path("supermercados-folletos-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido",
           "pollo", "tomate", "plátano", "manzana", "yogur", "queso", "atún", "agua", "azúcar")
PRICE_RE = re.compile(r"\\d{1,4}[,.]\\d{2}\\s*€")


def get(url):
    response = requests.get(url, headers=HEADERS, timeout=35)
    response.raise_for_status()
    return response


def clean(text):
    return re.sub(r"\\s+", " ", text or "").strip()


def match_queries(text):
    low = clean(text).casefold()
    found = []
    for query in QUERIES:
        if all(re.search(r"(?<!\\w)" + re.escape(token) + r"(?!\\w)", low) for token in query.split()):
            if query == "pasta" and any(x in low for x in ("dentífr", "dental", "pasta de dientes")):
                continue
            found.append(query)
    return found


def extract_carrefour():
    result = {
        "chain": "Carrefour",
        "store": {"address": "Av. de la Albufera, s/n, Alfafar 46910",
                  "postal_code": "46910",
                  "source": "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"},
        "source_type": "folletos enlazados desde ficha de tienda Alfafar en Milloo",
    }
    try:
        page = get(CARREFOUR_STORE_URL)
        soup = BeautifulSoup(page.text, "html.parser")
        flyers, seen = [], set()
        for a in soup.select("a[href]"):
            href = urljoin(CARREFOUR_STORE_URL, a.get("href", ""))
            title = clean(a.get_text(" ", strip=True))
            if "/es/folleto/carrefour/" in href and title and href not in seen:
                seen.add(href)
                flyers.append({"title": title, "url": href})
        if not flyers:
            raise RuntimeError("La ficha de tienda no expone enlaces de folletos")
        # Prefer the currently active flyer by its date range, not by arbitrary link order.
        today = datetime.now().date()
        dated = []
        for flyer in flyers:
            m = re.search(r"del (\\d{1,2}) al (\\d{1,2}) de diciembre", flyer["title"], re.I)
            if m:
                start, end = map(int, m.groups())
                from datetime import date
                active = date(today.year, 12, start) <= today <= date(today.year, 12, end)
                dated.append((active, start, flyer))
        current = next((x[2] for x in dated if x[0]), flyers[0])
        flyer_page = get(current["url"])
        flyer_soup = BeautifulSoup(flyer_page.text, "html.parser")
        offers, seen_offers = [], set()
        for a in flyer_soup.select("a[href]"):
            text = clean(a.get_text(" ", strip=True))
            href = urljoin(current["url"], a.get("href", ""))
            if not text or href in seen_offers:
                continue
            prices = PRICE_RE.findall(text)
            promo = [m for m in ("3x2", "2x1", "2ª unidad", "segunda unidad", "50%", "70%", "30%", "25%", "20%") if m in text.casefold()]
            # Product offer rows carry a price, or an explicit promotion with a product description.
            if not prices and not promo:
                continue
            if len(text) < 8:
                continue
            seen_offers.add(href)
            offers.append({
                "text": text[:900], "url": href,
                "matched_queries": match_queries(text),
                "price_mentions": prices,
                "promotion_markers": promo,
                "page_number": (re.search(r"pág\\.?\\s*(\\d+)", text, re.I).group(1)
                                if re.search(r"pág\\.?\\s*(\\d+)", text, re.I) else None),
            })
        result.update({
            "status": "extracted" if offers else "flyer_found_no_offer_rows",
            "flyer_title": current["title"], "flyer_url": current["url"],
            "available_flyers": flyers, "offers": offers,
            "relevant_offer_count": sum(bool(x["matched_queries"]) for x in offers),
            "extraction_method": "structured offer links and visible text on store-linked flyer page",
            "store_linkage": "El folleto se lista en la ficha Milloo de Carrefour Alfafar; confirmar condiciones en el folleto y en caja.",
        })
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result


def extract_dia():
    # The official page verifies the exact store and active flyer period, but its PDF
    # endpoint currently closes automated connections. Do not substitute online prices.
    return {
        "chain": "DIA",
        "store": {"address": "Av. de l'Oest, 19, Valencia 46001",
                  "store_id": "1671", "postal_code": POSTAL_CODE, "source": DIA_STORE_URL},
        "source_type": "folleto oficial asociado a la tienda",
        "flyer_url": DIA_PDF_URL,
        "validity": "2026-12-16/2026-12-22",
        "status": "flyer_confirmed_prices_not_extracted",
        "note": "La ficha oficial confirma el folleto y sus fechas, pero el endpoint PDF no permite descargar el documento desde el entorno automatizado. No se asignan precios del catálogo online al folleto físico.",
        "offers": [],
    }


def main():
    report = {
        "postal_code": POSTAL_CODE,
        "generated_at": datetime.now().astimezone().isoformat(),
        "carrefour": extract_carrefour(),
        "dia": extract_dia(),
        "policy": "El folleto vinculado acredita una promoción publicada, no stock en estantería. No mezclar precios online, ofertas Club ni precios sin fecha. Los precios efectivos de multi-compra se calculan solo cuando la mecánica y el número de unidades están claros.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for chain in ("carrefour", "dia"):
        item = report[chain]
        offers = item.get("offers", [])
        matched = [x for x in offers if x.get("matched_queries")]
        print(f"{chain}: {item['status']}; offers={len(offers)}; relevant={len(matched)}")
        print("  sample:", [(x.get("text", "")[:100], x.get("price_mentions", []), x.get("matched_queries", [])) for x in matched[:12]])
        if item.get("error"):
            print("  ERROR:", item["error"])
    print("Report written to", OUT)


if __name__ == "__main__":
    main()
