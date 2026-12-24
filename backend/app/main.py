import logging
import threading

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db, init_db
from app.matching import normalize_product_name, similarity
from app.config import settings
from app.models import Product, ScraperStatus, Supermarket
from app.places import PlacesNotConfigured, find_chains_in_radius, CHAIN_SEARCH_TERMS
from app.scheduler import start_scheduler, shutdown_scheduler
from app.scraper_runner import run_full_scrape, get_last_run, get_scrape_state
from app.buscador_supermercados.service import search_supermarkets
from app.schemas import (
    CheapestNearbyResponse,
    CheapestNearbyResult,
    CheapestResponse,
    CheapestResult,
    HealthResponse,
    NearbyStore,
    SupermarketStatus,
    LiveCheapestResponse,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="SuperBarato API",
    description="API que, dado un producto, devuelve el supermercado más económico.",
    version="1.0.0",
)

# En producción, restrinja allow_origins a los dominios/app que realmente
# consuman la API en vez de "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    start_scheduler()
    # Primer scrape en segundo plano para no bloquear el arranque de la API
    threading.Thread(target=run_full_scrape, daemon=True).start()


@app.on_event("shutdown")
def on_shutdown() -> None:
    shutdown_scheduler()


@app.post("/api/v1/admin/rescrape")
def force_rescrape(key: str = Query(..., description="ADMIN_API_KEY configurada en el servidor")):
    """
    Lanza un re-escaneo inmediato de todos los supermercados, sin esperar al
    ciclo programado (por defecto cada 3h). Pensado para probar un cambio en
    un scraper sin tener que reiniciar el servidor. Requiere ADMIN_API_KEY
    configurada como variable de entorno; si no está configurada, el
    endpoint devuelve 404 como si no existiera.
    """
    if not settings.admin_api_key:
        raise HTTPException(status_code=404, detail="Not found")
    if key != settings.admin_api_key:
        raise HTTPException(status_code=403, detail="Clave incorrecta")

    threading.Thread(target=run_full_scrape, daemon=True).start()
    return {"status": "re-escaneo lanzado en segundo plano"}


