"""Extrae candidatos de precios del folleto Carrefour público asociado a Alfafar.

Fuente: visor público de RadarSuper que reproduce el folleto Carrefour.
No consulta precios online como si fueran precios de tienda física y no verifica stock.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

POSTAL_CODE = "46910"
# La ruta oficial /0001/folletos.e está enlazada desde la ficha de Alfafar,
# pero no se ha verificado que "0001" sea el código interno de tienda.
OFFICIAL_FLYER_ROUTE_ID = "0001"
STORE_ADDRESS = "Avenida de la Albufera, s/n, 46910 Alfafar"
STORE_PAGE = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
OFFICIAL_STORE_FLYER_PAGE = "https://www.carrefour.es/0001/folletos.e"
FLYER_ID = "7930-3x2"
FLYER_TEMPLATE = f"https://radarsuper.com/folletos/carrefour/{FLYER_ID}?pagina={{page}}"
OUT = Path("carrefour-flyer-alfafar.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,3}[,.]\d{2})\s*€")
PRODUCT_HINT = re.compile(
    r"\b(leche|huevo|aceite|arroz|pasta|cafe|pollo|pechuga|tomate|"
    r"platano|banana|manzana|yogur|queso|atun|agua|azucar|aceituna|"
    r"cerveza|vino|sidra|tosta|tagliatelle|salami|jamon|cava|fanta|"
    r"chocolate|patata|pescado|salmon|gambon|langostino|lubina|"
    r"rape|corvina|rodaballo|cochinillo|cordero|pavita|pina|aguacate|"
    r"melon|naranja|kiwi|manzana|turron|gamba|marisco|pulpo|"
    r"\d+\s?(?:g|kg|ml|cl|l|ud|uds|unidades?)\b)",
    re.I,
)
PACK_RE = re.compile(
    r"(?:(\d+)\s*[x×]\s*)?(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l)\b",
    re.I,
)


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold())
    return "".join(ch for ch in value if unicodedata.category(ch) != "Mn")


def pack_unit(name: str, price: float, block: str) -> dict:
    text = norm(name + " " + block)
    # Si el folleto fija el precio por kg/litro, esa base prevalece sobre
    # menciones de caja (p. ej. caja de 2 kg a 8,89 €/kg).
    if re.search(r"\b(?:el kg|por kg|kilo)\b", text):
        return {"unit_size": "1 kg", "price_per_unit": round(price, 4), "price_per_unit_unit": "kg"}
    if re.search(r"\b(?:el litro|por litro)\b", text):
        return {"unit_size": "1 L", "price_per_unit": round(price, 4), "price_per_unit_unit": "L"}
    # No interpretar rangos de peso de piezas (p. ej. 1–3 kg) como envase exacto.
    if re.search(r"\d+(?:[,.]\d+)?\s*[-–]\s*\d+(?:[,.]\d+)?\s*(?:kg|g|ml|cl|l)\b", text):
        return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None}
    match = PACK_RE.search(text)
    if match:
        count = int(match.group(1) or 1)
        # Muchos folletos escriben primero el tamaño y después "Pack 12 unidades"
        # (p. ej. "lata 33 cl Pack 12 unidades"). Contar el contenido completo.
        suffix = text[match.end():match.end() + 55]
        suffix_pack = re.search(
            r"\bpack\s*(\d+)\s*(?:unidades?|uds?|latas?|botellas?)?\b",
            suffix,
        )
        prefix = text[max(0, match.start() - 35):match.start()]
        prefix_pack = re.search(r"\bpack\s*(\d+)\b", prefix)
        if suffix_pack:
            count *= int(suffix_pack.group(1))
        elif prefix_pack and not match.group(1):
            count *= int(prefix_pack.group(1))
        amount = float(match.group(2).replace(",", ".")) * count
        unit = match.group(3).lower()
        if unit in ("g", "kg"):
            kg = amount if unit == "kg" else amount / 1000
            return {"unit_size": f"{kg:g} kg", "price_per_unit": round(price / kg, 4), "price_per_unit_unit": "kg"} if kg > 0 else {}
        litres = amount if unit == "l" else amount / (1000 if unit == "ml" else 100)
        return {"unit_size": f"{litres:g} L", "price_per_unit": round(price / litres, 4), "price_per_unit_unit": "L"} if litres > 0 else {}
    return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None}


def extract_page(html: str, page_no: int, url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]
    # Eliminar navegación y pie de página: contiene preguntas globales como
    # "¿Hay 3x2 o 2x1?" que no son promociones de cada producto.
    footer_markers = (
        "Pregunta sobre este folleto",
        "Resúmenes, mejores ofertas y productos",
        "Pregúntame sobre las ofertas",
        "Resúmeme las mejores ofertas",
        "¿Cuál es el chollo de la semana?",
        "¿Hay 3x2 o 2x1?",
        "Compáralo con otro súper",
        "Enviar Comentarios del folleto",
        "Todavía no hay comentarios",
        "Ver más Ir al foro",
        "Normas de la comunidad",
    )
    for index, line in enumerate(lines):
        if any(marker.casefold() in line.casefold() for marker in footer_markers):
            lines = lines[:index]
            break
    try:
        start = next(i for i, line in enumerate(lines) if "Productos y precios leídos automáticamente" in line)
        lines = lines[start + 1:]
    except StopIteration:
        return []

    # Las fichas terminan en "Ver ficha e histórico". No se mezclan tarjetas.
    blocks, current = [], []
    for line in lines:
        if line.casefold().startswith("ver ficha e histórico"):
            if current:
                blocks.append(current)
            current = []
        else:
            current.append(line)
    if current:
        blocks.append(current)

    offers = []
    for block in blocks:
        block_text = " ".join(block)
        candidates = []
        for line in block:
            clean = line.strip(" •·")
            if len(clean) >= 5 and PRODUCT_HINT.search(norm(clean)) and not PRICE_RE.search(clean):
                if not any(x in norm(clean) for x in (
                    "productos y precios", "ver ficha", "carrefour.es",
                    "en esta pagina", "folleto carrefour", "publicidad",
                    "página del folleto", "productos en esta página",
                    "ofertas de carne y pescado", "fruta, verdura y lácteos",
                    "hay 3x2 o 2x1", "compáralo con otro súper",
                )):
                    candidates.append(clean)
        names = list(dict.fromkeys(candidates))
        if len(names) != 1:
            continue
        prices = [m.group(1).replace(",", ".") for m in PRICE_RE.finditer(block_text)]
        if not prices:
            continue
        # El precio impreso en el folleto es el dato principal. El precio online
        # citado entre paréntesis se conserva aparte y nunca lo sustituye.
        flyer_price = float(prices[-1])
        online_match = re.search(
            r"Mismo precio que en tienda\s*\((\d{1,3}[,.]\d{2})\s*€",
            block_text, re.I,
        )
        promo = None
        if re.search(r"\b3\s*[x×]\s*2\b", block_text, re.I):
            promo = {"type": "3x2", "minimum_quantity": 3, "effective_unit_factor": 2 / 3}
        elif re.search(r"\b2\s*[x×]\s*1\b", block_text, re.I):
            promo = {"type": "2x1", "minimum_quantity": 2, "effective_unit_factor": 0.5}
        elif re.search(r"2ª\s*unidad\s*-?\s*50\s*%", block_text, re.I):
            promo = {"type": "second_unit_50_percent", "minimum_quantity": 2, "effective_unit_factor": 0.75}

        unit = pack_unit(names[0], flyer_price, block_text)
        offers.append({
            "page": page_no,
            "product_name_candidate": names[0],
            "price_eur": round(flyer_price, 2),
            **unit,
            "promotion": promo,
            "online_price_reported": float(online_match.group(1).replace(",", ".")) if online_match else None,
            "price_type": "flyer_price_review_required",
            "raw_product_block": block_text[:1000],
            "source_url": url,
            "product_price_link_status": "same_flyer_page_card_review_required",
            "review_required": True,
            "store_price_verified": False,
            "stock_verified": False,
        })
    return offers



def probe_official_store_flyer(session: requests.Session) -> dict:
    """Comprueba la ruta pública oficial sin intentar sortear bloqueos."""
    try:
        response = session.get(OFFICIAL_STORE_FLYER_PAGE, timeout=18)
        return {
            "http_status": response.status_code,
            "final_url": response.url,
            "content_type": response.headers.get("content-type"),
            "javascript_app_shell": "doesn't work properly without JavaScript" in response.text
                or "enable JavaScript" in response.text,
            "accessible": response.ok,
        }
    except requests.RequestException as exc:
        return {"accessible": False, "error_type": type(exc).__name__, "error": str(exc)[:300]}


def main() -> None:
    report = {
        "chain": "Carrefour",
        "postal_code": POSTAL_CODE,
        "store_code": None,
        "official_store_flyer_route_id": OFFICIAL_FLYER_ROUTE_ID,
        "store_address": STORE_ADDRESS,
        "store_page": STORE_PAGE,
        "official_store_flyer_page": OFFICIAL_STORE_FLYER_PAGE,
        "official_store_flyer_probe": None,
        "flyer_id": FLYER_ID,
        "flyer_page": FLYER_TEMPLATE.format(page=1),
        "generated_at": datetime.now().astimezone().isoformat(),
        "expected_validity": "2026-12-11/2026-12-28",
        "store_flyer_association": "official_store_page_links_to_store_flyer_route_but_extracted_flyer_identity_not_verified",
        "store_binding_verified": False,
        "stock_verified": False,
        "pages_read": 0,
        "structured_offers": [],
        "policy": (
            "Folleto público encontrado en directorios para Carrefour Alfafar; "
            "Los precios del folleto son candidatos; no se confunden con precios "
            "online ni se presume stock o precio final en caja. La ruta oficial " 
            "de folletos de Alfafar se registra aparte; no se ha demostrado que " 
            "este folleto concreto sea el que sirve esa ruta."
        ),
    }
    session = requests.Session()
    session.headers.update(HEADERS)
    report["official_store_flyer_probe"] = probe_official_store_flyer(session)
    try:
        for page_no in range(1, 97):
            url = FLYER_TEMPLATE.format(page=page_no)
            response = session.get(url, timeout=18)
            if response.status_code == 404:
                break
            response.raise_for_status()
            report["pages_read"] += 1
            report["structured_offers"].extend(extract_page(response.text, page_no, url))
            time.sleep(0.12)
        report["status"] = (
            "structured_flyer_candidates_review_required"
            if report["structured_offers"] else "no_structured_flyer_candidates"
        )
    except Exception as exc:
        report["status"] = "partial_or_failed"
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)[:700]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Carrefour Alfafar flyer: {report['status']}; "
        f"pages={report['pages_read']}; offers={len(report['structured_offers'])}"
    )
    if report.get("error"):
        print("ERROR:", report["error"])


if __name__ == "__main__":
    main()
