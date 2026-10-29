> Estado vigente, pruebas y bloqueadores: `ESTADO_ACTUAL.md`. Este documento conserva la guía de despliegue; las funciones de fases 2–3 se detallan allí.

# KiosTap + FlowPass — candidata integrada de despliegue (RC)

Esta es **la aplicación comercial v0.45 original** con mejoras verificadas. No es la demo v0.62; utiliza los mismos usuarios, negocios, licencias, pedidos, caja y servicios FlowPass de la versión comercial. El nuevo inventario usa `business_id` en todas sus tablas y registra costos históricos cuando se cobra un pedido en efectivo.

## Cambios comprobados

- Conservación de la base de datos comercial, sus tablas, API y componentes de KiosTap y FlowPass.
- Nuevo inventario, recetas, movimientos e historial de costo, protegidos por roles y por negocio.
- Cobro con descuento de inventario en una transacción SQLite; si falta stock, no se registra la venta ni su asiento de caja.
- Márgenes **estimados solo sobre pedidos con costo completo**. Los históricos sin receta/costo aparecen como desconocidos; no se presentan como utilidad neta.
- Arreglo de autenticación por cookie HttpOnly en los endpoints de administrador general (`platform_auth`).
- Interfaz `/inventario` accesible para propietarios desde la navegación original.
- Protecciones de idempotencia y caja de la v0.45 intactas.

## Lo que NO se incorporó automáticamente

Las versiones v0.46–v0.62 eran **demos independientes** con tablas, autenticación y formatos de pedidos diferentes. Importarlas enteras a la base comercial crearía dos sistemas paralelos con riesgo de pérdidas/doble cobro. Esta candidata no afirma tener división avanzada de pagos, pagos bancarios, offline compartido, PWA instalable certificada ni notificaciones externas en producción. La integración de inventario sí fue realizada sobre el código comercial.

## Instalación en Render a partir de un repositorio

1. Extrae este ZIP. La raíz que subas a un repositorio de GitHub/GitLab debe contener `render.yaml` y el directorio `servidor/`. No subas bases, secretos, fotos privadas o respaldos al repositorio.
2. En Render, crea un *Blueprint* desde ese repositorio y configura las variables solicitadas por `render.yaml`. El servicio utiliza **plan con disco persistente** y un único proceso. No uses plan gratuito sin persistencia.
3. Configura un bucket S3 **privado** (y claves con permisos mínimos) independiente del servidor. El arranque falla si la copia inicial no puede verificarse.
4. Configura `FORWARDED_ALLOW_IPS` con las IP o CIDR del proxy de Render verificadas en el entorno real. **No uses `*`** como sustituto: permitiría falsificar la IP del cliente y afectar límites de abuso. Comprueba que las solicitudes públicas en HTTPS lleguen a la aplicación con esquema `https` (si no, el sistema responde HTTP 426).
5. Configura `MESA_PUBLIC_URL` como `https://` seguido del dominio real asignado a la aplicación. Configura responsable y contacto de privacidad auténticos; la plantilla no aporta un aviso legal validado.
6. **No marques** `MESA_LEGAL_REVIEW_CONFIRMED=1` sin la revisión real. Si falta, producción se bloqueará. La llave de MFA se genera y debe conservarse fuera de los respaldos de la base.
7. Para una **instalación existente**, haz primero una copia verificable de disco y base (incluidos `tracking_secret.bin` y fotos). Conserva el mismo almacenamiento persistente y claves; no restablezcas ni crees una base nueva. Después aplica la actualización en una copia de ensayo y valida antes de tocar producción.
8. Ejecuta por consola privada `python scripts/create_platform_admin.py --email TU_CORREO` y `python scripts/enroll_platform_mfa.py --email TU_CORREO` con el mismo `MESA_DATA_DIR` y configuración segura. No publiques las claves ni el secreto TOTP.
9. Valida inicio de sesión, gestión de licencias, agenda, QR, pedido, cocina, cobro, devolución, inventario, caja, respaldos y restauración aislada con dispositivos reales.

## Pruebas locales sin pagar servidor

Desde `servidor`, instala dependencias (`pip install -r requirements-test.txt`) y ejecuta:

```bash
python scripts/run_checks.py
python -m pytest -q tests/test_release_integrated_inventory.py tests/test_release_inventory_details.py tests/test_release_deploy_gates.py
python scripts/run_release_checks.py
```

Para un servidor local de prueba **con datos ficticios**:

```bash
export MESA_PRODUCTION=0
export MESA_DATA_DIR="$PWD/data-piloto"
export MESA_ENABLE_DAILY_BACKUPS=0
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

La apertura de negocio de prueba puede utilizar la página principal. En producción el autorregistro queda deshabilitado y el operador general configura las empresas y licencias.

## Importante antes de publicar

- Render requiere un repositorio git, no simplemente cargar un ZIP como instalación final.
- La infraestructura pagada **no ha sido creada ni probada aquí**, por lo que esta entrega es una **candidata de despliegue, no un servicio habilitado para clientes reales**.
- Las condiciones legales, la cobranza del servicio, el envío real de recordatorios, la impresión térmica y los instaladores móviles requieren validación externa.
- Una nueva versión del software no sustituye pruebas de restauración ni aceptación del piloto real.

Consulta `RESULTADOS_PRUEBAS.md` y `CHECKLIST_PARA_PUBLICAR.md` antes de habilitar clientes reales.
