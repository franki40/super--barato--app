"""Diagnóstico aislado: cobertura real de Open Prices (Open Food Facts)
para Carrefour (y de paso Lidl/DIA/Eroski) cerca de Valencia.

Open Prices es un proyecto de datos abiertos (licencia ODbL) de precios
enviados por voluntarios con foto del ticket/etiqueta, con ubicación
(lat/lon vía OpenStreetMap). La lectura (GET) no requiere cuenta ni
clave de API. No sustituye un catálogo completo: solo cubre lo que la
gente haya fotografiado y subido, así que la pregunta real es cuánta
cobertura hay en Valencia, no si la vía es legal (lo es).

No modifica ningún scraper existente. No escribe en la base de datos.
"""
from __future__ import annotations

import json

import httpx

_API_BASE = "https://prices.openfoodfacts.org/api/v1/prices"
_VALENCIA_LAT = 39.4699
_VALENCIA_LON = -0.3763
_RADIUS_KM = 15

_CHAINS = ("Carrefour", "Eroski", "Dia", "Lidl")


def main() -> None:
    client = httpx.Client(
        timeout=httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0),
        headers={"User-Agent": "SuperBarato/0.1 (source-evaluation)"},
    )
    try:
        for chain in _CHAINS:
            resp = client.get(_API_BASE, params={
                "location__osm_address_country_code": "ES",
                "location__osm_name__like": chain,
                "lat": _VALENCIA_LAT,
                "lon": _VALENCIA_LON,
                "radius_km": _RADIUS_KM,
                "size": 20,
                "order_by": "-created",
            })
            print(f"OPEN_PRICES_STATUS cadena={chain} http={resp.status_code}")
            resp.raise_for_status()
            payload = resp.json()
            count = payload.get("total") if isinstance(payload, dict) else None
            items = payload.get("items", []) if isinstance(payload, dict) else []
            print(f"OPEN_PRICES_TOTAL cadena={chain} total={count} items_en_pagina={len(items)}")
            for item in items[:8]:
                loc = item.get("location") or {}
                print("OPEN_PRICES_ITEM=" + json.dumps({
                    "cadena": chain,
                    "producto": item.get("product_name"),
                    "precio": item.get("price"),
                    "moneda": item.get("currency"),
                    "fecha": item.get("date"),
                    "tienda_osm_name": loc.get("osm_name"),
                    "tienda_osm_brand": loc.get("osm_brand"),
                    "ciudad": loc.get("osm_address_city"),
                    "codigo_postal": loc.get("osm_address_postcode"),
                }, ensure_ascii=False, default=str))

        # Sin filtro de cadena, solo por cercanía, para ver qué tiendas hay realmente en Valencia.
        resp = client.get(_API_BASE, params={
            "location__osm_address_country_code": "ES",
            "lat": _VALENCIA_LAT, "lon": _VALENCIA_LON, "radius_km": _RADIUS_KM,
            "size": 50, "order_by": "-created",
        })
        payload = resp.json()
        items = payload.get("items", [])
        print(f"OPEN_PRICES_TOTAL_GENERAL_VALENCIA total={payload.get('total')} items_en_pagina={len(items)}")
        marcas = sorted({
            (it.get("location") or {}).get("osm_brand") or (it.get("location") or {}).get("osm_name") or "?"
            for it in items
        })
        print(f"OPEN_PRICES_TIENDAS_REALES_VALENCIA={marcas}")
    finally:
        client.close()


if __name__ == "__main__":
    main()
