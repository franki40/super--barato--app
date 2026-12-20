#!/usr/bin/env python3
"""Comprueba si AZ Labs permite evaluar cobertura/consulta sin credenciales."""
import json
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://azlabs.ai/api/v1/grocery"

def request(path):
    req = urllib.request.Request(
        BASE + path,
        headers={"User-Agent": "SuperBarato/0.1 (source-evaluation)", "Accept": "application/json",
                 "X-AZLabs-Client": "direct"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            body = response.read().decode("utf-8")
            return {"status": response.status, "headers": dict(response.headers),
                    "body": json.loads(body) if body else None}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            body = body[:3000]
        return {"status": exc.code, "body": body}
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

def main():
    stores = request("/stores?country=es")
    print(json.dumps({"endpoint": "stores", **stores}, ensure_ascii=False))
    query = urllib.parse.urlencode({"q": "leche entera 1 l", "country": "es", "postcode": "46001", "limit": 5})
    compare = request("/compare?" + query)
    print(json.dumps({"endpoint": "compare", **compare}, ensure_ascii=False))
    result = {"stores": stores, "compare": compare}
    with open("azlabs-public-check.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    if stores.get("status") == 200 and compare.get("status") == 200:
        print("PUBLIC_API_ACCESS=AVAILABLE")
    elif stores.get("status") == 200:
        print("PUBLIC_API_ACCESS=STORES_ONLY")
    else:
        print("PUBLIC_API_ACCESS=API_KEY_REQUIRED_OR_UNAVAILABLE")

if __name__ == "__main__":
    main()
