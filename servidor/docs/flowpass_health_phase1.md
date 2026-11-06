# FlowPass Health — Arquitectura de fase 1 (2026-11)

> Estado: investigación + núcleo técnico aislado. NO aprobado para uso clínico.
> No introducir pacientes reales ni importar expedientes hasta completar seguridad, requisitos normativos y validación profesional.

## Objetivo
Extender FlowPass con un circuito de atención ambulatoria:
registro verificado → cita/turno → preconsulta de enfermería → revisión médica →
nota clínica → receta únicamente autorizada por el médico → seguimiento.

Ya existe infraestructura útil:
- flowpass_module.py: turnos multinegocio, admite business_type='clinic'.
- flowpass_appointments.py: profesionales, citas y check-in vinculado al turno.
- commercial_plans.py: licencias y plazas de FlowPass.

NO usar el folio del turno público como llave del expediente ni publicar datos
clínicos en el QR. NO confundir los perfiles cajero/cocina con roles sanitarios.

## Recorrido fase 1 (consulta externa, no urgencias)
1. Recepción verifica identidad, cita y turno; asigna encuentro clínico.
2. Enfermería registra peso, talla, temperatura, presión arterial, frecuencia
   cardiaca, respiratoria y saturación. Cada dato conserva unidad, fecha/hora,
   responsable y origen. Las correcciones mantienen historial.
3. El médico asignado revisa mediciones y antecedentes autorizados, y confirma
   que las ha visto antes de documentar.
4. La nota de consulta incorpora automáticamente signos objetivos, pero deja
   evaluación, diagnóstico y plan para el médico. Borrador NO equivale a firma.
5. La receta es un documento separado. Ningún medicamento/dosis se genera
   automáticamente. Requiere decisión, autorización, identificación y mecanismos
   de firma que correspondan al marco jurídico aplicable.
6. El seguimiento permite futuras citas y consulta autorizada del historial.

Hospitalización, urgencias, farmacia y sistemas de laboratorio: fuera de fase 1.

## Matriz mínima de roles
| Rol | Turnos | Signos vitales | Historia/nota | Prescripción |
| --- | --- | --- | --- | --- |
| Recepción | Sí | No | No | No |
| Enfermería | Asignados | Captura y revisión asignada | No por defecto | No |
| Médico tratante | Asignados | Consulta/revisa | Documentación autorizada | Solo tras validación legal y profesional |
| Administrador operativo | Configura clínica | No por defecto | No por defecto | No |
| Paciente | Su propio turno | Solo cuando se autorice | Documentos propios entregados | No |

Se requieren clinic_id, usuario, rol activo y relación clínica autorizada
en cada solicitud. La comprobación debe estar en servidor, no en la pantalla.
La propiedad del negocio o licencia de caja NO da acceso al expediente.

## Entidades futuras (NO crear todavía en la base comercial)
- clinical_patients: identificador pseudónimo por clínica, identidad protegida.
- clinical_encounters: relación con cita, turno y personal asignado.
- clinical_observations: valor, unidad, fecha/hora, autor, fuente, revisión.
- clinical_notes: borrador, versiones, autorizaciones y custodia.
- clinical_prescriptions: medicamento y dosis editados por médico, firma verificable.
- clinical_access_grants: relación de atención, roles granulares.
- clinical_audit: lectura y modificaciones con actor y hora, SIN valores médicos.
- clinical_consents: aviso, evidencia y base legal aplicable.

Explorar perfiles de interoperabilidad HL7 FHIR (Patient, Encounter, Observation,
MedicationRequest) después de la validación de requisitos. No afirmar
certificación por adoptar nombres o formatos similares.

## Requisitos no negociables antes de usar datos reales
- Hospedaje y almacenamiento clínicos separados de restaurantes y FlowPass comercial.
- Cifrado en tránsito y reposo, custodia de claves, MFA, mínimos privilegios.
- Acceso estrictamente por clínica + paciente + relación de atención.
- Auditoría de lecturas y cambios, sin contenido sensible en logs ni URLs.
- Protección de datos sensibles: aviso, autorizaciones según caso, contratos,
  plazos de conservación, derechos de los titulares y procedimiento de incidentes.
- Respaldos cifrados, recuperación verificada, manejo de fallos.
- Validación por profesionales médicos, revisión legal y de seguridad.
- Sin uso offline de datos médicos reales hasta tener almacenamiento local
  cifrado, sincronización, cierre y revocación seguros.
- Receta real solamente después de implantar requisitos de prescripción y firma.

## Marco normativo mexicano a revisar
- NOM-004-SSA3-2012, expediente clínico:
  https://platiica.economia.gob.mx/normalizacion/nom-004-ssa3-2012/
- NOM-024-SSA3-2012, sistemas de registro electrónico para la salud:
  https://sidof.segob.gob.mx/notas/docFuente/5280847
