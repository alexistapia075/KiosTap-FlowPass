# FlowPass Health — V0.5: cierre del piloto sintético

**Estado:** piloto técnico integrado exclusivamente con datos de prueba. No apto para pacientes reales o uso asistencial.

## Recorrido funcional completo
Recepción registra un turno generado por servidor y asigna enfermería y médico de su clínica. Enfermería captura los signos vitales, que quedan en un historial sintético exclusivamente en memoria. El médico asignado revisa los signos, consulta su historial y prepara una nota no firmada. Las correcciones de enfermería preservan mediciones anteriores; las versiones siguientes de notas recogen los valores vigentes.

Hay vistas diferenciadas de Recepción, Enfermería y Consultorio; la API autoriza por cuenta, clínica, rol y encuentro asignado. No se pueden emitir recetas, firmar documentos, exportar expedientes ni prescribir medicamentos.

## Aislamiento y controles
- Las rutas solo se registran fuera de producción y Render, con dos variables locales explícitas: FLOWPASS_HEALTH_DEMO=1 y FLOWPASS_HEALTH_DEMO_ACTORS_JSON configurada con cuentas ficticias.
- Las visitas usan identificadores sintéticos TEST-; no se aceptan nombres ni identificadores de pacientes reales.
- Las observaciones y versiones de notas se almacenan en SQLite :memory: y se pierden al reiniciar el servidor. No se modifica la base de datos comercial de KiosTap/FlowPass.
- Las correcciones crean registros nuevos con referencia al original, sin actualizarlo ni borrarlo.
- El médico solo consulta encuentros asignados; Recepción no recibe signos; administración operativa no recibe historial médico.
- Bitácora de prueba sin cifras de signos vitales, respuestas sin caché y autenticación/CSRF existentes en la aplicación.

## Cómo probarlo en una Mac
1. Utilizar una carpeta MESA_DATA_DIR exclusivamente de prueba, nunca una copia del volumen de Render; crear tres usuarios ficticios y obtener sus identificadores internos.
2. En una terminal de desarrollo configurar lo siguiente, sustituyendo los identificadores de ejemplo por los IDs internos de esas cuentas:

       export FLOWPASS_HEALTH_DEMO=1
       export FLOWPASS_HEALTH_DEMO_ACTORS_JSON='[
         {"user_id":"TEST-ID-RECEPTION","clinic_id":"clinic-demo","role":"reception"},
         {"user_id":"TEST-ID-NURSE","clinic_id":"clinic-demo","role":"nurse"},
         {"user_id":"TEST-ID-DOCTOR","clinic_id":"clinic-demo","role":"physician"}
       ]'

3. Desde la carpeta servidor, ejecutar:

       uvicorn server:app --host 127.0.0.1 --port 8000

4. Iniciar sesión con las cuentas ficticias y visitar http://127.0.0.1:8000/flowpass-health-demo. El rol determina la pantalla y los permisos sin confiar en el navegador.
5. Probar: alta de turno, enfermería, mediciones, corrección, valoración médica, borrador y versiones. Reiniciar el proceso para comprobar que desaparezcan los datos ficticios.

La prueba de API en GitHub Actions usa cuentas sintéticas y no requiere empleados ni pacientes reales. También se ejecutan las pruebas de navegador Chromium/WebKit.

## Barreras obligatorias antes del uso médico real

| Elemento | Estado |
| --- | --- |
| Piloto sintético conectado de recepción a nota | Implementado |
| Permisos por clínica/profesional en laboratorio | Probados |
| Historial y correcciones inmutables en memoria | Implementados |
| Servicio clínico independiente cifrado en reposo | Pendiente |
| Gestión externa de claves criptográficas | Pendiente |
| MFA para todo el personal clínico | Pendiente |
| Gestión de consentimientos/avisos de privacidad | Pendiente |
| Respaldo cifrado, recuperación y retención | Pendiente |
| Expediente persistente con custodia legal | Pendiente |
| Firma/autorización de recetas | Pendiente |
| Auditoría de lecturas persistente | Pendiente |
| Revisión médica, legal, privacidad y seguridad | Pendiente |
| Despliegue de módulos clínicos en Render | Bloqueado |

Este hito está terminado como **laboratorio funcional sintético**, no como plataforma clínica comercial final ni sistema certificado. No ingresar datos personales ni valores médicos reales en la demostración.

Referencias regulatorias de revisión en México: NOM-004-SSA3-2012, NOM-024-SSA3-2012 y legislación vigente de datos personales. Toda interpretación aplicable requiere revisión jurídica y médica.
