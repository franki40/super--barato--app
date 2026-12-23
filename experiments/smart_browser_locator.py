"""Navegador Chromium normal para localizar productos en webs oficiales.
No inicia sesión, no compra, no extrae precios y no elude CAPTCHA/controles.
Los resultados son pistas de localización, no prueba de stock/precio en tienda física.
"""
import json, re, time
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

SITES = {
    "carrefour": "https://www.carrefour.es/",
    "dia": "https://www.dia.es/",
    "eroski": "https://supermercado.eroski.es/es/",
}
QUERIES = ["leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido"]
OUT = "smart-browser-locator-report.json"

def visible_product_links(page, domain, query):
    links = page.locator("a[href]").evaluate_all("""els => els.map(a => ({
      text: (a.innerText || a.getAttribute('aria-label') || '').trim(),
      href: a.href
    }))""")
    found, seen = [], set()
    tokens = [x for x in re.findall(r"[a-záéíóúñ0-9]+", query.lower()) if len(x) > 2]
    for a in links:
        href, label = a["href"], re.sub(r"\s+", " ", a["text"])
        host = (urlparse(href).hostname or "").lower()
        if not (host == domain or host.endswith("." + domain)): continue
        if not label or href in seen: continue
        low = label.lower()
        if any(t in low for t in tokens) or any(x in href.lower() for x in ("producto", "product", "p/")):
            seen.add(href)
            found.append({"name": label[:180], "url": href})
    return found[:15]

def search_site(browser, retailer, home, query):
    page = browser.new_page(locale="es-ES")
    page.set_default_timeout(12000)
    result = {"query": query, "status": "unknown", "results": [], "page_title": "", "search_method": None}
    try:
        response = page.goto(home, wait_until="domcontentloaded", timeout=35000)
        result["http_status"] = response.status if response else None
        page.wait_for_timeout(2500)
        result["page_title"] = page.title()
        # Dismiss only ordinary consent banners; never interact with authentication or challenges.
        for pattern in [r"aceptar todas", r"aceptar", r"solo necesarias", r"continuar sin aceptar"]:
            try:
                btn = page.get_by_role("button", name=re.compile(pattern, re.I)).first
                if btn.is_visible(timeout=500):
                    btn.click(timeout=1000); page.wait_for_timeout(700); break
            except Exception: pass
        inputs = page.locator("input:visible")
        chosen = None
        for i in range(min(inputs.count(), 30)):
            el = inputs.nth(i)
            meta = " ".join([(el.get_attribute("placeholder") or ""), (el.get_attribute("aria-label") or ""), (el.get_attribute("type") or ""), (el.get_attribute("name") or "")]).lower()
            if any(k in meta for k in ("buscar", "search", "producto", "query")) or (el.get_attribute("type") in ("search", "text")):
                chosen = el; break
        if chosen:
            chosen.fill(query)
            chosen.press("Enter")
            page.wait_for_timeout(4000)
            result["search_method"] = "visible_search_input"
        else:
            result["search_method"] = "no_visible_search_input"
        domain = urlparse(home).hostname
        result["results"] = visible_product_links(page, domain, query)
        # Capture relevant visible text to diagnose pages where products are rendered without links.
        body = re.sub(r"\s+", " ", page.locator("body").inner_text()[:7000])
        result["visible_text_has_query"] = query.casefold() in body.casefold()
        result["final_url"] = page.url
        result["status"] = "completed"
    except Exception as e:
        result.update({"status":"error", "error_type":type(e).__name__, "error":str(e)[:350]})
    finally:
        page.close()
    return result

def main():
    report = {"mode":"normal_chromium_browser_locator_only", "prices_extracted":False,
              "stock_verified":False, "online_results_are_not_physical_store_proof":True,
              "generated_at":time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "retailers":{}}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for retailer, home in SITES.items():
            report["retailers"][retailer] = {"home":home, "queries":[]}
            for query in QUERIES:
                report["retailers"][retailer]["queries"].append(search_site(browser, retailer, home, query))
                time.sleep(1)
        browser.close()
    with open(OUT,"w",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False,indent=2)
    for name, data in report["retailers"].items():
        count=sum(len(q["results"]) for q in data["queries"])
        errs=sum(q["status"]=="error" for q in data["queries"])
        print(f"{name}: {count} enlaces localizados; {errs}/6 errores")
    print("Informe:", OUT)

if __name__=="__main__": main()
