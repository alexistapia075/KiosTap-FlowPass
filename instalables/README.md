# Clientes del mismo servidor comercial

Windows y macOS usan Electron; Android usa WebView sin puente JavaScript nativo; iPhone/iPad se instalan desde Safari mediante `/instalar`. No se incluye otro servidor, base de datos ni copia independiente del negocio. Las actualizaciones operativas se sirven desde el mismo origen HTTPS.

**Estado: Android compilado con `lint assembleRelease` y cero errores de lint; queda una advertencia por JavaScript, necesario para la aplicación y sin puente nativo. Se usó un dominio de ensayo `.invalid` y el APK sin firma no se distribuye. Windows y macOS no se han compilado. Ninguna plataforma nativa se ha probado en un dispositivo real ni incluye binarios firmados.** La ruta web/PWA se comprobó con Chromium, no en iPhone físico. No distribuir una compilación de ensayo como versión comercial.

## Configuración y compilación

Desde la raíz, con Node 22 o posterior, establece `KIOSTAP_URL` en el origen HTTPS del despliegue comercial verificado y ejecuta `node instalables/configure.cjs`. El proceso rechaza HTTP, credenciales, rutas, puertos y parámetros. No utilizar un servidor antiguo de prueba ni incrustar claves de acceso. Los archivos generados contienen únicamente el origen público; no se suben a Git.

Escritorio: en `instalables/desktop`, `npm ci`, `npm test`, `npm run dist`. Compilar Windows en Windows y macOS en macOS. Electron 45.1.0 y electron-builder 26.18.0 están fijados en el manifiesto y lockfile. Revisar sus avisos de seguridad antes de cada distribución. Para macOS proporcionar identidad Developer ID y notarización; para Windows certificado de firma propio mediante las variables de electron-builder. No incluir certificados en el paquete.

Android: abrir `instalables/android` en Android Studio con JDK 17, SDK 35 y Gradle 8.11.1, o ejecutar `gradle --no-daemon lint assembleRelease`. AGP 8.9.2. La aplicación admite API 26+, no acepta HTTP ni errores TLS, restringe la navegación al servidor y no permite cookies de terceros. Para firmar definir `ANDROID_KEYSTORE`, `ANDROID_STORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` en el entorno privado de compilación. Sin esas variables, el APK de release queda **sin firmar y no instalable**. Conservar la misma llave para futuras actualizaciones; no generar una identidad desechable para clientes.

El workflow manual `build-installers.yml` prepara candidatos sin publicar y requiere el dominio real como entrada. No se ha ejecutado en GitHub. Los artefactos temporales no son instaladores comerciales aprobados.

## Validación obligatoria de clientes nativos

Validar sobre el servidor comercial de ensayo: login/MFA/cierre de sesión, cambio de negocio, pedidos y mesas, cobro e inventario, informes/descargas, subida de foto, ventanas de confirmación, agenda y QR, sonidos, teclado, impresión y recuperación de red. Android incluye selector de imágenes e impresión del sistema; descargas mediante DownloadManager en Android 10+; versiones anteriores remiten al navegador. No se ha probado compatibilidad con impresoras térmicas ni permisos OEM.

El modo offline permite un borrador en la pestaña preparada durante hasta 24 horas. No garantiza recuperación tras reiniciar el proceso nativo o cerrar la pestaña. No hay cobros ni reservas confirmadas sin servidor. Se rechazan cambios de precios al sincronizar; volver a iniciar sesión y revisar permisos y negocio antes del envío.

Referencias verificadas: https://www.electronjs.org/docs/latest/tutorial/security ; https://developer.android.com/develop/ui/views/layout/webapps/webview ; https://developer.android.com/build/releases/agp-8-9-0-release-notes .
