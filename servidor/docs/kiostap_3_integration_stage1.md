# KiosTap 3.0 — Integración en aplicación real · Etapa 1

## Objetivo
Adaptar el lenguaje aprobado en el laboratorio HTML **Prismatic Crystals 3.0 V17** a la aplicación real que ya utilizan los negocios, sin sustituir sus módulos ni borrar datos.

## Cambios integrados
- Menú lateral flotante de bordes redondeados y fondo translúcido, **cerrado por defecto en móvil y escritorio**.
- Botón de tres líneas visible en ambos tamaños; abre el menú sin reconstruir el formulario ni el carrito.
- Cierre desde X, fondo exterior o tecla Esc, con devolución del foco al control, `aria-expanded`, `aria-hidden` y `inert` cuando el menú está cerrado.
- Barra superior flotante tipo cápsula; adaptación a móvil.
- Materiales de cristal para tarjetas y módulos, foco visible y diseño de bienvenida con desvanecido perla sin fotografía ficticia.
- Respeta `prefers-reduced-motion`, ajuste de intensidad de cristal y navegador sin desenfoque.
- Nueva capa CSS aislada `kiostap_integrated_shell_v18.css`.

## Lo que NO se integra aún
El V17 es una demo con datos inventados, no un backend. No se trasplantan datos de Caja, Inventario, Reportes, pedidos de ejemplo o roles simulados. La subida de imágenes al hero y el logo **aún no tiene persistencia segura en servidor**; se hará al definir almacenamiento, permiso de dueño, tamaño de archivo y separación por negocio. De este modo nunca se confunden un botón ficticio de demo con una transacción real.

## Operación y seguridad
- No se cambian rutas de cobros, pedidos, inventario, licencias, permisos ni autenticación.
- No se alteran tablas de la base de datos, usuarios ni negocios existentes.
- La validación real de roles continúa en el backend; `inert` es solo una mejora de interacción/accesibilidad.
- CSS se sirve desde mismo origen y con cache breve.
- Sin nuevas bibliotecas, canvas, renderizado WebGL ni animaciones constantes.

## Pruebas
`servidor/tests/kiostap_shell_v18_browser.cjs`: pruebas con Chromium y WebKit para apertura, cierre, foco, Esc, fondo, navegación y ausencia de desbordamiento. Se mantienen las pruebas previas de pedidos, menú móvil, permisos y demás módulos.

## Publicación
Esta etapa se integra al repositorio a través de PR, **sin lanzar deploy a Render**. La publicación a negocios que están probando el servicio requiere revisión visual en un entorno separado, comprobación de modo cocina y QA final.

## Siguientes etapas
1. Hero editable por negocio con imágenes optimizadas y almacenamiento seguro en backend.
2. Adaptar presentación de Pedidos + carrito flotante sin sustituir el checkout real.
3. Cocinas, Caja e Inventario: migración visual progresiva, manteniendo sus APIs existentes.
4. Reportes y empleados, con QA de rol y licencias real.