@app.get("/api/v1/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    """
    Estado del sistema, incluyendo si algún scraper lleva varias ejecuciones
    sin encontrar productos (señal de que esa web probablemente ha cambiado
    su estructura y los selectores de `app/scrapers/` necesitan revisión).
    La app Android consulta esto para avisar al usuario cuando los datos de
    un supermercado puedan no ser fiables.
    """
    supermarkets = db.query(Supermarket).all()
    statuses = []
    for sm in supermarkets:
        st = db.query(ScraperStatus).filter_by(supermarket_id=sm.id).first()
        statuses.append(
            SupermarketStatus(
                code=sm.code,
                name=sm.name,
                last_run_at=st.last_run_at if st else None,
                last_success_at=st.last_success_at if st else None,
                last_products_found=st.last_products_found if st else 0,
                consecutive_failures=st.consecutive_failures if st else 0,
                likely_site_changed=bool(st.likely_site_changed) if st else False,
                last_error=st.last_error if st else None,
            )
        )
    scrape_state = get_scrape_state()
    return HealthResponse(
        status="ok",
        last_scrape_run=get_last_run(),
        scrape_in_progress=scrape_state["in_progress"],
        scrape_started_at=scrape_state["started_at"],
        scrape_current_supermarket=scrape_state["current_supermarket"],
        supermarkets_loaded=[s.name for s in supermarkets],
        supermarket_status=statuses,
    )


@app.get("/api/v1/cheapest", response_model=CheapestResponse)
def cheapest(
    q: str = Query(..., min_length=2, description="Nombre del producto a buscar"),
    db: Session = Depends(get_db),
) -> CheapestResponse:
    """
    Devuelve ÚNICAMENTE el producto equivalente más barato encontrado y en
    qué supermercado está, sin listar el resto de opciones (por diseño:
    esta app no es un comparador, es un buscador del más barato).
    """
    normalized_query = normalize_product_name(q)

    # 1) Preselección rápida en BD por coincidencia parcial de texto
    candidates = (
        db.query(Product)
        .filter(Product.normalized_name.isnot(None))
        .filter(
            func.lower(Product.name).contains(q.lower())
            | Product.normalized_name.contains(
                normalized_query.split(" ")[0] if normalized_query else q.lower()
            )
        )
        .limit(500)
        .all()
    )

    # 2) Afinamos con similitud difusa sobre el nombre normalizado
    scored = []
    for p in candidates:
        score = similarity(normalized_query, p.normalized_name or "")
        if score >= settings.fuzzy_match_threshold:
            scored.append((score, p))

    if not scored:
        return CheapestResponse(
            query=q,
            cheapest=None,
            matches_found=0,
            message="No se ha encontrado ese producto en ningún supermercado todavía.",
        )

    # 3) De entre los que de verdad son "el mismo producto", el de menor precio
    best_score = max(s for s, _ in scored)
    # nos quedamos con los que están razonablemente cerca del mejor match
    same_product = [p for s, p in scored if s >= best_score - 5]
    winner = min(same_product, key=lambda p: p.price)

    result = CheapestResult(
        product_name=winner.name,
        brand=winner.brand,
        unit_size=winner.unit_size,
        price=winner.price,
        supermarket=winner.supermarket.name,
        url=winner.url,
        image_url=winner.image_url,
        last_updated=winner.last_updated,
    )
    return CheapestResponse(query=q, cheapest=result, matches_found=len(same_product))


@app.get("/api/v1/cheapest-nearby", response_model=CheapestNearbyResponse)
def cheapest_nearby(
    q: str = Query(..., min_length=2, description="Nombre del producto a buscar"),
    lat: float = Query(..., ge=-90, le=90, description="Latitud del usuario"),
    lon: float = Query(..., ge=-180, le=180, description="Longitud del usuario"),
    radius_km: float = Query(..., gt=0, description="Radio máximo de búsqueda en km"),
    db: Session = Depends(get_db),
) -> CheapestNearbyResponse:
    """
    Igual que /api/v1/cheapest, pero solo entre las cadenas que tengan una
    tienda física dentro de `radius_km` alrededor de (lat, lon). La
    ubicación de las tiendas físicas se resuelve en tiempo real vía Google
    Places (no la gestionan los scrapers, que solo leen el catálogo online).
    """
    if radius_km > settings.max_nearby_radius_km:
        raise HTTPException(
            status_code=400,
            detail=f"radius_km no puede superar {settings.max_nearby_radius_km} km",
        )

    all_supermarkets = db.query(Supermarket).all()
    chain_codes = [sm.code for sm in all_supermarkets]

    try:
        stores_by_chain = find_chains_in_radius(chain_codes, lat, lon, radius_km)
    except PlacesNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not stores_by_chain:
        return CheapestNearbyResponse(
            query=q,
            radius_km=radius_km,
            cheapest=None,
            matches_found=0,
            chains_in_radius=[],
            message="No se ha encontrado ninguna tienda de las cadenas disponibles en ese radio.",
        )

    normalized_query = normalize_product_name(q)
    candidate_ids = [sm.id for sm in all_supermarkets if sm.code in stores_by_chain]

    candidates = (
        db.query(Product)
        .filter(Product.supermarket_id.in_(candidate_ids))
        .filter(Product.normalized_name.isnot(None))
        .filter(
            func.lower(Product.name).contains(q.lower())
            | Product.normalized_name.contains(
                normalized_query.split(" ")[0] if normalized_query else q.lower()
            )
        )
        .limit(500)
        .all()
    )

    scored = []
    for p in candidates:
        score = similarity(normalized_query, p.normalized_name or "")
        if score >= settings.fuzzy_match_threshold:
            scored.append((score, p))

    chain_names = [sm.name for sm in all_supermarkets if sm.code in stores_by_chain]

    if not scored:
        return CheapestNearbyResponse(
            query=q,
            radius_km=radius_km,
            cheapest=None,
            matches_found=0,
            chains_in_radius=chain_names,
            message="Hay supermercados cerca, pero no se ha encontrado ese producto en ellos todavía.",
        )

    best_score = max(s for s, _ in scored)
    same_product = [p for s, p in scored if s >= best_score - 5]
    winner = min(same_product, key=lambda p: p.price)
    store = stores_by_chain[winner.supermarket.code]

    result = CheapestNearbyResult(
        product_name=winner.name,
        brand=winner.brand,
        unit_size=winner.unit_size,
        price=winner.price,
        supermarket=winner.supermarket.name,
        url=winner.url,
        image_url=winner.image_url,
        last_updated=winner.last_updated,
        store=NearbyStore(
            supermarket=winner.supermarket.name,
            store_name=store.name,
            address=store.address,
            distance_km=store.distance_km,
            latitude=store.latitude,
            longitude=store.longitude,
        ),
    )
    return CheapestNearbyResponse(
        query=q,
        radius_km=radius_km,
        cheapest=result,
        matches_found=len(same_product),
        chains_in_radius=chain_names,
    )



@app.get("/api/v1/live-cheapest", response_model=LiveCheapestResponse)
def live_cheapest(
    q: str = Query(
        ..., min_length=2, max_length=100,
        description="Producto que se quiere buscar en vivo",
    ),
    postal_code: str | None = Query(
        default=None,
        pattern=r"^\d{5}$",
        description="Código postal para seleccionar las fuentes y sucursales compatibles",
    ),
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float = Query(default=10.0, ge=1, le=30),
) -> dict:
    """
    Busca en vivo y devuelve solo el producto ganador por unidad comparable.
    Las ofertas de folleto indican su vigencia y condiciones; no confirman
    existencias en la sucursal. No escribe en la base de datos.
    """
    try:
        nearby_stores = None
        if latitude is not None or longitude is not None:
            if latitude is None or longitude is None:
                raise ValueError("Hay que indicar latitud y longitud conjuntamente.")
            try:
                found = find_chains_in_radius(
                    list(CHAIN_SEARCH_TERMS), latitude, longitude, radius_km
                )
            except PlacesNotConfigured as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            nearby_stores = {
                code: {
                    "name": store.name,
                    "address": store.address,
                    "distance_km": store.distance_km,
                    "latitude": store.latitude,
                    "longitude": store.longitude,
                }
                for code, store in found.items()
            }
        return search_supermarkets(
            q, postal_code=postal_code, latitude=latitude,
            longitude=longitude, radius_km=radius_km,
            nearby_stores=nearby_stores,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
