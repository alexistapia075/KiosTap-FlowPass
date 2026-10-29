# KiosTap + FlowPass — comprobaciones pendientes para el primer despliegue

## Estado verificado (29-oct-2026)
- El Blueprint `render.yaml` configura plan Starter, disco persistente de 5 GB, backups S3, `MESA_PRODUCTION=1`, `MESA_LEGAL_REVIEW_CONFIRMED` solicitada en Render y auto-deploy desactivado.
- Render dispone actualmente del servicio antiguo `Mesa-Lista-Web`. Aún no consta creado `kiostap-flowpass`.
- El servidor comercial **no arrancará** mientras `MESA_LEGAL_REVIEW_CONFIRMED` sea `0`. No alterar esta compuerta sin revisión legal efectuada.
- HTTPS detrás de Render utiliza `render_gateway:app` con `--no-proxy-headers`; las direcciones IP de cliente no se deben atribuir desde encabezados no confiables.
- `MESA_MFA_MASTER_KEY` generado por Render usa un valor base64 de 256 bits, compatible con la validación de 32 bytes en `security_controls.py`.
- `remote_backups.py` hace subida a S3, HEAD y lectura remota para comparar SHA-256 antes de declarar una copia verificada.
- Ningún secreto debe registrarse en este documento ni en git.

## Bloqueantes previos a atender negocios reales
1. Revisión legal y aviso de privacidad aplicable a México, con responsable y contacto reales. Confirmación manual exclusivamente después de la revisión.
2. Despliegue en Render: requiere autorizar los costos del plan Starter y disco. No confundirlo con una prueba local gratuita.
3. Prueba desde la URL HTTPS real de `/api/health`, interfaz, cookies Secure, logins, WS, QR, sesiones y permisos entre negocios.
4. Confirmar primera copia S3, permisos IAM y restauración verificada en entorno desechable.
5. Pruebas por rol y plan de las funcionalidades comerciales; sin datos personales reales antes de autorizar producción.
6. Verificar ausencia de registro público y endpoints heredados abiertos.

## Después de desplegar
- Revisar logs privados (sin secretos) de build/startup/health y hacer smoke tests.
- Verificar que las operaciones se recuperan correctamente tras reinicio y que backups no se guardan solo en disco local.
- Registrar incidente o hallazgo y corregir antes de dar acceso a clientes.
