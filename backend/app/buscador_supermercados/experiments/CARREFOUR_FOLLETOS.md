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


## Comprobación adicional del flujo oficial (21/12/2026)

Se volvió a seguir el enlace desde la ficha oficial de Carrefour Campanar:
- La ficha identifica el centro como hipermercado, en Avenida Manuel de Falla 13, 46015 Valencia, y separa explícitamente los apartados «Promociones especiales» y «Folletos».
- El enlace «Ver las promociones» conduce a `/supermercado/ofertas/cat20968591/c`. La página solicita código postal/ubicación y presenta los modos «Recogida Drive» y «Envío a domicilio». Por tanto, es un flujo del supermercado online/recogida, no una confirmación de precio de caja del hipermercado.
- El enlace «Ver los folletos disponibles» conduce a `/0012/folletos.e`; la página consultada devuelve una carcasa JavaScript sin el contenido del folleto en el HTML accesible.
- El catálogo 3x2 nacional publica precios y €/kg, pero no aporta en esa ficha una asociación verificable con el precio de caja del centro Campanar.
- La FAQ oficial confirma diferencias de precio y surtido entre centros. Esta limitación impide convertir esos precios en precio físico local confirmado.

Fuentes oficiales revisadas:
- Ficha Campanar: https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/campanar_-_valencia.aspx
- Folletos de Campanar: https://www.carrefour.es/0012/folletos.e
- Promociones online: https://www.carrefour.es/supermercado/ofertas/cat20968591/c
- FAQ de surtido y precios: https://www.carrefour.es/preguntas-frecuentes/mas-info/

### Resultado de esta comprobación

No aparece una vía oficial pública nueva que permita obtener simultáneamente folleto legible, precio local de caja y ámbito de tienda. No se debe implementar un scraper que trate la página de ofertas online como si fuese el folleto del hipermercado. La rama queda preparada y documentada, pero Carrefour todavía no es una fuente válida para declarar el ganador físico.


## Comprobación específica: Carrefour Alfafar (21/12/2026)

Tienda oficial:
- Carrefour Alfafar, Avenida de la Albufera s/n, 46910 Alfafar.
- Ficha oficial: https://www.carrefour.es/tiendas-carrefour/hipermercados/carrefour/alfafar_valencia.aspx
- La ficha tiene un apartado «Folletos» y enlaza a `https://www.carrefour.es/0001/folletos.e`.
- El catálogo vuelve a cargar como aplicación JavaScript; la lectura HTML accesible no contiene las páginas ni las ofertas.

Fuentes secundarias consultadas:
- Milloo muestra varios folletos atribuidos a Carrefour Alfafar, con títulos, fechas y algunos productos/precios: https://milloo.me/es/tienda/carrefour/F0MstifV7o-carrefour-alfafar-avenida-de-la-albufera
- RadarSuper indica que el folleto 3x2 del 11 al 28 de diciembre es una edición nacional de 96 páginas y que Alfafar figura como tienda: https://radarsuper.com/c/valencia/alfafar/carrefour-alfafar-valencia

Estas webs secundarias sirven para descubrir folletos y referencias, pero no son una fuente oficial verificable de precio de caja. RadarSuper declara además que los precios que muestra son del catálogo online y pueden variar por promociones locales. No se incorporan esos precios al ganador físico.

### Conclusión Alfafar

La ficha oficial confirma que Alfafar tiene un enlace de folletos propio (identificador `0001`), distinto del que se observó en Campanar (`0012`). Es un indicio útil para investigar la asociación tienda-folleto, pero el contenido oficial sigue sin estar disponible en el HTML accesible y no se ha validado precio local de caja. Carrefour Alfafar todavía no puede entrar como fuente de precio físico en SuperBarato.


## Muestreo de tiendas Carrefour en distintas provincias (21/12/2026)

Se ha ampliado la comprobación a más de 30 fichas de tiendas repartidas por Valencia, Madrid, Sevilla, Alicante, Barcelona/Girona, Zaragoza, A Coruña, Valladolid, Málaga, Murcia, Almería, Granada, Tarragona, Navarra, Asturias, La Rioja y Santa Cruz de Tenerife. Se han contrastado fichas oficiales cuando aparecían en el buscador y referencias secundarias que publican el enlace de folleto de cada tienda.

### Patrón observado

El enlace de folleto tiene la misma estructura en todos los formatos:
`https://www.carrefour.es/{CODIGO_TIENDA}/folletos.e`

