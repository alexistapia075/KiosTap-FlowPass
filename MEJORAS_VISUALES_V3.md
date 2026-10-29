# KiosTap + FlowPass · Visual V3

## Cambios
- Botones Liquid Glass con tinte según intención y, si existe, color base del botón original.
- Botones neutros legibles sobre superficies claras y oscuras; brillo no invasivo y respuesta táctil.
- Transiciones suavizadas para tarjetas, selecciones, modales y formularios.
- Animación de entrada solo al cambiar de sección (no durante actualizaciones automáticas).
- Respeta `prefers-reduced-motion`, foco de teclado, deshabilitado y carga.
- Controla rendimiento en móviles reduciendo la intensidad de desenfoque.

## Seguridad funcional
No se modifican los endpoints de negocio, cobros, reservaciones, permisos ni la base de datos.
Se conserva Visual V1 como base. V2 contenía un script parcial que fue retirado para evitar una referencia de variable no definida.

## Instalación
Descargar el proyecto completo y reemplazar los archivos correspondientes en el repositorio GitHub privado.
Revisar cambios, ejecutar pruebas y crear commit antes de desplegar. No copiar carpetas de datos ni secretos.

## Validación
`cd servidor && python -m pytest tests/test_visual_experience_v1.py tests/test_visual_experience_v3.py -q`
Para inspección visual real, probar en Safari Mac/iPhone y Chrome Android: navegación, formularios, pedidos QR, selección, carga y accesibilidad.
