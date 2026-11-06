# FlowPass Health — Evaluación previa a comercialización médica
Fecha: 6 de noviembre de 2026 · País: México · Decisión: NO-GO

**Esta evaluación NO es certificación, autorización sanitaria, registro COFEPRIS, dictamen de conformidad ni permiso para atender pacientes.**

## Propósito previsto inicial
Software para consultorios ambulatorios programados: recepción, turno, preconsulta, captura de signos vitales, consulta médica e historial clínico. No se propone uso en urgencias, hospitalización ni soporte automático de diagnóstico, dosificación o tratamiento sin una evaluación regulatoria específica.

La clasificación jurídica depende del uso previsto y del diseño real. Un sistema administrativo no necesariamente es un dispositivo médico; nuevas funciones de diagnóstico/monitorización o IA pueden cambiar la clasificación.

## Verificación del código existente
- Los perfiles clínicos actuales son identidades sintéticas configuradas desde el servidor. No existe inscripción/verificación real de médicos o enfermería.
- El historial del laboratorio utiliza SQLite exclusivamente en memoria. No puede custodiar expedientes a largo plazo.
- La nota es un borrador sin firma. No existe emisión de receta médica.
- El control de acceso, integridad y auditoría se han probado con datos ficticios; no se ha acreditado robustez de despliegue real, respaldo, cifrado clínico ni restauración.
- El laboratorio está deshabilitado en Render y cuando el sistema opera en producción.
- **La plataforma actual no está autorizada ni preparada para capturar información médica identificable.**

## Referencias normativas oficiales
- NOM-004-SSA3-2012, expediente clínico: https://sidof.segob.gob.mx/notas/docFuente/5272787 . Incluye identificación, antecedentes, notas, firma y conservación mínima general de cinco años desde el último acto médico, sin perjuicio de otros plazos aplicables.
- NOM-024-SSA3-2012, SIRES, intercambio y evaluación de la conformidad: https://sidof.segob.gob.mx/notas/docFuente/5280847 . Estado vigente: https://platiica.economia.gob.mx/normalizacion/nom-024-ssa3-2012/ . Determinar escenarios/guías/catálogos aplicables y la ruta vigente de evaluación o certificación ante DGIS u organismos correspondientes.
- Ley Federal de Protección de Datos Personales en Posesión de los Particulares, publicación de 2025 y reformas: https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPDPPP.pdf . Los datos de salud son sensibles. Requiere base jurídica, información al titular, derechos ARCO, confidencialidad y controles proporcionales al riesgo.
- Guía COFEPRIS de registro para dispositivos médicos y software como dispositivo médico: https://www.gob.mx/cofepris/documentos/guia-para-la-obtencion-del-registro-sanitario-de-dispositivos-medicos . Es necesario clasificar por finalidad clínica real; no asumir que cada app requiere registro.
- Si se determina que aplica software como dispositivo médico, evaluar también NOM-241-SSA1-2025 y NOM-137-SSA1-2025; referencias: https://dof.gob.mx/normasOficiales/9497/salud/salud.html y https://sidof.segob.gob.mx/notas/docFuente/5787790 .

## Matriz de entregables obligatorios antes de una versión comercial

| Clave | Evidencia requerida | Responsable que debe validarla | Estado |
|---|---|---|---|
| M01 | Propósito previsto, exclusiones y riesgos clínicos formalmente aprobados | Dirección médica | PENDIENTE |
| M02 | Opinión legal de alcance NOM-004 y NOM-024 y ruta DGIS | Asesor regulatorio sanitario | PENDIENTE |
| M03 | Evaluación documentada de ScDM y trámites COFEPRIS, si corresponde | Asesor regulatorio | PENDIENTE |
| M04 | Modelo completo de historia clínica y notas para consulta ambulatoria | Médico responsable e ingeniería | PENDIENTE |
| M05 | Identidad verificada de profesionales, MFA y accesos según relación de atención | Seguridad y responsable clínico | PENDIENTE |
| M06 | Separación real de organizaciones y bases de datos clínicos | Arquitectura y seguridad | PENDIENTE |
| M07 | Cifrado, gestión de claves, TLS, rotación de credenciales, seguridad de backups | Seguridad e infraestructura | PENDIENTE |
| M08 | Bitácora duradera e inalterable de lectura, modificación, firma, exportación y administración | Seguridad y auditoría | PENDIENTE |
| M09 | Notas firmadas válidas, correcciones trazables y prevención de alteraciones | Clínica, legal e ingeniería | PENDIENTE |
| M10 | Avisos de privacidad, responsable/encargado, permisos de tratamiento y ejercicio ARCO | Privacidad y legal | PENDIENTE |
| M11 | Conservación legal, exportación, eliminación controlada y custodia del expediente | Clínica y legal | PENDIENTE |
| M12 | Respaldo/restauración probados, continuidad y respuesta a incidentes | Infraestructura y operaciones | PENDIENTE |
| M13 | Interoperabilidad, catálogos y formatos aplicables según NOM-024 | Interoperabilidad y regulatorio | PENDIENTE |
| M14 | Pruebas clínicas de uso, pruebas de seguridad, pentest independiente, controles multi-clínica | QA, clínica y seguridad externa | PENDIENTE |
| M15 | Dictámenes, certificados, resoluciones y/o evidencia de no aplicabilidad que procedan | Regulatorio competente | PENDIENTE |
| M16 | Contratos, confidencialidad, soporte, capacitación y procedimiento de cambios | Legal y operaciones | PENDIENTE |

Ninguno de los puntos pendientes se puede dar por aprobado mediante una respuesta de IA ni un test de CI. Requieren evidencia, responsable real, fecha de validación, firma y soporte documental.

## Plan de implantación por hitos

A. Definir y congelar la finalidad ambulatoria y los actores; concluir clasificación de SIRES y ScDM con especialistas.

B. Separar plataforma clínica de KiosTap comercial. Implementar base persistente segura; acceso por médico y relación de atención, MFA, cifrado, firmas y trazabilidad, notas completas y sistemas de respaldo.

C. Preparar avisos y contratos de privacidad; registros y procedimientos de ejercicio de derechos, incidentes y conservación del expediente.

D. Validación independiente: pruebas multiempresa, restauración, revisión clínica, pruebas de intrusión, análisis de riesgos, control de cambios, pruebas con datos sintéticos.

E. Solicitudes, verificaciones y certificaciones/trámites aplicables. Solo después de los resultados favorables y las aprobaciones humanas correspondientes, deliberar GO de uso médico real.

## Criterio de lanzamiento

**Situación actual: NO-GO.** No se deben desplegar endpoints clínicos reales ni importar pacientes, historiales o recetas.

Un futuro estado GO exige evidencias de M01–M16, dictámenes regulatorios aplicables, restauración demostrada, aprobación escrita de dirección médica, responsable de privacidad, seguridad y legal. Si cualquiera está ausente, permanece NO-GO.

Este documento es un expediente técnico preliminar. No sustituye asesoría legal, revisión médica, certificación ni autorización de una autoridad competente.
