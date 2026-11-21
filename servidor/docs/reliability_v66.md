# KiosTap V66 — correcciones de operación

## Cambios
- Corrige ReferenceError al dibujar productos disponibles en la pantalla offline.
- Renueva la caché estática a V66 sin borrar IndexedDB ni pedidos pendientes.
- Mantiene todos los pendientes visibles aunque existan muchos pedidos cerrados posteriores.
- Agrega estado del dispositivo en Configuración y Más: preparación, caducidad y pendientes.
- Pantalla pública: cancela consultas a los 8 segundos, permite reintentos y muestra última actualización.
- Retira accesos a FlowPass Clínicas de inicio, servicios, navegación e instalación. El servicio descartado permanece suspendido.
- Actualiza instrucciones de instalación y evita avisos de pruebas en producción.
- Identifica versión y compilación en salud; Configuración muestra V66.
- Conserva las hojas de estilo y la distribución de escritorio/móvil V62–V65.

## Validación
57 casos Python del conjunto de regresión seleccionado cubren rutas, navegación, permisos, caja, finanzas, inventario, idempotencia y CSRF. Tras actualizar las expectativas de versión y el catálogo ficticio de una prueba histórica, no quedan fallos en ese conjunto (54 pasaron en la ejecución amplia; los archivos con las 3 fallas se repitieron y sus 5 casos pasaron).

Cinco pruebas de ejecución con JSDOM y fake-indexeddb cubren apertura del catálogo offline, varios pedidos, reapertura, caducidad sin eliminación, pendientes antiguos, consulta bloqueada y respuesta tardía, y acceso sin Clínicas. También pasan las pruebas de atomicidad/aislamiento de outbox y dos suites de cliente QR/carrito.

Las pruebas usan datos ficticios y bases temporales; no modifican negocios reales. No equivalen a certificación visual en Safari/iPhone físico.

## Límites conservados
La autorización local dura 24 horas, con renovación durante el uso conectado. Cocina, caja y sincronización entre dispositivos requieren servidor. La actualización corrige fallos del modo local existente; no introduce una red local compartida ni turnos FlowPass offline. No cambia esquema de base de datos ni lógica de cobro.

## Publicación
Despliegue manual del commit V66 desde main. Verificar /api/health, versión de scripts, ausencia de enlace a Clínicas y caché V66. Reabrir con internet para actualizar los recursos; no borrar datos del navegador si hay pedidos pendientes.
