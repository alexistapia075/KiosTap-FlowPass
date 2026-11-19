# KiosTap V61 — Carrito colaborativo por mesa (piloto)

## Estado
Implementado en la rama de desarrollo V61, **no habilitado en producción**.
Para activar en un entorno supervisado: `KIOSTAP_SHARED_TABLES=1`.
No modificar el plan comercial existente; solo negocios con KiosTap habilitado.
La ruta de cliente es `/pedido-compartido/{slug}?table={uuid}` y el menú QR existente
muestra «Pedir juntos» únicamente cuando la bandera está activa y el QR identifica una mesa.

## Flujo
1. Dos o más teléfonos abren el QR de la **misma mesa**.
2. El carrito se guarda en SQLite por negocio/mesa; los cambios se consultan cada 2,2 segundos mientras la pestaña está visible (sin prometer WebSockets cliente en esta fase).
3. Agregar o quitar requiere la última revisión del carrito; ante conflicto el segundo dispositivo actualiza en vez de sobrescribir.
4. Al confirmar, se congela la operación con una única clave de cliente por sesión. Cualquier teléfono puede reintentar **la misma** operación si el servidor tarda o la respuesta se pierde.
5. El backend ya existente crea un solo pedido público con precios verificados, una orden para el personal y un código de seguimiento. La lógica de pago antes/después del negocio se conserva.
6. La mesa puede iniciar un carrito nuevo **solo después** de registrar el anterior.

## API
- `GET /api/public/{slug}/tables/{table}/shared`
- `POST /api/public/{slug}/tables/{table}/shared/mutate`
- `POST /api/public/{slug}/tables/{table}/shared/submit`
- `POST /api/public/{slug}/tables/{table}/shared/new`

## Advertencias de seguridad y privacidad
- Cualquier persona que tenga **el QR/URL válido de la mesa** puede ver el carrito y editarlo mientras esté abierto. Esto es un piloto, **no aún apto para liberar a todos los negocios**: agregar un código de mesa rotativo o autorización física antes de habilitarlo en producción.
- Las notas y los nombres proporcionados por participantes son visibles a quien tenga el enlace. Sugerimos nombres cortos opcionales, sin información sensible.
- Las mutaciones se validan por revisión, SKU, extra y precio, y tienen límite de intentos por IP. Falta una política de retención/purga explícita para sesiones antiguas.
- La app valida nuevamente precios y disponibilidad al generar la orden; nunca marca un carrito como venta o cobro. Se debe verificar cómo maneja el personal los pedidos pendientes en Cocina.
- Antes de liberar, verificar cancelaciones, cambio de mesa, dispositivos con Wi-Fi lento, suspensión de cuenta, errores 429 y reintentos durante una caída del servidor.
- Los datos residen en `MESA_DATA_DIR` (SQLite): probar persistencia de disco y backups en Render antes de usar datos reales.

## Lo que NO cubre todavía
- **No es modo offline multi-dispositivo**. Sin internet solo es posible compartir entre teléfonos si hay un servidor local encendido y todos usan la misma red. Este piloto no implementa ese hub.
- No hay pagos de tarjeta, división de cuentas entre participantes ni WebSockets/SSE de carritos. La actualización es por consulta periódica; la emisión a pantallas del personal aprovecha los WebSockets existentes.
- Si un dispositivo nunca abrió el sitio, no puede instalar la PWA ni descargar catálogo sin conexión.

## Validación
- Ejecutar: `cd servidor && python -m pytest tests/test_shared_table_v61.py -q`.
- También ejecutar pruebas actuales de QR, pedidos, caja y trabajo offline.
- Probar dos teléfonos físicos, un tercero confirmando durante reconexión, y restauración después de caída de Render.
- No habilitar la bandera en el servicio usado por negocios hasta completar los criterios anteriores.
