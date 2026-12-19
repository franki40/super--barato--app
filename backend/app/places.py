"""
Localiza tiendas físicas de cada cadena de supermercado cerca de una
ubicación dada, usando la API de Google Places (Nearby Search).

Esto es independiente de los scrapers: los scrapers leen el catálogo
*online* de cada cadena (precios), mientras que este módulo resuelve
qué cadenas tienen una tienda *física* dentro de un radio dado alrededor
del usuario, para la búsqueda "por cercanía" (/api/v1/cheapest-nearby).
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_NEARBY_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"

# Términos de búsqueda usados en Google Places para cada cadena. Se busca
# por nombre de cadena como palabra clave (keyword), no por "type", porque
# Google no tiene una categoría específica por cadena de supermercado.
CHAIN_SEARCH_TERMS: dict[str, str] = {
    "mercadona": "Mercadona",
    "carrefour": "Carrefour",
    "dia": "Supermercado Dia",
    "lidl": "Lidl",
    "eroski": "Eroski",
    "consum": "Consum",
}


@dataclass
class StoreLocation:
    chain_code: str
    name: str
    address: str | None
    latitude: float
    longitude: float
    distance_km: float


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0  # radio medio de la Tierra en km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


class PlacesNotConfigured(RuntimeError):
    """Se intentó usar la búsqueda por cercanía sin GOOGLE_PLACES_API_KEY configurada."""


def find_nearest_store(
    chain_code: str, lat: float, lon: float, radius_km: float
) -> StoreLocation | None:
    """
    Devuelve la tienda física más cercana de una cadena dentro de un radio,
    o None si no hay ninguna. Lanza PlacesNotConfigured si falta la API key,
    y RuntimeError si Google Places devuelve un error inesperado.
    """
    if not settings.google_places_api_key:
        raise PlacesNotConfigured(
            "GOOGLE_PLACES_API_KEY no está configurada en el servidor"
        )

    keyword = CHAIN_SEARCH_TERMS.get(chain_code, chain_code)
    params = {
        "location": f"{lat},{lon}",
        "radius": int(radius_km * 1000),
        "keyword": keyword,
        "type": "supermarket",
        "key": settings.google_places_api_key,
    }
    try:
        resp = httpx.get(_NEARBY_SEARCH_URL, params=params, timeout=10.0)
        resp.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"fallo consultando Google Places para {chain_code}: {exc!r}") from exc

    data = resp.json()
    status = data.get("status")
    if status not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(
            f"Google Places devolvió estado {status!r} para {chain_code}: "
            f"{data.get('error_message', '')}"
        )

    best: StoreLocation | None = None
    for place in data.get("results", []):
        loc = place.get("geometry", {}).get("location", {})
        p_lat, p_lon = loc.get("lat"), loc.get("lng")
        if p_lat is None or p_lon is None:
            continue
        dist = _haversine_km(lat, lon, p_lat, p_lon)
        if dist > radius_km:
            continue
        if best is None or dist < best.distance_km:
            best = StoreLocation(
                chain_code=chain_code,
                name=place.get("name", keyword),
                address=place.get("vicinity"),
                latitude=p_lat,
                longitude=p_lon,
                distance_km=round(dist, 2),
            )
    return best


def find_chains_in_radius(
    chain_codes: list[str], lat: float, lon: float, radius_km: float
) -> dict[str, StoreLocation]:
    """
    Para cada código de cadena dado, busca su tienda más cercana dentro del
    radio. Devuelve solo las que tienen al menos una tienda dentro del radio.
    Si una cadena falla (p.ej. error puntual de Google), se omite y se
    registra el error, en vez de hacer fallar la búsqueda entera.
    """
    found: dict[str, StoreLocation] = {}
    for code in chain_codes:
        try:
            store = find_nearest_store(code, lat, lon, radius_km)
        except PlacesNotConfigured:
            raise
        except Exception:
            logger.exception("Fallo buscando tiendas de %s cerca de (%s, %s)", code, lat, lon)
            continue
        if store is not None:
            found[code] = store
    return found
