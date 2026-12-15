# Tareas 001 — Desglose de la etapa 1 (lectura del sensor en consola)

**Estado:** Aprobado · 2026-12-15
**Especificación:** [`SPEC.md`](SPEC.md) · **Plan:** [`PLAN.md`](PLAN.md) ·
**Constitución:** [`../CONSTITUTION.md`](../CONSTITUTION.md) v1
**Plataforma:** Raspberry Pi Pico (RP2040) + Zephyr RTOS + C
**Sensor:** SHARP 2Y0A21 F 4X B (versión analógica GP2Y0A21YK0F)

> Tareas pequeñas y ordenadas que implementan la especificación 001, con
> su trazabilidad a requisitos (R1–R9) y criterios de aceptación
> (A1–A12), y la prueba asociada a cada una. La numeración es secuencial:
> cada tarea se apoya en la anterior. **T03 (A1) es puerta dura**: no se
> alimenta el sensor hasta superarla.

---

## Fase 0 — Esqueleto, herramienta de captura y puerta eléctrica

| # | Tarea | Entregable / definición de hecho | Cubre | Prueba de la tarea |
|---|-------|----------------------------------|-------|--------------------|
| T01 | Crear esqueleto de la app en `001-mvp/` | `CMakeLists.txt`, `prj.conf` mínimo, `src/main.c` tipo «hola» por `printk`, carpetas `tools/`, `captures/`, `tests/`; sin código GPIO | Base R2/R4, R8 | `west build -b rpi_pico/rp2040 -S cdc-acm-console` compila y genera el `.uf2`; `grep -i gpio 001-mvp/src/main.c` sin resultados |
| T02 | Crear `tools/capture.py` | Grabador serie: puerto por argumento, *flush* por línea, `--seconds N`, `--wait-port`, Ctrl-C limpio | Infraestructura de A2–A10 | `python3 -m py_compile` OK; sin Pico enchufada, termina con error claro y sin traceback; `--help` muestra las opciones |
| T03 | **Montaje eléctrico y puerta A1** | Cableado sensor↔divisor (10 kΩ/10 kΩ + 100 nF)↔GP26, GND común, VCC a VBUS; revisar pinout sin tensión antes de alimentar | **A1** | Multímetro: VCC sensor 4,5–5,5 V y tensión en GP26 ≤3,3 V sin blanco, a 10 cm y a ~5 cm. **Si falla, se para y no se alimenta el sensor hasta corregirlo** |
| T04 | Overlay ADC en Devicetree | `001-mvp/boards/rpi_pico.overlay` (canal 0, ganancia 1, REF_INTERNAL, 12 bits) + `CONFIG_ADC=y` | R2 | Tras compilar, el `zephyr.dts` generado contiene `io-channels = <&adc 0>` y el canal 0 con los valores esperados; si no aparece, renombrar a `rpi_pico_rp2040.overlay` y recompilar |

## Fase 1 — Firmware de lectura (`001-mvp/src/main.c`)

| # | Tarea | Entregable / definición de hecho | Cubre | Prueba de la tarea |
|---|-------|----------------------------------|-------|--------------------|
| T05 | Setup del ADC y lectura `raw` | `ADC_DT_SPEC_GET_BY_IDX`, `adc_is_ready_dt`, `adc_channel_setup_dt`, `adc_sequence_init_dt`, buffer único; imprimir `raw` temporalmente | R2 | Captura breve con `capture.py`: valores en 0–4095 que suben al acercar el blanco; sin mensaje de setup fallido |
| T06 | Conversión a mV referidos al sensor | `adc_raw_to_millivolts_dt` × 2 (divisor) en una única función, con comentario de origen y factor nominal (R9) | R5 | Con blanco fijo, `v/2` impreso coincide con el multímetro en GP26 dentro de ±10 %; `v` crece al acercar el blanco |
| T07 | Arranque R1 + filtro R3 | Banner de 2 líneas, espera ≥100 ms, descarte de la primera muestra, inicialización del filtro con la primera válida; mediana de 3 + EMA entera (3/10) | R1, R3 | Captura de arranque: banner exacto (§2.1 de la SPEC) y primer `v` ya cerca del valor estable (sin rampa desde 0) |
| T08 | Cadencia y formato periódico | Bucle `k_sleep(50 ms)`, impresión cada 2ª muestra (10 Hz), `t=` con `k_uptime_get()`, línea `t=… raw=… v=…` | R4 | Captura de 12 s a distancia fija: ~120 líneas, Δt entre líneas ≈100 ms (conteo y marcas) |
| T09 | Clasificación y cm aprox. | Umbrales 400/2300 mV sobre `v` filtrada, `d=27.86·pow(V,-1.15)` redondeado solo en rango válido, guarda `v≤0`, formato completo con `d=` | R6 | Capturas preliminares sin blanco / a 30 cm / pegado: se ven `OUT`, `d=<n>cm` y `TOO_CLOSE` según la zona; 3 líneas válidas recomputadas a mano coinciden ±1 cm |
| T10 | Ruta de error del ADC | Si `adc_read_dt` falla: línea `ERR_ADC` inmediata, no tocar el filtro, reintentar al siguiente ciclo | R7 | Revisión del código (la desconexión del sensor *no* provoca este error: se lee flotante); la línea `ERR` se prueba como fixture sintético en T11 |

## Fase 2 — Herramientas de verificación automática

