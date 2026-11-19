# KiosTap V62 · Guía de interfaz inspirada en Apple

**Estado:** rama de desarrollo, sin fusionar ni desplegar. Afecta únicamente a
la interfaz del operador Simple. No sustituye el sistema clásico ni modifica
FlowPass, los pedidos QR o el servidor de caja.

## Orden de la pantalla Inicio

1. Acciones rápidas: Nuevo pedido (principal), Cobrar y Cocina (secundarias).
2. Estado operativo: Por cobrar, En cocina y Listos, con cifras grandes.
3. Pedidos activos: mesa o referencia, estado y total únicamente para roles
   autorizados. Cocina no ve importes en el resumen.
4. Indicador pequeño de modo offline. Solo informa «Funciona sin internet»
   tras validar el almacenamiento local; cuando hay desconexión permite
   abrir la pantalla de pedidos locales si está preparada.
5. Herramientas secundarias y FlowPass: sin banners grandes ni duplicación
   de gráficas de Finanzas.

## Navegación

- Móvil: dock inferior de hasta cinco destinos, cuatro funciones operativas
  y Más, que abre una hoja modal con opciones autorizadas.
- Escritorio: barra lateral opaca, funciones ordenadas por prioridad.
- Permisos por rol: dueño accede a Finanzas; mesero usa Pedidos; cocina ve
  Cocina; cajero usa Caja. El servidor conserva todas las autorizaciones.
- Más permite cambiar de negocio, configurar apariencia y cerrar sesión.

## Paleta clara

| Elemento | HEX |
| --- | --- |
| Fondo | #F2F2F7 |
| Tarjeta | #FFFFFF |
| Texto | #1C1C1E |
| Detalle | #68686E |
| Borde | #E2E2E8 |
| Acento por defecto | #205D48 |
| Por cobrar | #B94C12 |
| En cocina | #1467C8 |
| Listo | #187943 |

El color primario se adapta al negocio y se oscurece automáticamente cuando
hace falta para preservar el contraste del texto blanco.

## Componentes

- Tipografía del sistema de Apple, con equivalentes de sistema en Android y Windows.
- Botones de al menos 44 píxeles, áreas seguras para iPhone y cifras tabulares.
- Tarjetas de contenido sólidas; cristal únicamente en el dock de navegación.
- Íconos lineales coherentes y etiquetas claras.
- Transiciones breves con soporte para reducción de movimiento.
- Modo claro inicial; modo oscuro opcional.
- Calidad de efectos visuales baja por defecto, configurable desde Ajustes
  y almacenada separadamente de Classic/FlowPass.
- Sonido: un control compacto en el encabezado.

## Requisitos antes de liberar

Ejecutar las pruebas de UI de la V62, verificar el flujo real de pedidos y
cobros, y revisar manualmente la navegación en Safari iPhone, Android y Mac.
Probar colores claros de negocio, tema oscuro, varios roles, modo avión,
redimensionamiento y respuesta al primer toque. Esta versión no implementa
sincronización multi-dispositivo sin internet; requiere el futuro hub local.
