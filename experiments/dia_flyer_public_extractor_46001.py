"""Lee ofertas estructuradas del folleto DIA y usa OCR público como alternativa."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, date
from pathlib import Path
from io import BytesIO

import pytesseract
import requests
from PIL import Image
from bs4 import BeautifulSoup

# Permite ejecutar el adaptador real del backend sobre el informe recién extraído.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.buscador_supermercados.dia_flyer import adapt_dia_flyer_report

POSTAL_CODE = "46001"
STORE_ID = "1671"
STORE_ADDRESS = "Av. de l'Oest, 19, Valencia 46001"
STORE_PAGE = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
DIA_STORE_LIST_PAGE = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001"
OFFICIAL_FLYER_PDF = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21576"
FLYER_ID = "21600"  # Folleto oficial DIA 251, edición 30/12/2026–05/01/2027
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


def parse_pack_unit(product_name: str, price_eur: str) -> dict:
    """Normaliza envases; marca como aproximados los pesos/volúmenes variables."""
    text = norm(product_name)
    approximate = bool(re.search(r"\baprox(?:imadamente)?\.?\b", text))
    multi = re.search(r"(?:pack[- ]?)?(\d+)\s*[x×]\s*(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l)\b", text)
    single = re.search(r"(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l)\b", text)
    if multi:
        count = int(multi.group(1))
        amount = float(multi.group(2).replace(",", "."))
        unit = multi.group(3)
        amount *= count
    elif single:
        amount = float(single.group(1).replace(",", "."))
        unit = single.group(2)
    else:
        return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None, "unit_size_is_approximate": approximate}
    if unit in ("g", "kg"):
        kg = amount if unit == "kg" else amount / 1000
        if kg <= 0:
            return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None, "unit_size_is_approximate": approximate}
        return {"unit_size": f"{kg:g} kg", "price_per_unit": round(float(price_eur) / kg, 4), "price_per_unit_unit": "kg", "unit_size_is_approximate": approximate}
    litres = amount if unit == "l" else amount / (1000 if unit == "ml" else 100)
    if litres <= 0:
        return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None, "unit_size_is_approximate": approximate}
    return {"unit_size": f"{litres:g} L", "price_per_unit": round(float(price_eur) / litres, 4), "price_per_unit_unit": "L", "unit_size_is_approximate": approximate}


def extract_structured_offers(report: dict) -> list[dict]:
    offers = []
    pages_read = 0
    products_by_page = {}
    ignored = {"del folleto.", "ver ficha e histórico →"}
    for page_no in range(1, 17):
        url = FLYER_PAGE_TEMPLATE.format(page=page_no)
        response = requests.get(url, headers=HEADERS, timeout=12)
        if response.status_code != 200:
            continue
        pages_read += 1
        soup = BeautifulSoup(response.text, "html.parser")
        text = soup.get_text("\n", strip=True)
        lines = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines() if x.strip()]

        # RadarSuper presenta cada ficha de producto seguida por "Ver ficha e histórico".
        # Se analiza cada bloque por separado para asociar título y precio del mismo producto.
        page_products = []
        page_offers = []
        blocks = []
        current = []
        for line in lines:
            if line.casefold().startswith("ver ficha e histórico"):
                if current:
                    blocks.append(current)
                current = []
            else:
                current.append(line)
        if current:
            blocks.append(current)

        for block in blocks:
            clean = [x for x in block if x.casefold() not in ignored]
            if not clean:
                continue
            # Solo acepta bloques con un único nombre de producto reconocible.
            # Las páginas incluyen cabeceras, navegación y a veces varias fichas juntas;
            # si aparecen dos productos en el mismo bloque, se descarta para no cruzar precios.
            product_hint = re.compile(
                r"\b(?:leche|huevos?|aceite|arroz|pasta|cafe|pollo|pechuga|tomate|"
                r"platano|banana|manzana|yogur|queso|atun|agua|azucar|aceitunas?|"
                r"cerveza|vino|sidra|tostas?|tagliatelle|salami|jamon|cava|fanta|"
                r"chocolate|patatas?|pescado|salmon|gambon|langostino|"
                r"\d+\s?(?:g|kg|ml|cl|l|ud|uds|unidades?)\b)",
                re.I,
            )
            title_candidates = [
                x for x in clean
                if len(x) >= 8
                and product_hint.search(norm(x))
                and not any(token in norm(x) for token in (
                    "carrefour.es", "esta pagina", "avisa cuando",
                    "tu correo", "politica de privacidad", "ver mas"
                ))
                and not PRICE_RE.search(x)
            ]
            # Evita asociar el precio de una ficha con otro producto del mismo bloque.
            unique_titles = list(dict.fromkeys(title_candidates))
            if len(unique_titles) != 1:
                continue
            product_name = unique_titles[0]
            block_text = " ".join(clean)

            promo = re.search(r"En folleto\s+(\d{1,2}[,.]\d{2})\s*€", block_text, re.I)
            same_price = re.search(r"Mismo precio que en tienda\s*\((\d{1,2}[,.]\d{2})\s*€", block_text, re.I)
            if promo:
                price = promo.group(1).replace(",", ".")
                price_type = "flyer_promotion"
            elif same_price:
                price = same_price.group(1).replace(",", ".")
                price_type = "same_as_store_price_reported"
            else:
                price_match = PRICE_RE.search(block_text)
                if not price_match:
                    continue
                price = price_match.group(1).replace(",", ".")
                price_type = "listed_price_review_required"

            page_products.append(product_name)
            normalized_pack = parse_pack_unit(product_name, price)
            page_offers.append({
                "page": page_no,
                "product_name_candidate": product_name,
                "price_eur": price,
                **normalized_pack,
                "price_type": price_type,
                "raw_product_block": block_text[:900],
                "source_url": url,
                "product_price_link_status": "same_page_product_card_review_required",
                "review_required": True,
                "stock_verified": False,
            })

        products_by_page[str(page_no)] = page_products
        offers.extend(page_offers)

    report["structured_pages_read"] = pages_read
    report["products_by_page"] = products_by_page
    return offers

def extract_ocr_candidates(report: dict) -> None:
    for page_no in range(1, 17):
        image_url = IMAGE_PATTERN.format(page=page_no)
        response = requests.get(image_url, headers=HEADERS, timeout=20)
        if response.status_code == 404:
            break
        response.raise_for_status()
        image = Image.open(BytesIO(response.content)).convert("RGB")
        enlarged = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
        text6 = pytesseract.image_to_string(enlarged, lang="spa+eng", config="--oem 1 --psm 6")
        text11 = pytesseract.image_to_string(enlarged, lang="spa+eng", config="--oem 1 --psm 11")
        text = max((text6, text11), key=lambda value: len(value.strip()))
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


def main() -> None:
    report = {
        "chain": "DIA", "postal_code": POSTAL_CODE, "store_id": STORE_ID,
        "store_address": STORE_ADDRESS, "store_page": STORE_PAGE,
        "flyer_page": FLYER_PAGE_TEMPLATE.format(page=1), "flyer_id": FLYER_ID,
        "generated_at": datetime.now().astimezone().isoformat(),
        "status": "not_started", "pages_downloaded": 0, "candidate_matches": [],
        "expected_validity": "2026-12-30/2027-01-05",
        "store_page_mentions_validity": False,
        "store_flyer_association": "official_dia_store_1671_page_and_valencia_postal_listing_cross_check",
        "store_binding_verified": False,
        "stock_verified": False,
        "policy": "Folleto de Valencia asociado por una ficha pública a la tienda 1671; el stock y el precio final en caja no se verifican. Ofertas estructuradas u OCR son candidatas.",
    }
    try:
        store_response = requests.get(STORE_PAGE, headers=HEADERS, timeout=20)
        store_text = norm(re.sub(r"<[^>]+>", " ", store_response.text))
        official_store_response = requests.get(DIA_STORE_LIST_PAGE, headers=HEADERS, timeout=20)
        official_store_text = norm(re.sub(r"<[^>]+>", " ", official_store_response.text))
        report["store_page_http_status"] = store_response.status_code
        report["store_page_mentions_validity"] = ("30 de diciembre" in store_text and "05 de enero" in store_text)
        report["store_page_bytes"] = len(store_response.content)
        report["official_store_list_url"] = DIA_STORE_LIST_PAGE
        report["official_store_list_http_status"] = official_store_response.status_code
        report["official_store_list_confirms_store_and_period"] = (
            "av de l'oest, 19" in official_store_text
            and "30 de diciembre" in official_store_text
            and "05 de enero" in official_store_text
            and "46001" in official_store_text
            and "21576" in official_store_text
        )
        report["official_flyer_pdf"] = OFFICIAL_FLYER_PDF
        # La página directa de la tienda DIA enlaza el PDF oficial 21576.
        # No se considera verificado si la petición automatizada recibe un bloqueo.
        report["official_store_page_links_expected_pdf"] = (
            store_response.status_code == 200
            and "21576" in store_response.text
            and ("30 dic" in store_text or "30 de diciembre" in store_text)
            and ("5 ene" in store_text or "05 de enero" in store_text)
        )
        report["store_binding_verified"] = (
            report["official_store_list_confirms_store_and_period"]
            and report["official_store_page_links_expected_pdf"]
        )
        report["policy"] = (
            "Asociacion folleto-tienda verificada cruzando la ficha de tienda 1671 "
            "con el localizador oficial DIA y el enlace al PDF oficial; el stock "
            "y el precio final en caja no se verifican."
            if report["store_binding_verified"]
            else "Asociacion folleto-tienda no verificada; el stock y el precio final en caja tampoco."
        )
        offers = extract_structured_offers(report)
        report["structured_offers"] = offers
        report["structured_offers"] = [offer for offer in offers if offer.get("price_type") == "flyer_promotion"]
        report["non_promotion_prices_excluded"] = len(offers) - len(report["structured_offers"])
        adapted = adapt_dia_flyer_report(report, as_of=date.today())
        report["adapter_preview"] = {
            "candidate_count": len(adapted["candidates"]),
            "winner_eligible_count": len(adapted["winner_eligible_candidates"]),
            "rejected_count": len(adapted["rejected"]),
            "production_ready": adapted["production_ready"],
            "candidates": adapted["candidates"],
            "rejected": adapted["rejected"],
        }
        if offers:
            report["status"] = "structured_flyer_offers_extracted_review_required"
        else:
            extract_ocr_candidates(report)
            report["status"] = "flyer_images_ocr_review_required" if report["pages_downloaded"] else "no_flyer_images"
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"DIA flyer: {report['status']}; structured={len(report.get('structured_offers', []))}; "
          f"pages={report['pages_downloaded']}; candidates={len(report['candidate_matches'])}")
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
