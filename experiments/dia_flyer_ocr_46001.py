"""Extrae texto del PDF público del folleto DIA; candidatos diagnósticos, no integración."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import fitz
import requests
import pytesseract
from PIL import Image

POSTAL_CODE = "46001"
STORE_ID = "1671"
STORE_ADDRESS = "Av. de l'Oest, 19, Valencia 46001"
STORE_PAGE = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
FLYER_PAGE = "https://www.kaufino.com/es/dia/dia-folleto-valido-a-partir-del-miercoles-16-12"
PDF_URL = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21537"
OUT = Path("dia-flyer-ocr-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,2}[,.]\d{2})\s*€")
QUERIES = {
    "leche entera": ("leche", "entera"),
    "huevos": ("huevos",),
    "aceite de oliva": ("aceite", "oliva"),
    "arroz": ("arroz",),
    "pasta": ("pasta",),
    "cafe molido": ("cafe", "molido"),
    "pollo": ("pollo",),
    "tomate": ("tomate",),
    "platano": ("banana", "platano"),
    "manzana": ("manzana",),
    "yogur": ("yogur",),
    "queso": ("queso",),
    "atun": ("atun",),
    "agua": ("agua",),
    "azucar": ("azucar",),
}


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in value if unicodedata.category(ch) != "Mn")


def main() -> None:
    report = {
        "chain": "DIA",
        "postal_code": POSTAL_CODE,
        "store_id": STORE_ID,
        "store_address": STORE_ADDRESS,
        "official_store_page": STORE_PAGE,
        "flyer_page": FLYER_PAGE,
        "pdf_url": PDF_URL,
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started",
        "pdf_pages": 0,
        "candidate_matches": [],
        "scope": "chain_flyer; store_stock_unverified",
        "expected_validity": "2026-12-23/2026-12-29",
        "policy": "El folleto de cadena no demuestra stock en la tienda concreta. No publicar como precio local sin validar producto, unidad, promoción, vigencia y disponibilidad.",
    }
    try:
        # Descubrir los enlaces PDF publicados actualmente por DIA, sin adivinar IDs.
        probes = []
        for page_url in (STORE_PAGE, "https://www.dia.es/tiendas/folletos?t=895"):
            probe = requests.get(page_url, headers=HEADERS, timeout=30)
            ids = list(dict.fromkeys(re.findall(r"/download-resources/folleto-pdf/(\\d+)", probe.text)))
            probes.append({
                "url": page_url,
                "http_status": probe.status_code,
                "html_bytes": len(probe.content),
                "pdf_ids": ids,
                "mentions_expected_dates": ("23" in probe.text and "29" in probe.text),
            })
        report["official_page_probes"] = probes
        response = requests.get(PDF_URL, headers=HEADERS, timeout=45)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise RuntimeError(f"La fuente no devolvió PDF (content-type={response.headers.get('content-type')})")
        document = fitz.open(stream=response.content, filetype="pdf")
        report["pdf_pages"] = document.page_count
        report["pdf_bytes"] = len(response.content)
        # Algunos PDF de DIA son escaneos sin capa de texto; intentar OCR de las primeras páginas.
        date_evidence = []
        cover_text = ""
        for page_index in range(min(document.page_count, 4)):
            page = document[page_index]
            page_text = page.get_text("text")
            if not page_text.strip():
                pix = page.get_pixmap(matrix=fitz.Matrix(2.5, 2.5), alpha=False)
                image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                page_text = pytesseract.image_to_string(image, lang="spa+eng", config="--oem 1 --psm 11")
            if page_index == 0:
                cover_text = page_text
            if re.search(r"23\s*[/.-]\s*12", norm(page_text)) and re.search(r"29\s*[/.-]\s*12", norm(page_text)):
                date_evidence.append({"page": page_index + 1, "text": page_text[:700]})
        report["cover_text_preview"] = cover_text[:700]
        report["date_evidence"] = date_evidence
        # Fail closed: no price candidates from a flyer whose dates are not visibly confirmed.
        if not date_evidence:
            raise RuntimeError("El PDF descargado no acredita mediante texto u OCR la vigencia 23/12–29/12/2026; se descarta para evitar precios caducados.")
        for page_index, page in enumerate(document):
            raw_text = page.get_text("text")
            if not raw_text.strip():
                continue
            lines = [re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines() if line.strip()]
            page_norm = norm("\n".join(lines))
            for query, alternatives in QUERIES.items():
                found = [term for term in alternatives if norm(term) in page_norm]
                if not found:
                    continue
                relevant_lines = []
                for index, line in enumerate(lines):
                    line_norm = norm(line)
                    if any(norm(term) in line_norm for term in alternatives):
                        relevant_lines.extend(lines[max(0, index - 1):min(len(lines), index + 4)])
                # Preserve order and remove repeated lines without losing adjacent price context.
                nearby = list(dict.fromkeys(relevant_lines))[:24]
                prices = [m.group(1).replace(",", ".") for line in nearby for m in PRICE_RE.finditer(line)]
                report["candidate_matches"].append({
                    "query": query,
                    "page": page_index + 1,
                    "matched_terms": found,
                    "nearby_text": nearby,
                    "price_tokens_for_manual_review": prices,
                    "review_required": True,
                })
        report["status"] = "pdf_text_extracted_review_required"
        document.close()
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DIA flyer PDF: {report['status']}; pages={report['pdf_pages']}; "
          f"candidates={len(report['candidate_matches'])}")
    for item in report["candidate_matches"][:40]:
        print(f"  p.{item['page']} {item['query']}: prices={item['price_tokens_for_manual_review']}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
