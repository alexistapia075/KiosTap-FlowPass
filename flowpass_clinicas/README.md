# FlowPass Clínicas 1.0 — aplicación administrativa independiente

**Estado:** entrega funcional independiente para validación comercial con datos de prueba. No es expediente clínico ni está autorizada para guardar datos médicos; no se han realizado validación externa, pentest ni pruebas de recuperación en infraestructura de producción.

El código se encuentra totalmente separado del servidor principal en la carpeta flowpass_clinicas. Tiene su propia base SQLite, sesiones, cuentas, interfaz y puntos de acceso. No utiliza ni modifica KiosTap, FlowPass, Render ni el prototipo FlowPass Health.

## Alcance de esta primera entrega

- Recepción: agenda, consulta de turnos, check-in, ausencia y cancelación.
- Recordatorios: botón para copiar un texto de confirmación de cita y enviarlo manualmente; no hay mensajes automáticos ni almacenamiento de teléfonos.
- Profesionales: citas propias y marcar servicio como completado.
- Administrador: crear cuentas de personal, definir servicios, duración y precio en MXN, visualizar informes.
- Caja: cobro registrado manualmente por cita completada (efectivo, tarjeta o transferencia) y rechazo de cobros duplicados; no cobra en línea ni emite CFDI.
- Agenda: control atómico de traslapes para un mismo profesional. Los espacios son locales y utilizan fecha y hora civil sin conversión entre zonas horarias.
- Auditoría administrativa: acciones registradas en base de datos.
- Aislamiento: una instalación y base de datos por consultorio/empresa; no es todavía una plataforma multitenant de producción.

## Generar el instalador ZIP independiente

Desde la raíz del repositorio, ejecutar:

       python3 flowpass_clinicas/build_package.py

Se creará el archivo dist/FlowPass-Clinicas-v1-independiente.zip y un checksum SHA256.
El ZIP contiene solo FlowPass Clínicas, sin KiosTap, FlowPass, datos médicos ni bases locales. Para ejecutarlo se necesita Python instalado; **no es todavía un .app nativo firmado de macOS ni un APK**.

El ZIP se construye localmente porque la cuota de almacenamiento de artefactos de GitHub Actions está agotada. La compilación y validación del ZIP se siguen probando automáticamente, pero GitHub Actions no permite subirlo como artefacto por ahora.

## Instalación en macOS

Requisitos: Python 3.12 o superior, Terminal y entorno de desarrollo local aislado.

1. Desde la carpeta del repositorio, ejecutar:

       python3 -m venv .venv-clinicas
       source .venv-clinicas/bin/activate
       python -m pip install -r flowpass_clinicas/requirements.txt

2. Elegir la carpeta donde se almacenará la **base exclusivamente administrativa** de esta instalación:

       export FLOWPASS_CLINICAS_DB="$HOME/FlowPassClinicas-Desarrollo/clinicas.sqlite3"

3. Crear un administrador inicial sin contraseña predeterminada, con contraseña introducida en Terminal:

       python -m flowpass_clinicas.app init-admin --username admin --name "Administración"

4. Iniciar desde la raíz del repositorio (NO desde servidor):

       uvicorn flowpass_clinicas.app:app --host 127.0.0.1 --port 8790

5. Abrir:

       http://127.0.0.1:8790/

6. Desde Administración crear un profesional, una cuenta de recepción y un servicio con precio y duración. Registrar una cita en Agenda, marcar su llegada, finalizarla y cobrarla.

Esta primera versión debe instalarse con cuentas y alias de prueba. No introduzcas nombres de pacientes, motivos de consulta, diagnósticos, resultados, signos vitales, notas médicas o recetas.

## Roles y límites

| Función | Administración | Recepción | Profesional |
| --- | --- | --- | --- |
| Consultar agenda del consultorio | Sí | Sí | Solo las propias |
| Crear citas | Sí | Sí | No |
| Recepción y cambio de estado | Sí | Sí | Solo completar las propias |
| Crear servicios y cuentas | Sí | No | No |
| Cobrar y ver ingresos | Sí | Sí | No |
| Ver historial clínico | No existe | No existe | No existe |

La API comprueba la sesión, el rol y la autorización. CSRF se verifica en acciones autenticadas. Las sesiones tienen cookie HttpOnly SameSite Strict, se almacenan solo mediante hash de token y caducan. Las contraseñas se derivan con PBKDF2-SHA256 y sal independiente. Se crean sin valores predeterminados. La auditoría y los cobros son append-only dentro de SQLite (esto no sustituye control de acceso a discos ni copias). La agenda previene traslapes con una transacción SQLite.

## Antes de un despliegue externo o comercial

- **No levantar este servidor en una IP pública sin HTTPS**. Configurar proxy TLS y la variable FLOWPASS_CLINICAS_HTTPS=1 para cookies Secure, además de rate limiting de borde y restricciones de acceso.
- Establecer una política de privacidad y contratos adecuados al tipo de información administrativa utilizada. Los datos de citas médicas pueden revelar información sensible aunque no se almacene una historia clínica.
- Aislar cada organización, administrar secretos, restringir permisos del archivo SQLite, definir backups cifrados y restauración verificada.
- Añadir verificación de correo o identidad, MFA, recuperación y revocación de credenciales, gestión de personal inactivo y sistema de soporte si se amplía a clientes comerciales.
- Validar accesibilidad, rendimiento y experiencia de usuario con personas reales y hacer revisión de seguridad externa.
- El cambio estético integral se realizará más adelante, sin mezclarlo con esta entrega funcional.

### Comprobación automática

       python -m unittest discover -s flowpass_clinicas/tests -p 'test_*.py' -v

Pruebas: sesiones, CSRF, permisos, citas traslapadas y adyacentes, recepción, cobro único, reportes, cuentas iniciales y exclusión explícita de funciones médicas.

**No es una autorización sanitaria ni una certificación de software médico.** El nombre «Clínicas» refleja el segmento comercial administrativo, no la existencia de un expediente médico. No contiene diagnósticos, receta ni registro clínico.
