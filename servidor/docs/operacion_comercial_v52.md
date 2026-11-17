# KiosTap V52 — Operación comercial: comandas y QR con aprobación

## Qué cambia realmente

- **Impresión manual de comandas** desde Cocina, pedidos, Servicio y cobros, Mesas y el historial. La hoja se ajusta a 58 mm u 80 mm; la impresora se selecciona desde el sistema operativo. No incluye impresión silenciosa, cola de impresión ni control de una impresora física por red.
- **Precuentas y comprobantes no fiscales**, claramente separados de facturas CFDI. Nunca crean un pago. En cuentas con devoluciones se identifica el importe devuelto.
- **Modalidad QR por negocio**, configurable solo por el propietario desde Mesas y cuentas:
  - `pay_first` (predeterminada): el cliente confirma, paga en caja y solo entonces cocina prepara.
  - `staff_approval`: **solo QR de mesa**. El pedido queda pendiente hasta que el mesero/dueño revise y pulse **Autorizar y enviar a cocina** en Servicio y cobros. El pago puede registrarse durante o después de la preparación.
- Cada pedido conserva la modalidad con la que se creó. Cambiar la configuración no reescribe pedidos ni movimientos anteriores.
- Se conservan las restricciones de licencias, usuarios, stock por receta y claves de idempotencia del servicio.
- No se modifican importes, fórmulas de corte, devoluciones ni pagos fuera de los endpoints existentes.

## Restricciones importantes

1. El QR de mesa puede ser compartido, por lo que **no se inicia cocina automáticamente**: el empleado debe reconocer el pedido y decidir si lo autoriza. La limitación de pedidos por dispositivo y red permanece activa.
2. No se registra venta al imprimir ni al autorizar la cocina. Al enviar a cocina se descuenta inventario **una sola vez**, usando el flujo existente. La venta se registra al cobrar.
3. No crear una falsa factura ni ofrecer pago offline: la emisión de CFDI requiere proveedor PAC, RFC/régimen y requisitos fiscales del negocio. Las terminales y transferencias siguen verificándose fuera de KiosTap.
4. El navegador abre el diálogo de impresión. Para autoimpresión o impresión de red se requiere un agente local y pruebas con modelos reales de impresoras.

## Prueba obligatoria antes de ampliar la venta

Usar una empresa/mesa de prueba, no movimientos reales de caja:

1. Propietario cambia a `staff_approval`; empleado sin acceso a Configuración no puede cambiarla.
2. Cliente QR confirma pedido con extras y notas; aparece **Esperando autorización**. No se prepara ni cobra automáticamente.
3. Mesero autoriza; Cocina recibe la comanda, marca listo, registra entrega. Caja aún muestra saldo pendiente.
4. Cajero registra abonos y pago total; verificar que importe y cambio coinciden y que stock se consumió una sola vez.
5. Imprimir comanda de 58 mm, precuenta y comprobante final en 80 mm. Verificar mesa, cantidades, extras, notas y que el comprobante diga **no fiscal**.
6. Repetir el envío con la misma clave: no puede duplicarse el pedido ni el cargo.
7. Comprobar que un empleado sin permiso y un propietario de otro negocio no pueden consultar la impresión.
8. Repetir en iPhone Safari y Android, con el QR real. Cerrar turno y verificar que los totales coincidan con el dinero recibido.

### Metas de aceptación propuestas

- Cero pedidos duplicados, pérdidas de comandas o diferencias de caja.
- Todos los pedidos QR en modalidad de aprobación pasan por una autorización humana.
- Una reimpresión no cambia el estado del pedido.
- Un corte de caja y una restauración de respaldo verificado funcionan tras la jornada.
- Registrar tiempos de atención y cuántas veces un empleado debió corregir/consultar un pedido.

## Pendiente para próximas versiones

- Descuentos con reglas, límites de permisos y efectos en recibos/reportes/devoluciones.
- Pago/impresión sin conexión solo después de diseñar reconciliación y resolución de conflictos.
- Integración con un PAC autorizado para CFDI real.
- Impresión automática térmica: QZ Tray, agente local u otra solución compatible, según impresora y plataforma.
