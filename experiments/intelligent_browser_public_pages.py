"""Prueba aislada de navegador Chromium normal sobre páginas públicas de productos.
No inicia sesión, no añade al carrito y no intenta sortear controles de acceso.
Los precios online se registran como NO verificados para tienda física.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

PAGES = {
    "carrefour": {
        "url": "https://www.carrefour.es/supermercado/productoscrf-entera/F-1kc6vZ11cx/g",
        "store": "Carrefour Alfafar (46910)",
    },
    "dia": {
        "url": "https://www.dia.es/huevos-leche-y-mantequilla/leche/entera/c/13uoF18h0",
        "store": "DIA Av. de l'Oest, 19, Valencia (46001)",
    },
    "eroski": {
        "url": "https://supermercado.eroski.es/es/supermercado/ahorroeroski/2059806-alimentacion/2059807-leche-batidos-y-bebidas-vegetales/",
        "store": "EROSKI/city Marqués de Dos Aigües, Valencia (46002)",
    },
}
OUT = Path("intelligent-browser-report.json")
PRICE_RE = re.compile(r"(?<!\\d)(\\d{1,3}(?:\\.\\d{3})*,\\d{2})\\s*€")
UNIT_RE = re.compile(r"(\\d+(?:[,.]\\d+)?\\s*€\\s*/\\s*(?:l|litro|kg|unidad))", re.I)


def extract_price_context(text: str):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    found = []
    for i, line in enumerate(lines):
        if PRICE_RE.search(line) or UNIT_RE.search(line):
            context = " | ".join(lines[max(0, i - 2): min(len(lines), i + 2)])
            found.append({"context": context[:500]})
    # Remove repeated adjacent contexts caused by duplicated responsive DOM nodes.
    unique = []
    seen = set()
    for item in found:
        if item["context"] not in seen:
            seen.add(item["context"])
            unique.append(item)
    return unique[:100]


def main():
    report = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "method": "Playwright Chromium normal, JavaScript rendered",
        "notice": "Public web catalogue only; online prices are not verified as physical-store prices.",
        "results": {},
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="es-ES", timezone_id="Europe/Madrid")
        page = context.new_page()
        page.set_default_timeout(20000)
        for retailer, cfg in PAGES.items():
            item = {
                "url": cfg["url"],
                "requested_store": cfg["store"],
                "store_price_verified": False,
            }
            try:
                response = page.goto(cfg["url"], wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(7000)
                item["http_status"] = response.status if response else None
                item["final_url"] = page.url
                item["title"] = page.title()
                body = page.locator("body").inner_text(timeout=15000)
                item["body_chars"] = len(body)
                item["price_contexts"] = extract_price_context(body)
                item["price_context_count"] = len(item["price_contexts"])
                item["page_text_sample"] = body[:5000]
                lower = body.casefold()
                item["possible_consent_or_access_gate"] = any(
                    term in lower for term in ("captcha", "verifica que eres", "acceso denegado", "access denied")
                )
                item["status"] = "loaded" if len(body) > 300 else "empty_or_blocked"
            except Exception as exc:
                item["status"] = "error"
                item["error_type"] = type(exc).__name__
                item["error"] = str(exc)[:700]
            report["results"][retailer] = item
            print(f"{retailer}: {item['status']} — HTTP {item.get('http_status')} — precios/contextos {item.get('price_context_count', 0)}")
        browser.close()
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Informe:", OUT)


if __name__ == "__main__":
    main()
