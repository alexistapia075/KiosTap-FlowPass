# ENTREGA DE FLOWPASS HEALTH — VERSIÓN FINAL DEL PILOTO (NOVIEMBRE 2026)

**Esta es la entrega final del PILOTO TÉCNICO DE DESARROLLO. No es una aplicación médica comercial ni puede manejar pacientes reales.**

Se entregan dos modalidades diferentes:

## 1) Vista previa inmediata, sin instalación

Abre el archivo **FlowPass_Health_Vista_Previa.html** desde Finder o tu navegador.

- Es una sola página autónoma, sin dependencias, descargas externas ni servidor.
- Permite explorar Recepción, Enfermería y Consultorio con pacientes **ficticios** y datos temporales.
- Sirve para revisar diseño, navegación, turnos, signos vitales y nota sin firma.
- El selector de área es una simulación visual: **no implementa autenticación clínica real**.
- No guarda datos; al recargar se reinicia.
- No confundir esta página con la aplicación conectada de la sección siguiente.

## 2) Piloto integrado con API, roles e historial ficticio

El código que funciona con el servidor existente de KiosTap/FlowPass está ubicado en:

- servidor/flowpass_health_core.py — flujo clínico y roles.
- servidor/flowpass_health_demo_api.py — API con sesión y asignación de profesionales.
- servidor/flowpass_health_record_lab.py — esquema de historial **exclusivamente SQLite en memoria**.
- servidor/flowpass_health_demo.py — activación protegida contra Render/producción.
- servidor/web/flowpass_health_workflow.html — interfaz conectada.
- servidor/web/flowpass_health_workflow.js — interacción con API.
- servidor/web/flowpass_health_demo.css — identidad visual Prismatic Crystals.
- servidor/docs/flowpass_health_v05_acceptance.md — instalación completa y límites.
- servidor/tests/test_flowpass_health_demo_api.py — pruebas de acceso, versión y correcciones.
- servidor/tests/flowpass_health_connected_browser.cjs — recorrido en navegador.

### Cómo ejecutarlo en macOS para desarrollar

Este modo requiere **tres usuarios ficticios locales existentes** en una base KiosTap completamente aislada; no trae cuentas médicas automáticas ni utiliza credenciales de clientes reales.

1. Extraer el ZIP del repositorio y abrir Terminal en la carpeta del proyecto.
2. Preparar entorno y dependencias:

       cd servidor
       python3 -m venv .venv
       source .venv/bin/activate
       python -m pip install -r requirements.txt

3. Configurar una carpeta de datos SOLO de prueba y no usar datos de producción:

       export MESA_DATA_DIR="$HOME/FlowPassHealth-Solo-Pruebas"
       export FLOWPASS_HEALTH_DEMO=1

4. Una vez creadas las tres cuentas ficticias, identificar los valores internos de usuario en esa instalación local y configurar el padrón de perfiles:

       export FLOWPASS_HEALTH_DEMO_ACTORS_JSON='[
         {"user_id":"ID_FICTICIO_RECEPCION","clinic_id":"clinic-demo","role":"reception"},
         {"user_id":"ID_FICTICIO_ENFERMERIA","clinic_id":"clinic-demo","role":"nurse"},
         {"user_id":"ID_FICTICIO_MEDICO","clinic_id":"clinic-demo","role":"physician"}
       ]'

5. Iniciar solamente en loopback:

       uvicorn server:app --host 127.0.0.1 --port 8000

6. Iniciar sesión con cada cuenta de pruebas y abrir:

       http://127.0.0.1:8000/flowpass-health-demo

Para cuentas no incluidas en el padrón, la API bloquea el acceso. El personal solo ve sus visitas asignadas. El servidor debe permanecer fuera de Render y fuera de modo producción.

## Estado de entrega y seguridad

| Capacidad | Estado |
| --- | --- |
| Panel de recepción, preconsulta y consultorio | Entregado |
| UI independiente sin conexión | Entregada |
| Captura ficticia de signos vitales | Entregada |
| Asignación por clínica, enfermería y médico | Entregada en el piloto |
| Historial y correcciones trazables | Entregado, **solo en memoria** |
| Borradores clínicos sin firma | Entregados |
| Aislamiento entre clínicas en pruebas | Verificado |
| Autenticación de usuarios clínicos en producción | Pendiente |
| Registro real de pacientes y expediente médico permanente | **NO DISPONIBLE** |
| Cifrado y custodia de expedientes reales | **NO DISPONIBLE** |
| Consentimientos, retención, respaldos y recuperación | **NO DISPONIBLES** |
| Recetas y firma médica legalmente válidas | **NO DISPONIBLES** |
| Validación médica, de privacidad, jurídica y de seguridad | **PENDIENTE** |

Nunca ingresar nombres, historiales, diagnósticos, medicamentos o signos de pacientes reales en estas demostraciones.

**No desplegar este módulo a Render** sin una implementación independiente de seguridad y cumplimiento. KiosTap y FlowPass comerciales permanecen separados; las rutas del laboratorio ni siquiera se registran en modo producción o en servidores Render.

## Pruebas

El flujo automatizado de GitHub Actions ejecuta tests de roles, clínica, historial, versión de notas, rutas deshabilitadas y navegadores Chromium/WebKit. La entrega estable se identifica por la rama de versión fijada tras la revisión del CI.

## Alcance del cierre

El piloto técnico finaliza con una experiencia completa de extremo a extremo **de demostración**. El producto médico comercial requiere una etapa distinta de ingeniería, auditoría y aprobación, y no se considera entregado.
