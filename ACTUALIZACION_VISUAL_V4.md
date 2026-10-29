# KiosTap + FlowPass — Experiencia V4 (contraste y feedback sonoro)

## Problemas corregidos
- «Cancelar pendiente» conserva fondo rojo profundo con letras blancas; ya no queda texto rojo sobre botón verde.
- Contraste más fuerte para notas, subtítulos, estados y campos sobre superficies claras.
- Botón «Sonidos: sí/no» accesible para silenciar el dispositivo (preferencia guardada en `localStorage`).
- Señales originales sintetizadas con Web Audio para: añadir al carrito QR, confirmar pedido, cobrar en caja, pedido listo, solicitar turno y confirmar reservación.
- Los sonidos se emiten **únicamente tras una respuesta exitosa de la API** o una confirmación local simulada. No confirman que se haya realizado un cargo bancario real.
- En Safari/iOS los sonidos requieren interactuar primero con la página; el navegador puede impedir reproducirlos antes de ello. No se reproducen en pestañas ocultas.

## Notas
- No cambia esquemas de base de datos, licencias, pagos ni algoritmos de stock.
- Los avisos de cocina en tiempo real existentes siguen siendo una funcionalidad separada.
- `Visual_V4_Vista_Previa.html` funciona sin red, con cuentas, pedidos y cobros ficticios.
- Los ZIP incluyen el proyecto completo y un parche que conserva las rutas originales de GitHub.
- Deben probarse los sonidos en Safari del Mac y Safari del iPhone antes del despliegue comercial.
