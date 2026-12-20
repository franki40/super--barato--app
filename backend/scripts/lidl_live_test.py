"""Diagnóstico aislado de resultados de búsqueda de Lidl España.

No cambia el scraper de producción ni guarda datos. Compara el nombre del
producto con la consulta y registra por separado las distintas pistas de
categoría que devuelve Lidl. Los resultados son candidatos para revisión,
no filtros aplicados a la app.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import Counter
from typing import Any

import httpx

URL = "https://www.lidl.es/q/api/search"
BASE = {
    "assortment": "ES",
    "locale": "es_ES",
    "version": "v2.0.0",
    "fetchsize": 60,
    "offset": 0,
}
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    ),
}
# Consultas de alimentos con candidatos previos y variantes para diagnosticar café/plátano.
QUERIES = [
    "aceite de oliva", "pasta", "pollo", "manzana", "queso",
    "platano", "platano de canarias", "cafe molido",
    "cafe", "cafe en grano", "cafe natural",
    "cafe soluble", "capsulas de cafe", "capsulas compatibles",
    "nescafe", "dolce gusto", "nespresso", "cafe descafeinado",
]
PET_WORDS = ("perro", "perros", "gato", "gatos", "mascota", "mascotas")
CATEGORY_PATHS = (
    "Food", "F+V", "Fruta y verdura", "Alimentación", "Alimentacion",
)
RULES = {
    "leche entera": {
        "include": (r"\bleche\b",),
        "exclude": (),
    },
    "huevos": {
        "include": (r"\bhuevos?\b",),
        "exclude": (),
    },
    "aceite de oliva": {
        "include": (r"\baceite\b", r"\boliva\b"),
        "exclude": (r"\banchoas?\b", r"\batun\b"),
    },
    "pan de molde": {
        "include": (r"\bpan de molde\b", r"\bpan de sandwich\b"),
        "exclude": (),
    },
    "pasta": {
        "include": (
            r"\bpasta\b", r"\blumaconi\b", r"\bmacarron(?:es)?\b",
            r"\bespagueti\b", r"\bpenne\b", r"\bfusilli\b",
            r"\btallarines\b", r"\bespirales\b",
        ),
        # Esta consulta corresponde a pasta alimentaria, no a máquinas
        # ni utensilios que solo mencionan la palabra pasta.
        "exclude": (
            r"\bmaquina para pasta\b", r"\bcocedora de pasta\b",
            r"\barrocera\b", r"\bpalomitas\b",
        ),
    },
    "arroz": {
        "include": (r"\barroz\b",),
        "exclude": (r"\bperro\b", r"\bmascota\b", r"\barrocera\b"),
    },
    "tomate frito": {
        "include": (
            r"\btomate frito\b", r"\bsalsa de tomate\b",
            r"\btomate triturado\b",
        ),
        "exclude": (r"\btriturador(?:a)?\b", r"\bpicadora\b"),
    },
    "pollo": {
        "include": (r"\bpollo\b",),
        "exclude": (r"\bcaldo de pollo\b", r"\bcomida para\b"),
    },
    "platano": {
        "include": (r"\bplatano(?:s)?\b",),
        "exclude": (),
    },
    "platano de canarias": {
        "include": (r"\bplatano(?:s)?\b",),
        "exclude": (),
    },
    "manzana": {
        "include": (r"\bmanzana(?:s)?\b",),
        "exclude": (r"\bpato\b", r"\bmousse\b"),
    },
    "yogur natural": {
        "include": (r"\byogur(?:es)?\b",),
        "exclude": (),
    },
    "queso": {
        "include": (r"\bqueso(?:s)?\b",),
        # Evita dulces y utensilios que contienen la palabra queso.
        "exclude": (
            r"\bpalmera\b", r"\btabla de quesos\b",
            r"\bset de tabla de quesos\b",
        ),
    },
    "atun en lata": {
        "include": (r"\batun\b",),
        "exclude": (),
    },
    "cafe molido": {
        "include": (
            r"\bcafe molido\b", r"\bcafe natural molido\b",
            r"\bcafe en grano\b",
        ),
        "exclude": (
            r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b",
        ),
    },
    "cafe": {
        "include": (r"\bcafe\b",),
        "exclude": (
            r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b",
            r"\bvaso para cafe\b", r"\btaza de cafe\b",
        ),
    },
    "cafe en grano": {
        "include": (r"\bcafe en grano\b",),
        "exclude": (
            r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b",
        ),
    },
    "cafe natural": {
        "include": (r"\bcafe natural\b",),
        "exclude": (
            r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b",
        ),
    },
    "cafe soluble": {
        "include": (r"\bcafe soluble\b", r"\bcafe instantaneo\b"),
        "exclude": (
            r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b",
        ),
    },
    "capsulas de cafe": {
        "include": (r"\bcapsulas? de cafe\b", r"\bcapsulas? de caf[eé]\b"),
        "exclude": (
            r"\bcafetera\b", r"\bsoporte para capsulas\b",
            r"\bporta capsulas\b",
        ),
    },
    "capsulas compatibles": {
        "include": (
            r"\bcapsulas? compatibles?\b", r"\bcapsulas? dolce gusto\b",
            r"\bcapsulas? nespresso\b",
        ),
        "exclude": (
            r"\bcafetera\b", r"\bsoporte para capsulas\b",
            r"\bporta capsulas\b",
        ),
    },
    "nescafe": {
        "include": (r"\bnescafe\b",),
        "exclude": (r"\bcafetera\b", r"\bmolinillo\b"),
    },
    "dolce gusto": {
        "include": (r"\bdolce gusto\b",),
        "exclude": (r"\bcafetera\b", r"\bsoporte\b", r"\bporta capsulas\b"),
    },
    "nespresso": {
        "include": (r"\bnespresso\b",),
        "exclude": (r"\bcafetera\b", r"\bsoporte\b", r"\bporta capsulas\b"),
    },
    "cafe descafeinado": {
        "include": (r"\bcafe descafeinado\b", r"\bdescafeinado\b"),
        "exclude": (r"\bcafetera\b", r"\bmolinillo\b", r"\bmaquina espresso\b"),
    },
    "azucar": {
        "include": (r"\bazucar\b",),
        "exclude": (r"\bcarbon\b", r"\bcola zero\b", r"\brefresco\b"),
    },
    "agua mineral": {
        "include": (r"\bagua mineral\b", r"\bagua natural\b"),
        "exclude": (r"\bagua micelar\b", r"\blimpiador\b"),
    },
}


def norm(value: Any) -> str:
    raw = str(value or "").casefold()
    raw = "".join(
        c for c in unicodedata.normalize("NFD", raw)
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]+", " ", raw).strip()


def flatten(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return " ".join(f"{k} {flatten(v)}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return " ".join(flatten(v) for v in value)
    return str(value)


def product_fields(item: dict[str, Any]) -> dict[str, str]:
    box = item.get("gridbox") or {}
    data = box.get("data") or {}
    meta = box.get("meta") or {}
    keyfacts = data.get("keyfacts") or {}
    tracking = item.get("tracking") or {}
    xpayload = tracking.get("xPayload") or {}
    price_data = data.get("price") or {}
    if price_data.get("price") is None:
        price_data = (
            ((data.get("zones") or {}).get("PEN") or {}).get("currentPrice")
            or {}
        )

    category_fields = {
        "category": flatten(data.get("category")),
        "breadcrumbs": flatten(meta.get("wonCategoryBreadcrumbs")),
        "primary_path": flatten(keyfacts.get("wonCategoryPrimaryPath")),
        "tracking_category": flatten(xpayload.get("category")),
        "item_category": flatten((item.get("meta") or {}).get("category")),
    }
    category_text = " ".join(v for v in category_fields.values() if v)
    item_meta = item.get("meta") or {}
    return {
        "product_id": str(
            item.get("productId")
            or data.get("variantId")
            or data.get("productId")
            or data.get("erpNumber")
            or "-"
        ),
        "ean": str(
            meta.get("ean")
            or meta.get("gtin")
            or item_meta.get("ean")
            or item_meta.get("gtin")
            or "-"
        ),
        "title": str(data.get("title") or data.get("fullTitle") or "(sin título)"),
        "price": str(price_data.get("price") if price_data.get("price") is not None else "-"),
        "brand": flatten(data.get("brand")) or "-",
        "category_text": category_text,
        "category_fields": " ; ".join(
            f"{key}={value or '-'}" for key, value in category_fields.items()
        ),
    }



# Productos concretos para inspeccionar la estructura real de identificadores.
INSPECT_TERMS = {
    "aceite de oliva": ("aceite de oliva virgen extra",),
    "pasta": ("lumaconi",),
    "pollo": ("redondo de pollo", "pechuga de pollo"),
    "manzana": ("manzana golden",),
    "queso": ("queso manchego", "queso de oveja"),
    "platano": ("platano de canarias",),
    "platano de canarias": ("platano de canarias",),
    "cafe molido": ("molinillo de cafe",),
    "cafe": ("cafe",),
    "cafe en grano": ("cafe en grano",),
    "cafe natural": ("cafe natural",),
    "cafe soluble": ("cafe soluble", "cafe instantaneo"),
    "capsulas de cafe": ("capsulas de cafe",),
    "capsulas compatibles": ("capsulas compatibles", "capsulas dolce gusto", "capsulas nespresso"),
    "nescafe": ("nescafe",),
    "dolce gusto": ("dolce gusto",),
    "nespresso": ("nespresso",),
    "cafe descafeinado": ("cafe descafeinado", "descafeinado"),
}
IDENTIFIER_KEYS = {
    "id", "ean", "gtin", "sku", "productid", "variantid",
    "erpnumber", "productnumber", "articlenumber", "articleid",
}


def identifier_paths(value: Any, prefix: str = "") -> list[str]:
    """Devuelve rutas de campos identificadores sin volcar el JSON completo."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            key_norm = re.sub(r"[^a-z0-9]", "", str(key).casefold())
            if (
                key_norm in IDENTIFIER_KEYS
                or any(token in key_norm for token in ("ean", "gtin", "barcode"))
            ):
                if isinstance(child, (str, int, float)) or child is None:
                    found.append(f"{path}={str(child)[:100]}")
                elif isinstance(child, (dict, list)):
                    found.append(f"{path}=<{type(child).__name__}>")
            found.extend(identifier_paths(child, path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(identifier_paths(child, f"{prefix}[{index}]"))
    return found


def inspect_identifier_structure(query: str, items: list[dict[str, Any]]) -> None:
    terms = tuple(norm(term) for term in INSPECT_TERMS.get(query, ()))
    selected = []
    for item in items:
        box = item.get("gridbox") or {}
        data = box.get("data") or {}
        title = norm(data.get("title") or data.get("fullTitle") or "")
        product_id = str(item.get("productId") or "")
        known_sample = query == "cafe molido" and product_id == "100408703001"
        if known_sample or (terms and any(term in title for term in terms)):
            selected.append(item)
        if len(selected) >= 3:
            break

    print(f"INSPECCION_ID query={query!r} seleccionados={len(selected)}", flush=True)
    for item in selected:
        box = item.get("gridbox") or {}
        data = box.get("data") or {}
        meta = item.get("meta") or {}
        title = data.get("title") or data.get("fullTitle") or "(sin título)"
        print(
            "  OBJETO="
            f"title={str(title)[:100]!r} "
            f"productId={item.get('productId', '-')!r} "
            f"item_keys={sorted(item.keys())} "
            f"meta_keys={sorted(meta.keys()) if isinstance(meta, dict) else '-'} "
            f"gridbox_keys={sorted(box.keys()) if isinstance(box, dict) else '-'} "
            f"data_keys={sorted(data.keys()) if isinstance(data, dict) else '-'}",
            flush=True,
        )
        paths = identifier_paths(item)
        print(
            "  RUTAS_IDENTIFICADOR="
            + (" | ".join(paths[:40]) if paths else "NINGUNA"),
            flush=True,
        )

        if norm(title) == norm("Plátano de Canarias"):
            zones = data.get("zones") or {}
            pen = zones.get("PEN") or {}
            regions_v2 = data.get("regionsV2") or {}
            regions_prices = data.get("regionsPrices") or {}
            valencia_regions = {
                region_key: region
                for region_key, region in regions_v2.items()
                if "valencia" in norm(region.get("regionName", ""))
            }
            print(
                "  DIAGNOSTICO_PRECIO "
                f"data.price={str(data.get('price'))[:1200]!r} "
                f"PEN.currentPrice={str(pen.get('currentPrice'))[:1200]!r} "
                f"valencia_regions={str(valencia_regions)[:2000]!r} "
                f"regions_prices_keys={sorted(regions_prices.keys())!r} "
                f"zones_disponibles={sorted(zones.keys()) if isinstance(zones, dict) else '-'}",
                flush=True,
            )
            for region_key, region in valencia_regions.items():
                price_id = str(region.get("regionPriceId") or "")
                region_price = regions_prices.get(price_id, {})
                print(
                    "  PRECIO_REGION_VALENCIA "
                    f"region_key={region_key!r} region_name={region.get('regionName')!r} "
                    f"regionPriceId={price_id!r} "
                    f"precio_regional={str(region_price)[:2400]!r}",
                    flush=True,
                )


def category_status(category_text: str) -> str:
    value = norm(category_text)
    if any(norm(tag) in value for tag in CATEGORY_PATHS):
        return "ALIMENTARIA"
    if value:
        return "NO_CONFIRMADA"
    return "AUSENTE"


def title_match(query: str, title: str) -> tuple[bool, str]:
    value = norm(title)
    rule = RULES[query]
    if any(re.search(pattern, value) for pattern in rule["exclude"]):
        return False, "El título contiene un término excluido para esta búsqueda"
    matched = [p for p in rule["include"] if re.search(p, value)]
    if not matched:
        return False, "El título no confirma el producto buscado"
    return True, "Coincidencia de nombre: " + ", ".join(matched)


def classify(query: str, fields: dict[str, str]) -> tuple[str, str]:
    title = norm(fields["title"])
    if any(re.search(rf"\b{re.escape(norm(word))}\b", title) for word in PET_WORDS):
        return "DESCARTAR_MASCOTAS", "El título apunta a productos para mascotas"

    matches, match_reason = title_match(query, fields["title"])
    category = category_status(fields["category_text"])

    if matches and category == "ALIMENTARIA":
        if fields["price"] == "-":
            return "CANDIDATO_ALIMENTARIO_SIN_PRECIO", match_reason
        return "CANDIDATO_ALIMENTARIO", match_reason
    if matches and category != "ALIMENTARIA":
        if fields["price"] == "-":
            return "CANDIDATO_NOMBRE_SIN_CATEGORIA_NI_PRECIO", match_reason
        return "CANDIDATO_NOMBRE_CATEGORIA_PENDIENTE", match_reason
    if category == "ALIMENTARIA":
        return "REVISAR_COINCIDENCIA", match_reason
    return "SIN_COINCIDENCIA_CONFIRMADA", match_reason


def main() -> int:
    errors = 0
    total = 0
    candidates_with_price = 0
    candidates_without_price = 0

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for query in QUERIES:
            try:
                response = client.get(
                    URL, params=dict(BASE, q=query), headers=HEADERS
                )
                response.raise_for_status()
                payload = response.json()
                items = payload.get("items") or []
                total += len(items)
                inspect_identifier_structure(query, items)
                counts: Counter[str] = Counter()
                print(
                    f"\nCONSULTA={query!r} HTTP={response.status_code} "
                    f"numFound={payload.get('numFound')} recibidos={len(items)}",
                    flush=True,
                )

                for item in items:
                    fields = product_fields(item)
                    label, reason = classify(query, fields)
                    counts[label] += 1
                    # Solo contar como candidato válido lo que coincide
                    # con el nombre y tiene categoría alimentaria confirmada.
                    if label == "CANDIDATO_ALIMENTARIO":
                        candidates_with_price += 1
                    if label == "CANDIDATO_ALIMENTARIO_SIN_PRECIO":
                        candidates_without_price += 1
                    print(
                        f"  [{label}] {fields['title']} | "
                        f"precio={fields['price']} | ID={fields['product_id']} | "
                        f"EAN={fields['ean']} | marca={fields['brand']} | "
                        f"categorías=({fields['category_fields']}) | {reason}",
                        flush=True,
                    )
                print(
                    "RESUMEN=" + " | ".join(
                        f"{key}:{value}" for key, value in counts.items()
                    ),
                    flush=True,
                )
            except Exception as exc:
                errors += 1
                print(
                    f"ERROR consulta={query!r}: {type(exc).__name__}: {exc}",
                    flush=True,
                )
            time.sleep(0.25)

    print(
        f"\nTOTAL_PRODUCTOS={total} "
        f"CANDIDATOS_CON_PRECIO={candidates_with_price} "
        f"CANDIDATOS_SIN_PRECIO={candidates_without_price} "
        f"ERRORES_TECNICOS={errors}",
        flush=True,
    )
    print(
        "DIAGNÓSTICO EXPERIMENTAL: no se aplica ningún filtro al scraper, "
        "a la base de datos ni a la app. Las categorías no confirmadas "
        "quedan pendientes de revisión.",
        flush=True,
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
