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
