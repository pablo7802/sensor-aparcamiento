# Roadmap — Sensor de aparcamiento (prototipo de laboratorio)

**Estado:** intención aprobada · 2026-12-15
**Constitución:** [`CONSTITUTION.md`](CONSTITUTION.md) v1.1
**Alcance:** este documento recoge las ideas **todavía no implementadas**
para llegar al proyecto final. No es una especificación: cada etapa
tendrá su propio `SPEC.md` aprobado antes de tocar código.

---

## Decisión de alcance final

El proyecto **no saldrá del laboratorio**. El resultado final será un
prototipo de banco con:

- Raspberry Pi Pico (RP2040) + **un único** sensor SHARP 2Y0A21
  (GP26/ADC0 a través del divisor resistivo, alimentación USB 5 V).
- Firmware en C con Zephyr RTOS.
- **Único aviso al operario: LED por zonas.** La telemetría por puerto
  serie (USB CDC) se mantiene como salida de laboratorio/diagnóstico.

Esta decisión **descarta expresamente** la evolución «v2 de vehículo»
esbozada en la constitución §9 (alimentación 12 V, buzzer, multi-sensor,
carcasa y pruebas en coche), que queda sustituida por este roadmap.

## Punto de partida

- **Etapa `001-mvp` (lectura en consola):** código y herramientas
  completos y verificados en PC; pendiente la sesión de banco
  (puerta eléctrica A1 y capturas T13–T18) y el veredicto T19.
  Detalle en `001-mvp/tests/RESULTS.md`.

## Etapas previstas

| Etapa | Objetivo | Entregable mínimo y prueba | Depende de |
|---|---|---|---|
| **002 Calibración** | Sustituir la fórmula provisional `27.86·V^-1.15` por la conversión real de este sensor, usando las capturas de distancias conocidas de `001-mvp` (15–80 cm, criterio A12). Decidir tabla interpolada o ley de potencia ajustada; revisar los umbrales `OUT`/`TOO_CLOSE` (400/2300 mV provisionales) con los datos medidos | Conversión calibrada en `src/` con constantes documentadas (origen: datos de banco) + validación en distancias **no** usadas para ajustar (p. ej. 25/50/70 cm), con error admisible y repetibilidad fijados en su SPEC | Cerrar `001-mvp` (evidencias A12) |
| **003 LED por zonas** | Único aviso al operario: aplicar las zonas de la constitución §5.1 sobre centímetros ya calibrados (apagado / parpadeo lento / parpadeo rápido / fijo cerca), con histéresis si las fronteras oscilan. La telemetría puede incorporar el campo de zona ya con datos fiables | Máquina de estados de zonas en `src/`; prueba de transición en cada frontera y de la frecuencia de parpadeo prevista; regresión de `001-mvp`/`002` que aplique | 002 |

## Descartado expresamente (no se implementará)

- Buzzer o cualquier aviso sonoro.
- Segundo o más sensores SHARP, y cualquier fusión multi-sensor.
- Integración en vehículo: alimentación 12 V y su electrónica,
  montaje en parachoques, carcasa de exterior y pruebas con blancos
  reales de tráfico.
- Display, WiFi y registro persistente en el prototipo final.

## Disciplina de cierre por etapa

Cada etapa (`002-…`, `003-…`) seguirá el mismo patrón que `001-mvp`:

- `specs/00X-<nombre>/SPEC.md` (+ plan y tareas si se considera necesario).
- Carpeta-app `00X-<nombre>/` autónoma y compilable, con su `src/main.c`.
- Herramientas reutilizadas (`capture.py`, `check_capture.py`,
  `bench_captures.sh`) adaptadas solo si su SPEC lo exige.
- Evidencias de banco versionadas (`captures/*.log`,
  `tests/RESULTS.md`) con veredicto por criterio antes de dar la etapa
  por cerrada; un commit por etapa en GitHub.
- Al cerrar una etapa (veredicto PASS en `tests/RESULTS.md` y evidencias
  ya commiteadas): crear el tag anotado con el nombre de la etapa sobre
  el commit del veredicto (`001-mvp`, `002-calibracion`,
  `003-led-zonas`) y **subirlo expresamente** con
  `git push origin <etapa>`, verificando con
  `git ls-remote --tags origin`. Los tags son inmutables: una
  corrección posterior genera un commit nuevo y un tag patch
  (`001-mvp.1`), nunca se mueve el tag existente.
