# KiosTap V63 — consistencia visual y reparación móvil (19 nov 2026)

## Incidencias reproducibles identificadas en capturas de iPhone

- Barra superior translucida adherida que cubre los títulos de pantallas al desplazarse (Inicio, Pedidos, Finanzas, Catálogo, Equipo, Configuración).
- Botón flotante del carrito de Pedidos cruza el dock inferior de cinco secciones.
- Períodos 30/90 días de Finanzas y botones de tema oscuro o efectos altos con texto ilegible por reglas anteriores de color/transparencia.
- Texto de empleado, correo y tipo de acceso sin salto de línea correcto.
- FlowPass en Inicio con texto muy tenue/ilegible sobre tarjeta blanca.
- Mesas y cuentas renderizado por una página independiente, con fondo, botones y tamaño tipográfico distintos.
- Estilos no unificados en Catálogo, Finanzas, Equipo y Configuración; inconsistencia entre tema claro y oscuro.

## Solución de V63

1. Nueva capa CSS `kiostap_apple_operator_v63.css` **después** de la V62, limitada al operador con clase `body.kt-simple-v32`. No se aplica al menú QR, ni cambia el sitio clásico.
2. Encabezado móvil compacto **en flujo normal, no sticky**; ya no se superpone con los títulos o listas al hacer scroll.
3. Dock inferior sólido, 5 destinos del mismo ancho, áreas táctiles de más de 44px; carrito en móvil alineado por encima del dock y con espacio para evitar tapar productos.
4. Tipografía, contraste y fondos sólidos coherentes en todas las secciones principales (incluidas tarjetas de productos y cuentas de equipo).
5. Textos de modo claro/oscuro y 7/30/90 días con color de primer plano explícito, incl. -webkit-text-fill-color para Safari.
6. Mesas y cuentas integra `kiostap_apple_tables_v63.css` y una breve explicación desplegable de modalidades QR sin cambiar sus identificadores ni la lógica.
7. Encabezados de Catálogo y Equipo más cortos y consistentes; `Interfaz V63` en Ajustes.

## Validación y publicación

- Verificación estática de sintaxis JavaScript, llaves CSS, rutas CSS, orden de estilos y controles sensibles.
- Prueba aislada `tests/test_apple_operator_v63.py`: comprueba assets, endpoints, recuperación de la pantalla clásica y la página Mesas.
- Se reutiliza la batería de V62, QR, restaurante, finanzas y offline.
- **Sin cambios a base de datos, licencias, pagos, pedidos públicos, cola offline ni flujo de cocina.**
- Validar usando un entorno Render *sin datos de clientes* antes de desplegar en KiosTap oficial. El estilo en Safari real requiere verificación posterior (las pruebas no sustituyen un teléfono).
- Reversión: despliegue anterior de Render a V62 si se detecta incidencia de uso.
