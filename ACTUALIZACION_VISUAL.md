# KiosTap + FlowPass · Experiencia Visual V1

Actualización de diseño para el proyecto **comercial RC**, no una demo reemplazando al servidor.

## Cambios

- 14 interfaces reales reciben la nueva capa de estilos y animaciones (`servidor/web/visual_experience_v1.css` y `.js`).
- KiosTap negocios: fondo perlado con luz ambiental sutil, tarjetas de profundidad ligera, botones con respuesta táctil, estados, formularios y navegación refinados.
- QR clientes: portada más inmersiva, tarjetas de productos, carrito accesible en móvil, animaciones táctiles y seguimiento visual de las cuatro etapas del pedido (incluye cancelación).
- FlowPass: tratamiento visual distinto para turnos (tema oscuro turquesa), reservas (claro) y panel de personal (oscuro).
- Respeta `prefers-reduced-motion`, foco visible, navegación por teclado en productos del QR y estilo de impresión.
- Las rutas `/visual_experience_v1.css` y `/visual_experience_v1.js` se sirven desde el mismo origen.

## Compatibilidad y protección

La versión nueva **no modifica** la base de datos, los precios, las licencias, la API de pedidos, la lógica de cobros ni FlowPass. `servidor/server.py` solo añade dos rutas para recursos estáticos. `pedido.html` cambia la presentación del seguimiento y permite abrir productos con Enter/Espacio; conserva su mecanismo idempotente de envío y seguimiento.

## Cómo actualizar el repositorio privado existente

1. Detén cualquier despliegue o piloto en curso y conserva una copia de tu versión actual.
2. Descomprime `KiosTap_FlowPass_Visual_V1_Proyecto_Actualizado.zip`.
3. En Finder abre la carpeta del repositorio local **KiosTap-FlowPass** mediante GitHub Desktop → **Repository → Show in Finder**.
4. Copia **el contenido** de `KiosTap_FlowPass_RC_Servidor` extraído sobre la raíz del repositorio existente, aceptando reemplazar los archivos que cambiaron. No copies la carpeta como subcarpeta adicional.
5. Revisa en GitHub Desktop los cambios antes de hacer commit. No incluyas bases de datos, archivos `.env` con claves ni datos privados.
6. Haz Commit (por ejemplo `Mejora visual y animaciones KiosTap FlowPass`) y después Push origin.
7. Si Render está conectado, revisa configuración, vistas y logs en el entorno privado antes de activar la app para negocios.

## Validación local

Desde `servidor`, con dependencias ya instaladas:

```
python -m pytest -q tests/test_visual_experience_v1.py tests/test_release_integrated_inventory.py tests/test_release_deploy_gates.py tests/test_v044_cookie_csrf.py
```

La vista previa HTML independiente se abre haciendo doble clic y usa datos ficticios; no reemplaza el servidor.

### Verificaciones físicas pendientes

- Safari iPhone y Mac: login, pedidos, checkout, cocina, caja y navegación horizontal/vertical.
- FlowPass en iPhone: reservar, volver atrás, recibir turno, verificar estado.
- Contraste y fuentes grandes (zoom 200%), teclado, VoiceOver, modo reducir movimiento.
- Comprobar animaciones de baja carga en teléfonos modestos y conexión inestable.

No se ha completado una prueba visual automatizada con navegador: la política de ejecución del navegador bloqueó su apertura en este entorno. Se verificaron scripts y pruebas HTTP. Este parche no convierte la candidata comercial en un sistema autorizado para producción.
