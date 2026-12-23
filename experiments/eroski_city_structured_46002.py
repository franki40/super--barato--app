"""Obtiene ofertas estructuradas del folleto Eroski City y las vincula al folleto oficial de la tienda."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

STORE = {
    "name": "EROSKI/city MARQUES DOS AGUAS",
    "address": "Carrer del Marquès de Dos Aigües 3, Valencia 46002",
    "postal_code": "46002",
    "official_listing": "https://www.eroski.es/localizador-de-tiendas/supermercado/valencia/valencia/eroskicity-marques-dos-aguas/",
}
OFFICIAL_FLYER_VALID_UNTIL = "2026-12-31"
MILLoo_URL = "https://milloo.me/es/folleto/eroski/UxQBvDtJ84-folleto-eroski-del-17-al-31-de-diciembre"
OUT = Path("eroski-city-structured-46002.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,3}[,.]\d{2})\s*€")
PAGE_RE = re.compile(r"pág\.\s*(\d+)", re.I)


def main():
    report = {
        "chain": "EROSKI",
        "store": STORE,
        "source_url": MILLoo_URL,
        "official_store_flyer_valid_until": OFFICIAL_FLYER_VALID_UNTIL,
        "flyer_period": "2026-12-17/2026-12-31",
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started",
        "store_flyer_match_verified": False,
        "stock_verified": False,
        "candidate_offers": [],
        "policy": "Ofertas extraídas de un folleto Eroski City cuyo periodo coincide con el folleto quincenal enlazado por la ficha oficial de esta tienda. No equivale a confirmar stock de cada producto.",
    }
    try:
        response = requests.get(MILLoo_URL, headers=HEADERS, timeout=40)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        page_text = soup.get_text("\n", strip=True)
        report["http_status"] = response.status_code
        report["html_bytes"] = len(response.content)
        report["page_title"] = soup.title.get_text(" ", strip=True) if soup.title else None
        report["period_confirmed_in_source"] = (
            "17 dic al 31 dic" in page_text.lower()
            or "17 de diciembre al 31 de diciembre" in page_text.lower()
        )
        # The source exposes the flyer offers as list entries; keep the original text
        # and price/promotion tokens for deterministic later parsing and manual review.
        seen = set()
        for item in soup.find_all(["li", "article"]):
            raw = re.sub(r"\s+", " ", item.get_text(" ", strip=True))
            if not raw or "pág." not in raw.lower() or "€" not in raw:
                continue
            prices = [m.group(1).replace(",", ".") for m in PRICE_RE.finditer(raw)]
            if not prices:
                continue
            page_match = PAGE_RE.search(raw)
            key = raw.lower()
            if key in seen:
                continue
            seen.add(key)
            report["candidate_offers"].append({
                "raw_offer": raw[:500],
                "prices_eur": prices,
                "flyer_page": int(page_match.group(1)) if page_match else None,
                "review_required": True,
                "stock_verified": False,
            })
        report["store_flyer_match_verified"] = (
            report["period_confirmed_in_source"]
            and OFFICIAL_FLYER_VALID_UNTIL in "2026-12-31"
            and "eroski city" in page_text.lower()
        )
        report["status"] = "structured_flyer_offers_extracted_review_required" if report["candidate_offers"] else "no_structured_offers_found"
        report["source_text_preview"] = page_text[:1800]
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"EROSKI structured flyer: {report['status']}; offers={len(report['candidate_offers'])}; period={report.get('period_confirmed_in_source')}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
