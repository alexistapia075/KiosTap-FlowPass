# KiosTap V61 — pedidos compartidos por mesa (piloto, sin despliegue)

## Estado real
La V61 está guardada en la rama de desarrollo `feature/shared-table-cart-v61`.
**No está fusionada ni activada en Render**. La bandera `KIOSTAP_SHARED_TABLES`
permanece apagada por defecto: `0`.

## Cómo funcionará en un piloto controlado con internet
1. El dueño entra en **KiosTap → Mesas y cuentas**, elige una mesa y usa
   **Código para pedir juntos**. Genera un código alfanumérico de 12 caracteres.
2. Deja ese código **físicamente junto al QR de la mesa** (no lo publica en el enlace).
   Si vuelve a generar otro, se revocan al instante las sesiones anteriores,
   se vacía el carrito anterior (sin afectar pedidos confirmados) y se inicia
   una nueva sesión. Se bloquea la rotación si hay un envío incierto.
3. El cliente escanea el QR habitual y pulsa **Pedir juntos**. Introduce el
   código físico para desbloquear su carrito grupal. El acceso al carrito se
   conserva en una cookie HttpOnly, SameSite=Strict, delimitada a esa mesa,
   con duración máxima de 4 horas.
4. Los clientes agregan productos con nombres opcionales, cantidades, extras y
   notas. El sistema verifica la última revisión antes de cada modificación.
   El backend envía notificaciones WebSocket a los participantes conectados,
   con una consulta periódica (~2,2 s) como respaldo si una conexión se corta
   o los participantes caen en procesos diferentes del servidor.
5. Uno confirma todo el carrito. Se congela el contenido, se valida el precio
   contra el catálogo del servidor y se envía con una clave idempotente única.
   En caso de pérdida de confirmación, varios teléfonos pueden reintentar
   **el mismo** pedido sin generarlo de nuevo.
6. Tras confirmar, el pedido entra en el flujo actual de caja/cocina según la
   configuración de pago antes o después del negocio. Cuando ya está
   confirmado, se puede abrir otra ronda.

## Seguridad aplicada
- El QR **por sí solo ya no da acceso** al carrito. La lectura, escritura y
  confirmación exigen una cookie firmada para esa mesa.
- Solo el propietario puede generar o rotar el código, usando la autenticación
  y protección CSRF ya existentes del backend KiosTap.
- El código se almacena como HMAC en SQLite, no en texto claro. Solo se muestra
  al propietario al generar el nuevo código.
- La cookie se asocia al código vigente y caduca en 4 horas; al regenerar
  un código, las cookies anteriores dejan de funcionar. Los WebSockets
  conectados reciben una señal de acceso revocado y se cierran.
- Un cambio de código inicia un carrito vacío: los siguientes clientes no ven
  los nombres ni productos del grupo anterior. Las órdenes guardadas en caja
  y cocina permanecen intactas.
- Los mensajes compartidos se escapan antes de insertarse en HTML. Los precios,
  IDs de producto, extras, totales, cuotas y estado de mesa se validan otra vez
  en el servidor.
- Las lecturas del carrito no abren transacciones de escritura salvo que
  necesiten crear una sesión nueva. Respuestas privadas: `no-store, private`.
- Las operaciones públicas tienen limitador de solicitudes por IP/ruta.

## Límites que impiden liberación masiva
- No hay aún **servidor local multi-dispositivo**, por lo que el carrito
  compartido necesita internet. La cola offline actual se mantiene separada.
- El código físico puede ser copiado/fotografiado: debe regenerarse en cada
  cambio de turno o ante cualquier sospecha. La regeneración descarta productos
  todavía no enviados: el propietario debe confirmar que la mesa está libre. Un visitante con código válido
  puede ver y editar todo el carrito; más adelante se requieren permisos por
  participante o una sesión de mesa supervisada.
- La división de cuentas por participante y un historial de participantes
  se añadirán después de comprobar que caja no registra dos cobros.
- Una caída durante `submitting` debe recuperarse con el mismo identificador.
  Falta una prueba de estrés con corte de conexión y reinicio de proceso.
- Hay que comprobar los efectos del modo de pago flexible, devoluciones,
  agotados, cambios de mesa y restablecimiento de una sesión caducada.
- El sistema depende de la persistencia real de SQLite y sus backups en
  `MESA_DATA_DIR`. No habilitar en un servidor efímero.

## Pruebas
```bash
cd servidor
python -m pytest tests/test_shared_table_v61.py tests/test_restaurant_operations.py tests/test_customer_qr_v20.py -q
```

Una tarea CI específica está en `.github/workflows/shared-table-v61.yml`.
Los jobs actuales de GitHub Actions están terminando sin ejecutar pasos:
**eso no significa que hayan pasado las pruebas**. Se requiere ejecución
real en un entorno con dependencias disponibles y en dos teléfonos físicos.

## Siguiente fase: KiosTap Local Hub
Un proceso local con almacenamiento durable y host fijo en la LAN:
- Descubrimiento y entrega de la app local antes de cualquier corte,
  idealmente mediante HTTPS local con certificados válidos.
- Carritos con revisiones + eventos WebSocket por mesa, unidos al estado
  confirmado del hub.
- Cola de sincronización firmada con el backend y deduplicación por clave
  de operación. Nunca contar ventas locales no reconciliadas como cobradas.
- Recuperación ante caída de hub/router y autorización por dispositivo.
- Requiere conectar router, dispositivo host y, para apagones, respaldo eléctrico.

**No asumir que una PWA por sí sola puede intercambiar pedidos entre teléfonos
cuando falla internet y no hay servidor local.**