Muestras de códigos encontrados:
- Valencia: Alfafar `0001`, Campanar `0012`, El Saler `0039`, Gandía `0034`, Massalfassar `0166`, Paterna `0068`, Alzira `0088`.
- Madrid: Madrid Sur `0203`, Getafe `0049`, Los Ángeles `0092`, Montequinto no aplica (Sevilla) `0054`, Express Alameda `4691`, Market Vallecas `6005`.
- Sevilla: San Pablo `0002`, Macarena `0023`, Express Julio César `8456`, Express Alemanes `8374`.
- Otras provincias: Málaga Rosaleda `0033`, Murcia Zaraiche `0074`, A Coruña Alfonso Molina `0011`, Los Rosales `0110`, Valladolid 2 aparece como ficha oficial; Valladolid Vallsur `0235`, Zaragoza Actur ficha oficial, Almería `0079`, Granada `0018`, Tarragona `0060`, Pamplona `0208`, Gijón `0045`, Girona `0149`, Lleida `0076`, Logroño `0230`, Tenerife `0032`.

Los códigos no parecen ser códigos postales: son identificadores internos de centro, con longitud de cuatro cifras y ceros iniciales; en las fichas de Express/Market también aparecen códigos de cuatro cifras. No debe inferirse el código a partir del CP ni generarse secuencialmente.

### Prueba directa de cuatro destinos oficiales

Se abrieron:
- `https://www.carrefour.es/0001/folletos.e` (Alfafar)
- `https://www.carrefour.es/0203/folletos.e` (Madrid Sur)
- `https://www.carrefour.es/0002/folletos.e` (Sevilla San Pablo)
- `https://www.carrefour.es/0234/folletos.e` (Terrassa)

En los destinos accesibles, la respuesta legible muestra la misma carcasa de aplicación y el mensaje de que necesita JavaScript. No entrega las páginas del folleto, PDF ni datos de producto. La cuarta ruta no fue accesible en la herramienta de consulta. Por tanto, cambiar el código de tienda en la URL no resuelve por sí solo la extracción.

### Hallazgo útil: folleto nacional vs. precio de tienda

RadarSuper publica el mismo folleto 3x2 (96 páginas, 11–28 diciembre de 2026) para tiendas de Madrid y Almería/Granada/Lleida, e indica que Carrefour publica una edición nacional. Su página general explica que los folletos que ha recopilado no distinguen ediciones provinciales y que las restricciones locales deben figurar en el propio folleto.

Esto aporta una pista de alcance: algunas campañas de folleto son nacionales y se pueden reutilizar para identificar productos/ofertas, pero no resuelve el precio de caja local. RadarSuper también declara que los precios de producto que lee proceden de la tienda online, que pueden diferir del folleto y que en caja manda el precio anunciado para esa tienda. Por eso sus importes de catálogo no se usan como precios físicos confirmados.

### Conclusión de esta ronda

La clave parcial encontrada es el identificador interno de tienda en la ruta `/{CODIGO_TIENDA}/folletos.e`. Permite relacionar la ficha de cada centro con su sección de folletos, pero el contenido lo carga una aplicación JavaScript no expuesta en la respuesta HTML que podemos consultar. El folleto 3x2 parece nacional en la muestra revisada; las condiciones impresas en cada oferta determinan si se aplica a todos los formatos/tiendas.

No se ha encontrado todavía un endpoint oficial público, PDF oficial descargable desde esa ruta, ni una relación fiable entre el folleto y el precio de caja de un hipermercado concreto. Carrefour no se añade aún a `SEARCHERS`.


## Nueva vía técnica: ejecutar JavaScript de la página (21/12/2026)

Se confirma que tiene sentido probar un navegador JavaScript real para esta página, en lugar de analizar solo el HTML inicial. El folleto usa una aplicación cliente y el HTML estático no incluye su contenido.

Se localizó un proyecto público de GitHub que recorre catálogos de Carrefour con Puppeteer y exporta resultados a JSON/CSV/HTML:
- https://github.com/gllera/carrefour

Ese proyecto demuestra que el catálogo de promociones puede leerse desde un navegador automatizado, pero incluye un plugin stealth para reducir la detección. **No se reutiliza esa parte ni se adoptan técnicas de evasión.** Tampoco demuestra que la aplicación de folletos por tienda use el mismo origen de datos que las páginas de promociones nacionales.

### Prueba permitida propuesta

