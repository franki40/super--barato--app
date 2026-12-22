"""Diagnóstico aislado: ¿se puede usar el buscador real de carrefour.es
(no la API, bloqueada) con un navegador real, bloqueando imágenes/CSS/
fuentes para ahorrar recursos, y extrayendo solo nombre + precio + precio
por unidad (igual que Mercadona/Consum)?

También mide la memoria pico del proceso (Python + Chromium) para saber
si esto podría caber en el plan gratuito de Render (512 MB).

No modifica ningún scraper existente. No escribe en la base de datos.
Solo diagnóstico, pensado para ejecutarse en CI (el sandbox no tiene
acceso de red a dominios externos).
"""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime, timezone

import psutil
from playwright.sync_api import sync_playwright

QUERIES = ["leche entera"]
UNIT_PRICE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*€\s*/\s*(l|kg|litro|kilo)", re.IGNORECASE)
PRICE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*€")

# Prueba de control: ¿el 403 anterior fue por bloquear CSS/imágenes/fuentes,
# o por repetir peticiones seguidas desde la misma IP? Aquí NO bloqueamos
# nada (igual que el primer diagnóstico, que sí funcionó) para aislar la causa.
BLOQUEAR_RECURSOS = os.environ.get("CARREFOUR_BLOQUEAR_RECURSOS", "0") == "1"
BLOCKED_RESOURCE_TYPES = {"image", "stylesheet", "font", "media"}

_peak_rss_mb = 0.0
_stop_sampling = False


def _sample_memory() -> None:
    """Hilo en segundo plano: suma la RSS de este proceso Python más la de
    todos los procesos chromium/chrome lanzados por Playwright, y se queda
    con el máximo visto."""
    global _peak_rss_mb
    this_pid = psutil.Process().pid
    while not _stop_sampling:
        total = psutil.Process(this_pid).memory_info().rss
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                name = (proc.info["name"] or "").lower()
                if "chrom" in name:
                    total += proc.info["memory_info"].rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        total_mb = total / (1024 * 1024)
        if total_mb > _peak_rss_mb:
            _peak_rss_mb = total_mb
        time.sleep(0.5)


def _block_unneeded_resources(route) -> None:
    if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
        route.abort()
    else:
        route.continue_()


def _try_accept_cookies(page) -> None:
    candidatos = [
        "button:has-text('Aceptar')",
        "button:has-text('ACEPTAR')",
        "#onetrust-accept-btn-handler",
        "button:has-text('Aceptar todas')",
    ]
    for selector in candidatos:
        try:
            locator = page.locator(selector).first
            if locator.is_visible(timeout=2000):
                locator.click(timeout=2000)
                print(f"COOKIES_ACEPTADAS_CON={selector!r}")
                return
        except Exception:
            continue
    print("COOKIES_NO_SE_ENCONTRO_BANNER")


def _find_search_input(page):
    candidatos = [
        "input[type='search']",
        "input[placeholder*='uscar' i]",
        "input[name*='search' i]",
        "input[data-testid*='search' i]",
        "input#search",
    ]
    for selector in candidatos:
        try:
            locator = page.locator(selector).first
            if locator.is_visible(timeout=2000):
                print(f"INPUT_BUSQUEDA_ENCONTRADO={selector!r}")
                return locator
        except Exception:
            continue
    return None


