import datetime as dt

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship

from app.database import Base


class Supermarket(Base):
    __tablename__ = "supermarkets"

    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False)   # ej: "mercadona"
    name = Column(String(100), nullable=False)                # ej: "Mercadona"

    products = relationship("Product", back_populates="supermarket")


class Product(Base):
    """
    Un producto tal y como aparece publicado en UN supermercado concreto.
    El mismo producto "real" (p.ej. Leche entera Pascual 1L) aparecerá como
    varias filas de Product, una por supermercado, enlazadas por su nombre
    normalizado para poder compararlas (ver app/matching.py).
    """
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    supermarket_id = Column(Integer, ForeignKey("supermarkets.id"), nullable=False)

    name = Column(String(300), nullable=False)          # nombre tal cual lo da el super
    normalized_name = Column(String(300), index=True)    # nombre limpiado para matching
    brand = Column(String(150), nullable=True)
    # Antes String(50): algunos supermercados (p.ej. Consum, vía su API JSON)
    # devuelven aquí una descripción más larga que "1L"/"500g", lo que
    # provocaba un DataError de PostgreSQL ("value too long for type
    # character varying(50)") al guardar y perdía el lote entero de
    # productos de esa ejecución. Se amplía con margen de sobra.
    unit_size = Column(String(255), nullable=True)        # ej: "1L", "500g"
    price = Column(Float, nullable=False)                # precio actual en euros
    price_per_unit = Column(Float, nullable=True)        # ej: €/kg o €/L si se puede calcular
    url = Column(String(500), nullable=True)
    image_url = Column(String(500), nullable=True)
    external_id = Column(String(150), nullable=True)      # id/sku en la web del super
    last_updated = Column(DateTime, default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow)

    supermarket = relationship("Supermarket", back_populates="products")

    __table_args__ = (
        UniqueConstraint("supermarket_id", "external_id", name="uq_super_external_id"),
    )


class ScraperStatus(Base):
    """
    "Salud" del scraper de cada supermercado, actualizada tras cada ejecución
    (por defecto, una vez al día). Permite detectar que una web ha cambiado
    su estructura: si un scraper que normalmente encuentra productos empieza
    a devolver 0 resultados o a fallar varias veces seguidas, es una señal
    clara de que sus selectores ya no encajan con el HTML real.
    """
    __tablename__ = "scraper_status"

    id = Column(Integer, primary_key=True)
    supermarket_id = Column(Integer, ForeignKey("supermarkets.id"), unique=True, nullable=False)

    last_run_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)       # última vez que encontró productos
    last_products_found = Column(Integer, default=0)
    consecutive_failures = Column(Integer, default=0)        # ejecuciones seguidas sin resultados/con error
    last_error = Column(String(500), nullable=True)
    likely_site_changed = Column(Integer, default=0)         # 0/1: posible cambio de web detectado

    supermarket = relationship("Supermarket")

