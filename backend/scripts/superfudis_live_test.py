"""Prueba aislada del comparador público Superfudis; no usa BD ni modifica producción."""
from __future__ import annotations

import json
import httpx

URL = "https://supercomparador-i9tw.onrender.com/api/v1/compare-basket"
PAYLOAD = {
    "items": [
        {"query": "leche entera", "quantity": 1},
        {"query": "aceite de oliva", "quantity": 1},
        {"query": "huevos", "quantity": 1},
    ],
    "retailers": ["Mercadona", "Carrefour", "Dia", "Consum", "Eroski", "El Corte Inglés", "Ahorramás", "BM", "Alcampo"],
    "include_delivery": False,
}
HEADERS = {
    "User-Agent": "SuperBarato-Research/1.0",
    "Accept": "application/json",
    "Content-Type": "application/json",
}

def main() -> None:
    print("PRUEBA SUPERFUDIS: una única petición, con espera máxima de 60 segundos.")
    try:
        response = httpx.post(URL, json=PAYLOAD, headers=HEADERS, timeout=60.0)
    except httpx.HTTPError as exc:
        print(f"ERROR_CONEXION={type(exc).__name__}: {exc}")
        return

    print(f"HTTP={response.status_code}")
    print(f"CONTENT_TYPE={response.headers.get('content-type', '')}")
    if response.status_code != 200:
        print("RESPUESTA=" + response.text[:4000])
        return

    try:
        data = response.json()
    except ValueError:
        print("ERROR: la respuesta no es JSON.")
        print("RESPUESTA=" + response.text[:4000])
        return

    print("TOP_LEVEL_KEYS=" + json.dumps(list(data) if isinstance(data, dict) else type(data).__name__))
    rendered = json.dumps(data, ensure_ascii=False, indent=2)
    print("RESULTADO_JSON=" + rendered[:18000])
    if len(rendered) > 18000:
        print("AVISO=respuesta recortada en el registro; no se ha alterado la respuesta del servidor.")

if __name__ == "__main__":
    main()
