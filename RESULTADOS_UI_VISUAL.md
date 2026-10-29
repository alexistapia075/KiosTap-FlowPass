# Verificación visual V1 · 28 de octubre de 2026

- **8 pruebas pytest focalizadas**: superadas (activos/rutas, inventario integrado, despliegue, CSRF/sesiones), advertencias de deprecación FastAPI `on_event` no relacionadas.
- **21 scripts inline de HTML** (incluyendo vista previa independiente) superaron `node --check`.
- `visual_experience_v1.js`: `node --check` superado.
- `server.py`: compilación Python superada.
- `visual_experience_v1.css`: 95 reglas analizadas, sin errores de sintaxis detectados por `tinycss2` antes de añadir dos reglas responsive finales.
- Pruebas históricas ampliadas: 8 módulos ejecutados y aprobados antes del corte por tiempo de ejecución. **La batería completa no terminó**, y no debe declararse aprobada.
- **Sin validación visual automatizada**: Chromium fue bloqueado o excedió el límite del entorno. Se requieren pruebas visuales en Safari y móviles reales.
- Se mantuvo intacta la lógica económica, de licencias y de pedidos del backend.


## Visual V2
- Animaciones más suaves y escalonadas.
- Botones Liquid Glass con tonos por acción.
- Transiciones de tarjetas y secciones más fluidas.
