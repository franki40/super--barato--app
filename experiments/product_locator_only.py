"""Prueba aislada: localizar páginas públicas de productos, sin extraer ni comparar precios.

Usa únicamente resultados públicos de un buscador general y conserva enlaces de
los dominios oficiales de Carrefour, DIA y Eroski. No usa login, APIs privadas
ni técnicas para eludir controles. No forma parte del backend de producción.
"""
from __future__ import annotations

import json
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, urlparse
from urllib.request import Request, urlopen

OUT = "product-locator-only-report.json"
ENGINE = "https://html.duckduckgo.com/html/?q="
RETAILERS = {
    "carrefour": ("carrefour.es", "Carrefour Alfafar 46910"),
    "dia": ("dia.es", "DIA Valencia 46001"),
    "eroski": ("eroski.es", "Eroski Valencia 46002"),
}
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido")


class ResultsParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self._anchor = None
        self._snippet = None
        self._capture = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()
        if tag == "a" and "result__a" in classes:
            self._anchor = {"href": attrs.get("href", ""), "title": ""}
            self._capture = "title"
        elif "result__snippet" in classes:
            self._snippet = ""
            self._capture = "snippet"

    def handle_data(self, data):
        if self._capture == "title" and self._anchor is not None:
            self._anchor["title"] += data
        elif self._capture == "snippet" and self._snippet is not None:
            self._snippet += data

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor is not None:
            self.items.append({**self._anchor, "snippet": self._snippet or ""})
            self._anchor = None
            self._capture = None
        elif self._capture == "snippet":
            self._capture = None


def resolve_url(raw):
    parsed = urlparse(raw)
    if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        return target or raw
    return raw


def official_domain(url, domain):
    host = (urlparse(url).hostname or "").lower()
    return host == domain or host.endswith("." + domain)


def search_one(retailer, domain, location, query):
    q = f"site:{domain} {query} {location}"
    req = Request(ENGINE + quote_plus(q), headers={"User-Agent": "Mozilla/5.0 (compatible; SuperBaratoProductLocator/0.1)"})
    with urlopen(req, timeout=20) as response:
        html = response.read().decode("utf-8", errors="replace")
    parser = ResultsParser()
    parser.feed(html)
    results = []
    seen = set()
    for item in parser.items:
        url = resolve_url(item["href"])
        if not official_domain(url, domain) or url in seen:
            continue
        seen.add(url)
        results.append({
            "title": " ".join(item["title"].split()),
            "url": url,
            "snippet": " ".join(item["snippet"].split()),
            "product_match": query.casefold() in (item["title"] + " " + item["snippet"]).casefold(),
        })
    return {"query": query, "results": results[:8], "result_count": len(results)}


def main():
    report = {
        "mode": "locator_only",
        "prices_extracted": False,
        "price_comparison_performed": False,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "retailers": {},
    }
    for retailer, (domain, location) in RETAILERS.items():
        store = {"domain": domain, "location_hint": location, "status": "completed", "queries": {}}
        for query in QUERIES:
            try:
                store["queries"][query] = search_one(retailer, domain, location, query)
            except Exception as exc:
                store["queries"][query] = {"query": query, "error_type": type(exc).__name__, "error": str(exc)[:400], "results": []}
            time.sleep(1.5)
        report["retailers"][retailer] = store
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    for retailer, data in report["retailers"].items():
        found = sum(len(q.get("results", [])) for q in data["queries"].values())
        errors = sum("error" in q for q in data["queries"].values())
        print(f"{retailer}: {found} páginas oficiales localizadas; {errors}/{len(QUERIES)} consultas con error")
    print("Informe:", OUT)


if __name__ == "__main__":
    main()
