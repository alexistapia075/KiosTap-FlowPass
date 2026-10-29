# Pruebas de navegador del sistema comercial

Datos de prueba identificados como tales, creados en una base temporal y eliminados al terminar. No conectar este script a producción. El servidor y el puerto de prueba son locales.

Requisitos: Python con `requirements-test.txt`, Node y Chromium de Playwright.
Desde `servidor/browser_tests`:

```
npm ci
npx playwright install chromium
```

Desde `servidor`:

```
python scripts/run_browser_checks.py
```

Opcional: `CHROMIUM_PATH` permite usar un ejecutable Chromium ya instalado. En esta entrega se probó con Chromium 153.0.8010.0 y Playwright 1.62.1. Las capturas se guardan solo en la carpeta temporal del sistema para inspección local; no forman parte del ZIP.

Casos: alta de mesa; edición de un pedido pendiente; división en dos cuentas; cobro separado; caja e inventario; selector de mesa de la toma de pedidos; menú QR móvil; impresión del QR sin controles operativos; reserva FlowPass con respuesta perdida, recarga y recuperación del mismo comprobante; resumen de reserva recuperada; ausencia de errores JS y desbordamiento horizontal en los casos móviles cubiertos.

Casos de fase 3: preparar catálogo y borrador, desconectar red, recargar y abrir `/cloud` offline, restaurar el mismo carrito, rechazar un precio cambiado, actualizar el precio y enviar una única orden, bloquear envío si falla almacenamiento y bloquear acceso local después de logout.

No sustituye pruebas en Safari/iPhone real, lectura del QR con cámara, impresión física, carga ni despliegue Render.
