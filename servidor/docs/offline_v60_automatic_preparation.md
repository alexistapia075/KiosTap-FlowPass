# KiosTap V60 — modo offline automático para propietarios y meseros autorizados

## Qué cambia
- Al iniciar sesión con internet, KiosTap prepara automáticamente catálogo, mesas, borrador, autorización local y archivos estáticos para la **misma instalación** (Safari o icono instalado).
- La preparación se repite tras reconexión y periódicamente cuando el catálogo cambia, sin borrar la cola de pedidos de IndexedDB ni sus borradores.
- Se admite al propietario y al mesero que tenga el permiso **Tomar pedidos**. Caja y Cocina no adquieren acceso a tomar pedidos por estar offline.
- El estado **Pedidos disponibles sin internet** se muestra solo si el service worker V60 controla la página, los cuatro archivos están cacheados, el catálogo/borrador son legibles y la autorización local todavía es válida.
- Si falla la actualización de catálogo se conserva el respaldo local anterior cuando aún sea válido, y se muestra el problema.
- Al perder internet en Inicio o Tomar pedidos, si no hay un envío incierto ni un formulario en edición y el borrador está guardado, se abre la pantalla offline automáticamente.
- El carrito conectado que cambió desde la última copia se recupera **solo cuando el borrador local está vacío y no hay envío incierto**; de lo contrario se conservan ambos sin sobrescribir nada.
- Al reconectar, el empleado con permiso puede revisar su cola local y sincronizar cada pedido explícitamente; siguen aplicándose controles de servidor y deduplicación.

## Lo que NO puede hacer una PWA
- Un dispositivo que nunca abrió KiosTap con internet no puede descargar un catálogo durante un apagón.
- El sistema operativo puede retirar datos de aplicaciones web si falta almacenamiento; la web no puede garantizar su conservación ilimitada.
- Los pedidos de dos dispositivos desconectados no se ven entre sí sin una red/servidor local.
- Cobros en línea, envíos a cocina y caja compartida requieren que el servidor esté disponible.

## Prueba en dispositivo
1. Con internet, abrir KiosTap desde el **mismo icono** que se usará sin internet; iniciar sesión como dueño o mesero autorizado.
2. Permanecer en Inicio mientras prepara automáticamente. Comprobar el estado **Pedidos disponibles sin internet**, sin tener que pulsar un botón. Si Safari está activando un worker nuevo, reabrir con internet.
3. Agregar un producto al carrito y activar modo avión. Verificar que la pantalla local permita revisar el carrito sin perder el pedido.
4. Guardar un pedido pendiente; cerrar y volver a abrir el mismo icono en modo avión, y verificar la cola.
5. Reconectar internet, revisar **Pedidos offline** y sincronizar una sola vez. Comprobar folio, cocina y caja.
6. Repetir en otro usuario autorizado y verificar que solo ve su cola local; un cajero sin permiso no debe acceder a tomar pedidos offline.
7. Simular un corte de conexión con Wi-Fi asociado pero sin salida a internet: el botón de revisión no debe quedar bloqueado indefinidamente.

**No borrar datos de Safari ni reinstalar la PWA si hay pedidos pendientes de sincronización.**

## Seguridad
El service worker V60 cachea únicamente pantalla offline, scripts estáticos, manifest e iconos. No cachea endpoints privados, cookies, tokens ni datos bancarios. Los datos de pedidos se guardan en IndexedDB por usuario y negocio. La vigencia local de autorización sigue limitada a 24 horas y se renueva cuando el usuario autenticado puede sincronizar con internet.
