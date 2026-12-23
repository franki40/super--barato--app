"""Descarga páginas públicas del folleto Eroski City y extrae candidatos mediante OCR."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import pytesseract
import requests
from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO

STORE = {
    "name": "EROSKI/city MARQUES DOS AGUAS",
    "address": "Carrer del Marquès de Dos Aigües 3, Valencia 46002",
    "postal_code": "46002",
    "official_listing": "https://www.eroski.es/localizador-de-tiendas/supermercado/valencia/valencia/eroskicity-marques-dos-aguas/",
}
PERIOD = "2026-12-17/2026-12-31"
SOURCE_PAGE = "https://online-ofertas.es/eroski-folleto-del-17-12-2026-al-31-12-2026"
OUT = Path("eroski-city-structured-46002.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,3}[,.]\d{2})\s*€", re.I)


def main():
    report = {
        "chain": "EROSKI",
        "store": STORE,
        "source_url": SOURCE_PAGE,
        "flyer_period": PERIOD,
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started",
        "store_flyer_type_period_match": True,
        "stock_verified": False,
        "candidate_offers": [],
        "pages": [],
        "policy": "El folleto Eroski City coincide en formato y vigencia con el folleto quincenal enlazado por la ficha oficial de la tienda. No confirma existencias de cada producto. OCR genera candidatos que requieren revisión.",
    }
    try:
        response = requests.get(SOURCE_PAGE, headers=HEADERS, timeout=35)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        text = soup.get_text("\n", strip=True)
        report["source_http_status"] = response.status_code
        report["source_title"] = soup.title.get_text(" ", strip=True) if soup.title else None
        report["period_confirmed"] = "17/12/2026" in text and "31/12/2026" in text
        image_match = re.search(r'(https://online-ofertas\.es/wp-content/plugins/images/eroski/[^"\']+/page_001\.webp)', response.text)
        if not image_match:
            raise RuntimeError("La página pública no expone la imagen page_001.webp esperada")
        first_image = image_match.group(1)
        report["image_pattern"] = re.sub(r"page_001\.webp$", "page_{page:03d}.webp", first_image)

        for page_no in range(1, 13):
            image_url = report["image_pattern"].format(page=page_no)
            img_response = requests.get(image_url, headers=HEADERS, timeout=25)
            if img_response.status_code == 404:
                break
            img_response.raise_for_status()
            image = Image.open(BytesIO(img_response.content)).convert("RGB")
            enlarged = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
            text_block = pytesseract.image_to_string(enlarged, lang="spa+eng", config="--oem 1 --psm 6")
            text_sparse = pytesseract.image_to_string(enlarged, lang="spa+eng", config="--oem 1 --psm 11")
            ocr_text = max((text_block, text_sparse), key=lambda value: len(value.strip()))
            lines = [re.sub(r"\s+", " ", line).strip() for line in ocr_text.splitlines() if line.strip()]
            report["pages"].append({
                "page": page_no,
                "image_url": image_url,
                "http_status": img_response.status_code,
                "width": image.width,
                "height": image.height,
                "ocr_text": ocr_text[:5000],
            })
            for idx, line in enumerate(lines):
                if not PRICE_RE.search(line):
                    continue
                context = " | ".join(lines[max(0, idx-2):min(len(lines), idx+3)])
                prices = [m.group(1).replace(",", ".") for m in PRICE_RE.finditer(context)]
                report["candidate_offers"].append({
                    "page": page_no,
                    "context": context[:600],
                    "prices_eur": prices,
                    "review_required": True,
                    "stock_verified": False,
                })

        report["status"] = "ocr_candidates_extracted_review_required" if report["candidate_offers"] else "images_downloaded_no_price_candidates"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"EROSKI City flyer: {report['status']}; pages={len(report['pages'])}; candidates={len(report['candidate_offers'])}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
