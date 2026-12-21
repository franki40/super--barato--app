# Experimento Carrefour: folletos y promociones en tienda

Estado: investigación aislada. No forma parte de `SEARCHERS` y no se ejecuta en producción.

## Vía oficial encontrada

La ficha oficial de Carrefour Campanar (Valencia) enlaza a los folletos de esa tienda:
- https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/campanar_-_valencia.aspx

El enlace específico de folletos es `https://www.carrefour.es/0012/folletos.e`. La página se carga como aplicación JavaScript y la vista de lectura disponible no expone el catálogo ni un PDF descargable. No se ha identificado todavía un feed oficial público reutilizable para el folleto individual.

Carrefour sí publica páginas oficiales de campañas con productos, precios, precio por unidad y condiciones:
- https://www.carrefour.es/supermercado/ofertas26dic/ofertas26dic/g
- https://www.carrefour.es/supermercado/ofertas3x2dic26/ofertas3x2dic26/g
- https://www.carrefour.es/supermercado/ofertasacumuladiciembre26/ofertasacumuladiciembre26/g

En esas páginas aparecen condiciones de promociones que, en algunos casos, mencionan expresamente su validez en tiendas Carrefour (con excepciones) y en carrefour.es/supermercado. También aparecen campañas como 3x2 con vigencia y cálculo de la unidad promocionada.

## Límite importante confirmado por Carrefour

La FAQ oficial de Carrefour indica que:
- cada tienda tiene un surtido específico;
- para confirmar si un artículo está disponible en una tienda concreta recomienda consultar directamente con ese centro;
- puede haber pequeñas diferencias de precio entre dos centros, y el precio final puede decidirlo cada tienda.

Fuente oficial: https://www.carrefour.es/preguntas-frecuentes/mas-info/

Por tanto, que una promoción diga «válido en tiendas Carrefour» permite reconocer el ámbito de la promoción, pero no demuestra por sí solo que el precio base publicado en el catálogo web sea exactamente el precio de caja del centro Campanar. No podemos presentar ese precio como precio físico local confirmado.

## Regla de seguridad para SuperBarato

No convertir un precio de catálogo online en precio de tienda física. Una oferta solo podrá considerarse candidata para una tienda física cuando la documentación oficial:
1. indique expresamente que es válida en tiendas físicas;
2. incluya la tienda o formato correspondiente, o una regla inequívoca que incluya el hipermercado/Market seleccionado;
3. esté dentro de sus fechas de vigencia;
4. permita determinar el precio efectivo y el precio por kg/litro/unidad sin asumir condiciones de tarjeta, cupón futuro, compra múltiple o productos de terceros;
5. no tenga una exclusión que afecte a esa tienda;
6. aporte una fuente de precio base asociada al centro concreto, o una confirmación oficial equivalente.

Las promociones 3x2 o 2ª unidad requieren calcular el coste efectivo según las unidades exigidas; no deben presentarse como precio unitario ordinario. Los cupones para una compra futura tampoco reducen el precio pagado en esa visita y deben excluirse del precio inmediato.

## Estado de implementación

- Rama de experimento creada desde `main`: `experimento/carrefour-folletos`.
- Esta investigación se mantiene en esta rama.
- No se ha añadido Carrefour a `SEARCHERS`.
- No se han modificado Mercadona, Consum ni Lidl.
- No se ha modificado `main`, Render, la base de datos ni Android.
- No se han usado servicios con cuenta/API key ni se han sorteado bloqueos.
- No se ha incorporado código de extracción todavía: el contenido del folleto individual sigue detrás de una aplicación JavaScript y no se ha verificado un endpoint/documento oficial reutilizable. Añadir un parser sin conocer el formato real produciría resultados inventados o incompletos.

## Siguiente criterio para cerrar el experimento

Solo implementar el adaptador cuando se pueda recuperar de forma estable el contenido oficial (PDF, JSON o HTML público) y asociarlo a la tienda/formato, incluyendo precio base local. Después se validará con pruebas de fecha, ámbito de tienda, promociones condicionadas, unidad de referencia y productos ambiguos. Hasta entonces, Carrefour permanece fuera del cálculo del ganador.
