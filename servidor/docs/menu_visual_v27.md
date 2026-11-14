# KiosTap V27 · Menú desde foto o PDF

**Alcance:** función adicional a «Importar menú» en Administración del catálogo. No modifica órdenes, caja, ni inventario y no registra productos al leer documentos.

## Experiencia
1. Dueño entra a Administración del catálogo → Importar menú.
2. Elige JPG, PNG, WebP, una foto de cámara compatible o PDF; confirma el aviso.
3. Pulsa Analizar foto o PDF. Aparecen las filas detectadas con nombre, categoría, precio en MXN, descripción y disponibilidad.
4. Revisa todas las filas. Los duplicados y los precios poco legibles empiezan sin «Incluir»; puede corregir los datos y añadir filas olvidadas.
5. Pulsa Guardar productos incluidos; utiliza el endpoint de importación V26, con protección por negocio, permisos, deduplicación, transacción y auditoría.

## Motores y disponibilidad
- **PDF con texto seleccionable:** extracción básica local usando `pypdf==6.21.4`, sin API ni cargos de IA. Es una lectura aproximada, especialmente en diseños complejos, y requiere revisión.
- **Fotos y PDFs escaneados:** motor visual opcional mediante la API Responses de OpenAI y salida JSON estructurada. Es necesario configurar `OPENAI_API_KEY` como **secreto de entorno en Render**. El modelo predeterminado es `gpt-4.1-mini`; opcionalmente puede definirse `OPENAI_MENU_VISION_MODEL`.
- **Sin clave:** el servidor explica que la imagen no se puede reconocer aún, sin intentar enviarla; la opción de PDF con texto sigue operativa.
- **Privacidad:** el documento se envía al proveedor solo cuando el motor visual está configurado y el dueño pulsa Analizar con consentimiento. La API se invoca con `store: false`. No se escribe el documento original en el disco de la aplicación ni se guarda en la base de datos. La vista previa tampoco guarda productos.
- **Costo:** el reconocimiento visual es un servicio de pago por consumo de la API; las tarifas dependen del modelo y del documento. El cobro de la API es independiente de la suscripción ChatGPT.

## Configuración en Render
1. Abrir el servicio **KiosTap** en Render → **Environment**.
2. Agregar `OPENAI_API_KEY` con su valor privado mediante la interfaz segura de Render (nunca en GitHub, una captura, una URL ni el chat).
3. Guardar y desplegar, verificar en Administración del catálogo que aparezca «Reconocimiento visual activo».
4. Revisar facturación y límites de uso de OpenAI, empezando con un menú de prueba.

## Límites y seguridad
- 6 MB por archivo, PDF de 1 a 6 páginas; JPEG/PNG/WebP.
- Safari puede convertir un archivo HEIC a JPEG en el navegador si puede decodificarlo.
- Máximo 200 artículos devueltos, cuatro análisis por propietario y negocio en diez minutos.
- Requiere sesión del propietario, CSRF y consentimiento.
- Sin IA el PDF no debe ser un escaneo (solo texto seleccionable).
- El modelo puede equivocarse: los precios y productos **siempre deben revisarse**.
- La fase de guardar repite la detección de duplicados y no modifica artículos existentes.

## Regresiones
- `test_menu_visual_v27.py`: archivo malformado/límites; foto; PDF con texto; CSRF; permisos; simulación de respuesta del motor visual; cero escrituras en la vista previa; confirmación por endpoint V26.
- `menu_visual_v27.cjs`: estado, sanitización de HTML, edición/validación de precio y exclusión de filas no seleccionadas.
