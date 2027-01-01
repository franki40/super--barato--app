"""Extrae candidatos de precios del folleto Carrefour público asociado a Alfafar.

Fuente: visor público de RadarSuper que reproduce el folleto Carrefour.
No consulta precios online como si fueran precios de tienda física y no verifica stock.
"""
from __future__ import annotations

import json
import re
from io import BytesIO
import time
import unicodedata
from datetime import datetime
from urllib.parse import urljoin, urlparse
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from PIL import Image
import pytesseract
from pytesseract import Output

POSTAL_CODE = "46910"
# La ficha oficial de Alfafar enlaza directamente con /0001/folletos.e.
# Se verifica esa relación; el contenido del folleto sigue requiriendo JS y
# no se puede confirmar automáticamente qué edición concreta carga la ruta.
OFFICIAL_FLYER_ROUTE_ID = "0001"
STORE_ADDRESS = "Avenida de la Albufera, s/n, 46910 Alfafar"
STORE_PAGE = "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"
OFFICIAL_STORE_FLYER_PAGE = "https://www.carrefour.es/0001/folletos.e"
FLYER_ID = "8151-3x2"
FLYER_IMAGE_ID = "8151"
FLYER_PAGE_COUNT = 84
FLYER_TEMPLATE = f"https://radarsuper.com/folletos/carrefour/{FLYER_ID}?pagina={{page}}"
# Respaldo público Kimbino para contrastar páginas alimentarias con datos incompletos
# o JPG no disponibles en RadarSuper. URLs revisadas visualmente.
KIMBINO_FALLBACK_IMAGES = {
    # Páginas revisadas para contrastar pesos/precios por kg y litro.
    6: "https://eu.kimbicdn.com/es/data/2/100272/5.jpg?t=1798527884",
    9: "https://eu.kimbicdn.com/es/data/2/100272/8.jpg?t=1798527884",
    11: "https://eu.kimbicdn.com/es/data/2/100272/10.jpg?t=1798527884",
    22: "https://eu.kimbicdn.com/es/data/2/100272/21.jpg?t=1798527884",
    # Páginas adicionales cuyo JPG no está disponible en RadarSuper.
    38: "https://eu.kimbicdn.com/es/data/2/100272/37.jpg?t=1798527884",
    40: "https://eu.kimbicdn.com/es/data/2/100272/39.jpg?t=1798527884",
}
OUT = Path("carrefour-flyer-alfafar.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
PRICE_RE = re.compile(r"(?<!\d)(\d{1,3}[,.]\d{2})\s*€")
GROCERY_HINT = re.compile(
    r"\b(leche|huevo|aceite|arroz|pasta|cafe|pollo|pechuga|tomate|platano|banana|"
    r"manzana|yogur|queso|atun|agua|azucar|aceituna|cerveza|vino|sidra|tosta|"
    r"salami|jamon|cava|chocolate|patata|pescado|salmon|gambon|langostino|"
    r"turron|gamba|marisco|pulpo|cordero|pavo|pavita|panettone|panecillo|"
    r"pizza|barrita|krissia|mejillon|ensalada|fruta|verdura|"
    r"lubina|rape|corvina|rodaballo|cochinillo|aguacate|melon|naranja|kiwi)\b",
    re.I,
)

PRODUCT_HINT = re.compile(
    r"\b(leche|huevo|aceite|arroz|pasta|cafe|pollo|pechuga|tomate|"
    r"platano|banana|manzana|yogur|queso|atun|agua|azucar|aceituna|"
    r"cerveza|vino|sidra|tosta|tagliatelle|salami|jamon|cava|fanta|"
    r"chocolate|patata|pescado|salmon|gambon|langostino|lubina|"
    r"rape|corvina|rodaballo|cochinillo|cordero|pavita|pina|aguacate|"
    r"pomelo|mandarina|alcachofa|"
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
    # Evitar convertir especificaciones técnicas o gramajes de papel en
    # cantidades de alimento: "5G" en móviles y "75 g" en folios no son
    # contenido neto comparable por kg.
    name_norm = norm(name)
    if re.search(r"\b(?:smartphone|movil|telefono|redmi|iphone|galaxy)\b", name_norm):
        return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None}
    if re.search(r"\b(?:folios?|papel|hojas?\s+a4|din\s*a4)\b", name_norm):
        return {"unit_size": None, "price_per_unit": None, "price_per_unit_unit": None}
    text = norm(name + " " + block)
    # OCR confunde a veces la L final de "1L" con una I mayúscula.
    text = re.sub(r"(?<=\d)i\b", "l", text)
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
    # Si el envase solo indica número de unidades (p. ej. 24 porciones,
    # 30 cápsulas o 136 pañales), comparar por unidad individual.
    count_match = re.search(
        r"\bpack\s*(\d+)\s*(?:unidades?|uds?|capsulas?|panales?)\b",
        text,
    )
    if count_match:
        count = int(count_match.group(1))
        if count > 0:
            return {
                "unit_size": f"{count} unidades",
                "price_per_unit": round(price / count, 4),
                "price_per_unit_unit": "unidad",
            }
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
        prices = [float(m.group(1).replace(",", ".")) for m in PRICE_RE.finditer(block_text)]
        if not prices:
            continue
        # El precio impreso en el folleto es el dato principal. El precio online
        # citado entre paréntesis se conserva aparte y nunca lo sustituye.
        online_match = re.search(
            r"Mismo precio que en tienda\s*\((\d{1,3}[,.]\d{2})\s*€",
            block_text, re.I,
        )
        if len(prices) == 1:
            flyer_price = prices[0]
        elif online_match and len(prices) == 2:
            online_value = float(online_match.group(1).replace(",", "."))
            flyer_candidates = [value for value in prices if abs(value-online_value) > 0.001]
            flyer_price = flyer_candidates[0] if len(flyer_candidates) == 1 else prices[-1]
        else:
            # Una ficha con varios importes puede mezclar productos distintos.
            # Sin asociación inequívoca nombre/precio, se descarta completa.
            continue
        promo = None
        if re.search(r"\b3\s*[x×]\s*2\b", block_text, re.I):
            promo = {"type": "3x2", "minimum_quantity": 3, "discount_rule": "lowest_price_free", "effective_unit_factor": None}
        elif re.search(r"\b2\s*[x×]\s*1\b", block_text, re.I):
            promo = {"type": "2x1", "minimum_quantity": 2, "discount_rule": "lowest_price_free", "effective_unit_factor": None}
        elif re.search(r"2(?:ª|a)\s*unidad\s*-?\s*50\s*%", block_text, re.I):
            promo = {"type": "second_unit_50_percent", "minimum_quantity": 2, "discount_rule": "50_percent_on_lower_priced_second_unit", "effective_unit_factor": None}

        unit = pack_unit(names[0], flyer_price, block_text)
        offers.append({
            "page": page_no,
            "product_name_candidate": names[0],
            "price_eur": round(flyer_price, 2),
            **unit,
            "promotion": promo,
            "effective_price": None,
            "effective_price_per_unit": None,
            "effective_price_requires_basket": bool(promo),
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




def ocr_image_lines(image_bytes: bytes) -> list[dict]:
    """Devuelve líneas OCR con coordenada vertical para asociar promociones."""
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    data = pytesseract.image_to_data(
        image, lang="spa+eng", config="--psm 6", output_type=Output.DICT
    )
    grouped: dict[tuple[int, int, int], list[tuple[str, int, int]]] = {}
    for i, raw in enumerate(data["text"]):
        word = str(raw).strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        grouped.setdefault(key, []).append((
            word, int(data["top"][i]), int(data["left"][i])
        ))
    lines = []
    for words in grouped.values():
        lines.append({
            "text": " ".join(item[0] for item in words),
            "top": round(sum(item[1] for item in words) / len(words)),
            "left": min(item[2] for item in words),
        })
    return sorted(lines, key=lambda item: (item["top"], item["left"]))


def attach_image_promotions(offers: list[dict], ocr_lines: list[dict]) -> dict:
    """Asocia distintivos a una sola oferta y devuelve diagnóstico auditable."""
    promo_lines = []
    for line in ocr_lines:
        text = norm(str(line.get("text", "")))
        if len(text) > 70 or re.search(r"chequeahorro|acumul|proximo cheque", text):
            continue
        if re.search(r"\b3\s*[x×]\s*2\b|\b2\s*[x×]\s*1\b|2(?:ª|a)\s*unidad|segunda\s*unidad|comprando\s*[23]\b", text, re.I):
            promo_lines.append(line)

    def distance(left: dict, right: dict) -> float:
        dy = int(left["top"]) - int(right["top"])
        dx = int(left["left"]) - int(right["left"])
        # Las líneas OCR "Comprando 3..." pueden abarcar varias columnas;
        # su borde izquierdo no representa la posición real de la promoción.
        context = norm(str(left.get("text", "")) + " " + str(right.get("text", "")))
        if re.search(r"\bcomprando\s*[23]\b", context):
            dx *= 0.35
        return (dx * dx + dy * dy) ** 0.5

    identified = []
    for offer in offers:
        name_tokens = {
            token for token in re.findall(r"[a-z0-9]+", norm(offer["product_name_candidate"]))
            if len(token) > 2 and token not in {"carrefour", "extra", "classic", "mercado"}
        }
        matches = []
        for line in ocr_lines:
            tokens = set(re.findall(r"[a-z0-9]+", norm(str(line.get("text", "")))))
            overlap = len(name_tokens & tokens)
            if name_tokens and overlap:
                matches.append((overlap / len(name_tokens), overlap, line))
        if not matches:
            continue
        matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
        score, overlap, name_line = matches[0]
        if score >= 0.25:
            identified.append((offer, name_line, score, overlap))

    diagnostics = {
        "offer_count": len(offers),
        "promo_lines": promo_lines[:20],
        "identified_products": [
            {
                "name": offer.get("product_name_candidate"),
                "name_line": name_line.get("text"),
                "name_top": name_line.get("top"),
                "name_left": name_line.get("left"),
                "token_score": round(score, 3),
                "token_overlap": overlap,
            }
            for offer, name_line, score, overlap in identified[:20]
        ],
        "assignments": [],
    }

    used_promo_lines = set()
    for offer, name_line, score, overlap in identified:
        if not promo_lines:
            diagnostics["assignments"].append({
                "product": offer.get("product_name_candidate"),
                "status": "no_promotion_badge_detected",
            })
            continue
        ranked = sorted(
            ((distance(line, name_line), idx, line) for idx, line in enumerate(promo_lines)),
            key=lambda item: item[0],
        )
        nearest_distance, promo_idx, nearest = ranked[0]
        competitor_distances = [
            distance(nearest, other_line)
            for other_offer, other_line, _, _ in identified
            if other_offer is not offer
        ]
        if promo_idx in used_promo_lines:
            status = "badge_already_used"
        elif nearest_distance > (
            260 if re.search(r"\bcomprando\s*[23]\b", norm(str(nearest.get("text", ""))))
            else 180
        ):
            status = "badge_too_far"
        elif competitor_distances and min(competitor_distances) <= nearest_distance:
            status = "another_product_is_closer"
        else:
            status = "candidate_badge_assigned"

        record = {
            "product": offer.get("product_name_candidate"),
            "name_line": name_line.get("text"),
            "badge_line": nearest.get("text"),
            "distance_px": round(nearest_distance, 1),
            "badge_top": nearest.get("top"),
            "badge_left": nearest.get("left"),
            "status": status,
        }
        if status != "candidate_badge_assigned":
            diagnostics["assignments"].append(record)
            continue

        # La frase "Comprando 3..." suele estar a la izquierda del precio
        # total de tres unidades; ampliar solo este contexto evita perderlo.
        horizontal_limit = 420 if re.search(
            r"\bcomprando\s*[23]\b", norm(str(nearest.get("text", "")))
        ) else 260
        promo_text = " ".join(
            str(line["text"]) for line in ocr_lines
            if abs(int(line["top"]) - int(nearest["top"])) <= 190
            and abs(int(line["left"]) - int(nearest["left"])) <= horizontal_limit
        )
        promo_norm = norm(promo_text)
        if re.search(r"chequeahorro|acumul|proximo cheque", promo_norm):
            record["status"] = "deferred_benefit_excluded"
            diagnostics["assignments"].append(record)
            continue

        promotion = None
        if re.search(r"\b3\s*[x×]\s*2\b", promo_norm):
            promotion = {"type": "3x2", "minimum_quantity": 3, "discount_rule": "lowest_price_free", "effective_unit_factor": 2 / 3}
        elif re.search(r"\b2\s*[x×]\s*1\b", promo_norm):
            promotion = {"type": "2x1", "minimum_quantity": 2, "discount_rule": "lowest_price_free", "effective_unit_factor": 0.5}
        elif re.search(r"\bcomprando\s*3\b", promo_norm):
            # Algunos folletos no imprimen "3x2": expresan el precio total
            # de las tres unidades. Solo lo clasificamos como 3x2 si ese total
            # equivale, con tolerancia, al precio de dos unidades normales.
            total_match = re.search(r"\b3\s*unidades?\s*([0-9]+(?:[,.][0-9]{1,2})?)\s*€", promo_norm)
            unit_match = re.search(r"la unidad sale a\s*([0-9]+(?:[,.][0-9]{1,2})?)", promo_norm)
            regular_price = float(offer.get("price_eur") or 0)
            total_price = float(total_match.group(1).replace(",", ".")) if total_match else None
            stated_unit_price = float(unit_match.group(1).replace(",", ".")) if unit_match else None
            factor = None
            if regular_price > 0 and total_price is not None:
                candidate_factor = (total_price / 3) / regular_price
                if abs(candidate_factor - (2 / 3)) <= 0.035:
                    factor = 2 / 3
            if regular_price > 0 and stated_unit_price is not None:
                candidate_factor = stated_unit_price / regular_price
                if abs(candidate_factor - (2 / 3)) <= 0.035:
                    factor = 2 / 3
            if factor is not None:
                promotion = {"type": "3x2", "minimum_quantity": 3, "discount_rule": "lowest_price_free", "effective_unit_factor": factor}
        else:
            second = re.search(r"(?:(?:2ª|2a|segunda))\s*unidad.{0,45}?(\d{1,2})\s*%", promo_norm)
            if second:
                discount = int(second.group(1))
                promotion = {
                    "type": f"second_unit_{discount}_percent",
                    "minimum_quantity": 2,
                    "discount_rule": "discount_on_lower_priced_second_unit",
                    "discount_percent": discount,
                    "effective_unit_factor": 1 - discount / 200,
                }
        if not promotion:
            record["status"] = "badge_context_has_no_supported_promotion"
            record["context"] = promo_text[:300]
            diagnostics["assignments"].append(record)
            continue

        used_promo_lines.add(promo_idx)
        factor = promotion.get("effective_unit_factor")
        offer["promotion"] = promotion
        offer["effective_price"] = (
            round(float(offer["price_eur"]) * factor, 2)
            if factor is not None else None
        )
        base_unit_price = offer.get("price_per_unit")
        offer["effective_price_per_unit"] = (
            round(float(base_unit_price) * factor, 4)
            if factor is not None and base_unit_price is not None else None
        )
        offer["effective_price_requires_basket"] = True
        offer["promotion_evidence"] = promo_text[:500]
        offer["promotion_source"] = "flyer_image_ocr"
        offer["promotion_review_required"] = True
        record["status"] = "promotion_attached"
        record["promotion"] = promotion
        record["context"] = promo_text[:300]
        diagnostics["assignments"].append(record)

    diagnostics["promotion_count_attached"] = sum(
        1 for offer in offers if offer.get("promotion")
    )
    return diagnostics

def fetch_flyer_page_image(session: requests.Session, page_no: int) -> tuple[bytes, str]:
    """Descarga la imagen de RadarSuper y usa un respaldo público permitido si falta."""
    radar_url = (
        f"https://radarsuper.com/img/s/chain-leaflets/carrefour/{FLYER_IMAGE_ID}/"
        f"page-{page_no:03d}.jpg?quality=80&width=1200"
    )
    urls = [radar_url]
    fallback = KIMBINO_FALLBACK_IMAGES.get(page_no)
    if fallback:
        urls.append(fallback)
    errors = []
    for image_url in urls:
        try:
            response = session.get(image_url, timeout=18)
            response.raise_for_status()
            # No aceptar una página HTML de error como si fuera una imagen.
            image = Image.open(BytesIO(response.content))
            image.verify()
            return response.content, image_url
        except Exception as exc:
            errors.append(f"{image_url}: {type(exc).__name__}")
    raise requests.RequestException("; ".join(errors))


def verify_official_store_route(session: requests.Session) -> dict:
    """Verifica que la ficha oficial de Alfafar enlaza con su ruta de folletos."""
    try:
        response = session.get(STORE_PAGE, timeout=18)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        links = [
            anchor for anchor in soup.find_all("a", href=True)
            if "ver los folletos disponibles" in anchor.get_text(" ", strip=True).casefold()
        ]
        linked_url = urljoin(response.url, links[0]["href"]) if len(links) == 1 else None
        linked_path = urlparse(linked_url).path if linked_url else None
        expected_path = f"/{OFFICIAL_FLYER_ROUTE_ID}/folletos.e"
        return {
            "store_page_http_status": response.status_code,
            "linked_flyer_url": linked_url,
            "linked_flyer_path": linked_path,
            "expected_flyer_path": expected_path,
            "route_link_verified": linked_path == expected_path,
        }
    except (requests.RequestException, IndexError) as exc:
        return {
            "route_link_verified": False,
            "error_type": type(exc).__name__,
            "error": str(exc)[:300],
        }


def probe_official_store_flyer(session: requests.Session) -> dict:
    """Comprueba la ruta pública oficial sin intentar sortear bloqueos."""
    route_check = verify_official_store_route(session)
    try:
        response = session.get(OFFICIAL_STORE_FLYER_PAGE, timeout=18)
        return {
            **route_check,
            "http_status": response.status_code,
            "final_url": response.url,
            "content_type": response.headers.get("content-type"),
            "javascript_app_shell": "doesn't work properly without JavaScript" in response.text
                or "enable JavaScript" in response.text,
            "accessible": response.ok and not (
                "doesn't work properly without JavaScript" in response.text
                or "enable JavaScript" in response.text
            ),
        }
    except requests.RequestException as exc:
        return {
            **route_check,
            "accessible": False,
            "error_type": type(exc).__name__,
            "error": str(exc)[:300],
        }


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
        "expected_validity": "2026-12-29/2027-01-13",
        "official_store_route_verified": False,
        "store_flyer_association": "official_store_page_route_verified_but_specific_flyer_identity_not_verified",
        "store_binding_verified": False,
        "stock_verified": False,
        "pages_read": 0,
        "ocr_pages_processed": 0,
        "ocr_pages_skipped_irrelevant": 0,
        "ocr_errors": [],
        "promotion_ocr_diagnostics": [],
        "structured_offers": [],
        "policy": (
            "La ficha oficial de Carrefour Alfafar enlaza con la ruta /0001/folletos.e. "
            "El contenido de esa ruta no es accesible sin JavaScript, por lo que "
            "no se confirma que el folleto externo analizado sea la edición servida "
            "por Carrefour para esa tienda. Los precios siguen siendo candidatos; "
            "no se confunden con precios online ni se presume stock."
        ),
    }
    session = requests.Session()
    session.headers.update(HEADERS)
    report["official_store_flyer_probe"] = probe_official_store_flyer(session)
    report["official_store_route_verified"] = bool(
        report["official_store_flyer_probe"].get("route_link_verified")
    )
    try:
        for page_no in range(1, FLYER_PAGE_COUNT + 1):
            url = FLYER_TEMPLATE.format(page=page_no)
            response = session.get(url, timeout=18)
            if response.status_code == 404:
                break
            response.raise_for_status()
            report["pages_read"] += 1
            page_offers = extract_page(response.text, page_no, url)
            grocery_offers = [
                offer for offer in page_offers
                if GROCERY_HINT.search(norm(offer.get("product_name_candidate", "")))
            ]
            if not grocery_offers:
                report["ocr_pages_skipped_irrelevant"] += 1
            else:
                try:
                    image_bytes, image_source_url = fetch_flyer_page_image(session, page_no)
                    ocr_lines = ocr_image_lines(image_bytes)
                    page_diagnostics = attach_image_promotions(grocery_offers, ocr_lines)
                    page_diagnostics["page"] = page_no
                    page_diagnostics["image_source_url"] = image_source_url
                    page_diagnostics["ocr_line_count"] = len(ocr_lines)
                    page_diagnostics["ocr_lines_preview"] = ocr_lines[:80]
                    report["promotion_ocr_diagnostics"].append(page_diagnostics)
                    report["ocr_pages_processed"] += 1
                except Exception as ocr_exc:
                    report["ocr_errors"].append({
                        "page": page_no,
                        "error_type": type(ocr_exc).__name__,
                        "error": str(ocr_exc)[:180],
                    })
            report["structured_offers"].extend(page_offers)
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
