# KiosTap V53 — Fase 1: pedidos locales y cola de revisión

## Alcance implementado
- Preparación **explícita del dispositivo por el propietario** mientras tenga internet, desde Tomar pedidos / Preparar modo sin conexión.
- Catálogo y mesas en **IndexedDB por usuario y negocio**, más versión y fecha de actualización. Solo se guarda una copia de productos y precios; el servidor sigue siendo la fuente de verdad.
- Borrador local versionado, comprobación de escritura entre pestañas, y migración del borrador anterior de localStorage cuando se abre por primera vez.
- Guardado de **varios pedidos** en una cola local, incluso sin conexión. Guardar un pedido y vaciar el borrador ocurren en **una transacción IndexedDB**; cada pedido obtiene un UUID y conserva la carga exacta para el servidor.
- Indicadores visibles: **pendiente de revisión**, **envío incierto**, **requiere revisión** y **confirmado**. Los pedidos no son pagos, ventas ni comandas de cocina hasta que los reciba el servidor.
- Al volver a internet, el propietario abre **KiosTap → Tomar pedidos → Pedidos offline**. Debe confirmar cada pedido. La app consulta antes la clave de operación: si ya existe, lo marca confirmado sin crear otra copia; si no existe, envía la misma carga con la misma clave. Los errores 400, 409 y 422 permanecen para revisión; los errores de red quedan como inciertos.
- La pantalla de contingencia y su JavaScript están precargados por el service worker, pero nunca se almacenan respuestas privadas de /api, sesiones ni información de pagos en el cache.
- El acceso al modo local dura **hasta 24 horas** desde que el propietario preparó ese dispositivo. Tras caducar se requiere sesión online, pero la cola no se borra.

## Limitaciones y reglas de seguridad
1. Solo propietario en esta fase. No habilitar a empleados ni compartir una cola entre dispositivos hasta validar permisos por dispositivo, revocación y sincronización multiusuario.
2. El navegador puede borrar almacenamiento local; IndexedDB **no sustituye respaldos**. Usar un dispositivo de confianza y evitar modo privado y limpieza de datos. No hay cifrado de registros locales en reposo, por lo que el dispositivo debe estar protegido.
3. Si el dispositivo no puede guardar datos, bloquear y mostrar error. Nunca decir que el pedido fue guardado si falló la transacción.
4. Sin internet no se envían órdenes a cocina ni otros dispositivos; no se registran pagos, consumo de inventario, devoluciones o tickets fiscales.
5. Si el precio del servidor cambió, conservar la operación local **sin enviarla** hasta revisión. Nunca alterar la carga o generar otra clave automáticamente para pasar la validación.
6. No hay sincronización automática en segundo plano (especialmente en Safari iPhone). La primera fase es **manual y supervisada** para prevenir pérdidas y duplicados.
7. El catálogo preparado no se actualiza mientras el dispositivo está desconectado; productos agotados pueden aparecer provisionalmente y deberán verificarse en el servidor.
8. FlowPass todavía no guarda ni avanza turnos localmente en esta fase. Se diseñará una cola separada con reglas contra dobles reservaciones.

## Prueba operativa obligatoria
1. En un **negocio de prueba**, propietario prepara el modo offline conectado; desconecta internet, recarga la pantalla de contingencia y comprueba que aparecen productos y mesas.
2. Crea tres pedidos en distintas mesas, incluye extras y notas; recarga el navegador, verifica que siguen guardados. Ninguna orden debe aparecer en cocina o caja todavía.
3. Reestablece internet y abre la app principal con el **mismo usuario, negocio y perfil del navegador**; revisa el contador y sincroniza el primer pedido.
4. Simula corte de conexión durante el envío. Vuelve a reintentar **la misma operación**, verificando por clave y evitando un folio adicional.
5. Actualiza un precio en el servidor antes de sincronizar otro pedido y confirma que queda en **requiere revisión**, sin cobro silencioso.
6. Cambia a otro negocio/usuario y verifica que no se muestran los pedidos del primero.
7. Repite en Safari iOS instalado, Android y computadora, con y sin modo avión. Registra los casos en que el navegador elimina la base local o expira la sesión.
8. Comprueba cierre de caja contra movimientos reales; los eventos locales sin confirmar nunca deben contarse como ventas.

**Objetivo para liberar masivamente**: cero duplicados, cero pedidos afirmados como cobrados antes de sincronizar, y recuperación correcta de borradores en los tres tipos de dispositivo.