- Ley Federal de Protección de Datos Personales en Posesión de los Particulares:
  https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPDPPP.pdf

Estas referencias no equivalen a certificación ni sustituyen asesoría.

## Estado del repositorio tras este incremento
- flowpass_health_core.py: prototipo en memoria, datos sintéticos, sin API, sin BD.
- tests/test_flowpass_health_core.py: pruebas de flujo, separación entre clínicas,
  permisos, mediciones y creación de nota SIN firma ni medicamentos.
- Revisión CI independiente antes de merge.
- No hay habilitación de módulo en producción.

## Siguiente incremento
1. UI integrada a FlowPass pero disponible SOLO en desarrollo, con datos ficticios.
2. Revisión de identidad del paciente y permisos clínicos con especialistas.
3. Diseño de servicio segregado, cifrado, modelo de datos y seguridad.
4. Prueba supervisada clínica y jurídica antes de almacenar expedientes reales.


## Hito: interfaz ficticia de tres áreas (versión siguiente)
La demo tiene tres pestañas: Recepción, Enfermería y Consultorio.
- Recepción crea turnos ficticios A-001, A-002, etc.; no acepta identidad real.
- Enfermería registra mediciones con unidades; valida pares sistólica/diastólica.
- Consultorio revisa signos y prepara una nota en memoria sin firma.
- No hay recetas, diagnósticos automáticos, API clínica ni persistencia.
- Los datos se pierden al recargar/cerrar y no se sincronizan con FlowPass real.
- Los perfiles visuales de esta **maqueta** NO equivalen a autorizaciones clínicas:
  el núcleo Python flowpass_health_core.py sigue siendo independiente.

### Activación EXCLUSIVAMENTE en desarrollo local
El servidor crea las cuatro rutas de demostración solamente cuando coinciden:
1. MESA_PRODUCTION no es 1 (modo piloto/desarrollo).
2. FLOWPASS_HEALTH_DEMO=1 (habilitación explícita).
3. No hay entorno Render detectado por RENDER_SERVICE_ID o RENDER_EXTERNAL_URL.

Rutas de desarrollo:
- GET /api/flowpass-health/demo-enabled (autenticada)
- GET /flowpass-health-demo (autenticada)
- GET /flowpass_health_demo.css (autenticada)
- GET /flowpass_health_demo.js (autenticada)

El panel FlowPass muestra un enlace al laboratorio solo si la respuesta
autenticada habilita la demo. Estas rutas están **ausentes** en producción.
La app publicada a los negocios no tiene acceso al módulo clínico.

Para pruebas locales, desde el directorio servidor, usar un entorno de prueba
con una cuenta ficticia ya existente y activar FLOWPASS_HEALTH_DEMO=1 sin
activar MESA_PRODUCTION ni usar datos comerciales reales. Se debe emplear
una base de datos ficticia separada; jamás copiar el volumen de Render.

No se debe anunciar ni vender la demo como expediente electrónico, sistema de
prescripción o herramienta sanitaria. Su único objetivo es verificar el flujo
de trabajo y la usabilidad antes de la ingeniería clínica y de cumplimiento.


## V0.3 — API local de pruebas con acceso por profesional asignado
La interfaz enlazada sustituye la simulación exclusivamente del navegador.
**Solo funciona en desarrollo local, con usuarios y clínicas ficticios.**

- Recepción registra una visita sintética y elige enfermería y médico
  únicamente entre miembros de su clínica configurados en servidor.
- Enfermería solo ve los encuentros asignados a su propia cuenta.
- Médico solo puede consultar y revisar encuentros que le correspondan.
- La API determina clínica y rol desde la sesión autenticada y un padrón
  de prueba en variables del servidor; no los acepta desde el navegador.
- Las observaciones y el estado están en memoria del proceso local;
  no existe escritura a SQLite, envío a sistemas externos ni expediente real.
- La nota médica se entrega como borrador sin firma; los campos editados
  por el médico no se envían ni guardan en el servidor.
- No hay receta, firma, medicamentos, generación de PDF ni exportación.
- Cambios de profesional y flujo de reasignación quedan fuera de la V0.3;
  requerirán controles administrativos y auditoría antes de probar datos reales.

### Activar V0.3 con cuentas exclusivamente de prueba
Crear cuentas ficticias separadas en un entorno de desarrollo con base de
datos independiente, y obtener sus identificadores internos. El administrador
local define tres actores diferentes (no basta con cambiar una pestaña de UI):

    export FLOWPASS_HEALTH_DEMO=1
    export FLOWPASS_HEALTH_DEMO_ACTORS_JSON='[
      {"user_id":"test-recep-001","clinic_id":"clinic-demo","role":"reception"},
      {"user_id":"test-nurse-001","clinic_id":"clinic-demo","role":"nurse"},
      {"user_id":"test-doctor-001","clinic_id":"clinic-demo","role":"physician"}
    ]'

