# KiosTap + FlowPass — estado actual

Actualizado el 29 de octubre de 2026. Proyecto comercial único, fase 3: borrador offline, dependencias corregidas y proyectos de instalación. **Todavía no es la versión final comercial.**

## Incorporado en fase 3

- Borrador offline integrado con el mismo carrito: preparación explícita por el dueño, catálogo y mesas guardados sin cachear API privadas, recuperación al recargar en la misma pestaña, cierre de acceso local al salir y expiración a las 24 horas.
- Sincronización manual al volver: autenticación real, autorización por negocio, validación de mesa y catálogo, claves idempotentes. No confirma cobros ni reservas offline.
- Si cambian los precios, tanto en caja como en el menú QR el servidor rechaza el envío y exige revisar el nuevo total. Si se llena el almacenamiento, se bloquea el envío antes de contactar al servidor.
- Manifest actualizado a KiosTap + FlowPass y página `/instalar` para PWA, incluido el procedimiento Safari/iPhone. No se certificó la instalación en iPhone físico.
- Proyectos fuente en `instalables/` para Windows/macOS y Android; workflow manual de compilación privada sin publicación. Android compilado y lint sin errores; solo advertencia de JavaScript habilitado. APK de ensayo sin firma no distribuido. Firma, instalación y aceptación en dispositivos pendientes; consultar su README para el resultado de compilación.
- Corregidos los avisos conocidos de dependencias: FastAPI 0.162.0, Starlette 1.3.1, python-multipart 0.0.31, Pillow 13.0.0 y cryptography 50.0.0. Dependencias transitivas fijadas en `constraints.txt` al entorno probado.

## Evidencia de fase 3

- **46/46 módulos del servidor** aprobados tras actualizar dependencias: `informes/pruebas_fase_3_actualizadas.txt`.
- Navegador Chromium: recorrido anterior de mesas/caja/QR/FlowPass, más desconexión real, recarga, carrito recuperado, precio cambiado rechazado en caja y QR, actualización de precio y envío único, bloqueo por cuota de almacenamiento y cierre del acceso offline. Cero errores JavaScript de página: `informes/pruebas_navegador_fase_3.txt`.
- Auditoría inicial: 68 avisos en cuatro paquetes. Auditoría posterior con restricciones: **cero vulnerabilidades conocidas reportadas**, sin equivaler a una certificación ni garantizar ausencia de fallos propios. JSON inicial y final en `informes/`.
- Auditoría npm del proyecto escritorio: cero avisos conocidos. Tres pruebas de política de origen, navegación y descarga: `informes/pruebas_instalables_fase_3.txt`.
- Carga local acotada: 144 solicitudes, concurrencia 8, 144 respuestas HTTP 200, 24 pedidos distintos y base íntegra. p95 142 ms en esta ejecución. No demuestra capacidad en Render ni para 1.000 negocios: `informes/prueba_carga_fase_3.json`.

## Entregado y probado en fases 1–2

- Mesas por negocio: nombre, capacidad, activación, pedidos abiertos e importe pendiente; no se permite desactivar una mesa con pedidos abiertos.
- QR específico por mesa, menú público asociado y cartel para imprimir. Sin datos precargados en el paquete.
- Selector de mesa en la toma de pedidos existente. Se mantiene el pedido sin mesa y para llevar.
- Edición de pedidos sin cobrar: cantidades, indicaciones, referencia, mesa y nuevos productos sin extras. El servidor recalcula con precios actuales y exige motivo y revisión vigente.
- División de un pedido pendiente en 2–12 cuentas por unidades de artículos. Conserva precios y total exactos. El pedido original queda en el historial como dividido, sin generar ingreso adicional. Las cuentas derivadas no admiten otra división.
- Cobro individual en la caja existente; movimiento de efectivo e inventario atómico por cuenta. La cocina recibe cada cuenta al cobrarla. Los reintentos de edición/división recuperan su resultado mediante una clave y huella de contenido, sin repetir la operación.
- Seguimiento QR del pedido dividido con folio, importe y estado de las cuentas, sin revelar información de otros negocios.
- Los pedidos de mesa y cuentas derivadas no se cancelan automáticamente a los 15 minutos. Requieren finalización o cancelación explícita. Los pedidos anteriores sin mesa conservan su política de expiración.
- Limpieza del estado visual al cambiar de negocio o cerrar sesión, y descarte de respuestas de módulos correspondientes al negocio anterior.
- FlowPass: recuperación de reserva tras perder respuesta y recargar, probada ahora en navegador. Se corrigieron el resumen del comprobante recuperado y la posición del control de sonidos para que no cubra acciones; se mejoró el contraste del texto secundario.

