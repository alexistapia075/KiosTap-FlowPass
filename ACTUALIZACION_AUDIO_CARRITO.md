# Corrección: sonido de «Agregar al carrito» (V4.1)

- El flujo operativo de KiosTap añadía productos sin llamar al evento de audio. Ahora emite `cart` **después** de actualizar el carrito y el borrador correctamente.
- Se reparó el mismo flujo en el HTML de prueba descargable.
- En Safari, `AudioContext.resume()` puede completar después del evento de click. Ahora se reproduce el sonido cuando el contexto termina de reanudarse, sin marcar como correcto un intento rechazado.
- Las adiciones consecutivas al carrito suenan cada vez; otras operaciones conservan la protección contra doble aviso.
- El control **Sonidos: sí/no** sigue disponible y recuerda la preferencia en el dispositivo.

## Probar
1. Abre el HTML V4.1 en Safari y comprueba que el control diga **Sonidos: sí**. Si dice no, actívalo.
2. Entra en **Tomar pedidos**, abre un producto y pulsa **Agregar al carrito**. Debe sonar una confirmación corta de dos notas.
3. Repite con otro producto: debe volver a sonar. La aplicación no reproduce sonidos por operaciones rechazadas.
4. Para aplicar a GitHub usa el parche, revisa el commit y súbelo. No sustituir bases de datos ni credenciales.

La confirmación acústica definitiva en Safari e iPhone requiere probar en esos dispositivos, porque la configuración de audio del sistema y el navegador puede silenciar Web Audio.
