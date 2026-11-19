# KiosTap V64 — Un solo lenguaje de iconos

Alcance: KiosTap operativa y su interfaz Simple en navegador/PWA. Se normalizan
**iconos de navegación y controles**, sin cambiar su comportamiento de clic.

## Biblioteca
`servidor/web/kiostap_icons_v64.js` incorpora 58 iconos vectoriales tipo Lucide,
con `viewBox 0 0 24 24`, trazo 1.85, extremos y uniones redondeadas.
Todos los iconos están embebidos como SVG. No se cargan fuentes ni CDN.

- Inicio → home
- Nuevo pedido → plus
- Cocina → chef-hat
- Caja y cobro → credit-card
- Más → more-horizontal
- Ajustes → settings
- Sonido activado → volume-2
- Sonido desactivado → volume-x
- Catálogo → book-text / utensils
- Carrito → shopping-cart
- Finanzas → chart-column
- Equipo → users
- Licencias y accesos → shield / lock-keyhole
- FlowPass → calendar-days
- Fotos/reconocimiento → camera
- Modo claro y oscuro → sun / moon

## Reglas
- Icono por defecto 22x22, 20-22 en controles compactos.
- Superficie y borde idénticos en el engrane y la bocina, controles 44x44.
- Color `currentColor`; no emojis ni colores impuestos en cada icono.
- Estados de audio con `aria-pressed`, `aria-label` y título accesibles.
- SVG decorativos llevan `aria-hidden=true`, sin duplicar lo que lee VoiceOver.
- Estados de carga y operaciones de pedidos no se alteran.
- CSS nueva `kiostap_icons_v64.css` después del diseño V63.
- El sonido conserva su AudioContext y sus manejadores anteriores.

## Validación
Pruebas: `tests/test_ui_icons_v64.py` y batería de V62/V63, QR,
restaurante y recuperación sin internet. Las pruebas de Render deben pasar
antes de desplegar en la instancia comercial. Revisar en Safari iPhone,
especialmente bocina, engrane, modo oscuro y carrito.