La siguiente prueba debe usar Playwright o Puppeteer estándar, sin stealth, sin rotación de IP, sin modificar huellas, sin resolver CAPTCHA y sin intentar superar respuestas 403:
1. Abrir la URL pública del folleto de una tienda (por ejemplo `https://www.carrefour.es/0001/folletos.e`) en Chromium normal.
2. Esperar a que termine la carga normal de JavaScript.
3. Registrar únicamente las URL y metadatos de las peticiones/respuestas públicas que la propia página realiza para cargar su folleto.
4. Si aparece un documento público PDF/JSON/HTML con productos y condiciones, comprobar su asociación con el código de tienda.
5. Si la página exige acceso, CAPTCHA o devuelve un bloqueo, detener la prueba y documentarlo; no intentar evitarlo.
6. No guardar cookies, credenciales ni datos personales.

### Estado

La prueba de navegador aún no se ha ejecutado desde el entorno de desarrollo, porque la integración disponible de GitHub permite inspeccionar y editar el repositorio, pero no ejecutar un navegador Chromium contra Carrefour. No se afirma que se haya descubierto ya el endpoint del folleto. El paso siguiente es ejecutar esta prueba estándar en un entorno autorizado y solo después implementar un lector si el contenido público está disponible.

## Prueba real con JavaScript estándar preparada (21/12/2026)

Se ha añadido en esta rama un pequeño experimento con Playwright estándar (Chromium normal, sin stealth ni técnicas de evasión):
- Script: `tools/carrefour-folletos-js-probe.mjs`
- Workflow: `.github/workflows/carrefour-folletos-js-probe.yml`
- Tiendas de prueba: Alfafar (`0001`), Campanar (`0012`) y Madrid Sur (`0203`).

El script abre las páginas públicas, espera la ejecución normal de JavaScript y registra solo metadatos de respuestas del propio dominio Carrefour (URL, estado HTTP, tipo de contenido y claves de JSON). No almacena cookies, credenciales ni datos personales. Si Carrefour devuelve un bloqueo, se limita a registrarlo; no intenta sortearlo. El informe se publica como artefacto de GitHub Actions.

Ejecución inicial:
- Run: https://github.com/franki40/super--barato--app/actions/runs/50864701752
- Estado en la última comprobación: `queued`; aún no hay resultado del navegador.
- No se ha identificado todavía el endpoint del folleto ni se ha añadido Carrefour al buscador.

Esta prueba solo investiga la carga pública del folleto. No accede a cuentas ni realiza compras, y no modifica los scrapers de Mercadona, Consum o Lidl.


## Resultado final de la prueba Playwright (21/12/2026)

La ejecución real de GitHub Actions terminó correctamente a nivel técnico:
- Run: https://github.com/franki40/super--barato--app/actions/runs/50864701752
- Resultado del workflow: `success`.
- El navegador Chromium estándar se instaló y ejecutó el script sin errores del propio proceso.
- Artefacto generado: `carrefour-folletos-js-probe`.

**Resultado de las tres tiendas: bloqueo HTTP 403 de Cloudflare.**
- Alfafar (`0001`): HTTP 403; título de página «Attention Required! | Cloudflare».
- Campanar (`0012`): HTTP 403; mismo bloqueo.
- Madrid Sur (`0203`): HTTP 403; mismo bloqueo.

El navegador recibió únicamente la página de bloqueo y los recursos de la pantalla de Cloudflare. No apareció ninguna llamada pública con el folleto, ni PDF, JSON, HTML de productos, imágenes de páginas o enlaces de catálogo. Por tanto, JavaScript estándar no desbloquea el folleto: el servidor detiene la navegación antes de entregar la aplicación.

No se intenta resolver el desafío ni modificar el navegador para eludirlo. La vía de Playwright queda probada y cerrada bajo las condiciones actuales.

### Decisión

- No integrar Carrefour en el buscador de precios físicos.
- No usar los precios del catálogo online como sustituto del precio en caja.
- Mantener la documentación y el script en esta rama experimental.
- No tocar `main`, Render, la base de datos, Android ni los scrapers de Mercadona, Consum o Lidl.

La comprobación no ha encontrado una fuente nueva válida para Carrefour, pero sí ha descartado con evidencia reproducible la vía de cargar los folletos oficiales con un navegador JavaScript estándar desde el runner utilizado.


## Segunda ronda: folletos de otras provincias y formatos (21/12/2026)

Se han contrastado catálogos por provincia y fichas de tiendas fuera de Valencia:

