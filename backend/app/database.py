import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

logger = logging.getLogger(__name__)

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    # Importa los modelos para que SQLAlchemy conozca las tablas antes de crearlas
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _run_lightweight_migrations()


def _run_lightweight_migrations() -> None:
    """
    Pequeños ajustes de columnas que create_all() NO aplica, porque esa
    función solo crea tablas que faltan: nunca modifica una tabla que ya
    existe. Sin Alembic de momento (proyecto pequeño), así que los cambios
    de columna se aplican aquí a mano, en SQL crudo. Cada sentencia debe
    ser segura de ejecutar una y otra vez en cada arranque (idempotente):
    si la columna ya tiene el ancho deseado, ALTER COLUMN ... TYPE no hace
    nada dañino, solo confirma que ya está bien.
    """
    if engine.dialect.name != "postgresql":
        return  # en sqlite (desarrollo local) VARCHAR no impone un límite real
    statements = [
        # 2026-12-19: unit_size pasó de VARCHAR(50) a VARCHAR(255) porque
        # el scraper de Consum (API JSON) guarda aquí una descripción que
        # puede ser más larga que "1L"/"500g", lo que producía un DataError
        # de PostgreSQL al guardar y perdía el lote entero de productos.
        "ALTER TABLE products ALTER COLUMN unit_size TYPE VARCHAR(255)",
    ]
    with engine.connect() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
                conn.commit()
            except Exception:
                logger.exception("Fallo aplicando migración ligera: %s", stmt)
                conn.rollback()