def _buscar(page, query: str) -> None:
    print(f"=== BUSQUEDA: {query!r} ===")
    input_locator = _find_search_input(page)
    if input_locator is None:
        print("NO_SE_ENCONTRO_INPUT_DE_BUSQUEDA")
        return

    try:
        outer_html = input_locator.evaluate("el => el.outerHTML")
        print(f"INPUT_OUTER_HTML={outer_html[:300]!r}")
    except Exception as exc:
        print(f"NO_SE_PUDO_LEER_OUTER_HTML={exc}")

    try:
        input_locator.click(timeout=5000)
    except Exception as exc:
        print(f"CLICK_NORMAL_FALLO={exc}")
        try:
            input_locator.click(timeout=5000, force=True)
            print("CLICK_FORZADO_OK")
        except Exception as exc2:
            print(f"CLICK_FORZADO_TAMBIEN_FALLO={exc2}")
            page.screenshot(path=f"carrefour-busqueda-error-{query.replace(' ', '_')}.png", full_page=True)
            return

    try:
        input_locator.fill(query, timeout=5000)
    except Exception as exc:
        print(f"FILL_FALLO={exc}, probando type() caracter a caracter")
        try:
            input_locator.type(query, delay=50, timeout=10000)
        except Exception as exc2:
            print(f"TYPE_TAMBIEN_FALLO={exc2}")
            page.screenshot(path=f"carrefour-busqueda-error-{query.replace(' ', '_')}.png", full_page=True)
            return

    input_locator.press("Enter")
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception as exc:
        print(f"NETWORKIDLE_TIMEOUT={exc}")
    page.wait_for_timeout(1500)

    print(f"URL_RESULTADOS={page.url}")
    print(f"TITULO_RESULTADOS={page.title()!r}")

    # No sabemos aún el selector exacto de las tarjetas de producto:
    # probamos varios candidatos genéricos y mostramos cuántos matches da cada uno.
    candidatos_tarjeta = [
        "[data-testid*='product' i]",
        "article",
        "li[class*='product' i]",
        "div[class*='product-card' i]",
        "a[href*='/p']",
    ]
    for selector in candidatos_tarjeta:
        count = page.locator(selector).count()
        print(f"CANDIDATO_TARJETA {selector!r} -> {count} elementos")

    # Mejor candidato probable: enlaces a fichas de producto ("/p" al final de la URL,
    # como vimos en el diagnóstico anterior: .../R-551303199/p)
    tarjetas = page.locator("a[href*='/p']")
    total = min(tarjetas.count(), 8)
    print(f"EXTRAYENDO_PRIMERAS={total}_TARJETAS_DE_a[href*='/p']")
    for i in range(total):
        tarjeta = tarjetas.nth(i)
        try:
            texto = " ".join(tarjeta.inner_text(timeout=3000).split())
        except Exception as exc:
            print(f"TARJETA_{i}_ERROR={exc}")
            continue
        href = tarjeta.get_attribute("href") or ""
        precios = PRICE_RE.findall(texto)
        unit_match = UNIT_PRICE_RE.search(texto)
        print(f"TARJETA_{i}_HREF={href}")
        print(f"TARJETA_{i}_TEXTO={texto[:200]!r}")
        print(f"TARJETA_{i}_PRECIOS_DETECTADOS={precios}")
        print(f"TARJETA_{i}_PRECIO_POR_UNIDAD={unit_match.group(0) if unit_match else None}")


def main() -> None:
    global _stop_sampling
    sampler = threading.Thread(target=_sample_memory, daemon=True)
    sampler.start()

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
        if BLOQUEAR_RECURSOS:
            context.route("**/*", _block_unneeded_resources)
        print(f"BLOQUEAR_RECURSOS={BLOQUEAR_RECURSOS}")
        print(f"HORA_INICIO_UTC={datetime.now(timezone.utc).isoformat()}")
        page = context.new_page()

        response = page.goto("https://www.carrefour.es/", wait_until="domcontentloaded", timeout=30000)
        print(f"STATUS_HOMEPAGE={response.status if response else None}")

        _try_accept_cookies(page)

        for query in QUERIES:
            try:
                _buscar(page, query)
            except Exception as exc:
                print(f"BUSQUEDA_{query!r}_FALLO_INESPERADO={exc}")

        browser.close()

    _stop_sampling = True
    sampler.join(timeout=2)
    print(f"MEMORIA_PICO_TOTAL_MB={_peak_rss_mb:.1f}")


if __name__ == "__main__":
    main()
