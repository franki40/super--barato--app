"""Diagnóstico OCR del folleto público EROSKI/city de Valencia; no integra precios sin validar."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from io import BytesIO
from pathlib import Path

import requests
import pytesseract
from PIL import Image, ImageOps, ImageEnhance

STORE = {
    "name": "EROSKI/city MARQUES DOS AGUAS",
    "address": "Carrer del Marquès de Dos Aigües 3, Valencia 46002",
    "postal_code": "46002",
    "official_store_url": "https://www.eroski.es/tiendas/",
}
# Public image endpoint linked by Eroski's city leaflet index (page 1).
IMAGE_URL = (
    "https://folletos.eroski.es/eroski/supermercados/city/esp/"
    "web-2qdiciembre2026esperoski-folleto-eroski-city-quincenal/"
    "Image.ashx?ImageType=Normal&PageNumber={page}"
)
OUT = Path("eroski-flyer-ocr-46002.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoFlyerResearch/1.0)"}
MAX_PAGES = 32
QUERIES = {
    "leche entera": ("leche", "entera"),
    "huevos": ("huevos",),
    "aceite de oliva": ("aceite", "oliva"),
    "arroz": ("arroz",),
    "pasta": ("pasta",),
    "cafe molido": ("cafe", "molido"),
    "pollo": ("pollo",),
    "tomate": ("tomate",),
    "platano": ("platano",),
    "banana": ("banana",),
    "manzana": ("manzana",),
    "yogur": ("yogur",),
    "queso": ("queso",),
    "atun": ("atun",),
    "agua": ("agua",),
    "azucar": ("azucar",),
}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,3}[,.]\d{2})\s*€")
DATE_RE = re.compile(r"\b(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(20\d{2})\b")

UNIT_PRICE_RE = re.compile(
    r"(?<!\d)(\d{1,3}[,.]\d{2})\s*(?:€\s*)?/\s*(kg|k|l)\b",
    re.I,
)


def extract_tile_unit_price_candidates(tile_text: str, *, page: int, tile: dict, source_url: str) -> list[dict]:
    """Extrae €/kg o €/L solo si nombre y precio aparecen próximos en el OCR."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in tile_text.splitlines() if line.strip()]
    tile_norm = norm(tile_text)
    matched_queries = [
        query for query, terms in QUERIES.items()
        if all(norm(term) in tile_norm for term in terms)
    ]
    if len(matched_queries) != 1:
        return []

    matches = list(UNIT_PRICE_RE.finditer(tile_text))
    unique = {(m.group(1).replace(",", "."), m.group(2).lower()) for m in matches}
    if len(unique) != 1:
        return []
    price, unit = next(iter(unique))
    unit = "kg" if unit in {"kg", "k"} else "L"

    query = matched_queries[0]
    query_terms = [norm(term) for term in QUERIES[query]]
    name_lines = [
        (index, line) for index, line in enumerate(lines)
        if all(term in norm(line) for term in query_terms)
        and not UNIT_PRICE_RE.search(line)
    ]
    price_line_indexes = [
        index for index, line in enumerate(lines)
        if UNIT_PRICE_RE.search(line)
    ]
    if not name_lines or not price_line_indexes:
        return []

    pairs = sorted(
        (abs(name_index - price_index), name_index, name_line, price_index)
        for name_index, name_line in name_lines
        for price_index in price_line_indexes
    )
    line_distance, name_index, name_candidate, price_line_index = pairs[0]
    if line_distance > 2:
        return []
    meaningful_tokens = [
        token for token in re.findall(r"[a-z0-9]+", norm(name_candidate))
        if len(token) > 2
    ]
    if len(set(meaningful_tokens)) < 2:
        return []

    return [{
        "page": page,
        "tile_row": tile.get("row"),
        "tile_column": tile.get("column"),
        "query_category": query,
        "product_name_candidate": name_candidate[:180],
        "name_line_index": name_index,
        "price_line_index": price_line_index,
        "ocr_line_distance": line_distance,
        "displayed_price_per_unit": float(price),
        "price_per_unit_unit": unit,
        "raw_tile_ocr": tile_text[:900],
        "source_url": source_url,
        "identity_status": "category_only_ocr_candidate",
        "unit_price_status": "single_unit_price_token_adjacent_to_name",
        "review_required": True,
        "store_price_verified": False,
        "stock_verified": False,
    }]



def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in value if unicodedata.category(ch) != "Mn")


