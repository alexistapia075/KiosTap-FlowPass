> Registro histórico de fase 1. El estado vigente está en `../ESTADO_ACTUAL.md`; mesas/cuentas y pruebas de navegador avanzaron en fase 2.

# KiosTap + FlowPass — auditoría inicial y correcciones

Fecha: 28 de octubre de 2026. Base: ZIP Visual V4.1 adjunto.
Estado: fase 1 de estabilización, NO versión final comercial ni despliegue validado.
Este informe prevalece sobre afirmaciones de finalización en documentos históricos incluidos.

## Alcance y evidencia

Inventario del ZIP: 132 archivos, backend Python/FastAPI/SQLite, interfaz HTML/JavaScript, 42 módulos de pruebas y Blueprint Render. Se revisaron estructura, rutas, controles de acceso, modelos, flujo de reservas, extras del menú, persistencia local, empaquetado y configuración de despliegue. No se afirma revisión manual exhaustiva de cada línea ni cobertura completa de cada función.

La ejecución inicial aprobó 41/42 módulos. La prueba restante dependía de /mnt/data, una ruta ausente en este entorno. Se corrigió su portabilidad conservando las pruebas negativas de almacenamiento efímero y la simulación explícita de volumen montado.

Tras las correcciones: 44/44 módulos aprobados mediante `cd servidor && python scripts/run_release_checks.py`. Log: `informes/pruebas_fase_1.txt`. El recuento corresponde a módulos, no a casos individuales. Los casos nuevos cubren extras maliciosos/duplicados, origen del login/registro, reintentos concurrentes de reservas, secreto incorrecto, cambio de contenido, otro negocio y recuperación de una reserva cancelada, además de exclusión de archivos privados del ZIP.

26 bloques JavaScript (archivos y scripts inline) superaron `node --check`. Esto comprueba sintaxis, no aspecto visual ni funcionamiento en Safari.

La instalación del navegador automatizado falló al descargar Chromium. No se completó la prueba visual ni el escenario de pérdida de respuesta con recarga en navegador. El comportamiento equivalente del servidor sí se probó por API; la nueva interfaz requiere validación visual. No se realizaron pruebas en dispositivos reales, pentest completo, análisis de vulnerabilidades de dependencias ni prueba de capacidad de producción. Las pruebas de concurrencia existentes y nuevas son funcionales, no una estimación de clientes soportados.

## Correcciones integradas

1. **Extras del menú: inyección de HTML persistente.** La actualización aceptaba identificadores arbitrarios y las interfaces los insertaban en atributos HTML. Ahora el servidor admite únicamente identificadores alfanuméricos, guion y guion bajo, de hasta 80 caracteres; rechaza duplicados. Las superficies afectadas escapan también los valores existentes. No se borraron productos ni se reescribió el historial.
2. **Origen del acceso.** Login y registro rechazan un encabezado Origin de otro sitio. Se mantienen los clientes API sin Origin y la protección CSRF existente de acciones autenticadas.
3. **Reservas públicas recuperables.** Nuevo secreto de reintento independiente del identificador de solicitud; se guardan sus hashes y la huella del contenido. Repetir el mismo envío recupera la misma reserva y comprobante. Cuatro solicitudes simultáneas crean una sola reserva. Un secreto distinto, ausencia del secreto o contenido cambiado no revela el comprobante. Los clientes antiguos conservan su comportamiento de conflicto y las reservas históricas se preservan.
4. **Interfaz de reservas.** Guarda el envío pendiente antes de enviarlo, conserva su clave al reintentar y muestra recuperación tras recargar. Impide iniciar otro envío mientras la respuesta sea incierta. Los errores de validación y los conflictos inequívocos de horario permiten volver al formulario. Si el almacenamiento está bloqueado, avisa antes de enviar.
5. **Paquete reproducible.** `servidor/scripts/build_release.py` excluye datos, claves, respaldos, entornos, cachés y ZIP anidados; genera hashes SHA-256 y ejecuta el verificador. Se permite `.env.example`, que el verificador anterior rechazaba por error. Nunca copiar `servidor/data` desde un ZIP de código a producción.

El ZIP recibido contenía `servidor/data/mesa_lista.sqlite3` y `tracking_secret.bin`. No se consultaron sus registros de clientes ni se incluyen en la entrega. El original adjunto permanece como antecedente de versión. Si esa clave llegó a utilizarse en producción o se compartió fuera del equipo, debe planearse su rotación considerando los comprobantes activos; no se rotó ninguna clave de un servidor real.

## Bloqueadores del lanzamiento

