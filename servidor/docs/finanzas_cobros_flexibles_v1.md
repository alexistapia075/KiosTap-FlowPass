# KiosTap · Finanzas V1 / Cobro flexible (rama de desarrollo)

> **NO PUBLICAR sin validar CI, respaldo/restauración y pruebas de caja reales.**
> Esta rama no contiene una migración de producción ejecutada ni aprobación de despliegue.

## Funciones

- **Venta rápida:** el dueño o cajero con acceso autorizado a Caja registra un cobro sin productos. Requiere un turno abierto; el importe entra una sola vez en el libro de ventas y, si el método es efectivo, también en el saldo de caja.
- **Gasto rápido:** solo dueño. Registra una salida operativa, y reduce el efectivo esperado si se marcó efectivo. No altera ni falsifica cantidades de inventario.
- **Reportes por fecha:** ingreso bruto, devoluciones, venta neta, gastos registrados y flujo después de gastos. Las ventas rápidas se asignan al día del negocio (America/Mexico_City), nunca a la fecha UTC. El flujo NO es utilidad contable.
- **Conciliación de Caja:** cada turno completo se muestra una sola vez, en la fecha local en que abrió; los turnos que cierran después de medianoche no se duplican. Se distinguen propinas, movimientos en efectivo y diferencias entre efectivo esperado y contado.
- **Historial completo:** el reporte general recorre los pedidos de forma progresiva y no omite ventas más antiguas por superar 30 000 registros; el resumen de un día solo consulta operaciones de esa fecha.
- **Productos:** ranking de unidades por fecha, excluye ventas manuales sin artículo identificado.
- **Modo de cobro de QR:** el dueño configura antes, después o flexible. Los pedidos QR con mesa identificada permiten pagar después con autorización humana antes de cocina. Pedidos sin mesa o para llevar requieren cobro previo para iniciar preparación. El sistema **no procesa pagos de tarjeta**.
- **Compatibilidad:** sin preferencia financiera nueva se usa el modo QR anterior del negocio; los pedidos antiguos conservan su flujo.
- **Reintentos:** venta/gasto rápido usa clave única; ante respuesta incierta debe consultarse la clave antes de crear un nuevo movimiento. El modo de pago de QR forma parte de la huella del pedido.

## Comprobaciones indispensables en entorno aislado

1. Crear dos negocios A y B. No permitir que personal de A consulte movimientos de B.
2. Crear cajero sin la sección Caja; verificar rechazo 403 de venta rápida y lectura de preferencias.
3. Abrir un turno en A, registrar venta en efectivo, repetir misma clave y comprobar que caja y ventas solo suman una vez.
4. Registrar venta por transferencia; comprobar ingreso sin aumento de efectivo físico.
5. Registrar gasto de efectivo; comprobar descenso del saldo esperado y rechazo ante efectivo insuficiente.
6. Simular pérdida de respuesta HTTP y usar Comprobar movimiento: no repetir una operación confirmada.
7. Comparar reporte general y finanzas con pedidos clásicos, abonos parciales, devoluciones y ventas manuales en días distintos.
8. Crear pedido de mesa modo «después», autorizarlo en cocina, cobrarlo al final; no duplicar el abono ni el costo de ingredientes.
9. Crear pedido «antes» y tratar de enviarlo a cocina sin pagar; debe rechazarse.
10. Cambiar la preferencia del negocio después de un pedido; el pedido existente no debe cambiar de modalidad.
11. Comprobar Safari iOS, navegador Android, reconexión, impresión, licencias y cierre de caja.
12. Realizar respaldo consistente de SQLite, recuperación aislada y comprobación del historial antes de desplegar.
13. Probar al menos 30 025 pedidos en una empresa y un pedido con pagos parciales; el reporte no debe truncar el total ni duplicar el ingreso.
14. Abrir una caja antes de medianoche y cerrarla de madrugada: aparece solo en el día de apertura. Una venta rápida a las 03:00 UTC puede pertenecer al día anterior de México.
15. Desde una fecha histórica, el formulario de ventas/gastos debe permanecer desactivado. El usuario debe elegir el día actual para registrar movimientos.

## Diagnóstico de CI

En la ejecución asociada a esta rama, GitHub Actions informa fallos generalizados, incluidos flujos no relacionados. El conector devuelve trabajos fallidos sin pasos/logs detallados; por tanto **no puede atribuirse la causa al código ni considerarse superadas las pruebas**. En el intento de repetición aislada del trabajo `finance-qr` (ejecución `44398035466`), GitHub aceptó el reintento pero volvió a devolver un trabajo `failure` sin pasos; descargar su registro devolvió `BlobNotFound` (404). GitHub Status indica Actions operativo el 18 de noviembre de 2026; esto **no** aclara la situación de esta cuenta. Revisar el detalle del trabajo en la interfaz web de GitHub, los permisos y si el presupuesto/facturación de Actions permite ejecutar runners antes de autorizar la fusión.

## Reversión

Una vez se registren ventas rápidas o pedidos QR flexibles en una base real, un rollback a versiones que no interpreten estos movimientos puede producir reportes incorrectos. Para producción, usar una estrategia **forward-fix**, respaldos y despliegue gradual, en lugar de sustituir una base por un respaldo anterior a operaciones recientes.