def main():
    report = {
        "chain": "EROSKI",
        "store": STORE,
        "source_type": "imágenes públicas del folleto EROSKI/city",
        "image_url_template": IMAGE_URL,
        "generated_at": datetime.now().astimezone().isoformat(),
        "expected_validity": "2026-12-17/2026-12-31",
        "official_store_flyer_valid_until": "2026-12-31",
        "official_store_listing": "https://www.eroski.es/localizador-de-tiendas/supermercado/valencia/valencia/eroskicity-marques-dos-aguas/",
        "status": "not_started",
        "pages": [],
        "candidate_matches": [],
        "unit_price_candidates": [],
        "validity_dates_found": [],
        "store_price_verified": False,
        "policy": "El folleto se usa como fuente de candidatos. No se asigna a tienda física ni al comparador hasta verificar vigencia, producto, unidad, promoción y aplicación a la tienda.",
    }
    try:
        session = requests.Session()
        session.headers.update(HEADERS)
        consecutive_missing = 0
        for page_no in range(1, MAX_PAGES + 1):
            url = IMAGE_URL.format(page=page_no)
            response = session.get(url, timeout=40)
            if response.status_code in (403, 404):
                report["pages"].append({"page": page_no, "http_status": response.status_code, "status": "unavailable"})
                consecutive_missing += 1
                if page_no > 1 and consecutive_missing >= 2:
                    break
                continue
            response.raise_for_status()
            if not response.headers.get("content-type", "").lower().startswith("image/"):
                report["pages"].append({
                    "page": page_no, "http_status": response.status_code,
                    "content_type": response.headers.get("content-type"),
                    "status": "not_an_image",
                })
                consecutive_missing += 1
                if page_no > 1 and consecutive_missing >= 2:
                    break
                continue
            consecutive_missing = 0
            image = Image.open(BytesIO(response.content)).convert("RGB")
            # OCR por mosaicos: las páginas contienen varios anuncios independientes.
            # Leer cada zona por separado mejora la asociación espacial de nombres y precios.
            gray = ImageOps.grayscale(image)
            enlarged = gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS)
            enlarged = ImageEnhance.Contrast(enlarged).enhance(2.2)
            enlarged = ImageEnhance.Sharpness(enlarged).enhance(1.6)
            tile_records = []
            tile_texts = []
            width, height = enlarged.size
            # 2 columnas x 3 filas con solape del 8% para no cortar rótulos.
            for row in range(3):
                for col in range(2):
                    left = max(0, int(col * width / 2 - width * 0.04))
                    upper = max(0, int(row * height / 3 - height * 0.04))
                    right = min(width, int((col + 1) * width / 2 + width * 0.04))
                    lower = min(height, int((row + 1) * height / 3 + height * 0.04))
                    tile = enlarged.crop((left, upper, right, lower))
                    tile_text = pytesseract.image_to_string(tile, lang="spa+eng", config="--oem 1 --psm 6")
                    tile_texts.append(tile_text)
                    tile_records.append({
                        "row": row + 1, "column": col + 1,
                        "ocr_text_length": len(tile_text.strip()),
                        "ocr_preview": tile_text[:1100],
                    })
            text = "\n".join(tile_texts)
            for tile_record, tile_text in zip(tile_records, tile_texts):
                report["unit_price_candidates"].extend(
                    extract_tile_unit_price_candidates(
                        tile_text, page=page_no, tile=tile_record, source_url=url
                    )
                )
            clean_lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]
            dates = ["/".join(m.groups()) for m in DATE_RE.finditer(text)]
            report["validity_dates_found"].extend(dates)
            page_record = {
                "page": page_no,
                "http_status": response.status_code,
                "image_bytes": len(response.content),
                "image_size": list(image.size),
                "ocr_text_length": len(text),
                "ocr_tiles": tile_records,
                "ocr_preview": text[:2600],
                "dates": dates,
            }
            report["pages"].append(page_record)
            for i, line in enumerate(clean_lines):
                around = " | ".join(clean_lines[max(0, i-2):min(len(clean_lines), i+3)])
                around_norm = norm(around)
                for query, terms in QUERIES.items():
                    if all(norm(term) in around_norm for term in terms):
                        prices = [m.group(1).replace(",", ".") for m in PRICE_RE.finditer(around)]
                        report["candidate_matches"].append({
                            "query": query,
                            "page": page_no,
                            "ocr_context": around[:700],
                            "price_tokens": prices,
                            "review_required": True,
                            "source_url": url,
                        })
        report["candidate_matches"] = list({
            (x["query"], x["page"], x["ocr_context"]): x
            for x in report["candidate_matches"]
        }.values())
        report["validity_dates_found"] = list(dict.fromkeys(report["validity_dates_found"]))
        if any(p.get("image_bytes") for p in report["pages"]):
            report["status"] = "images_downloaded_ocr_completed_review_required"
        else:
            report["status"] = "no_flyer_images_accessible"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"EROSKI flyer OCR: {report['status']}; pages={sum(1 for p in report['pages'] if p.get('image_bytes'))}; candidates={len(report['candidate_matches'])}")
    for item in report["candidate_matches"][:30]:
        print(f"  p.{item['page']} {item['query']}: {item['price_tokens']} — {item['ocr_context'][:150]}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
