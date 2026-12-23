"""Lee el folleto DIA vigente desde imágenes públicas; no presupone stock en tienda."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from io import BytesIO

import pytesseract
import requests
from PIL import Image

POSTAL_CODE = "46001"
STORE_ID = "1671"
STORE_ADDRESS = "Av. de l'Oest, 19, Valencia 46001"
STORE_PAGE = "https://radarsuper.com/d/valencia/valencia/dia-valencia-1671"
FLYER_ID = "21548"
FLYER_PAGE = f"https://radarsuper.com/folletos/dia/dia-{FLYER_ID}?pagina=1"
FLYER_PAGE_TEMPLATE = f"https://radarsuper.com/folletos/dia/dia-{FLYER_ID}?pagina={{page}}"
IMAGE_PATTERN = f"https://radarsuper.com/img/s/chain-leaflets/dia/{FLYER_ID}/page-{{page:03d}}.jpg?quality=80&width=1200"
OUT = Path("dia-flyer-ocr-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,2}[,.]\d{2})\s*€")
QUERIES = {
    "leche entera": ("leche", "entera"), "huevos": ("huevos",),
    "aceite de oliva": ("aceite", "oliva"), "arroz": ("arroz",),
    "pasta": ("pasta",), "cafe molido": ("cafe", "molido"),
    "pollo": ("pollo",), "tomate": ("tomate",), "platano": ("platano", "banana"),
    "manzana": ("manzana",), "yogur": ("yogur",), "queso": ("queso",),
    "atun": ("atun",), "agua": ("agua",), "azucar": ("azucar",),
}


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in value if unicodedata.category(ch) != "Mn")


def main() -> None:
    report = {
        "chain": "DIA", "postal_code": POSTAL_CODE, "store_id": STORE_ID,
        "store_address": STORE_ADDRESS, "store_page": STORE_PAGE,
        "flyer_page": FLYER_PAGE, "flyer_id": FLYER_ID,
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started", "pages_downloaded": 0, "candidate_matches": [],
        "expected_validity": "2026-12-23/2026-12-29",
        "store_flyer_association": "third_party_store_listing_reports_same_valencia_edition",
        "stock_verified": False,
        "policy": "Folleto nacional/semanal asociado por una ficha pública a la tienda 1671; el stock y el precio final en caja no se verifican. OCR solo genera candidatos.",
    }
    try:
        store_response = requests.get(STORE_PAGE, headers=HEADERS, timeout=30)
        store_text = store_response.text
        store_norm = norm(re.sub(r"<[^>]+>", " ", store_text))
        report["store_page_http_status"] = store_response.status_code
        report["store_page_mentions_validity"] = ("23 al 29 de diciembre" in store_norm or "23 al 29 de diciembre" in store_text.lower())
        report["store_page_bytes"] = len(store_response.content)
        if store_response.status_code != 200:
            report["store_page_note"] = "La ficha de tienda no se pudo descargar desde el runner; se conserva como referencia pública."

        # Preferir el texto estructurado que acompaña a cada página del folleto.
        structured_offers = []
        structured_pages = 0
        for page_no in range(1, 14):
            page_url = FLYER_PAGE_TEMPLATE.format(page=page_no)
            page_response = requests.get(page_url, headers=HEADERS, timeout=12)
            if page_response.status_code != 200:
                continue
            structured_pages += 1
            soup = BeautifulSoup(page_response.text, "html.parser")
            page_text = soup.get_text("\\n", strip=True)
            marker = "Productos y precios leídos automáticamente de la página"
            if marker not in page_text:
                continue
            section = page_text.split(marker, 1)[1]
            for stop in ("Ir a Carrefour", "Pregunta sobre este folleto", "Comentarios del folleto"):
                if stop in section:
                    section = section.split(stop, 1)[0]
            for line in [re.sub(r"\\s+", " ", x).strip() for x in section.splitlines() if x.strip()]:
                prices = [m.group(1).replace(",", ".") for m in PRICE_RE.finditer(line)]
                if prices and len(line) > 12:
                    structured_offers.append({
                        "page": page_no, "raw_offer": line[:500],
                        "prices_eur": prices, "source_url": page_url,
                        "review_required": True, "stock_verified": False,
                    })
        report["structured_pages_read"] = structured_pages
        report["structured_offers"] = structured_offers
        if structured_offers:
            report["status"] = "structured_flyer_offers_extracted_review_required"
        else:
            for page_no in range(1, 14):
            image_url = IMAGE_PATTERN.format(page=page_no)
            response = requests.get(image_url, headers=HEADERS, timeout=25)
            if response.status_code == 404:
                break
            response.raise_for_status()
            image = Image.open(BytesIO(response.content)).convert("RGB")
            enlarged = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
            text = pytesseract.image_to_string(enlarged, lang="spa+eng", config="--oem 1 --psm 11")
            lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]
            report["pages_downloaded"] += 1
            report.setdefault("page_previews", []).append({
                "page": page_no, "image_url": image_url, "ocr_text": text[:3000]
            })
            page_norm = norm("\n".join(lines))
            for query, terms in QUERIES.items():
                matched = [term for term in terms if norm(term) in page_norm]
                if not matched:
                    continue
                context = []
                for i, line in enumerate(lines):
                    if any(norm(term) in norm(line) for term in terms):
                        context.extend(lines[max(0, i-2):min(len(lines), i+3)])
                context = list(dict.fromkeys(context))[:25]
                prices = [m.group(1).replace(",", ".") for line in context for m in PRICE_RE.finditer(line)]
                report["candidate_matches"].append({
                    "query": query, "page": page_no, "matched_terms": matched,
                    "nearby_text": context, "price_tokens_for_manual_review": prices,
                    "review_required": True,
                })
        report["status"] = "flyer_images_ocr_review_required" if report["pages_downloaded"] else "no_flyer_images"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DIA flyer: {report['status']}; pages={report['pages_downloaded']}; candidates={len(report['candidate_matches'])}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
