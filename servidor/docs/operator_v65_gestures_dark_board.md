# KiosTap V65 — Navegación por gestos, tema oscuro y pantalla pública

Alcance: experiencia Simple del operador y la pantalla pública de espera `/espera/{slug}`. **Sin migraciones de datos ni cambios en lógica de pedidos, cobros, permisos o sincronización offline.**

## Navegación y gesto

- Escritorio desde 1024 px: sidebar fija; el botón de hamburguesa ya no aparece en Simple. Cuando se visita Pedidos, Caja, Cocina, Finanzas, etc., aparece una flecha **Volver** en el encabezado.
- `operatorBack()` usa una pila local de las últimas páginas, validada contra `allowedPages()` al regresar. Si ya no existe una ruta válida, vuelve a Inicio. Al cambiar negocio se vacía el historial.
- Móvil y tablets pequeños: deslizar **a la derecha** empezando a 32–96 px del borde izquierdo abre la barra lateral; deslizar **a la izquierda dentro de la barra** la cierra.
- Para no interferir con el gesto nativo de Safari, se evita el borde extremo (menos de 32 px). El gesto requiere desplazamiento horizontal de al menos 85 px, claramente superior al vertical y completado antes de 850 ms.
- El gesto se suspende en formularios, diálogos, cuando el carrito está abierto y en escritorio. No se llama a `preventDefault()`, por lo que no roba el scroll vertical.
- El botón **Más → Menú lateral** es alternativa accesible para personas que no utilizan gestos. Se conserva el cierre con Escape y al tocar el fondo oscuro.

## Sistema visual unificado

- Nueva hoja `kiostap_operator_v65.css` después de V62–V64.
- Los botones primarios llevan fondo sólido y texto blanco; secundarios fondo sólido y texto legible; seleccionados y deshabilitados tienen estados diferenciados.
- Corregidos específicamente los selectores **Comer aquí / Para llevar**, periodos de Finanzas (7/30/90 días), ajustes de tema y acciones de Catálogo.
- Modo oscuro con tokens semánticos (fondo, superficie, elevación, texto, secundarios, borde, botones) y compatibilidad con el acento de cada negocio. Se reforzó el contraste en KPIs/Finanzas, filas, listas, componentes secundarios, navegación, formularios y menús.
- CSS limitado a Simple, sin añadir capas oscuras al panel Classic.

## Pantalla pública

- `espera.html` ahora usa un diseño de KiosTap: encabezado, nombre del negocio, hora, dos secciones «Listos para recoger» y «En preparación», SVG locales y botón de sonido del mismo set.
- `kiostap_public_board_v65.js` sigue consultando el endpoint público existente cada 4 segundos, con textos insertados mediante `textContent` para evitar HTML no confiable.
- Cuando falla la consulta mantiene los últimos datos visibles y muestra un indicador de conexión. Se detecta el entorno de pruebas para mostrar aviso solo cuando procede.
- Nueva hoja autónoma con modo oscuro vinculado al sistema operativo, diseño responsivo y respeto por movimiento reducido.

## Validación

Suite aislada en Render con `test_navigation_visual_v65.py` y regresiones de QR, caja, restaurante, V62–V64 y offline. Las pruebas de servidor **no sustituyen** revisar el aspecto real en Safari iPhone/Android/Mac; las capturas del usuario podrán identificar cualquier capa residual.

## Rollback

Se mantiene la posibilidad de desplegar el commit anterior V64 desde Render si la nueva navegación falla en un dispositivo real. No borrar datos del navegador ni IndexedDB para probar una actualización.