- A Coruña (Alfonso Molina y Los Rosales): aparecen los folletos nacionales y campañas con precios de alimentación; la página provincial incluye además una campaña breve del 21 al 24 de diciembre. No se aprecia una edición provincial independiente en la muestra consultada.
- Alicante (Gran Vía y Puerta de Alicante): catálogo coincidente con el patrón nacional.
- Málaga (Alameda, Rosaleda y Los Patios): catálogo coincidente con el patrón nacional para hipermercados.
- Murcia (Atalayas, Zaraiche e Infante): mismo patrón nacional.
- Barcelona: mismo catálogo general; la versión en catalán traduce los nombres de los productos, no implica precios distintos.
- Zaragoza: catálogo nacional, con los mismos folletos y vigencias.

Fuentes de los catálogos provinciales consultados:
- https://milloo.me/es/a-coruna/folleto/carrefour
- https://milloo.me/es/alicante/folleto/carrefour
- https://milloo.me/es/malaga/folleto/carrefour
- https://milloo.me/es/murcia/folleto/carrefour
- https://milloo.me/es/barcelona/folleto/carrefour
- https://milloo.me/es/zaragoza/folleto/carrefour

### Hallazgo nuevo: los formatos pequeños sí muestran folletos distintos

En las fichas de algunos Carrefour Express/City/Market aparecen folletos locales distintos de los folletos generales de hipermercado:

1. Carrefour Express, Paseo Antonio Machado 62, Málaga:
   - Folleto propio del 18 de diciembre al 2 de enero.
   - Ofertas tipo menú: café latte 250 ml + bollería por 1,75 €; refresco 50 cl + sándwich por 2,59 €; refresco + ensalada por 4,79 €.
   - La ficha de Milloo vincula expresamente ese folleto con esa tienda.
   - Página: https://milloo.me/es/tienda/carrefour/EhXau92nj7-carrefour-express-malaga-paseo-antonio-machado
   - Folleto: https://milloo.me/es/folleto/carrefour/PmCPetCoPR-folleto-carrefour-del-18-de-diciembre-al-2-de-enero

2. Carrefour City, Calle San Pablo 3, Sevilla:
   - Folleto de cestas/lotes navideños del 3 de noviembre al 24 de diciembre, con lotes de 11,49 € en adelante.
   - Página: https://milloo.me/es/tienda/carrefour/nxnQZbEdv0-carrefour-express-sevilla-calle-san-pablo
   - Folleto: https://milloo.me/es/folleto/carrefour/3Ythhobd8y-folleto-carrefour-del-3-de-noviembre-al-24-de-diciembre

3. Carrefour Market Juan Sebastián Elcano, Málaga:
   - Ficha con folleto propio antiguo de cestas navideñas, no catálogo corriente de alimentación.
   - Página: https://milloo.me/es/tienda/carrefour/2A3lXwew1h-carrefour-market-malaga-avenida-de-juan-sebastian-elcano

Estos ejemplos confirman que los folletos pueden variar por formato/tienda, especialmente Express y City. Pero las ofertas encontradas son menús preparados o cestas de Navidad, no precios ordinarios de leche, huevos, arroz, aceite, etc. Además, Milloo es un agregador de folletos, no Carrefour; sus datos sirven para localizar y leer campañas, pero antes de usarlos en SuperBarato habría que validar que el folleto es oficial y que el precio se aplica en caja en esa tienda.

### Conclusión de esta ronda

La búsqueda por provincia no ha descubierto una edición alimentaria diferente para los hipermercados revisados. La pista más prometedora es separar el tratamiento por formato de tienda: hipermercado con folleto nacional, y Express/City/Market con posibles folletos locales. No se incorpora aún Carrefour al buscador porque no se ha validado una oferta ordinaria de alimentación con precio por kg/litro aplicable a la tienda física concreta.


## Tercera ronda: identificadores de folletos de tiendas Express y campañas de apertura (21/12/2026)

Se han localizado y contrastado más fichas oficiales de Carrefour Express en Madrid, Málaga y Barcelona. Sus enlaces de folletos conducen a identificadores de centro diferentes de los hipermercados:
- Carrefour City Calle Mayor 11, Madrid: `https://www.carrefour.es/5921/folletos.e`.
- Carrefour Express Calle Especería 7, Málaga: `https://www.carrefour.es/8359/folletos.e`.
- Carrefour Express Sant Antoni Abad 6-8, Barcelona: `https://www.carrefour.es/5384/folletos.e`.

