# KiosTap + FlowPass — Resultado verificable de integración

**Estado: CANDIDATA TÉCNICA PARA DESPLIEGUE CONTROLADO, NO CERTIFICADA PARA VENTA.**

## Base utilizada

Proyecto comercial íntegro v0.45, no la demo v0.62. Se conservaron rutas y permisos de KiosTap, FlowPass y la consola general. Se añadieron inventario por negocio, recetas, movimientos y costos históricos por venta, además de la corrección de autenticación de la consola.

## Pruebas ejecutadas en el entorno

- Batería ampliada: **37/37 módulos aprobados** con **47 pruebas pytest contadas**. Tres comprobadores heredados se ejecutaron como scripts (cero pruebas pytest contables).
- **1 prueba adicional** de costo desconocido cuando un producto tiene extras sin receta, completada satisfactoriamente fuera del barrido anterior.
- `python scripts/run_checks.py`: **17 pruebas + 3 verificadores heredados**, sin fallos (subconjunto de los anteriores).
- Escenario real de API (TestClient) con **dos negocios**: inventario independiente, recetas, stock insuficiente, cobros, protección contra duplicados, caja, devolución, costo histórico, sesiones, CSRF y autorización.
- `python -m compileall`: sintaxis Python válida.
- `node --check` del JS principal e inventario: sintaxis válida.
- Configuración de Render verificada mediante pruebas unitarias de blueprint y precondiciones de seguridad.

## Lo que no se pudo probar aquí

- No se pudo ejecutar el recorrido visual automatizado en Chromium: la navegación a localhost fue **bloqueada por el entorno**. No declarar prueba visual aprobada.
- Sin servidor contratado, dominio, disco Render, bucket S3 ni credenciales de usuario, no se verificó despliegue real, HTTPS detrás del proxy, restauración remota, WebSocket/CSRF desde varios dispositivos ni envío de recordatorios.
- No hubo pruebas de campo con impresora térmica ni pagos bancarios reales.
- No se auditaron exhaustivamente todas las rutas contra vulnerabilidades de negocio, CSP/XSS o estrés concurrente.
- Demos v0.46–v0.62 de caja dividida/roles locales/etc. **no fueron fusionadas íntegramente** por incompatibilidad con la base comercial.

## Importante antes de activar el servidor

Configura un proxy confiable en `FORWARDED_ALLOW_IPS` de forma que la aplicación vea las peticiones HTTPS correctamente. La configuración no establece `*` por defecto. Revisa el aviso legal y realiza un piloto privado sobre el servidor real antes de habilitar clientes.