| # | Tarea | Entregable / definición de hecho | Cubre | Prueba de la tarea |
|---|-------|----------------------------------|-------|--------------------|
| T11 | `check_capture.py` — núcleo | Parser regex estricto, tolera solo el banner; cadencia (A3), formato (A4), coherencia estado↔`v` y recomputo del cm (A7); salida `PASS/FAIL` y exit ≠ 0 | A3, A4, A7 | Fixtures sintéticos: log válido → PASS; formato roto, `OUT` con `v>400`, cm descuadrado y línea `ERR_ADC` válida → cada caso da el veredicto esperado |
| T12 | `check_capture.py` — estadísticas | Modo *fixed* (descarta 2 s; mediana/mín/máx/pico a pico), modo `--compare` por distancias, modo *step* (bandas ±100 mV, tiempo de transición) | A5, A6, A9, A12 | Fixtures sintéticos con valores conocidos: el pico a pico, el orden de medianas y el tiempo de escalón calculados coinciden con los sembrados |

## Fase 3 — Pruebas en banco y cierre

| # | Tarea | Entregable / definición de hecho | Cubre | Prueba de la tarea |
|---|-------|----------------------------------|-------|--------------------|
| T13 | Grabación y arranque formal | Compilar, grabar por BOOTSEL/UF2, `capture.py --wait-port` + reconectar USB | **A2** | `captures/boot.log`: banner presente y primer valor filtrado y estable |
| T14 | Captura fija a 30 cm (12 s) | Blanco mate perpendicular a 30 cm; análisis con T11+T12 | **A3, A4, A6, A7** | Checker en modo *fixed*: 9–11 líneas/s, 0 líneas fuera de patrón, pico a pico ≤50 mV tras 2 s, cm recomputado ±1 cm |
| T15 | Capturas a distancias conocidas | 15/20/40/60/80 cm (6 s cada una tras ≥2 s de asentamiento), reutilizando la de 30 cm; cinta desde la cara del sensor | **A5, A12** | `--compare`: medianas de `v` estrictamente decrecientes con la distancia; ficheros `dist{15,20,30,40,60,80}.log` guardados y reutilizables para calibrar |
| T16 | Casos límite | Sin blanco (4 s) y blanco a 8–10 cm (4 s) | **A8** (+A7) | `no-target.log` todo `OUT` con `v≤400 mV`; `close10.log` con correspondencia `TOO_CLOSE`⇔`v≥2300 mV`; si a 8 cm `v` baja (no monotonicidad), se anota como limitación |
| T17 | Respuesta a escalón | Captura continua: 3 s estable a 20 cm → mover a 60 cm → 4 s estable | **A9** | Checker modo *step*: transición entre bandas ≤1000 ms |
| T18 | Robustez y LED | Cerrar el terminal 3 s y reabrirlo con la Pico en marcha; retirar el blanco de golpe; observar el LED durante T13–T18 | **A10, A11** | Sin cuelgue ni reinicio (`t=` continúa en la segunda captura, no vuelve a 0) y LED integrado apagado en todo momento |
| T19 | Registro y veredicto | Rellenar `001-mvp/tests/RESULTS.md` (A1–A12: método, valores, evidencia, veredicto); puerta de etapa | **A1–A12** | Etapa superada si A1–A11 cumplen y A12 queda archivada; si A6 falla, registrar dispersión real, ajustar α y repetir T14 (+T15/T17 como regresión) |

---

## Cobertura de requisitos (R) por tarea

| Req. | Tareas | Req. | Tareas |
|------|--------|------|--------|
| R1 Arranque | T07 → prueba en T13 | R6 Cm/estados | T09 → T11, T14, T16 |
| R2 Muestreo/DT | T01, T04, T05 | R7 Error ADC | T10 → fixture en T11 |
| R3 Filtrado | T07 → T14, T17 | R8 Sin LED | T01 (sin GPIO) → T18 |
| R4 Consola 10 Hz | T08 → T14 | R9 Constantes documentadas | T05–T09 (cada conversión con su comentario) |
| R5 Conversión mV | T06 → T14 | | |

## Cobertura de aceptación (A) por tarea

| Criterio | Tareas de prueba |
|----------|------------------|
| A1 Eléctrica | T03 (puerta), registro en T19 |
| A2 Arranque | T07 (comportamiento), T13 (formal) |
| A3 Cadencia | T08, T11, T14 |
| A4 Formato | T08, T11, T14 |
| A5 Monotonía | T12 (`--compare`), T15 |
| A6 Estabilidad | T07, T12, T14 |
| A7 Consistencia cm | T09, T11, T14, T16 |
| A8 Estados límite | T09, T16 |
| A9 Escalón | T07, T12, T17 |
| A10 Robustez | T18 |
| A11 Sin LED | T01 (sin GPIO), T18 (observación en T13–T18) |
| A12 Datos calibración | T12, T15 |

## Orden y bloqueos

1. **T03 es puerta dura eléctrica**: si GP26 supera 3,3 V, no se alimenta el sensor (T05+) hasta corregirlo.
2. **T11/T12 deben estar verdes con fixtures antes de gastar banco** en T14+.
3. **Regresión mínima** tras cualquier corrección posterior a T14: repetir T14 + T15 + T17; si cambia el cableado, repetir además T03.
4. La etapa se da por cerrada en **T19**, con `RESULTS.md` completo (método, valores medidos, fichero de evidencia y veredicto por criterio) y los `.log` de T15 archivados para la calibración siguiente.
