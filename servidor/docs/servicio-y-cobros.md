# Servicio y cobros

Acceso: menú de KiosTap → **Servicio y cobros** (`/servicio`).

- El dueño o mesero envía un pedido a cocina sin exigir el pago. Cocina lo marca listo; el mesero, cocina o dueño registra la entrega. El saldo pendiente sigue visible hasta liquidar.
- El perfil **Mesero**, en Usuarios y contraseñas, toma pedidos y atiende el servicio. No cobra, devuelve dinero, administra empleados ni cambia inventario. También se verifican los módulos y lugares autorizados por el plan.
- Caja puede registrar abonos o combinar efectivo, tarjeta y transferencia. Las propinas son independientes de la venta. KiosTap **registra** pagos de tarjeta/transferencia ya confirmados en la terminal/banco; no procesa transacciones bancarias.
- El dueño registra devoluciones de cada cobro por su método original, con motivo. Las devoluciones no reabren la deuda. Para cancelar un servicio con dinero recibido, primero deben devolverse todos los abonos y propinas.
- El inventario se consume una sola vez al enviar a cocina o recibir el primer abono. No se repone automáticamente al cancelar o devolver: los ingredientes pueden haberse utilizado. Recetas permite configurar ingredientes del producto base y de cada extra.
- Solo se edita o divide una cuenta antes de preparación/abonos. Las pantallas tradicionales dirigen los pedidos nuevos de servicio a esta pantalla; el servidor bloquea las rutas antiguas para evitar un segundo cobro.
- Los formularios conservan la misma operación en sessionStorage antes de enviar. Si se pierde la respuesta, **Comprobar operación** recupera el resultado sin repetirlo, incluso después de cerrar el turno. No cierres definitivamente la pestaña ni borres sus datos mientras haya una operación sin confirmar.
- El borrador sin conexión admite extras, cantidades e indicaciones. Al volver, revisa precios y confirma el pedido. No ofrece cobros desconectados ni sincronización bancaria automática.

## Reportes

Ventas y devoluciones se contabilizan por fecha del movimiento; los abonos se cuentan al recibirlos, sin volver a sumarlos al liquidar. Las propinas no son venta. El desglose por método en Servicio incluye movimientos de esa pantalla; el saldo de Caja también incluye movimientos y cobros tradicionales. Los conteos de pedidos/productos siguen correspondiendo a pedidos liquidados; una devolución monetaria parcial no identifica unidades de producto devueltas.

## Validación y límites

Pruebas locales: API de servicio, concurrencia y reintentos; permisos/revocación y aislamiento por negocio; abonos mixtos, propinas y devoluciones; consumo único de recetas/extras y reversión atómica ante existencias insuficientes; regresiones de caja, pedidos, inventario y persistencia. Pruebas DOM: contenido exacto de un cobro mixto, pérdida de respuesta, recarga/reintento y borrador offline con extras/cantidad/indicaciones.

No se completó la prueba visual en navegador en el entorno de desarrollo (el lanzamiento de Chromium fue bloqueado por restricciones de sockets). `tests/service_browser.cjs` deja el escenario para un equipo con Playwright y un servidor de prueba aislado en 127.0.0.1:8789. No ejecutar contra una base de producción. Safari/iPhone, lectores, impresoras y terminal bancaria requieren comprobación física.

## Operación y recuperación

Migración aditiva: se conservan pedidos existentes; nuevas columnas y tablas almacenan preparación, cobros, devoluciones y roles. Antes de usar el nuevo flujo puede revertirse el despliegue sin eliminar esas columnas. **Después de registrar abonos o meseros no se debe volver a una versión anterior que desconozca estos datos**: usar una corrección hacia adelante y conservar el libro de cobros. No restaurar una copia antigua sobre ventas posteriores. El respaldo verificado de arranque y los respaldos programados existentes siguen aplicando.
