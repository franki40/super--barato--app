# Experimento Carrefour: folletos y promociones en tienda

Estado: investigación aislada. No forma parte de `SEARCHERS` y no se ejecuta en producción.

## Vía oficial encontrada

La ficha oficial de Carrefour Campanar (Valencia) enlaza a los folletos de esa tienda:
- https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/campanar_-_valencia.aspx

El enlace específico de folletos es `https://www.carrefour.es/0012/folletos.e`, pero la respuesta accesible sin ejecutar JavaScript es únicamente la carcasa de la aplicación. No se ha identificado todavía un feed o documento descargable oficial que entregue el contenido del folleto de tienda.

Carrefour sí publica páginas oficiales de campañas con productos, precio y precio por unidad. Ejemplos observados durante la investigación:
- https://www.carrefour.es/supermercado/ofertas26dic/ofertas26dic/g
- https://www.carrefour.es/supermercado/ofertas3x2dic26/ofertas3x2dic26/g
- https://www.carrefour.es/supermercado/imbatibles26-3x2/F-1xwaiZ22rss/g

Estas páginas son catálogos digitales de promociones y no prueban por sí solas que todos los precios sean aplicables en cualquier tienda física.

## Regla de seguridad para SuperBarato

No convertir un precio de catálogo online en precio de tienda física. Una oferta solo podrá considerarse candidata para una tienda física cuando la propia documentación oficial de esa oferta:
1. indique expresamente que es válida en tiendas físicas;
2. incluya la tienda o formato correspondiente, o una regla inequívoca que incluya el hipermercado/Market seleccionado;
3. esté dentro de sus fechas de vigencia;
4. permita determinar el precio efectivo y el precio por kg/litro/unidad sin asumir condiciones de tarjeta, cupón futuro, compra múltiple o productos de terceros;
5. no tenga una exclusión que afecte a esa tienda.

Por ejemplo, una promoción descrita como cupón canjeable en tiendas Carrefour (con sus excepciones) es distinta de una promoción cuyo texto solo habla de la compra online. Las promociones 3x2 o 2ª unidad requieren calcular el coste efectivo según las unidades exigidas; no deben presentarse como precio unitario ordinario.

## Estado de implementación

- Rama de experimento creada desde `main`: `experimento/carrefour-folletos`.
- No se ha añadido Carrefour a `SEARCHERS`.
- No se han modificado Mercadona, Consum ni Lidl.
- No se ha modificado `main`, Render, la base de datos ni Android.
- No se han usado servicios con cuenta/API key ni se han sorteado bloqueos.
- No se ha incorporado código de extracción todavía: el contenido del folleto individual sigue detrás de una aplicación JavaScript y no se ha verificado un endpoint/documento oficial reutilizable. Añadir un parser sin conocer el formato real produciría resultados inventados o incompletos.

## Siguiente criterio para cerrar el experimento

Solo implementar el adaptador cuando se pueda recuperar de forma estable el contenido oficial (PDF, JSON o HTML público) y asociarlo a la tienda/formato. Después se validará con pruebas de fecha, ámbito de tienda, promociones condicionadas, unidad de referencia y productos ambiguos. Hasta entonces, Carrefour permanece fuera del cálculo del ganador.
