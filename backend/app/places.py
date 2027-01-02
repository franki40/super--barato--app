"""
Localiza supermercados físicos cercanos mediante OpenStreetMap/Overpass.
No requiere claves API. Los datos de tiendas se consultan por ubicación;
los precios siguen procediendo de los adaptadores de supermercados.
"""
from __future__ import annotations

import logging
import math
import re
import time
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

import httpx

logger = logging.getLogger(__name__)


class PlacesNotConfigured(RuntimeError):
    """Compatibilidad con el endpoint; OpenStreetMap no requiere clave API."""


# Instancias globales públicas. Private.coffee permite uso en aplicaciones;
# maps.mail.ru y dresel.systems sirven como alternativas si una instancia cae.
# Se evita depender de overpass-api.de, que puede no ser accesible desde Render.
_OVERPASS_URLS = (
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://ovp.dresel.systems/api/interpreter",
)
CHAIN_SEARCH_TERMS: dict[str, str] = {
    "mercadona": "Mercadona",
    "carrefour": "Carrefour",
    "dia": "DIA",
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
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2)
         * math.sin(d_lambda / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def _norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


def _chain_for(tags: dict[str, str]) -> str | None:
    values = [_norm(str(tags.get(k, ""))) for k in ("brand", "name", "operator")]
    aliases = {
        "mercadona": ("mercadona",),
        "carrefour": ("carrefour",),
        "dia": ("dia", "supermercados dia"),
        "lidl": ("lidl",),
        "eroski": ("eroski",),
        "consum": ("consum",),
    }
    for code, needles in aliases.items():
        for value in values:
            if any(re.search(rf"(?<![a-z0-9]){re.escape(n)}(?![a-z0-9])", value)
                   for n in needles):
                return code
    return None


def _address(tags: dict[str, str]) -> str | None:
    street = " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x)
    parts = [street, tags.get("addr:postcode"), tags.get("addr:city")]
    result = ", ".join(x for x in parts if x)
    return result or None


@lru_cache(maxsize=128)
def _query_overpass(lat_rounded: float, lon_rounded: float, radius_m: int, cache_bucket: int):
    # cache_bucket changes every 10 minutes to keep public-service traffic modest.
    query = (
        "[out:json][timeout:15];("
        f'node["shop"~"supermarket|convenience"](around:{radius_m},{lat_rounded},{lon_rounded});'
        f'way["shop"~"supermarket|convenience"](around:{radius_m},{lat_rounded},{lon_rounded});'
        f'relation["shop"~"supermarket|convenience"](around:{radius_m},{lat_rounded},{lon_rounded});'
        ");out center tags;"
    )
    last_error = None
    timeout = httpx.Timeout(18.0, connect=6.0)
    for endpoint in _OVERPASS_URLS:
        try:
            response = httpx.post(
                endpoint, data={"data": query}, timeout=timeout,
                headers={"User-Agent": "SuperBarato/1.0 (supermarket locator; contact: support@superbarato.app)"},
            )
            response.raise_for_status()
            payload = response.json()
            return payload.get("elements", [])
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            logger.warning("Overpass endpoint %s no disponible: %s", endpoint, exc)
    raise RuntimeError(f"No se pudo consultar ninguna instancia OpenStreetMap/Overpass: {last_error}")


def _nearby_elements(lat: float, lon: float, radius_km: float):
    return _query_overpass(
        round(lat, 4), round(lon, 4), int(radius_km * 1000),
        int(time.time() // 600),
    )


def find_nearest_store(
    chain_code: str, lat: float, lon: float, radius_km: float
) -> StoreLocation | None:
    best = None
    for element in _nearby_elements(lat, lon, radius_km):
        tags = element.get("tags") or {}
        if _chain_for(tags) != chain_code:
            continue
        center = element.get("center") or {}
        p_lat = element.get("lat", center.get("lat"))
        p_lon = element.get("lon", center.get("lon"))
        if p_lat is None or p_lon is None:
            continue
        distance = _haversine_km(lat, lon, float(p_lat), float(p_lon))
        if distance > radius_km:
            continue
        candidate = StoreLocation(
            chain_code=chain_code,
            name=tags.get("name") or tags.get("brand") or CHAIN_SEARCH_TERMS.get(chain_code, chain_code),
            address=_address(tags),
            latitude=float(p_lat),
            longitude=float(p_lon),
            distance_km=round(distance, 2),
        )
        if best is None or candidate.distance_km < best.distance_km:
            best = candidate
    return best


def find_chains_in_radius(
    chain_codes: list[str], lat: float, lon: float, radius_km: float
) -> dict[str, StoreLocation]:
    found: dict[str, StoreLocation] = {}
    try:
        # Warm the shared cache once; each chain is then filtered locally.
        _nearby_elements(lat, lon, radius_km)
    except Exception:
        logger.exception("Fallo consultando tiendas cercanas en OpenStreetMap")
        return found
    for code in chain_codes:
        try:
            store = find_nearest_store(code, lat, lon, radius_km)
        except Exception:
            logger.exception("Fallo buscando tiendas de %s cerca de (%s, %s)", code, lat, lon)
            continue
        if store is not None:
            found[code] = store
    return found
