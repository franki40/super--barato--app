import datetime as dt
from typing import Optional

from pydantic import BaseModel


class CheapestResult(BaseModel):
    product_name: str
    brand: Optional[str] = None
    unit_size: Optional[str] = None
    price: float
    supermarket: str
    url: Optional[str] = None
    image_url: Optional[str] = None
    last_updated: dt.datetime

    model_config = {"from_attributes": True}


class CheapestResponse(BaseModel):
    query: str
    cheapest: Optional[CheapestResult] = None
    matches_found: int
    message: Optional[str] = None


class SupermarketStatus(BaseModel):
    code: str
    name: str
    last_run_at: Optional[dt.datetime] = None
    last_success_at: Optional[dt.datetime] = None
    last_products_found: int = 0
    consecutive_failures: int = 0
    likely_site_changed: bool = False
    last_error: Optional[str] = None

    model_config = {"from_attributes": True}


class HealthResponse(BaseModel):
    status: str
    last_scrape_run: Optional[dt.datetime] = None
    scrape_in_progress: bool = False
    scrape_started_at: Optional[dt.datetime] = None
    scrape_current_supermarket: Optional[str] = None
    supermarkets_loaded: list[str]
    supermarket_status: list[SupermarketStatus] = []


class NearbyStore(BaseModel):
    supermarket: str
    store_name: str
    address: Optional[str] = None
    distance_km: float
    latitude: float
    longitude: float


class CheapestNearbyResult(CheapestResult):
    store: NearbyStore


class CheapestNearbyResponse(BaseModel):
    query: str
    radius_km: float
    cheapest: Optional[CheapestNearbyResult] = None
    matches_found: int
    chains_in_radius: list[str] = []
    message: Optional[str] = None



class LiveCheapestProduct(BaseModel):
    supermarket_code: str
    supermarket: str
    external_id: str
    name: str
    brand: Optional[str] = None
    unit_size: Optional[str] = None
    price: float
    price_per_unit: float
    price_per_unit_unit: str
    url: Optional[str] = None
    image_url: Optional[str] = None
    store_address: Optional[str] = None
    source: Optional[str] = None
    attribution_url: Optional[str] = None
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    conditions: Optional[str] = None
    promotion_type: Optional[str] = None
    promotion_min_quantity: int = 1
    flyer_edition: Optional[str] = None
    requires_loyalty_card: bool = False
    store_flyer_association_verified: bool = False
    store_specific_stock_verified: bool = False
    availability_note: Optional[str] = None


class LiveCheapestError(BaseModel):
    supermarket_code: str
    supermarket: str
    error: str


class LiveCheapestResponse(BaseModel):
    query: str
    postal_code: Optional[str] = None
    cheapest: Optional[LiveCheapestProduct] = None
    matches_found: int
    supermarkets_checked: int
    comparison_basis: Optional[str] = None
    errors: list[LiveCheapestError] = []
    note: str
