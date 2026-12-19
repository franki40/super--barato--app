"""
Configuración centralizada de la aplicación.
Todos los valores se pueden sobrescribir mediante variables de entorno
(ver .env.example) para no tener que tocar código al desplegar.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Base de datos. Por defecto SQLite local para desarrollo;
    # en producción se recomienda Postgres, p.ej.:
    # postgresql+psycopg2://usuario:password@host:5432/superbarato
    database_url: str = "sqlite:///./superbarato.db"

    # Cada cuántos minutos se relanza el scraping de todos los supermercados.
    # Cada ejecución también comprueba si alguna web ha cambiado su
    # estructura (ver scraper_runner.py y ScraperStatus en models.py).
    scrape_interval_minutes: int = 180

    # Nº de ejecuciones consecutivas sin resultados/con error de un scraper
    # antes de marcarlo como "posible cambio en la web" en /api/v1/health.
    # Con el intervalo de 180 min por defecto, 4 fallos seguidos equivalen a
    # unas 12 horas sin poder leer esa web: tiempo suficiente para no avisar
    # por un fallo puntual, pero sin tardar un día entero en detectarlo.
    scraper_failure_threshold: int = 4

    # Umbral de similitud (0-100) para considerar que dos nombres de producto
    # de supermercados distintos son "el mismo producto"
    fuzzy_match_threshold: int = 82

    # Tiempo máximo (segundos) de espera por petición HTTP a cada supermercado
    http_timeout_seconds: int = 15

    # User-Agent usado en las peticiones de scraping
    user_agent: str = (
        "Mozilla/5.0 (compatible; SuperBaratoBot/1.0; "
        "+https://example.com/bot-info)"
    )

    # Activa el modo de datos de ejemplo (sin red) — útil para desarrollar
    # la app Android o probar la API sin depender de las webs reales.
    use_sample_data: bool = False

    # Clave para poder forzar un re-escaneo manual vía POST /api/v1/admin/rescrape
    # sin esperar al siguiente ciclo programado. Cámbiela en producción; si se
    # deja vacía, ese endpoint queda desactivado.
    admin_api_key: str = ""

    # Clave de la API de Google Places, usada para localizar tiendas físicas
    # cercanas al usuario (GET /api/v1/cheapest-nearby). Se configura como
    # variable de entorno en Render, nunca se escribe en el repo. Si se deja
    # vacía, ese endpoint devuelve un error explicando que falta configurar.
    google_places_api_key: str = ""

    # Radio máximo (km) que se permite pedir en /api/v1/cheapest-nearby, para
    # evitar llamadas desproporcionadas a la API de Google Places.
    max_nearby_radius_km: float = 50.0


settings = Settings()
