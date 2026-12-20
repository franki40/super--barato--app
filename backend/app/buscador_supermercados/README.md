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
- Lidl: API JSON localizada y probada, pero excluida del comparador por ahora: las respuestas mezclan categorías y no aportan unidad/precio por kg o litro verificable.

Lidl, Carrefour, DIA y Eroski no se comparan todavía: Lidl no ofrece unidad verificable en la respuesta probada; Carrefour, DIA y Eroski dieron bloqueos o no devolvieron fichas válidas. Se incorporarán solo tras encontrar una vía estable y permitida.

## Uso desde backend
Importar search_supermarkets desde app.buscador_supermercados.service y pasar el nombre del producto.

La función aún no está conectada a FastAPI ni a Android. Primero se validará en esta rama para evitar afectar a producción.
