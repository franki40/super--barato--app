"""Prueba aislada de una clasificación conservadora de resultados Lidl.

No cambia el scraper de producción ni guarda datos: compara categoría y título,
y muestra candidatos para revisión antes de plantear cualquier filtro real.
"""
from __future__ import annotations

import re
import time
import unicodedata
from collections import Counter
from typing import Any

import httpx

URL = "https://www.lidl.es/q/api/search"
BASE = {"assortment": "ES", "locale": "es_ES", "version": "v2.0.0", "fetchsize": 60, "offset": 0}
HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "es-ES,es;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
}
QUERIES = [
    "leche entera", "huevos", "aceite de oliva", "pan de molde", "pasta",
    "arroz", "tomate frito", "pollo", "platano", "manzana", "yogur natural",
    "queso", "atun en lata", "cafe molido", "azucar", "agua mineral",
]
# Sinónimos de productos que pueden aparecer con un nombre comercial distinto.
TERMS = {
    "leche entera": ("leche",),
    "huevos": ("huevo",),
    "aceite de oliva": ("aceite", "oliva"),
    "pan de molde": ("pan de molde", "pan de sandwich"),
    "pasta": ("pasta", "lumaconi", "macarron", "espagueti", "penne", "fusilli", "tallarines"),
    "arroz": ("arroz",),
    "tomate frito": ("tomate", "salsa de tomate"),
    "pollo": ("pollo",),
    "platano": ("platano",),
    "manzana": ("manzana",),
    "yogur natural": ("yogur",),
    "queso": ("queso",),
    "atun en lata": ("atun",),
    "cafe molido": ("cafe",),
    "azucar": ("azucar",),
    "agua mineral": ("agua",),
}
PET_WORDS = ("perro", "perros", "gato", "gatos", "mascota", "mascotas")
SUGAR_FALSE_POSITIVES = ("carbon", "cola zero", "refresco")


def norm(value: Any) -> str:
    raw = str(value or "").casefold()
    raw = "".join(c for c in unicodedata.normalize("NFD", raw) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", raw).strip()


def text_value(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, dict):
        for key in ("name", "title", "label", "value", "code"):
            if value.get(key) is not None:
                return str(value[key])
        return str(value)
    if isinstance(value, list):
        return " > ".join(text_value(x) for x in value[:5])
    return str(value)


def product_fields(item: dict[str, Any]) -> tuple[str, str, str, str]:
    box = item.get("gridbox") or {}
    data = box.get("data") or {}
    meta = box.get("meta") or {}
    title = str(data.get("title") or data.get("fullTitle") or "(sin título)")
    brand = text_value(data.get("brand"))
    price = (data.get("price") or {}).get("price")
    if price is None:
        pen = ((data.get("zones") or {}).get("PEN") or {}).get("currentPrice") or {}
        price = pen.get("price")
    category = text_value(data.get("category") or meta.get("wonCategoryBreadcrumbs"))
    if category == "-":
        category = text_value(((data.get("keyfacts") or {}).get("wonCategoryPrimaryPath")))
    return title, str(price if price is not None else "-"), brand, category


def classify(query: str, title: str, price: str, category: str) -> tuple[str, str]:
    title_n, category_n = norm(title), norm(category)
    is_food_category = any(tag in category_n for tag in ("food", "f v", "fruta", "verdura"))
    if not is_food_category:
        return "DESCARTAR_CATEGORIA", "La categoría no es alimentación"
    if any(word in title_n for word in PET_WORDS):
        return "DESCARTAR_MASCOTAS", "El título apunta a comida/uso para mascotas"
    if query == "azucar" and any(word in title_n for word in SUGAR_FALSE_POSITIVES):
        return "REVISAR", "Posible falso positivo de azúcar"
    terms = TERMS[query]
    if not any(norm(term) in title_n for term in terms):
        return "REVISAR", "Categoría alimentaria, pero el título no confirma el producto"
    if price == "-":
        return "CANDIDATO_SIN_PRECIO", "Coincide el título, pero falta precio"
    return "CANDIDATO", "Categoría alimentaria y título coincidente"


def main() -> int:
    errors = 0
    total = 0
    candidate_total = 0
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for query in QUERIES:
            try:
                response = client.get(URL, params=dict(BASE, q=query), headers=HEADERS)
                response.raise_for_status()
                payload = response.json()
                items = payload.get("items") or []
                total += len(items)
                counts: Counter[str] = Counter()
                print(f"\nCONSULTA={query!r} HTTP={response.status_code} numFound={payload.get('numFound')} recibidos={len(items)}", flush=True)
                for item in items:
                    title, price, brand, category = product_fields(item)
                    label, reason = classify(query, title, price, category)
                    counts[label] += 1
                    if label in ("CANDIDATO", "CANDIDATO_SIN_PRECIO"):
                        candidate_total += 1
                    print(f"  [{label}] {title} | precio={price} | marca={brand} | categoría={category} | {reason}", flush=True)
                print("RESUMEN=" + " | ".join(f"{k}:{v}" for k, v in counts.items()), flush=True)
            except Exception as exc:
                errors += 1
                print(f"ERROR consulta={query!r}: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.25)
    print(f"\nTOTAL_PRODUCTOS={total} CANDIDATOS_CON_PRECIO={candidate_total} ERRORES_TECNICOS={errors}", flush=True)
    print("DIAGNÓSTICO EXPERIMENTAL: los candidatos requieren revisión; no se aplica ningún filtro al scraper ni a la app.", flush=True)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
