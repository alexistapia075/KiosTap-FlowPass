# KiosTap V59 — validación del modo offline

## Alcance real y seguro
- El dispositivo debe prepararse **desde el mismo contenedor** que se usará en modo avión: Safari no comparte el almacenamiento con la app instalada en iOS.
- El propietario debe iniciar sesión con internet y elegir **Inicio → Preparar este dispositivo**. Se guarda catálogo, borrador, mesas y archivos públicos del shell offline.
- El estado **Dispositivo preparado** solo se muestra tras verificar el catálogo, el borrador, la caché V59 y la confirmación del service worker activo.
- Si el worker aún se está activando, KiosTap pide reabrir la misma app con internet antes de usar modo avión.
- La autorización local caduca después de 24 horas: es necesario renovarla con internet.
- Los pedidos creados offline quedan solo en IndexedDB. No se cobran ni llegan a cocina o a otros dispositivos hasta una sincronización manual y autenticada.
- **Cerrar acceso local** elimina la autorización, pero no elimina los pedidos ni sus borradores.

## Prueba de aceptación en iPhone
1. Con internet, abre KiosTap **desde el icono instalado** (si usarás ese icono sin internet). No prepares en Safari para luego abrir desde el icono.
2. Inicia sesión como dueño y entra a **Inicio → Preparar este dispositivo**. Si pide reabrir, hazlo con internet y verifica el estado **Dispositivo preparado para modo avión**.
3. Pulsa **Abrir pedidos locales** y **Diagnosticar conexión y datos**. Verifica catálogo, autorización válida y archivos offline completos.
4. Activa modo avión, cierra la pantalla y vuelve a abrir el mismo icono. Debes ver el catálogo local en **Pedidos sin conexión**.
5. Agrega un producto y pulsa **Guardar pedido pendiente**. Revisa la lista de pedidos locales sin internet.
6. Vuelve a conectarte y abre **Tomar pedidos → Pedidos offline**. Confirma y sincroniza cada orden únicamente tras verificarla. Revisa cocina y caja en línea.
7. Prueba un dispositivo sin preparación: debe mostrar un diagnóstico y nunca inventar un catálogo ni abrir datos ajenos.

No borres los datos del navegador ni desinstales la PWA si tienes pedidos sin sincronizar. El almacenamiento puede ser eliminado por el sistema operativo y una web no puede garantizar conservarlo.

## Límites de seguridad
El service worker solo guarda pantalla offline, JavaScript estático, manifest y logos públicos. Nunca cachea APIs privadas, cookies, pantalla autenticada, datos financieros ni pedidos. La cola está vinculada a usuario y negocio. El estado Listo requiere confirmar la versión V59 activa, no solo la existencia de caché.

Las pruebas automatizadas de contrato y simulación no sustituyen el ensayo en un iPhone real.