Los valores user_id del ejemplo son marcadores: reemplazarlos con IDs de
cuentas locales ficticias ya creadas. Cada clínica debe tener al menos recepción,
enfermería y médico. Cada cuenta tiene una clínica y un rol de prueba.

Iniciar servidor únicamente en loopback (127.0.0.1), con datos de prueba
locales y sin variables de Render o MESA_PRODUCTION=1, por ejemplo:

    cd servidor
    uvicorn server:app --host 127.0.0.1 --port 8000

Iniciar sesión con cada cuenta ficticia y visitar /flowpass-panel para acceder
al enlace de laboratorio. El usuario ve solo la etapa asignada a su rol.
La ruta /flowpass-health-demo y sus endpoints no se registran cuando falta
configuración, en Render o en modo producción.

### Endpoints dev-only
- GET /api/flowpass-health/demo/session
- GET /api/flowpass-health/demo/visits
- POST /api/flowpass-health/demo/visits
- GET /api/flowpass-health/demo/visits/{visit_id}
- POST /api/flowpass-health/demo/visits/{visit_id}/start-triage
- POST /api/flowpass-health/demo/visits/{visit_id}/complete-triage
- POST /api/flowpass-health/demo/visits/{visit_id}/start-consultation
- POST /api/flowpass-health/demo/visits/{visit_id}/review-vitals
- POST /api/flowpass-health/demo/visits/{visit_id}/prepare-note

Todas requieren sesión, permisos por rol y asignación. La protección CSRF
existente en KiosTap aplica a las operaciones con cookies de sesión.
No hay rutas para emitir recetas ni descargar documentos.

### Limitaciones deliberadas
- Sin acceso a información identificativa de pacientes, agenda real ni turnos
  FlowPass en producción. Los turnos se generan como TEST-[aleatorio].
- El estado en memoria se pierde al reiniciar servidor. Con más de un
  proceso o trabajador las sesiones de prueba no comparten estado.
- La UI no constituye prueba de cumplimiento legal ni validación clínica.
- No usar esta API para evaluación sanitaria con pacientes reales.


## V0.4 — Ensayo de modelo longitudinal y auditoría (solo datos sintéticos)

La nueva librería flowpass_health_record_lab.py ensaya una estructura de
expediente clínico **sin persistir información en disco**. La base SQLite se
crea siempre en memoria independiente (:memory:) y no puede recibir una ruta
de archivo, una conexión de Render ni una base existente.

### Estructura propuesta
- patients: referencia TEST- ficticia, **por clínica**; no almacena nombre,
  CURP, fecha de nacimiento, contacto ni otros identificadores reales.
- encounters: cada encuentro vincula una clínica, un paciente sintético,
  un folio de prueba y profesionales asignados.
- observations: mediciones de enfermería con fecha, autor, unidad y referencia
  a la medición reemplazada. La corrección no destruye la lectura original.
- note_versions: snapshots objetivos de mediciones para notas **sin firma**.
  No se almacenan diagnósticos, tratamientos ni texto libre.
- clinical_access_audit: actor, clínica, acción, encuentro y hora; sin valores
  de signos vitales y sin narrativas médicas.

Las relaciones clínicas usan claves compuestas (clinic_id, identificador)
con claves foráneas, y los procedimientos comprueban el rol y la asignación
al encuentro antes de permitir consultas o modificaciones. Los triggers
impiden UPDATE/DELETE en mediciones, versiones y auditoría del laboratorio.

### Alcance y limitaciones críticas
- Este ensayo **NO es un expediente electrónico seguro para uso real**:
  el almacenamiento en memoria carece de persistencia, respaldo, políticas
  de retención y cifrado de una solución clínica certificable.
- No hay endpoints para la librería nueva. Ni el usuario público ni el
  laboratorio conectado V0.3 pueden utilizarla todavía.
- La recepción nunca recibe mediciones ni notas desde esta librería;
  el administrador operativo solo puede consultar la bitácora de prueba.
- Los identificadores sintéticos son una barrera de ensayo, no sustituyen
  anonimización ni previenen por completo la introducción indebida de datos.
- Los triggers evitan modificaciones accidentales, **no** protegen contra
  quien controle el proceso SQLite, sus archivos o la máquina.
- Un médico revisará el diseño de nota y receta, y especialistas de
  privacidad y seguridad deberán aprobar autorización, custodia,
  conservación, firma, consentimiento y respuesta a incidentes antes de
  pensar en historias clínicas reales.

### Próximo hito
Implementar un servicio clínico **separado** de KiosTap y FlowPass comercial,
con gestión real de identidades sanitarias, asignación auditable, autorización
por relación de atención, claves criptográficas administradas, aislamiento
entre organizaciones, autenticación reforzada y pruebas de restauración.
No se habilitará almacenamiento médico real hasta completar las revisiones.
