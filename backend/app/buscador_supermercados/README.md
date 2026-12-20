# Buscador en vivo de supermercados (experimental)

Paquete independiente del scraping programado y de la base de datos.

## Funcionamiento
- Recibe un texto de producto, por ejemplo «aceite de oliva».
- Consulta en paralelo las fuentes habilitadas.
- Devuelve productos ordenados de menor a mayor precio y errores por supermercado.
- No guarda datos, no despliega y no modifica los scrapers existentes.

## Fuentes de esta primera prueba
- Mercadona: reutiliza la clase existente de búsqueda sin modificar su archivo.
- Consum: reutiliza la clase existente de búsqueda sin modificar su archivo.
- Lidl: adaptador experimental aislado en lidl_api.py, basado en su API JSON.

Carrefour, DIA y Eroski no se consultan todavía porque las pruebas anteriores dieron bloqueos o no devolvieron fichas válidas. Se incorporarán solo tras encontrar una vía estable y permitida.

## Uso desde backend
Importar search_supermarkets desde app.buscador_supermercados.service y pasar el nombre del producto.

La función aún no está conectada a FastAPI ni a Android. Primero se validará en esta rama para evitar afectar a producción.
