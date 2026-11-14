# KiosTap V31 — Reconocimiento de menús en dos columnas

## Problema visto en Safari
La primera fotografía del menú ficticio BRISA & FUEGO tiene **19 artículos** (9 izquierda, 10 derecha). El motor V30 detectó solo **11**, porque Tesseract fusionó productos situados a la misma altura y asignó precios de la columna derecha a nombres de la izquierda. Algunas categorías también aparecieron fusionadas como «Entradas Platos Fuertes».

## Solución
- El OCR de fotos solicita TSV con coordenadas de palabra a Tesseract.js 6.0.1. Detecta dos columnas por la distribución horizontal de precios; reconstruye líneas por coordenadas **y** (incluyendo importes en bloques OCR separados del nombre) y luego ordena palabras por **x**.
- Si TSV está ausente o no recupera ambos lados, realiza dos reconocimientos sobre mitades de Canvas por separado.
- Para PDF digital, PDF.js proporciona coordenadas de texto; lee cada columna sin utilizar OCR de imagen. Para PDF escaneado, aplica el mismo método de fotos a cada página (máximo 6).
- Selector de diseño en el importador: «Detectar automáticamente», «Una columna» y «Dos columnas». Forzar «Dos columnas» activa recorte real de ambas mitades.
- Impide importar filas con dos importes mezclados cuando no se consigue separar las columnas.
- Los artículos extraídos de columnas quedan **sin marcar** para importar; se exige revisar sus nombres, categorías y precios. Se excluyen los recuadros de extras y pies de menú.
- El proceso es local: no envía imágenes a KiosTap ni a ninguna API externa.

## Pruebas de regresión
`servidor/tests/menu_ocr_multicolumn_v31.cjs` comprueba la matriz completa de **19 artículos (foto 1)** y **39 (PDF 2 páginas)**, asignación de precios y categorías, palabras en bloques TSV distintos, precios sobre nombres y exclusión de adicionales; la simulación usa datos exactos del menú ficticio.

Las regresiones de OCR V28, V29, V30 e interfaz también deben permanecer aprobadas. **No equivalen a una prueba visual realizada directamente en Safari**, que sigue siendo necesaria para confirmar la precisión con fotos reales.

## Parche V31.1 — revisión segura
- OCR con confianza menor a 60: ninguna fila se selecciona automáticamente.
- Botón «Marcar datos completos» con confirmación explícita, exclusión de duplicados y validación local de campos; no reemplaza la revisión humana.
- Contador de productos incluidos actualizado al cambiar casillas, y cache bust para Safari.
- Pruebas añadidas para confianza 25 frente a 95.
