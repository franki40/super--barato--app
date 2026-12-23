"""Extracción estructurada de ofertas de folletos vinculados a tiendas físicas."""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin

import requests
import fitz
from bs4 import BeautifulSoup

POSTAL_CODE = "46001"
DIA_STORE_URL = "https://www.dia.es/tiendas/buscador-folletos/valencia/valencia/46001/1671"
DIA_PDF_URL = "https://www.dia.es/tiendas/download-resources/folleto-pdf/21537"
CARREFOUR_STORE_URL = "https://milloo.me/es/tienda/carrefour/F0MstifV7o-carrefour-alfafar-avenida-de-la-albufera"
OUT = Path("supermercados-folletos-46001.json")
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoResearch/1.0)"}
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido",
           "pollo", "tomate", "plátano", "manzana", "yogur", "queso", "atún", "agua", "azúcar")
PRICE_RE = re.compile(r"(?<!\d)(\d{1,4}[,.]\d{2})\s*€")
PROMO_RE = re.compile(r"\b(?:3\s*[x×]\s*2|2\s*[x×]\s*1|2ª\s*unidad|segunda\s*unidad|\d{1,2}\s*%)\b", re.I)
MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
          "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}


def get(url):
    response = requests.get(url, headers=HEADERS, timeout=35)
    response.raise_for_status()
    return response


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