| Prioridad | Área | Evidencia / limitación | Criterio de cierre |
|---|---|---|---|
| P0 | Validación de interfaz | Falta navegador automatizado y pruebas en Safari/iPhone | Probar login, roles, cambios de negocio, QR, cobro, cocina, agenda y recuperación de red en navegador y dispositivos |
| P0 | Render y recuperación | Configuración presente, sin despliegue ni respaldo remoto real probado | HTTPS, cookies, CSRF, WebSocket, disco persistente, reinicio, MFA y restauración S3 comprobados |
| P0 | Completitud KiosTap | Pedido `here/takeout`; mesa se usa como referencia libre. No se encontró modelo dedicado de mesa ni flujo de división de cuentas/modificaciones de pedido | Implementar contratos de datos y operaciones atómicas, UI y pruebas de caja/inventario sin duplicados |
| P0 | Offline | Borrador local KiosTap; service worker solo precarga manifest. No existe operación integral offline | Definir operaciones permitidas, persistencia por cuenta/negocio y resolución de conflictos; nunca simular un cobro confirmado |
| P0 | Instalables | No hay proyectos Xcode/Capacitor/Electron/Android en el adjunto | Preparar proyectos sobre la misma aplicación, compilar y probar con herramientas y firma por plataforma |
| P1 | Seguridad integral | CSP mínima; abundante HTML inline, límites de abuso en memoria, permisos aún sin matriz exhaustiva de regresión | Revisar todos los límites de autorización, entradas/salidas, sesiones y consumo de recursos |
| P1 | Planes | Precios presentes; cupos KiosTap marcados provisionales en el código | Cerrar contrato de cupos y comprobar activación, vencimiento, baja de plan y recuperación de empleados sin pérdida de datos |
| P1 | Recordatorios | Backend declara `automatic_delivery_enabled=False` y WhatsApp manual | Mostrar alcance comercial real; integrar y probar proveedor si se promete envío automático |
| P1 | UI Prismatic Crystals | Varias capas CSS/JS y páginas históricas; pruebas visuales actuales mayormente estáticas | Verificar contraste, foco, movimiento reducido, formularios, sonidos y rendimiento con datos reales |
| P1 | Rendimiento | SQLite y un worker; sin benchmark de capacidad comercial | Medir concurrencia, latencias, bloqueos, memoria y recuperación con volumen representativo |

## Plan comercial encontrado

| Plan | MXN/mes | Personal FlowPass |
|---|---:|---|
| FlowPass Solo | 250 | Dueño + 1 empleado |
| FlowPass Negocio | 350 | Dueño + 3 empleados; adicionales 50/mes |
| KiosTap Esencial | 299 | Sin FlowPass; cupo KiosTap provisional 2 empleados |
| KiosTap Pro | 499 | Sin FlowPass; cupo KiosTap provisional 6 empleados |
| Combo Pro + Negocio | 699 | FlowPass Negocio y KiosTap Pro |

No se cambiaron precios ni se inventó una decisión sobre los cupos provisionales de KiosTap. No hay procesador de suscripciones: los códigos se emiten después de verificar el pago por fuera del sistema.

## Fases restantes, con salida definida

1. **Estabilización inicial (esta entrega):** diagnóstico y primera corrección de bloqueadores con regresiones reproducibles. La auditoría integral continúa pendiente.
2. **Cierre operativo:** mesas, pedidos/modificaciones/división, caja e inventario; agenda, personal/comisiones y planes. Cada flujo termina solo cuando se prueba de extremo a extremo y entre dos negocios.
3. **Experiencia y desconexión:** interfaz única, accesibilidad, sonidos, QR y recuperación segura, con validación visual y fallos de red reales.
4. **Candidato comercial:** revisión final de seguridad/carga, staging Render, respaldo y restauración, proyectos instalables y pruebas en plataformas. Generar un solo paquete final al aprobar los criterios, sin incorporar nuevas funciones ajenas al alcance.

## Render: revisión local, sin cambios remotos

Se leyó la especificación oficial https://render.com/docs/blueprint-spec.md. `generateValue: true` genera 256 bits en base64, compatible con la validación MFA existente; no se modificó este campo. Una sospecha inicial de incompatibilidad quedó descartada. No se aplicaron cambios a Render ni a GitHub.

Antes del despliegue deben configurarse dominio HTTPS, proxy confiable, respaldo S3, identidad/contacto de privacidad y MFA. La revisión legal marcada en el entorno debe corresponder a una revisión real. No se estableció ese indicador por cuenta del usuario.

## Actualización y reproducción

Conservar respaldos existentes. Copiar el contenido de `KiosTap-FlowPass/` a la raíz del repositorio privado, manteniendo los secretos fuera del repositorio. Esta entrega contiene código de fase 1, no autorización de lanzamiento comercial. Las nuevas columnas de reservas se añaden sin eliminar datos al iniciar.

```
cd servidor
python -m pip install -r requirements-test.txt
python scripts/run_release_checks.py
python scripts/build_release.py ../../KiosTap_FlowPass_Comercial_Trabajo.zip
```

El flujo de pruebas separa procesos porque varios módulos históricos comparten estado global. No usar el resultado de `pytest` sin argumentos como prueba integral: el `pytest.ini` heredado descubre solo una parte de la suite. El empaquetador debe ser la única vía de entrega para evitar reincorporar bases de datos y secretos.
