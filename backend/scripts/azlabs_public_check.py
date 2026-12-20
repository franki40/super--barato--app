#!/usr/bin/env python3
"""Validación acotada de AZ Labs con clave privada de GitHub Actions."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://azlabs.ai/api/v1/grocery"
QUERIES = (
    "leche entera 1 l",
    "huevos 12 unidades",
    "aceite de oliva virgen extra 1 l",
    "arroz redondo 1 kg",
    "yogur natural 1 kg",
)

def request(path, api_key):
    req = urllib.request.Request(
        BASE + path,
        headers={
            "User-Agent": "SuperBarato/0.1 (source-evaluation)",
            "Accept": "application/json",
            "X-AZLabs-Client": "direct",
            "Authorization": f"Bearer {api_key}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            body = response.read().decode("utf-8")
            return {"status": response.status, "body": json.loads(body) if body else None}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            body = body[:2000]
        return {"status": exc.code, "body": body}
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

def main():
    api_key = os.environ.get("AZLABS_API_KEY", "").strip()
    if not api_key:
        print("AZLABS_API_KEY no configurada; prueba omitida sin exponer credenciales.")
        return 0
    stores = request("/stores?country=es", api_key)
    print(json.dumps({"endpoint": "stores", **stores}, ensure_ascii=False))
    comparisons = {}
    for query in QUERIES:
        params = urllib.parse.urlencode({
            "q": query, "country": "es", "postcode": "46001", "limit": 5
        })
        result = request("/compare?" + params, api_key)
        comparisons[query] = result
        print(json.dumps({"query": query, **result}, ensure_ascii=False))
    output = {"stores": stores, "comparisons": comparisons}
    with open("azlabs-validation-results.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    if stores.get("status") != 200:
        raise RuntimeError("No se pudo consultar la cobertura de supermercados.")
    if not any(r.get("status") == 200 for r in comparisons.values()):
        raise RuntimeError("La API no devolvió ninguna comparación válida.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
