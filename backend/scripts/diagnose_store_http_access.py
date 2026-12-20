#!/usr/bin/env python3
"""Diagnóstico no invasivo de 403 con identificación transparente.

Una única petición por supermercado. No reintenta, no resuelve desafíos,
no rota IP, no usa proxies ni automatiza navegadores.
"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = (
    "SuperBarato/1.0 "
    "(+https://github.com/franki40/super--barato--app)"
)
REQUESTS = (
    ("dia", "https://www.dia.es/search?q=leche%20entera"),
    ("carrefour", "https://www.carrefour.es/search?q=leche%20entera"),
    ("eroski", "https://supermercado.eroski.es/es/search/?text=leche%20entera"),
)
CHALLENGE_MARKERS = (
    "captcha", "cloudflare", "challenge-platform", "access denied",
    "automated requests", "are you human", "robot",
)


def main() -> None:
    for store, url in REQUESTS:
        request = Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "es-ES,es;q=0.9",
            },
        )
        try:
            with urlopen(request, timeout=15) as response:
                status = response.status
                final_url = response.geturl()
                content_type = response.headers.get("Content-Type", "")
                body = response.read(4096).decode("utf-8", errors="replace")
        except HTTPError as exc:
            status = exc.code
            final_url = exc.geturl()
            content_type = exc.headers.get("Content-Type", "")
            body = exc.read(4096).decode("utf-8", errors="replace")
        except (URLError, TimeoutError, OSError) as exc:
            print(json.dumps({
                "store": store, "result": "network_error",
                "error_type": type(exc).__name__, "error": str(exc)[:300],
            }, ensure_ascii=False))
            continue

        lowered = body.lower()
        print(json.dumps({
            "store": store,
            "status": status,
            "final_url": final_url,
            "content_type": content_type,
            "body_sample_bytes": len(body.encode("utf-8")),
            "challenge_markers": [
                marker for marker in CHALLENGE_MARKERS if marker in lowered
            ],
            "sample": " ".join(body.split())[:350],
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