def match_queries(text):
    low = clean(text).casefold()
    found = []
    for query in QUERIES:
        if all(re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", low) for token in query.split()):
            if query == "pasta" and any(x in low for x in ("dentífr", "dental", "pasta de dientes")):
                continue
            found.append(query)
    return found


def flyer_dates(title, today):
    """Devuelve rango de vigencia si el título contiene fechas españolas completas."""
    match = re.search(r"del\s+(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)\s+(?:al|a)\s+(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)(?:\s+(?:de\s+)?(20\d{2}))?", title, re.I)
    if not match:
        match = re.search(r"del\s+(\d{1,2})\s+al\s+(\d{1,2})\s+de\s+([a-záéíóú]+)(?:\s+(20\d{2}))?", title, re.I)
        if not match:
            return None
        start, end, month_name, year = match.groups()
        month = MONTHS.get(month_name.casefold())
        if not month:
            return None
        year = int(year or today.year)
        try:
            return date(year, month, int(start)), date(year, month, int(end))
        except ValueError:
            return None
    start, start_month, end, end_month, year = match.groups()
    sm, em = MONTHS.get(start_month.casefold()), MONTHS.get(end_month.casefold())
    if not sm or not em:
        return None
    y = int(year or today.year)
    ey = y + (1 if em < sm else 0)
    try:
        return date(y, sm, int(start)), date(ey, em, int(end))
    except ValueError:
        return None


def parse_offer_text(text, source_url):
    text = clean(text)
    prices = PRICE_RE.findall(text)
    matched = match_queries(text)
    promos = [m.group(0) for m in PROMO_RE.finditer(text)]
    if not matched or not (prices or promos):
        return None
    price = float(prices[0].replace(",", ".")) if prices else None
    return {
        "name": text[:240],
        "text": text[:900],
        "price": price,
        "currency": "EUR" if price is not None else None,
        "price_mentions": [p.replace(",", ".") for p in prices],
        "promotion_markers": promos,
        "matched_queries": matched,
        "url": source_url,
        "price_basis": "folleto_publicado; verificar condiciones y disponibilidad en tienda",
    }


def extract_dom_offers(soup, page_url):
    """Lee tarjetas y bloques de texto, no solo enlaces: los precios suelen estar en div/span."""
    selectors = (
        "article", "li", "[class*='offer']", "[class*='product']",
        "[class*='card']", "[data-testid*='offer']", "[data-testid*='product']",
        "a[href]",
    )
    candidates = []
    seen = set()
    for node in soup.select(",".join(selectors)):
        text = clean(node.get_text(" ", strip=True))
        if not text or len(text) > 900 or len(text) < 8:
            continue
        parsed = parse_offer_text(text, urljoin(page_url, node.get("href", "")) if node.name == "a" else page_url)
        if not parsed:
            continue
        key = (tuple(parsed["matched_queries"]), parsed["price"], parsed["text"].casefold())
        if key in seen:
            continue
        seen.add(key)
        candidates.append(parsed)

    # Elimina bloques contenedores duplicados cuando un bloque hijo ya expresa la misma oferta.
    compacted = []
    for item in candidates:
        words = set(item["text"].casefold().split())
        if any(
            item["matched_queries"] == other["matched_queries"]
            and item["price"] == other["price"]
            and item is not other
            and len(other["text"]) < len(item["text"])
            and set(other["text"].casefold().split()).issubset(words)
            for other in candidates
        ):
            continue
        compacted.append(item)
    return compacted


def extract_carrefour():
    result = {
        "chain": "Carrefour",
        "store": {"name": "Carrefour Alfafar", "address": "Av. de la Albufera, s/n, Alfafar 46910",
                  "postal_code": "46910",
                  "source": "https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx"},
        "source_type": "folletos publicados en la ficha de Carrefour Alfafar en Milloo",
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

        # Fallback to structured links embedded in JSON/Next data, without bypassing access controls.
        if not flyers:
            for match in re.finditer(r'https?://[^"\\\s]+/es/folleto/carrefour/[^"\\\s]+', page.text):
                href = match.group(0).replace("\\u002F", "/")
                if href not in seen:
                    seen.add(href)
                    flyers.append({"title": "", "url": href})
        if not flyers:
            raise RuntimeError("La ficha no contiene enlaces de folletos accesibles")

        today = datetime.now().date()
        dated = [(flyer_dates(f["title"], today), f) for f in flyers]
        active = [(span, f) for span, f in dated if span and span[0] <= today <= span[1]]
        if active:
            current_span, current = max(active, key=lambda x: x[0][0])
        else:
            current_span, current = None, flyers[0]

        flyer_response = get(current["url"])
        flyer_soup = BeautifulSoup(flyer_response.text, "html.parser")
        offers = extract_dom_offers(flyer_soup, current["url"])
        result.update({
            "status": "extracted" if offers else "flyer_found_no_matching_food_prices",
            "flyer_title": current["title"],
            "flyer_url": current["url"],
            "valid_from": current_span[0].isoformat() if current_span else None,
            "valid_until": current_span[1].isoformat() if current_span else None,
            "available_flyers": flyers,
            "offers": offers,
            "relevant_offer_count": len(offers),
            "extraction_method": "DOM product/offer cards and visible price text (not OCR)",
            "store_linkage": "Folleto listado en la ficha de Carrefour Alfafar; la promoción debe estar vigente y aplicarse a esa tienda.",
        })
    except Exception as exc:
        result.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return result



def extract_carrefour_official_catalog():
    """Fallback oficial: captura catálogo de campaña con precio/unidad; no lo atribuye a tienda sin prueba."""
    urls = (
        "https://www.carrefour.es/supermercado/ofertas3x2dic26/ofertas3x2dic26/g",
        "https://www.carrefour.es/supermercado/ofertasdic26/ofertasdic26/g",
    )
    report = {"source_type": "catálogo oficial Carrefour de campañas", "status": "not_accessible",
              "offers": [], "store_price_verified": False}
    errors = []
    for url in urls:
        try:
            response = get(url)
            soup = BeautifulSoup(response.text, "html.parser")
            found = extract_dom_offers(soup, url)
            for node in soup.select("article, li, [class*='product'], [class*='Product'], [class*='card']"):
                text = clean(node.get_text(" ", strip=True))
                if not text or len(text) > 1000:
                    continue
                matches = match_queries(text)
                prices = PRICE_RE.findall(text)
                unit = re.search(r"(\d+[,.]\d{2})\s*€\s*/\s*(kg|l|ud)", text, re.I)
                if not matches or not prices:
                    continue
                found.append({
                    "name": text[:240], "text": text[:900],
                    "price": float(prices[0].replace(",", ".")),
                    "price_mentions": [p.replace(",", ".") for p in prices],
                    "unit_price": float(unit.group(1).replace(",", ".")) if unit else None,
                    "unit": unit.group(2).casefold() if unit else None,
                    "matched_queries": matches, "url": url,
                })
            unique = {}
            for item in found:
                key = (tuple(item.get("matched_queries", [])), item.get("price"), item.get("text", "").casefold())
                unique[key] = item
            report.update({
                "status": "catalog_extracted" if unique else "catalog_no_matching_rows",
                "catalog_url": url,
                "offers": list(unique.values()),
                "note": "Precio publicado en catálogo oficial; no se incorpora al comparador físico hasta confirmar que la campaña se aplica a la tienda concreta.",
            })
            if unique:
                return report
        except Exception as exc:
            errors.append(type(exc).__name__ + ": " + str(exc)[:300])
    report["errors"] = errors
    return report



def extract_carrefour_public_flyer_pdf():
    """Extrae texto real de un PDF público enlazado desde el índice de folletos de Valencia."""
    pdf_url = "https://zmntypeqbdgzxdkpgdzm.supabase.co/storage/v1/object/public/chain-leaflets/carrefour/13970/folleto.pdf"
    report = {
        "chain": "Carrefour",
        "source_type": "PDF de folleto Carrefour enlazado desde el índice público de Valencia",
        "pdf_url": pdf_url,
        "status": "not_accessible",
        "offers": [],
        "store_price_verified": False,
        "store": {"name": "Carrefour Alfafar", "postal_code": "46910",
                  "address": "Av. de la Albufera, s/n, Alfafar"},
    }
    try:
        response = get(pdf_url)
        if not response.content.startswith(b"%PDF"):
            raise ValueError("La URL pública no ha devuelto un PDF válido")
        document = fitz.open(stream=response.content, filetype="pdf")
        pdf_pages = len(document)
        offers, seen = [], set()
        page_diagnostics = []
        price_contexts = []
        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text("text")
            lines = [clean(line) for line in page_text.splitlines()]
            lines = [line for line in lines if line]
            # Diagnóstico de capa de texto para adaptar el parser a la maquetación real del folleto.
            if page_number <= 8:
                page_diagnostics.append({
                    "page": page_number,
                    "text_length": len(page_text),
                    "sample": page_text[:2200],
                    "euro_symbols": page_text.count("€"),
                    "decimal_candidates": re.findall(r"(?<!\d)\d{1,3}[,.]\d{2}(?!\d)", page_text)[:35],
                })
            for hit in re.finditer(r".{0,70}(?:€|EUR).{0,70}", page_text, re.I | re.S):
                if len(price_contexts) < 60:
                    price_contexts.append({"page": page_number, "context": clean(hit.group(0))[:180]})
            # Los folletos distribuyen nombre, precio y unidad en líneas contiguas.
            for width in range(2, 7):
                for start in range(max(0, len(lines) - width + 1)):
                    text = " ".join(lines[start:start + width])
                    matched = match_queries(text)
                    prices = PRICE_RE.findall(text)
                    if not matched or not prices:
                        continue
                    if "pasta" in matched and any(x in text.casefold() for x in ("dental", "dentífr", "pasta de dientes")):
                        continue
                    unit = re.search(r"(\d+[,.]\d{2})\s*€\s*/\s*(kg|l|ud)", text, re.I)
                    item = {
                        "name": text[:240],
                        "text": text[:900],
                        "price": float(prices[0].replace(",", ".")),
                        "price_mentions": [p.replace(",", ".") for p in prices],
                        "unit_price": float(unit.group(1).replace(",", ".")) if unit else None,
                        "unit": unit.group(2).casefold() if unit else None,
                        "matched_queries": matched,
                        "page": page_number,
                        "url": pdf_url,
                        "price_basis": "precio impreso en folleto PDF; revisar condiciones de aplicación",
                    }
                    key = (tuple(matched), item["price"], page_number, text.casefold())
                    if key not in seen:
                        seen.add(key)
                        offers.append(item)
        document.close()
        # Preferimos bloques cortos, que suelen corresponder a una ficha y no a toda la página.
        compact = []
        for item in offers:
            if any(
                item["page"] == other["page"]
                and item["matched_queries"] == other["matched_queries"]
                and item["price"] == other["price"]
                and len(other["text"]) < len(item["text"])
                and other["text"].casefold() in item["text"].casefold()
                for other in offers if other is not item
            ):
                continue
            compact.append(item)
        report.update({
            "status": "extracted" if compact else "pdf_read_no_matching_rows",
            "pdf_pages": pdf_pages,
            "text_layer_diagnostics": page_diagnostics,
            "price_contexts": price_contexts,
            "offers": compact,
            "relevant_offer_count": len(compact),
            "extraction_method": "PyMuPDF text layer; no OCR",
            "store_linkage": "Folleto listado para Valencia; la aplicación a Carrefour Alfafar debe confirmarse por condiciones impresas en el propio folleto.",
            "note": "No se incorpora al comparador de tienda hasta confirmar que las condiciones del folleto incluyen este establecimiento y calcular promociones con sus requisitos.",
        })
    except Exception as exc:
        report.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return report



def probe_carrefour_radar_flyer():
    """Inspección de páginas del folleto actual; no publica precios al comparador."""
    base = "https://radarsuper.com/folletos/carrefour/7930-3x2"
    report = {"source": "RadarSuper, páginas del folleto Carrefour 3x2", "url": base,
              "status": "not_accessible", "pages": [], "store_price_verified": False}
    try:
        for page_number in (1, 3, 8, 18, 29):
            url = f"{base}?pagina={page_number}"
            response = get(url)
            soup = BeautifulSoup(response.text, "html.parser")
            for node in soup(["script", "style", "noscript"]):
                node.decompose()
            body_text = clean(soup.get_text(" ", strip=True))
            title = soup.title.get_text(" ", strip=True) if soup.title else None
            # Captura texto y estructura HTML de la zona de productos para descubrir
            # cómo se relacionan los nombres visibles con los precios publicados.
            fragments = []
            html_sections = []
            for marker in ("Productos en esta página", "En esta página del folleto"):
                pos = body_text.casefold().find(marker.casefold())
                if pos >= 0:
                    fragments.append({"section": marker, "text": body_text[pos:pos + 4200]})
                node = soup.find(string=re.compile(re.escape(marker), re.I))
                if node:
                    parent = node.parent
                    for _ in range(3):
                        if parent and parent.parent:
                            parent = parent.parent
                    html_sections.append({
                        "section": marker,
                        "html": str(parent)[:16000] if parent else "",
                    })
            product_attributes = []
            product_links = []
            for link in soup.select("a[aria-label^='Ver ficha de'], a[title^='Ver ficha:']"):
                href = link.get("href")
                label = link.get("aria-label") or link.get("title")
                if href and label:
                    product_links.append({"name": clean(label.replace("Ver ficha de", "").replace("Ver ficha:", "")),
                                          "url": urljoin("https://radarsuper.com", href)})
            detail_probes = []
            for item in product_links[:12]:
                try:
                    detail_response = get(item["url"])
                    detail_soup = BeautifulSoup(detail_response.text, "html.parser")
                    json_ld = []
                    for script in detail_soup.find_all("script", type="application/ld+json"):
                        raw = script.string or script.get_text(" ", strip=True)
                        if raw:
                            json_ld.append(raw[:5000])
                    detail_text = clean(detail_soup.get_text(" ", strip=True))
                    structured_offers = []
                    for raw in json_ld:
                        try:
                            parsed_ld = json.loads(raw)
                            nodes = parsed_ld if isinstance(parsed_ld, list) else [parsed_ld]
                            while nodes:
                                node = nodes.pop(0)
                                if isinstance(node, dict):
                                    graph = node.get("@graph")
                                    if isinstance(graph, list):
                                        nodes.extend(graph)
                                    if node.get("@type") == "Product" or "Product" in (node.get("@type") or [] if isinstance(node.get("@type"), list) else []):
                                        offer = node.get("offers", {})
                                        if isinstance(offer, list):
                                            offer = offer[0] if offer else {}
                                        if isinstance(offer, dict) and offer.get("price") is not None:
                                            structured_offers.append({
                                                "product_name": node.get("name") or item["name"],
                                                "brand": (node.get("brand") or {}).get("name") if isinstance(node.get("brand"), dict) else node.get("brand"),
                                                "price": float(str(offer["price"]).replace(",", ".")),
                                                "currency": offer.get("priceCurrency"),
                                                "valid_until": offer.get("priceValidUntil"),
                                                "availability": offer.get("availability"),
                                                "seller": (offer.get("seller") or {}).get("name") if isinstance(offer.get("seller"), dict) else offer.get("seller"),
                                                "unit_price": (offer.get("priceSpecification") or {}).get("price"),
                                                "unit": (((offer.get("priceSpecification") or {}).get("referenceQuantity") or {}).get("unitCode")),
                                                "gtin": node.get("gtin13") or node.get("gtin"),
                                                "source_url": item["url"],
                                                "scope": "cadena_carrefour; tienda_fisica_no_confirmada",
                                            })
                        except (ValueError, TypeError, AttributeError):
                            continue
                    detail_probes.append({
                        "name": item["name"], "url": item["url"],
                        "http_status": detail_response.status_code,
                        "title": detail_soup.title.get_text(" ", strip=True) if detail_soup.title else None,
                        "price_mentions": PRICE_RE.findall(detail_text)[:30],
                        "matching_queries": match_queries(item["name"] + " " + detail_text[:4000]),
                        "structured_offers": structured_offers,
                        "json_ld": json_ld[:4], "text_sample": detail_text[:2200],
                    })
                except Exception as detail_exc:
                    detail_probes.append({"name": item["name"], "url": item["url"],
                                          "error_type": type(detail_exc).__name__,
                                          "error": str(detail_exc)[:300]})
            for node in soup.find_all(True):
                attrs = node.attrs
                combined = " ".join(str(attrs.get(k, "")) for k in ("alt", "title", "aria-label", "data-name", "data-product", "class"))
                if combined and (match_queries(combined) or PRICE_RE.search(combined)):
                    product_attributes.append({"tag": node.name, "attributes": {k: str(v)[:400] for k, v in attrs.items() if k in ("alt", "title", "aria-label", "data-name", "data-product", "class", "href")}})
                if len(product_attributes) >= 80:
                    break
            report["pages"].append({
                "page": page_number, "http_status": response.status_code,
                "title": title, "page_text_length": len(body_text),
                "fragments": fragments, "html_sections": html_sections,
                "product_attributes": product_attributes,
                "product_links": product_links, "detail_probes": detail_probes,
                "matching_queries": match_queries(body_text),
                "price_mentions": PRICE_RE.findall(body_text)[:40],
            })
        report.update({"status": "probed", "note": "Diagnóstico de contenido público. No se convierte en precio físico hasta asociar producto, precio, promoción y condiciones de tienda."})
    except Exception as exc:
        report.update({"status": "failed", "error_type": type(exc).__name__, "error": str(exc)[:700]})
    return report


def extract_dia():
    return {
        "chain": "DIA",
        "store": {"address": "Av. de l'Oest, 19, Valencia 46001",
                  "store_id": "1671", "postal_code": POSTAL_CODE, "source": DIA_STORE_URL},
        "source_type": "folleto de cadena; asignación a tienda no verificada",
        "flyer_url": DIA_PDF_URL,
        "validity": "2026-12-23/2026-12-29",
        "status": "chain_flyer_store_assignment_unverified",
        "note": "Hay referencias públicas al folleto general DIA del 23 al 29 de diciembre, pero la ficha oficial de la tienda 1671 aún muestra el folleto del 16 al 22 y el PDF 21537 no ha podido validarse. No se asignan ofertas a esta tienda ni se incorporan precios.",
        "offers": [],
    }


def main():
    report = {
        "postal_code": POSTAL_CODE,
        "generated_at": datetime.now().astimezone().isoformat(),
        "carrefour": extract_carrefour(),
        "carrefour_official_catalog": extract_carrefour_official_catalog(),
        "carrefour_public_flyer_pdf": extract_carrefour_public_flyer_pdf(),
        "carrefour_radar_flyer_probe": probe_carrefour_radar_flyer(),
        "dia": extract_dia(),
        "policy": "No mezclar precios online con folleto físico. Los descuentos de multi-compra solo se convierten a precio efectivo cuando la regla y el número de unidades están claros. Un folleto acredita una promoción publicada, no stock en estantería.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for chain in ("carrefour", "carrefour_official_catalog", "carrefour_public_flyer_pdf", "carrefour_radar_flyer_probe", "dia"):
        item = report[chain]
        offers = item.get("offers", [])
        print(f"{chain}: {item['status']}; offers={len(offers)}")
        print("  sample:", [(x.get("name", "")[:100], x.get("price"), x.get("matched_queries")) for x in offers[:12]])
        if item.get("error"):
            print("  ERROR:", item["error"])
    print("Report written to", OUT)


if __name__ == "__main__":
    main()
