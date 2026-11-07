# KiosTap — Fase 1: sistema visual Prismatic Crystals

**Alcance:** rediseño de la base visual del producto existente, sin modificación de lógica, endpoints, base de datos ni roles. No forma parte de FlowPass ni FlowPass Clínicas.

## Fundamentos

- **Material:** cristal translúcido óptico con fondo visible, borde luminoso tenue, sombra ambiental suave y `backdrop-filter` moderado. No se reemplaza por tarjetas blancas opacas con sombra.
- **Color:** perla cálida, verde esmeralda profundo, acentos menta y reflejos cromáticos azules/lilas muy tenues.
- **Tipografía:** conserva la fuente instalada de interfaz. Mejora jerarquía y espaciado de titulares sin cargar fuentes externas.
- **Legibilidad:** texto de alto contraste en superficies semitranslúcidas, campo de formulario suficientemente opaco, foco visible en teclados, estados disabled distinguibles, estados offline/partial reconocibles.
- **Rendimiento:** solo CSS, sin nuevos listeners, efectos WebGL, texturas o animaciones permanentes; opción de calidad de cristal ligera ya existente y `prefers-reduced-motion` respetado.

## Componentes cubiertos

1. Pantalla de acceso: fondo ambiental, dos columnas, panel traslúcido, formularios.
2. Panel principal y selección de módulos: hero, tarjetas, indicadores y franja de plan.
3. Navegación: barra lateral, estado activo y barra superior traslúcida.
4. Elementos comunes: botones, campos, encabezados, tablas, tarjetas, cuadros de diálogo y estado de conexión.
5. Adaptación de 390 px a escritorio, con fallback cuando el navegador no soporta desenfoque.

## Exclusiones deliberadas

- No reorganizar `Tomar pedidos`, carrito ni cálculos de precios: fase 2 y 3.
- No cambiar operaciones de caja, cocina, inventario, QR, activaciones de licencia, roles o autenticación.
- No cambiar estética de FlowPass ni del producto independiente FlowPass Clínicas.
- No activar el rediseño en producción hasta completar CI y revisión de interfaz.

## Archivos modificados

- `servidor/web/kiostap_prismatic_phase1.css`: nuevo sistema de estilo encapsulado.
- `servidor/web/premium_online.html`: vincula la capa al final de la carga de estilos.
- `servidor/server.py`: sirve la hoja desde la misma app y origen para evitar CORS.
- `servidor/tests/kiostap_phase1_visual_browser.cjs`: pruebas Chromium/WebKit para login, módulos, menú, dashboard, foco visual y desbordamiento.
- `.github/workflows/quick-order-browser.yml`: ejecuta las pruebas visuales y mantiene la regresión de toma de pedidos.

## Pruebas y validación

CI: Chromium y WebKit, login ficticio, selección de módulos, sidebar, dashboard y flujo de pedidos preexistente, sintaxis JavaScript y ausencia de desbordamiento horizontal. Las pruebas de funciones existentes se mantienen obligatorias.

**Criterio para desplegar:** CI en verde + evaluación visual en móvil/escritorio y decisión explícita de publicación. Render en funcionamiento no se despliega automáticamente desde esta rama.

## Fase 2

Rediseño específico de Vista general, Tomar pedidos, Caja, Cocina, Catálogo y Gestión de empleados usando los materiales definidos aquí. La optimización de menos toques se abordará en Fase 3.
