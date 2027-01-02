"""Agregador de búsquedas en vivo; no escribe en la base de datos."""
from __future__ import annotations

import logging
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from app.scrapers.base import BaseScraper
from app.scrapers.mercadona import MercadonaScraper
from app.scrapers.consum import ConsumScraper
from app.buscador_supermercados.lidl_api import LidlApiSearch
from app.buscador_supermercados.quecomprar_api import fetch_flyer_offers
from app.buscador_supermercados.carrefour_alfafar import fetch_carrefour_alfafar_offers

logger = logging.getLogger(__name__)
# No se modifican los scrapers de Mercadona ni Consum.
SEARCHERS: tuple[type[BaseScraper], ...] = (
    MercadonaScraper, ConsumScraper, LidlApiSearch
)


def _normalise(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()



def _canonical_query(query: str) -> str:
    """Normaliza sinónimos y tamaños para buscar productos equivalentes.

    "Pata jamón serrano 8kg" debe consultar el catálogo como "jamon serrano":
    los catálogos suelen indexar el tipo de producto, no la expresión "pata",
    y el tamaño no debe impedir comparar formatos por €/kg.
    """
    terms = _normalise(query).split()
    if not terms:
        return query
    if "jamon" in terms and "serrano" in terms:
        return " ".join(term for term in terms if term not in {"pata", "pieza", "kg", "kilo", "kilos"} and not re.fullmatch(r"\\d+(?:[.,]\\d+)?(?:kg|kilo|kilos|g)?", term))
    return query


def _expected_unit(query: str) -> str | None:
    """Unidad común de referencia para categorías cuyo formato está verificado."""
    first = _normalise(_canonical_query(query)).split()
    if not first:
        return None
    category = first[0]
    if category in {"huevo", "huevos"}:
        return "docena"
    if category in {"leche", "aceite"}:
        return "L"
    if category in {"arroz", "pasta", "yogur", "jamon"}:
        return "kg"
    return None


def _unit_is_verified(supermarket_code: str, unit_size: str | None, expected_unit: str) -> bool:
    """Comprueba la unidad de cada resultado antes de compararlo."""
    # Mercadona price_per_unit procede de reference_price; el diagnóstico
    # confirmó la unidad de referencia de las categorías admitidas.
    if supermarket_code == "mercadona":
        return True
    if supermarket_code not in {"consum", "lidl", "carrefour", "eroski"} or not unit_size:
        return False

    description = _normalise(unit_size)
    if expected_unit == "L":
        return bool(re.search(r"\b\d+(?:[.,]\d+)?\s*(?:l|litro|litros|ml)\b", description))
    if expected_unit == "kg":
        return bool(re.search(r"\b\d+(?:[.,]\d+)?\s*(?:kg|kilo|kilos|gr|g)\b", description))
    if expected_unit == "docena":
        # Consum expresa medias docenas como "0,5 Dc"; la normalización
        # convierte la coma decimal en espacio, por lo que comprobamos la unidad.
        return bool(re.search(r"\b(?:dc|docena|docenas)\b", description))
    return False


def _is_relevant(query: str, product_name: str) -> bool:
    """Exige que el producto principal coincida, no solo que mencione un ingrediente."""
    query_terms = _normalise(_canonical_query(query)).split()
    name_terms = _normalise(product_name).split()
    if not query_terms or not name_terms:
        return False
    if name_terms[0] != query_terms[0]:
        return False

    # "Desnatado" suele aparecer en catálogo como "0% MG".
    # Solo aceptamos yogur natural con 0% de materia grasa explícito y
    # descartamos versiones edulcoradas, de sabores o tipo griego.
    if query_terms[0] == "yogur" and "desnatado" in query_terms:
        required = [term for term in query_terms if term != "desnatado"]
        if not all(term in name_terms for term in required):
            return False
        if not ("0" in name_terms and "mg" in name_terms):
            return False
        if any(term in {"edulcorado", "sabores", "frutas", "liquido", "griego"} for term in name_terms):
            return False
    elif not all(term in name_terms for term in query_terms):
        return False

    if query_terms[0] in {"huevo", "huevos"}:
        excluded = {
            "codorniz", "cocido", "cocidos", "chocolate", "sorpresa",
            "hilado", "flan", "claras", "bizcocho", "bizcochos",
        }
        if any(term in excluded for term in name_terms):
            return False
    if query_terms[0] == "leche" and "condensada" in name_terms:
        return False
    return True


def _to_float(value: Any) -> float | None:
    """Convierte precios numéricos o texto numérico; descarta valores inválidos."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None



def _is_relevant_flyer(query: str, item: dict[str, Any]) -> bool:
    """Tolera la marca al principio del nombre, pero exige producto principal."""
    name = str(item.get("name") or "")
    brand = str(item.get("brand") or "")
    name_terms = _normalise(name).split()
    brand_terms = _normalise(brand).split()
    if brand_terms and name_terms[:len(brand_terms)] == brand_terms:
        name_terms = name_terms[len(brand_terms):]
    chain = _normalise(str(item.get("supermarket") or item.get("supermarket_code") or "")).split()
    if chain and name_terms[:1] == chain[:1]:
        name_terms = name_terms[1:]
    return _is_relevant(query, " ".join(name_terms))


def _is_carrefour_alfafar(item: dict[str, Any]) -> bool:
    """Exige identidad explícita de la sucursal, no solo proximidad geográfica."""
    store_name = _normalise(str(item.get("nearest_store_name") or ""))
    store_address = _normalise(str(item.get("nearest_store_address") or ""))
    name_matches = store_name in {"carrefour alfafar", "hipermercado carrefour alfafar"}
    address_matches = (
        "alfafar" in store_address
        and "albufera" in store_address
        and ("s n" in store_address or "sin numero" in store_address)
    )
    return name_matches or address_matches



def _is_eroski_city_marques(item: dict[str, Any]) -> bool:
    """El folleto City solo se asocia a la sucursal elegida si coincide su formato."""
    return (
        _normalise(str(item.get("flyer_edition") or "")) == "eroski supermercados city"
        and bool(item.get("valid_until"))
    )


def _is_eroski_marques_store(store: dict[str, Any] | None) -> bool:
    """Solo acepta la sucursal Marqués Dos Aguas identificada por Places."""
    if not store:
        return False
    name = _normalise(str(store.get("name") or ""))
    address = _normalise(str(store.get("address") or ""))
    return (
        "eroski" in name
        and "marques" in name
        and "dos" in name
        and ("aguas" in name or "aigues" in name)
        and "marques" in address
        and ("aguas" in address or "aigues" in address)
    )


def search_supermarkets(
    query: str,
    postal_code: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_km: float = 10.0,
    nearby_stores: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Consulta fuentes en paralelo y devuelve solo el producto ganador."""
    cleaned = " ".join(query.split()) if isinstance(query, str) else ""
    search_query = _canonical_query(cleaned)
    if len(cleaned) < 2:
        raise ValueError("Escribe al menos dos caracteres para buscar un producto.")
    if len(cleaned) > 100:
        raise ValueError("La búsqueda no puede superar los 100 caracteres.")
    if postal_code is not None and not re.fullmatch(r"\d{5}", postal_code):
        raise ValueError("El código postal debe tener cinco cifras.")
    if (latitude is None) != (longitude is None):
        raise ValueError("Hay que indicar latitud y longitud conjuntamente.")
    if latitude is not None and not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Las coordenadas GPS no son válidas.")
    if not 1 <= radius_km <= 30:
        raise ValueError("El radio de búsqueda debe estar entre 1 y 30 km.")
    if latitude is not None and postal_code is not None:
        raise ValueError("Usa GPS o código postal, no ambos a la vez.")

    expected_unit = _expected_unit(cleaned)
    nearby_store_by_chain = nearby_stores or {}
    if latitude is not None and not nearby_store_by_chain:
        logger.info("No hay tiendas físicas verificadas dentro de %.1f km", radius_km)

    candidates: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    def run_one(searcher_type: type[BaseScraper]):
        scraper = (
            searcher_type(postal_code=postal_code)
            if searcher_type is MercadonaScraper and postal_code
            else searcher_type()
        )
        try:
            return scraper.code, scraper.display_name, scraper.search(search_query)
        finally:
            scraper.close()

    with ThreadPoolExecutor(max_workers=len(SEARCHERS)) as executor:
        futures = {executor.submit(run_one, cls): cls for cls in SEARCHERS}
        for future in as_completed(futures):
            cls = futures[future]
            try:
                code, display_name, found = future.result()
                for item in found:
                    if not _is_relevant(cleaned, item.name):
                        continue
                    if expected_unit is None or not _unit_is_verified(
                        code, item.unit_size, expected_unit
                    ):
                        continue
                    if latitude is not None:
                        nearby_store = nearby_store_by_chain.get(code)
                        if nearby_store is None:
                            continue
                    else:
                        nearby_store = None
                    candidates.append({
                        "supermarket_code": code,
                        "supermarket": display_name,
                        "external_id": item.external_id,
                        "name": item.name,
                        "brand": item.brand,
                        "unit_size": item.unit_size,
                        "price": item.price,
                        "price_per_unit": _to_float(item.price_per_unit),
                        "price_per_unit_unit": expected_unit,
                        "url": item.url,
                        "image_url": item.image_url,
                        **({
                            "store_address": nearby_store.get("address"),
                            "supermarket": f"{display_name} — {nearby_store.get('name')}",
                            "nearby_store_name": nearby_store.get("name"),
                            "distance_km": nearby_store.get("distance_km"),
                            "store_specific_stock_verified": False,
                            "availability_note": "La sucursal está dentro del radio indicado; las existencias del producto no están verificadas.",
                        } if nearby_store else {}),
                    })
            except Exception as exc:
                logger.warning("Búsqueda en %s fallida: %s", cls.code, exc)
                errors.append({
                    "supermarket_code": cls.code,
                    "supermarket": cls.display_name,
                    "error": str(exc)[:500],
                })


    # Carrefour Alfafar: solo se añade cuando el CP identifica esa tienda y la
    # API devuelve su posición exacta; no se cambia ningún scraper existente.
    if postal_code == "46910" and expected_unit is not None:
        try:
            flyer_report = fetch_flyer_offers(
                cleaned, city="Alfafar", chains=("Carrefour",)
            )
            for item in flyer_report.get("offers", []):
                if not _is_relevant_flyer(cleaned, item):
                    continue
                if not _is_carrefour_alfafar(item):
                    continue
                if not item.get("nearby_store_verified") or item.get("review_required"):
                    continue
                unit = str(item.get("price_per_unit_unit") or "").casefold()
                normalised_unit = "L" if unit == "l" else unit
                if normalised_unit != expected_unit:
                    continue
                if not _unit_is_verified("carrefour", item.get("unit_size"), expected_unit):
                    continue
                candidates.append({
                    "supermarket_code": "carrefour",
                    "supermarket": "Carrefour Alfafar",
                    "external_id": item["external_id"],
                    "name": item["name"],
                    "brand": item.get("brand"),
                    "unit_size": item.get("unit_size"),
                    "price": item["price"],
                    "price_per_unit": item["price_per_unit"],
                    "price_per_unit_unit": expected_unit,
                    "url": item["url"],
                    "image_url": item.get("image_url"),
                    "store_address": "Avenida de la Albufera, s/n, 46910 Alfafar, Valencia, Spain",
                    "store_specific_stock_verified": False,
                    "source": "Qué Comprar",
                    "attribution_url": item.get("attribution_url"),
                    "valid_until": item.get("valid_until"),
                    "conditions": item.get("conditions"),
                    "promotion_min_quantity": item.get("promotion_min_quantity", 1),
                    "requires_loyalty_card": item.get("requires_loyalty_card", False),
                })
        except Exception as exc:
            logger.warning("Búsqueda de folleto Carrefour Alfafar fallida: %s", exc)
            errors.append({
                "supermarket_code": "carrefour",
                "supermarket": "Carrefour Alfafar",
                "error": str(exc)[:500],
            })


    # Respaldo Carrefour Alfafar: solo dos precios del folleto pasan el filtro
    # de evidencia explícita "Mismo precio que en tienda" y coincidencia exacta
    # entre importe de folleto y precio comunicado como precio de tienda.
    # El snapshot caduca automáticamente el 13/01/2027; no se presume stock.
    carrefour_store = nearby_store_by_chain.get("carrefour") if latitude is not None else None
    carrefour_gps_match = bool(
        carrefour_store and _is_carrefour_alfafar({
            "nearest_store_name": carrefour_store.get("name"),
            "nearest_store_address": carrefour_store.get("address"),
        })
    )
    if expected_unit == "kg" and (
        postal_code == "46910" or carrefour_gps_match
    ):
        try:
            verified_flyer_offers = fetch_carrefour_alfafar_offers(
                cleaned,
                store=carrefour_store if latitude is not None else None,
            )
            for item in verified_flyer_offers:
                if not _is_relevant_flyer(cleaned, item):
                    continue
                if item.get("unit") != expected_unit:
                    continue
                candidates.append({
                    "supermarket_code": "carrefour",
                    "supermarket": "Carrefour Alfafar",
                    "external_id": f"carrefour-alfafar-flyer:{item['page']}:{item['name']}",
                    "name": item["name"],
                    "brand": item.get("brand"),
                    "unit_size": item["unit_size"],
                    "price": item["effective_price"],
                    "regular_price": item["price"],
                    "price_per_unit": item["effective_price_per_unit"],
                    "price_per_unit_unit": expected_unit,
                    "url": item["flyer_url"],
                    "image_url": None,
                    "store_address": item["store_address"],
                    "store_flyer_association_verified": True,
                    "store_specific_stock_verified": False,
                    "availability_note": item["availability_note"],
                    "source": item["source"],
                    "attribution_url": item["source_url"],
                    "valid_from": item["valid_from"],
                    "valid_until": item["valid_until"],
                    "conditions": item.get("promotion"),
                    "promotion_min_quantity": item["minimum_quantity"],
                    "requires_loyalty_card": False,
                    "price_evidence": item["price_evidence"],
                    "effective_price_requires_basket": item["effective_price_requires_basket"],
                })
        except Exception as exc:
            logger.warning("Búsqueda del folleto Carrefour Alfafar (respaldo) fallida: %s", exc)
            errors.append({
                "supermarket_code": "carrefour",
                "supermarket": "Carrefour Alfafar",
                "error": str(exc)[:500],
            })


    # Eroski Marqués Dos Aguas: la ficha oficial de esta sucursal la clasifica
    # como EROSKI City y publica el folleto City quincenal vigente 17-31/12.
    # Solo se admiten ofertas de esa edición/formato; la tienda más cercana
    # que devuelve el proveedor (Mislata) no se utiliza como sucursal destino.
    if postal_code == "46002" and expected_unit is not None:
        try:
            flyer_report = fetch_flyer_offers(
                cleaned, city="Valencia", chains=("Eroski",)
            )
            for item in flyer_report.get("offers", []):
                if not _is_relevant_flyer(cleaned, item):
                    continue
                if not _is_eroski_city_marques(item):
                    continue
                if item.get("review_required"):
                    continue
                unit = str(item.get("price_per_unit_unit") or "").casefold()
                normalised_unit = "L" if unit == "l" else unit
                if normalised_unit != expected_unit:
                    continue
                if not _unit_is_verified("eroski", item.get("unit_size"), expected_unit):
                    continue
                candidates.append({
                    "supermarket_code": "eroski",
                    "supermarket": "Eroski Marqués de Dos Aguas",
                    "external_id": item["external_id"],
                    "name": item["name"],
                    "brand": item.get("brand"),
                    "unit_size": item.get("unit_size"),
                    "price": item["price"],
                    "price_per_unit": item["price_per_unit"],
                    "price_per_unit_unit": expected_unit,
                    "url": item["url"],
                    "image_url": item.get("image_url"),
                    "store_address": "Carrer del Marquès de Dos Aigües 3, 46002 Valencia, Spain",
                    "store_flyer_association_verified": True,
                    "store_specific_stock_verified": False,
                    "availability_note": "Oferta del folleto Eroski City vigente para este formato de tienda; existencias en la sucursal no verificadas.",
                    "source": "Qué Comprar",
                    "attribution_url": item.get("attribution_url"),
                    "valid_from": item.get("valid_from"),
                    "valid_until": item.get("valid_until"),
                    "flyer_edition": item.get("flyer_edition"),
                    "conditions": item.get("conditions"),
                    "promotion_min_quantity": item.get("promotion_min_quantity", 1),
                    "requires_loyalty_card": item.get("requires_loyalty_card", False),
                })
        except Exception as exc:
            logger.warning("Búsqueda de folleto Eroski City Marqués Dos Aguas fallida: %s", exc)
            errors.append({
                "supermarket_code": "eroski",
                "supermarket": "Eroski Marqués de Dos Aguas",
                "error": str(exc)[:500],
            })


    # GPS: el folleto Eroski City solo se asocia si Google Places identifica
    # expresamente la sucursal Marqués Dos Aguas dentro del radio del usuario.
    # No usamos la tienda Mislata que pueda devolver el proveedor de folletos.
    if latitude is not None and expected_unit is not None:
        eroski_store = nearby_store_by_chain.get("eroski")
        if _is_eroski_marques_store(eroski_store):
            try:
                flyer_report = fetch_flyer_offers(
                    cleaned, city="Valencia", chains=("Eroski",)
                )
                for item in flyer_report.get("offers", []):
                    if not _is_relevant_flyer(cleaned, item):
                        continue
                    if not _is_eroski_city_marques(item) or item.get("review_required"):
                        continue
                    unit = str(item.get("price_per_unit_unit") or "").casefold()
                    normalised_unit = "L" if unit == "l" else unit
                    if normalised_unit != expected_unit:
                        continue
                    if not _unit_is_verified("eroski", item.get("unit_size"), expected_unit):
                        continue
                    candidates.append({
                        "supermarket_code": "eroski",
                        "supermarket": f"Eroski — {eroski_store.get('name')}",
                        "external_id": item["external_id"],
                        "name": item["name"],
                        "brand": item.get("brand"),
                        "unit_size": item.get("unit_size"),
                        "price": item["price"],
                        "price_per_unit": item["price_per_unit"],
                        "price_per_unit_unit": expected_unit,
                        "url": item["url"],
                        "image_url": item.get("image_url"),
                        "store_address": eroski_store.get("address"),
                        "nearby_store_name": eroski_store.get("name"),
                        "distance_km": eroski_store.get("distance_km"),
                        "store_flyer_association_verified": True,
                        "store_specific_stock_verified": False,
                        "availability_note": "Folleto Eroski City asociado a la sucursal identificada dentro del radio; existencias del producto no verificadas.",
                        "source": "Qué Comprar",
                        "attribution_url": item.get("attribution_url"),
                        "valid_from": item.get("valid_from"),
                        "valid_until": item.get("valid_until"),
                        "flyer_edition": item.get("flyer_edition"),
                        "conditions": item.get("conditions"),
                        "promotion_min_quantity": item.get("promotion_min_quantity", 1),
                        "requires_loyalty_card": item.get("requires_loyalty_card", False),
                    })
            except Exception as exc:
                logger.warning("Búsqueda GPS de folleto Eroski City fallida: %s", exc)
                errors.append({
                    "supermarket_code": "eroski",
                    "supermarket": "Eroski Marqués de Dos Aguas",
                    "error": str(exc)[:500],
                })

    # Solo llegan aquí candidatos cuya unidad ha sido verificada para su fuente.
    comparable = [
        item for item in candidates
        if isinstance(item.get("price_per_unit"), (int, float))
        and item["price_per_unit"] > 0
    ]
    if comparable:
        winner = min(comparable, key=lambda item: item["price_per_unit"])
        comparison_basis = "€/" + expected_unit
    else:
        winner = None
        comparison_basis = None

    return {
        "query": cleaned,
        "postal_code": postal_code,
        "cheapest": winner,
        "matches_found": len(candidates),
        "supermarkets_checked": len(SEARCHERS) + (1 if postal_code == "46910" else 0),
        "comparison_basis": comparison_basis,
        "errors": errors,
        "note": (
            "Se muestra únicamente el resultado ganador. "
            "Confirma disponibilidad y precio final en la web del supermercado."
        ),
    }