Las fichas oficiales enlazan explícitamente esos destinos desde el apartado «Folletos». Las páginas de destino vuelven a mostrar una aplicación JavaScript sin el contenido legible en HTML. La prueba Playwright anterior ya documentó que el navegador normal recibió 403 Cloudflare para otras tres tiendas; no se ha repetido ni intentado eludir ese bloqueo.

### Hallazgo útil: folletos de apertura de Express con alimentación y precios por unidad

Un agregador de folletos (Milloo, no Carrefour) ha indexado campañas de apertura de Carrefour Express con fechas, dirección y ofertas de productos alimentarios. Ejemplos:

**Valencia, Calle Padre Huérfanos 14**
- Folleto del 27 de noviembre al 11 de diciembre: atún Carrefour Classic pack 3 a 2,79 €, cookies 225 g a 1,49 €, naranja de mesa a 1,25 €/kg, barra de pan 250 g a 0,47 €, yogur griego pack 6 a 1,50 €.
- Es un folleto ya caducado; no usar precios actuales.
- Ficha: https://milloo.me/es/tienda/carrefour/6NRndfzDS2-carrefour-express-valencia-calle-padre-huerfanos
- Folleto: https://milloo.me/es/folleto/carrefour/DrgjcHenZZ-folleto-carrefour-del-27-de-noviembre-al-11-de-diciembre

**Valladolid, campaña de apertura Express**
- Folleto del 11 al 26 de diciembre, más de 300 productos según el agregador.
- Incluye naranja a 1,25 €/kg, pan 250 g a 0,47 €, yogur griego pack 6 a 1,50 €, arroz largo Carrefour Classic 1 kg a 1,35 €, leche Gaza 1 l: semidesnatada 1,05 €, entera 1,09 €, desnatada 1,00 €.
- La leche es una marca/proveedor regional (Gaza) y el folleto está vinculado a la apertura de Valladolid; no extrapolarla a Valencia.
- Fuente: https://milloo.me/es/folleto/carrefour/IA7ckirMmS-folleto-carrefour-del-11-al-26-de-diciembre

**Son Ferriol, Mallorca, campaña de apertura Express**
- Folleto del 17 al 31 de diciembre.
- Incluye naranja a 1,25 €/kg, pan 250 g a 0,47 €, yogur griego pack 6 a 1,50 €, arroz largo Carrefour Classic 1 kg a 1,35 €, además de aceitunas y productos locales.
- Fuente: https://milloo.me/es/folleto/carrefour/UTzxc3Twls-folleto-carrefour-del-17-al-31-de-diciembre

**Valencia, folletos de proximidad vigentes**
- La página provincial de Milloo muestra folletos generales de Carrefour y folletos de promociones locales de Express (menús y campañas de apertura).
- La campaña de menús (café+bollería 1,75 €, refresco+sándwich 2,59 €) aparece asociada a varias tiendas y fechas de validez que llegan al 31 de diciembre; no es una oferta de precio unitario para ingredientes básicos.
- Página: https://milloo.me/es/valencia/folleto/carrefour

### Qué aporta esta pista y qué no

1. Ya hay evidencia de que algunos Express tienen folletos/campañas de apertura con productos básicos, precios exactos, cantidades y vigencia; no todo se limita a menús preparados o cestas.
2. El agregador extrae texto de las páginas de los folletos y enlaza las ofertas con una tienda concreta. Esto podría servir como fuente de descubrimiento y OCR/lectura automática de folletos.
3. No demuestra que todos los Express tengan un folleto local activo, ni que la oferta de apertura se aplique a otros centros.
4. Milloo no es una fuente oficial de Carrefour. Antes de usar esos precios como precio físico en SuperBarato habría que verificar el folleto original (imagen/PDF), dirección/tienda, fechas, condiciones y si el precio es de caja.
5. Los precios de apertura caducados se descartan. Los precios de Valladolid no se aplican a Valencia. Las promociones nacionales 3x2 se mantienen separadas de las ofertas locales.

### Estado técnico

- Nueva pista para el adaptador futuro: índice público de folletos por tienda y páginas de folleto con texto de producto, cantidad, precio y vigencia.
- No se ha implementado integración, no se ha añadido Carrefour a `SEARCHERS` y no se ha usado scraping de la tienda online como sustituto del precio físico.
- Próximo trabajo: ampliar la muestra de folletos locales de apertura/Express en las provincias ya investigadas y buscar una forma de validar el folleto original con el establecimiento exacto, sin usar cuentas ni claves ni sortear bloqueos.
