# KiosTap V54 — estabilización comercial (primer hito)

## Errores concretos corregidos

1. **Pedido confirmado, pantalla con error.** El flujo podía confirmar en el servidor y luego tratar un fallo de actualización visual como un envío incierto. Se separan la respuesta del POST y la actualización visual en pedido normal, reintento y sincronización offline, conservando la misma clave de operación.
2. **Carrito reaparece tras caída.** Si IndexedDB guardaba un pedido offline pero la pestaña se cerraba antes de reflejarlo en el antiguo carrito conectado, existía riesgo de duplicar una orden. Antes de enviar online, el propietario comprueba si ese mismo carrito ya está en la cola pendiente de ese negocio.
3. **IndexedDB inutilizable.** En vez de bloquear todas las ventas, el propietario recibe una advertencia sobre el riesgo de duplicado y decide expresamente si continúa.
4. **Cambio de negocio entre comprobación y envío.** Un cambio de usuario o establecimiento durante la comprobación asíncrona detiene el POST.
5. **Comandas no autorizadas.** La impresión ahora señala **PRECOMANDA · NO PREPARAR** si no se ha registrado pago ni autorización de cocina, y muestra avisos para órdenes canceladas o devueltas.

## Ensayo de respaldos

- El servicio Render dispone de un disco persistente de **5 GB en /var/data**. Esto no acredita respaldo externo ni restauración real.
- La nueva prueba test_backup_restore_drill_v54.py usa SQLite WAL con empresas, pedidos y caja **sintéticos**; genera copia y espejo, restaura en carpeta temporal, compara registros y sumas, verifica clave de prueba e imagen, detecta alteraciones ZIP y verifica retención.
- Nunca ejecuta una restauración sobre bases de producción. La restauración externa real requerirá un entorno aislado, copia verificada y evidencia antes de afirmar que está validada.

## Comprobaciones de regresión

- order_confirmation_v54.cjs: éxito seguido de error visual, timeout/reintento, rechazo por cambios de precio, carrito offline duplicado y cambio de empresa.
- print_safety_v54.cjs: comanda pendiente, pagada, preparada, cancelada, devuelta y precuenta.
- scripts/release_gate_v54.py: gate local con pedidos, caja, servicio, restauración y cola IndexedDB con datos sintéticos.
- Workflow reliability-v54.yml para PR. GitHub Actions está finalizando trabajos previos sin pasos utilizables; no se deben declarar las pruebas automatizadas ejecutadas hasta obtener resultados reales. Revisar la configuración de Actions, permisos y límites de cuenta.

## Aceptación mínima antes de expansión

1. Suites sintéticas completas con reporte conservado.
2. Jornada en negocio de prueba: pedido, cocina, abonos, devolución, cierre de caja y exactitud de movimientos.
3. Cortar conexión tras enviar y recuperar **el mismo folio**, sin otra venta.
4. Verificar IndexedDB en iPhone Safari/PWA, Android y escritorio tras cerrar/reabrir navegador.
5. Probar impresora física 58/80 mm y fallos de conexión/papel.
6. Restaurar copia externa en un entorno aislado y cotejar saldos reales antes de usar el sistema como registro único.
7. Piloto de una semana sin pérdidas de pedidos, duplicados ni diferencias inexplicadas de caja.

## Pendiente después de V54

- Impresión automática con agente local e impresoras por cocina/barra/caja.
- Offline compartido entre dispositivos y pagos offline conciliables.
- Descuentos/promociones con reglas y reportes consistentes.
- CFDI mediante PAC para clientes que lo requieran.
- FlowPass: turnos offline sin dobles reservas.

La V54 no equivale a una certificación ni a una prueba física completa.