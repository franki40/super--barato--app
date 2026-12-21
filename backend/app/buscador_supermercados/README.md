# Buscador en vivo de supermercados (experimental)

Paquete independiente del scraping programado y de la base de datos.

## Funcionamiento
- Recibe un texto de producto, por ejemplo «aceite de oliva».
- Consulta en paralelo las fuentes habilitadas.
- Filtra resultados cuyo nombre no contenga todos los términos de la búsqueda.
- Compara únicamente precios expresados en una unidad de referencia. Si no hay datos comparables, no declara un ganador; nunca mezcla el precio del envase con el precio por kg/litro/unidad.
- Devuelve únicamente el producto ganador (o null si no hay coincidencias). No expone la lista de candidatos.
- No guarda datos, no despliega y no modifica los scrapers existentes.

## Fuentes de esta primera prueba
- Mercadona: reutiliza la clase existente de búsqueda sin modificar su archivo.
- Consum: reutiliza la clase existente de búsqueda sin modificar su archivo.
- Lidl: API JSON de búsqueda. Sus resultados pasan el mismo filtro de relevancia que las demás fuentes, y su precio por kg/litro se calcula a partir de `price.packaging.text` ("1 l", "200 g"...) SOLO cuando es una cantidad única e inequívoca; se descartan multipacks ("10x15 g") y cantidades aproximadas ("Aprox. 850 g"). Validado en `lidl_integration_live_test.py`: en Valencia (46001), sobre 6 búsquedas habituales, Lidl aporta coincidencias relevantes sin que ninguna gane de forma incorrecta ni se cuele un producto fuera de categoría.

Carrefour, DIA y Eroski siguen sin compararse: dieron bloqueo HTTP 403 (anti-bot) tanto en el scraping directo como en la biblioteca pública probada en `extra_supermarkets_valencia_test.py`. Se incorporarán solo tras encontrar una vía estable y permitida, sin saltarse esas protecciones.

## Uso desde backend
Importar search_supermarkets desde app.buscador_supermercados.service y pasar el nombre del producto.

La función aún no está conectada a FastAPI ni a Android. Primero se validará en esta rama para evitar afectar a producción.
