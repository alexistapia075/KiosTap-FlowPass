# KiosTap — Portada y logo por establecimiento · v19

## Alcance

Se añade **portada editable por negocio** en la app auténtica, con imagen de fondo y desvanecido perla en el inicio de servicios y Vista general. No se utiliza el HTML de laboratorio para caja o inventario.

- En **Configuración del negocio** el propietario puede subir su logo (la API ya existía) y una portada nueva. Los empleados pueden consultarlos, pero el servidor rechaza modificaciones si no tienen rol de dueño.
- Portada: PNG/JPEG/WebP estáticos, entrada de hasta 4 MiB, nueva codificación WebP sin metadatos, dimensión máxima de 1800 × 1000, persistencia en `MESA_DATA_DIR/uploads/<id-negocio>/`.
- Logo: API preexistente con límite de 2 MiB. No se modifica el flujo QR ni el logo de KiosTap.
- La portada se comparte por origen con el resto de las imágenes de productos; como toda imagen visible en la app, **es públicamente accesible por URL**, así que no se deben subir fotos privadas.
- No existen imágenes predeterminadas de clientes ficticios: si no se configura portada, queda un degradado.
- La imagen antigua del hero se elimina cuando se reemplaza o retira para evitar acumulación innecesaria. El resto de los archivos permanece intacto.

## Compatibilidad de datos

Una única migración aditiva ejecuta `ALTER TABLE businesses ADD COLUMN hero_image TEXT` si aún no existe. El valor inicial es `NULL`. No cambia las tablas de pedidos, ventas, pagos, usuarios, inventarios ni licencias. La respuesta `/api/me` incluye `hero_image` para el negocio autorizado, manteniendo sus campos existentes.

## Verificación

- `pytest -q servidor/tests/test_hero_branding_v19.py` desde la raíz del repositorio, con dependencias de prueba instaladas.
- `node --check servidor/web/premium_online.js`.
- `node servidor/tests/kiostap_shell_v18_browser.cjs` (requiere Playwright, Chromium/WebKit y servidor HTTP de archivos en `servidor/web`).
- CI de PR: `hero-branding-v19.yml` y `quick-order-browser.yml`.

La prueba de backend usa bases de datos nuevas en directorios temporales e incluye: CSRF, usuario sin sesión, aislamiento entre propietarios de distintas empresas, rechazo por formato y tamaño, lectura y borrado de archivos, auditoría y conservación de registros.

## Publicación segura — no es automática

1. Verificar que existe respaldo descargable y restaurable de `/var/data` (SQLite + `uploads` y secretos locales) antes de cambiar producción.
2. Ejecutar pruebas del PR y confirmar que la base usada en Render realmente apunta al disco persistente.
3. Hacer ensayo de la migración sobre una **copia**, no sobre los datos originales.
4. Probar acceso con dos empresas y roles distintos, pantallas de pedidos/cocina/caja, carrito móvil, subida de portada desde iPhone/Android y caché Safari.
5. Solo tras aceptar el resultado, integrar y desplegar manualmente a Render; comprobar `/api/health`, rutas de medios y operaciones. Mantener posibilidad de revertir código con la base de datos preservada.

**No desplegar todavía en el servidor de pruebas comerciales si falla cualquier paso anterior.**