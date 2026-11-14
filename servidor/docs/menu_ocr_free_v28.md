# KiosTap V28 — OCR gratuito de menús en el dispositivo

El botón principal «Reconocer gratis» aparece en **Administración del catálogo → Importar menú → Foto o PDF**.

## Lo que se puede hacer sin clave ni cobros por imagen

- Fotografías JPG/PNG/WebP, y HEIC/HEIF cuando Safari permite su conversión a JPG.
- PDF con texto seleccionable: lectura local en el navegador mediante PDF.js.
- PDF escaneados (hasta 6 páginas): renderizado local con PDF.js y reconocimiento OCR con Tesseract.js.
- Se analizan los productos y precios *aproximados*, detectando categorías, precios y artículos repetidos.
- El propietario debe corregir todas las lecturas dudosas, marcar «Incluir» y pulsar «Guardar productos incluidos». La vista previa no cambia el catálogo.
- El botón de guardar utiliza el endpoint V26 con autorizaciones por propietario, deduplicación transaccional y auditoría.

## Privacidad, costos y funcionamiento técnico

**El archivo completo no se envía a KiosTap ni a OpenAI al usar «Reconocer gratis».** La foto y los PDF se leen con Canvas/Web Workers y se descartan al terminar; los productos seleccionados sí se envían a KiosTap **al guardarlos**, como cualquier importación.

El navegador descarga Tesseract.js 6.0.1 y sus archivos WASM/diccionario español desde proveedores de distribución de software, y PDF.js 3.11.174 para renderizar PDFs. Esto requiere internet para la descarga inicial. La caché del navegador puede evitar repetirla, pero **no se promete modo sin conexión garantizado**.

No hay facturación de API por cada foto ni es necesario agregar `OPENAI_API_KEY` a Render. El navegador del negocio hace el trabajo y los procesos largos pueden consumir memoria, batería y tiempo, especialmente en iPhone.

**IA avanzada:** permanece en una sección desplegable cerrada por defecto, con consentimiento y advertencia de costo. Solo esa sección usa la API externa y únicamente si ya está configurada. No es necesaria para el modo gratuito.

## Límites y exactitud

- Máximo 6 MB por archivo y 6 páginas por PDF, máximo 200 artículos por lote.
- Los importes reconocidos son sugerencias, no cifras verificadas: toda cifra debe revisarse.
- PDF con tablas o fotos borrosas puede requerir corrección manual.
- Se omiten automáticamente productos ya existentes o repetidos en la lectura.
- Si el servicio externo de distribución del motor OCR está bloqueado, el usuario recibe un error y puede usar CSV/Excel o texto.

## Pruebas

- `servidor/tests/menu_ocr_free_v28.cjs`: análisis local con motores simulados para JPG, PDF digital y PDF escaneado; límites, categoría, precio, duplicados y cancelación.
- `servidor/tests/menu_ocr_ui_v28.cjs`: formulario gratuito, cero llamadas de reconocimiento pagadas, confirmación de selección y corrección del fallo V27 que bloqueaba el guardado de menús visuales.
- `servidor/tests/test_menu_ocr_v28_resources.py`: rutas HTTP y autorización de importación en base temporal.

Estas pruebas automatizadas/simuladas no equivalen a un ensayo visual en todos los iPhone. Verificar con una carta real antes de darlo por listo para todos los negocios.
