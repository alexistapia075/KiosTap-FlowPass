# KiosTap + FlowPass · Lista real antes de abrir al público

La distribución es una **candidata técnica de despliegue**, no una certificación de lanzamiento.

## Listo en el paquete

- [x] Código del proyecto comercial v0.45; no sustituido por las demos.
- [x] Inventario de ingredientes y recetas con referencias por negocio.
- [x] Costos históricos capturados al marcar pagado; descuentos de stock atómicos con cobro.
- [x] Corregido acceso cookie HttpOnly en consola administrativa.
- [x] Archivo `render.yaml` para servicio Python, un trabajador, disco persistente y HTTPS vía Render.
- [x] Variables obligatorias de backup, privacidad y MFA se exigen al arrancar.
- [x] Pruebas automáticas locales y pruebas de APIs para dos negocios.

## A completar con el servidor real

- [ ] Asociar el repositorio en Render y pagar el plan con disco persistente. El precio depende del servicio y del almacenamiento.
- [ ] Configurar dominio HTTPS real, `FORWARDED_ALLOW_IPS` con IPs de proxy de confianza y comprobar WebSocket/CSRF. No establecer `*` de forma indiscriminada.
- [ ] Conectar bucket S3 externo privado, probar creación y restauración de un respaldo.
- [ ] Configurar el administrador con MFA real sin publicar contraseñas/semillas.
- [ ] Verificar contratos, términos, aviso de privacidad, consentimiento y contacto antes de marcar `MESA_LEGAL_REVIEW_CONFIRMED=1`.
- [ ] Configurar licencias reales para negocios de prueba y comprobar suspensión/reactivación de todos los planes.
- [ ] Probar en iPhone/Android/Windows/macOS acceso web y funcionamiento con baja conexión.
- [ ] Probar con dos negocios y distintos empleados simultáneos; comprobar que no se mezclen pedidos, caja ni reservas.
- [ ] Registrar pedidos y cobros de prueba; arqueos de caja; cancelaciones y devoluciones.
- [ ] Probar FlowPass: agenda, citas concurrentes, ausencias, costos, comisiones, apertura/cierre y recordatorios integrados.
- [ ] Verificar impresora térmica y equipos reales, si se usarán.
- [ ] Validar que las modificaciones en producción no borran ningún dato de una instalación previa; realizar migración sobre copia antes de actualizar.

## No afirmar al vender sin validarlo

- Las notificaciones automáticas y cobros externos dependen de proveedores que requieren configuración y presupuesto.
- El código no demuestra sincronización de ventas offline entre equipos.
- El ZIP es código para un despliegue Git/Render; **no contiene instaladores `.ipa`, `.apk`, `.dmg`, `.exe` firmados**.
- Los cobros KiosTap v0.45 registrados en caja son efectivo; conectar POS o registrar pagos de tarjeta exige flujo adicional verificable.
- La división avanzada de cuentas de la demo v0.62 no fue trasplantada: sus tablas y reglas son distintas.