## Evidencia

- **45/45 módulos** de pruebas del servidor aprobados: `informes/pruebas_fase_2.txt`. Incluye todos los módulos de fase 1.
- Nueva regresión de restaurantes: permisos y separación entre negocios; mesas inválidas; revisiones antiguas; tres divisiones simultáneas; misma suma por cuentas; impedir doble cobro; integración de inventario; comprobante QR de cuentas divididas.
- **Prueba real automatizada en Chromium 153.0.8010.0 y Playwright 1.62.1**, con servidor HTTP local y base temporal: `informes/pruebas_navegador_fase_2.txt`.
- Navegador: crear mesa → editar pedido → dividir → cobrar; caja $61.70 y consumo de cinco porciones en la prueba; selector de mesa; pedido QR; diseño móvil sin desbordamiento horizontal en los casos cubiertos; cartel con estilo de impresión; reserva FlowPass con respuesta perdida y recarga, exactamente una cita; cero errores JavaScript de página.
- Inspección visual de capturas de escritorio, móvil y estilo de impresión. Capturas usadas solo para validación local, no incluidas en el paquete.
- Tras los ajustes de FlowPass se repitieron nueve casos relacionados de seguridad/reservas/UI y el escenario de navegador completo; todos pasaron.

Estos datos son exclusivamente resultados sintéticos de pruebas temporales, no ventas ni clientes reales. No equivalen a pruebas en Safari/iPhone físico ni a certificación de seguridad.

## Límites y trabajo restante

- Las ediciones y divisiones son **antes del cobro**. No hay modificación de ventas ya cobradas ni división por cantidades monetarias fraccionarias. Las devoluciones totales existentes se conservan.
- Los artículos con extras conservan su precio al dividir; el cálculo completo de costo de extras aún requiere recetas propias. El inventario mantiene su advertencia de costo incompleto.
- El modo offline es un borrador local de pedidos, no operación financiera compartida. No hay instaladores firmados ni envío automático de recordatorios; faltan pruebas del despliegue comercial real.
- Pendientes de aceptación: accesibilidad completa, Safari/dispositivos y sonido/impresión reales; carga en Render, seguridad del entorno desplegado y restauración remota. La carga local y regresión automatizada ya se ejecutaron.
- Los límites provisionales de empleados KiosTap y el alcance de cada plan siguen según el catálogo existente. No se cambiaron precios ni se declaró aprobado ese contrato comercial.

## Render revisado en esta sesión

El usuario confirmó **My Workspace**. El conector mostró únicamente `Mesa-Lista-Web` (`https://mesa-lista-web.onrender.com`), conectado a `alexistapia075/Mesa-Lista-Web`, plan Free, auto-deploy por commit, sin ruta de health configurada. No apareció un servicio conectado a `alexistapia075/KiosTap-FlowPass`. La consulta HTTPS a `/api/health` agotó el tiempo; esto no demuestra por sí solo que el servidor esté caído. No se cambiaron recursos ni variables y no se realizó despliegue. Antes de publicar hay que resolver el servicio comercial correcto, persistencia, respaldo S3, secretos y validación de arranque/restauración.

## Reproducir

Desde `servidor`:

```
python -m pip install -r requirements-test.txt
python scripts/run_release_checks.py
python scripts/run_load_checks.py
```

Pruebas de navegador: instrucciones en `servidor/browser_tests/README.md`. Se ejecutan contra una base temporal; no usar datos ni credenciales de producción.

## Actualizar el repositorio

Copiar el contenido de `KiosTap-FlowPass/` a la raíz del repositorio privado. El archivo `render.yaml` permanece en esa raíz. No copiar una base de datos de pruebas sobre producción. Las migraciones añaden tablas y columnas; no borran pedidos ni ventas. Hacer respaldo antes de aplicar la actualización a un servidor con datos reales.

La entrega mantiene un único ZIP y el mismo sistema comercial. El informe de fase 1 es un registro histórico, no el estado vigente. No se realizaron cambios remotos en GitHub o Render.
