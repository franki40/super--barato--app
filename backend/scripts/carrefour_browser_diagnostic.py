"""Diagnóstico aislado: ¿un navegador real (Playwright/Chromium) consigue
pasar el bloqueo anti-bot de carrefour.es que con httpx da 403?

El usuario ha autorizado explícitamente esta prueba sabiendo que supone
saltarse esa protección anti-bot (ver conversación del proyecto). Es
solo un diagnóstico de viabilidad: no se integra en ningún scraper ni
se despliega hasta que el usuario decida si quiere seguir por esta vía
de forma permanente.

No modifica ningún scraper existente. No escribe en la base de datos.
"""
from __future__ import annotations

import json
import re

from playwright.sync_api import sync_playwright

PRODUCT_URL = "https://www.carrefour.es/supermercado/aceite-de-oliva-virgen-extra-hojiblanca-carbonell-1-l/R-551303199/p"
PRICE_RE = re.compile(r"\d+[.,]\d{2}\s*€")


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
            ),
            locale="es-ES",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        response = page.goto(PRODUCT_URL, wait_until="domcontentloaded", timeout=30000)
        print(f"STATUS_INICIAL={response.status if response else None}")

        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception as exc:
            print(f"NETWORKIDLE_TIMEOUT={exc}")

        page.wait_for_timeout(2000)

        title = page.title()
        print(f"TITULO_PAGINA={title!r}")

        html = page.content()
        print(f"HTML_LEN={len(html)}")

        # ¿Sigue habiendo una página de bloqueo/challenge (Akamai, Cloudflare...)?
        bloqueo_hints = ["access denied", "request blocked", "are you a human",
                         "verificando que eres humano", "challenge-platform", "px-captcha"]
        encontrados = [h for h in bloqueo_hints if h in html.lower()]
        print(f"PISTAS_DE_BLOQUEO={encontrados}")

        precios_texto = PRICE_RE.findall(html)
        print(f"PRECIOS_EN_HTML={precios_texto[:10]}")

        # Intentar leer el precio tal como lo vería una persona, desde el DOM visible.
        try:
            price_locator = page.locator("[class*='price' i]").first
            price_text = price_locator.inner_text(timeout=5000)
            print(f"PRECIO_VISIBLE_EN_DOM={price_text!r}")
        except Exception as exc:
            print(f"NO_SE_ENCONTRO_PRECIO_EN_DOM={exc}")

        jsonld_scripts = page.locator("script[type='application/ld+json']")
        count = jsonld_scripts.count()
        print(f"NUM_BLOQUES_JSONLD={count}")
        for i in range(count):
            content = jsonld_scripts.nth(i).inner_text()
            if '"price"' in content or '"offers"' in content:
                try:
                    data = json.loads(content)
                except json.JSONDecodeError:
                    data = None
                print(f"JSONLD_{i}_CON_PRECIO_CRUDO=" + " ".join(content.split())[:500])
                print(f"JSONLD_{i}_PARSEADO={data}")

        page.screenshot(path="carrefour-producto.png", full_page=True)

        browser.close()


if __name__ == "__main__":
    main()
