# Revisión jurídica preliminar — KiosTap + FlowPass
**Fecha:** 29 de octubre de 2026  
**Ámbito:** México, software SaaS para restaurantes y servicios.  
**Estatus:** OBSERVACIONES PENDIENTES — NO constituye aprobación, dictamen ni certificación de cumplimiento legal.  
**No modificar** `MESA_LEGAL_REVIEW_CONFIRMED=0` mientras no haya revisión real y evidencia de implementación.

## Material examinado
- `servidor/web/privacidad.html` (aviso expresamente titulado BORRADOR).
- `servidor/web/terminos.html` (términos expresamente titulados BORRADOR).
- `servidor/security_controls.py`, `servidor/operations.py`, `render.yaml`.
- `servidor/remote_backups.py` para el proceso técnico de respaldos.
- Normativa federal mexicana disponible a 29/10/2026: Ley Federal de Protección de Datos Personales en Posesión de los Particulares (nueva ley DOF 20-03-2025; considerar reformas posteriores), Ley Federal de Protección al Consumidor y regulación aplicable a comercio electrónico.

## Hallazgos que impiden aprobar la revisión
1. **Identidad del proveedor no acreditada:** razón social/nombre legal, RFC, domicilio para privacidad y contratación y canales formales de contacto.
2. **Aviso de privacidad sin completar:** identidad y domicilio; correo de solicitudes ARCO; plazos de conservación por categoría; medios de limitación/revocación; mecanismo de cambios; proveedores/transferencias; uso de datos de titulares de diferentes negocios.
3. **Rol responsable/encargado indefinido:** separar datos de clientes de restaurantes/barberías (negocio responsable, plataforma encargada cuando corresponda) de datos propios de cuentas, soporte, seguridad y facturación de la plataforma. Formalizar acuerdos de tratamiento con negocios y subencargados según cada flujo.
4. **Inventario y mapa de datos incompletos:** nombres, teléfonos, correos, reservas, pagos, actividad y eventual información de menores. Comprobar datos sensibles y consentimientos/avisos necesarios.
5. **Términos comerciales incompletos:** contraparte, planes y precios efectivos, impuestos, facturación, renovaciones, cancelación, reembolsos, suspensión por falta de pago, exportación y borrado, disponibilidad y soporte.
6. **Contratos y transferencias con proveedores:** documentar Render, AWS y futuros servicios de correo/WhatsApp/pasarelas; país de almacenamiento, contratos, accesos y transferencias aplicables.
7. **Procesos probatorios:** implementar y verificar canal ARCO con plazos, registro de consentimientos cuando correspondan, solicitudes de supresión, manejo de incidentes y evidencia de aceptación de términos.
8. **Cumplimiento comercial y fiscal:** confirmar mecanismo de contratación, cobro mensual, comprobantes fiscales, condiciones transparentes, y evaluar obligaciones ante PROFECO y SAT según operación real.
9. **Seguridad:** inspección técnica integral aún pendiente (permisos multinegocio, roles, restauración externa S3, revocación de cuentas, pruebas del despliegue real). Tener funciones de seguridad en código no prueba cumplimiento operativo.

## Acciones para cerrar
- [ ] Completar datos verdaderos de la entidad responsable/proveedor y domicilio.
- [ ] Confirmar modalidades reales de cobro, cancelación y facturación.
- [ ] Completar inventario de datos y proveedores, y definir roles por finalidad.
- [ ] Redactar y aprobar aviso integral y términos definitivos sin marcadores.
- [ ] Formalizar acuerdos con negocios y subencargados aplicables.
- [ ] Verificar procedimientos ARCO, consentimiento, conservación y eliminación.
- [ ] Validar divulgación previa a contratación, aceptación y soporte.
- [ ] Revisión de abogado/a con práctica de privacidad y comercio electrónico en México.
- [ ] Pruebas de implementación técnica y evidencia documental.
- [ ] Registrar aprobación responsable antes de pasar `MESA_LEGAL_REVIEW_CONFIRMED` a `1`.

## Referencias normativas para verificar
- https://www.dof.gob.mx/nota_detalle.php?codigo=5752569&fecha=20/03/2025
- https://www.te.gob.mx/legislacion/media/files/3cc41f81a66fca1.htm

Este documento es una auditoría preliminar de brechas de documentación. No significa que la empresa esté registrada, que los acuerdos estén firmados, ni que se haya concluido revisión profesional.
