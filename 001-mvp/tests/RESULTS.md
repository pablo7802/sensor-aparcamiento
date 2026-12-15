# Resultados 001 — Etapa 1: lectura del sensor en consola

Registro de pruebas de la etapa (se completa por criterio A1–A12 según la
SPEC §4; veredicto y evidencia por tarea). Las tareas T01, T02, T04–T10
se implementaron sin hardware conectado: lo que exige Pico/sensor queda
marcado **PENDIENTE** hasta la sesión de banco. Regresión en PC:
`bash tests/run_all.sh` (unitarios + build), exit 0.

**Veredicto global (T19, provisional): ⏳ ETAPA NO CERRADA.** El código y
las herramientas están completos y verificados en PC/sintético; falta la
evidencia de banco (A1 primero, después las capturas T13–T18). No se
declara PASS la etapa hasta disponer de esos `.log` y de las medidas.

| Tarea | Criterio | Resultado | Evidencia / valor medido |
|-------|----------|-----------|--------------------------|
| T01 Esqueleto app | — | ✅ PASS (en PC) | `tests/check_build.sh` exit 0: build limpio, `build/001-mvp/zephyr/zephyr.uf2` generado (109 568 bytes con T06–T10) |
| T02 `capture.py` | — | ✅ PASS (en PC) | `tests/test_capture.py`: 3/3 tests OK (help, puerto ausente sin traceback, captura real vía PTY) |
| T03 Montaje/eléctrica | **A1** | ⏳ PENDIENTE hardware | Requiere Pico+sensor, divisor montado y multímetro: VCC sensor 4,5–5,5 V y GP26 ≤3,3 V (sin blanco, a 10 cm, a ~5 cm). **Puerta dura antes de T05 en hardware** |
| T04 Overlay ADC | R2 | ✅ PASS (en PC) | `zephyr.dts` generado: `io-channels = < &adc 0x0 >` desde `boards/rpi_pico.overlay`; canal 0 con ganancia 1, REF_INTERNAL, 12 bits |
| T05 Setup ADC + `raw` | R2 | ✅ código compila · ⏳ PENDIENTE hardware | Build sin errores (setup + `adc_read_dt` cada 50 ms, `raw=%u`); falta captura en placa: `raw` en 0–4095 respondiendo al blanco |
| T06 Conversión mV | R5 | ✅ código compila · ⏳ PENDIENTE hardware | `adc_raw_to_millivolts_dt` ×2 en `read_sensor_mv()`; falta contraste con multímetro en GP26 (±10 %) en banco |
| T07 Arranque + filtro | R1, R3 | ✅ código compila · ⏳ PENDIENTE hardware | Banner exacto, `k_sleep(100 ms)`, descarte de 1ª muestra, filtro inicializado con la 1ª válida; mediana3+EMA (3/10) entera. Falta captura de arranque en placa (formal en T13) |
| T08 Cadencia/formato | R4 | ✅ código compila · ⏳ PENDIENTE hardware | Muestreo 50 ms, impresión cada 2 muestras, `t=` con `k_uptime_get()`. Falta captura de 12 s (formal en T14) |
| T09 Clasificación/cm | R6 | ✅ código compila · ⏳ PENDIENTE hardware | Umbrales 400/2300 mV y `27.86·pow(V,-1.15)` solo en rango válido (guarda `v≤0` vía OUT). Sanidad aritmética: 400 mV→79,9 cm, 1204 mV→22,5 cm, 2299 mV→10,7 cm. Falta captura en las tres zonas |
| T10 Error ADC | R7 | ✅ código compila · ✅ fixture sintético · ⏳ error real no inducido | Línea `t=… raw=ERR v=ERR d=ERR_ADC` inmediata, sin tocar el filtro y con reintento; el fixture ERR de T11 pasa; desconectar el sensor no provoca este error (lectura flotante) |
| T11 Verificador núcleo | A3, A4, A7 | ✅ PASS (PC/sintético) | `test_check_capture.py`: formato roto→FAIL A4, OUT incoherente→FAIL A7, cm descuadrado→FAIL A7, línea `ERR_ADC` válida→PASS; log válido→PASS |
| T12 Verificador estadísticas | A5, A6, A9, A12 | ✅ PASS (PC/sintético) | Fixtures: fixed inestable→FAIL A6, `--compare` monótono/no monótono→PASS/FAIL A5, escalón sintético→PASS A9 en ≤1 s, no-target/close→PASS A8 |
| T13 Arranque formal | A2 | ⏳ PENDIENTE hardware | Procedimiento preparado en `tools/bench_captures.sh` (`--dry-run` verificado); falta `captures/boot.log` en placa |
| T14 Fija 30 cm | A3, A4, A6, A7 | ⏳ PENDIENTE hardware | Comando preparado (`fixed30.log` 12 s + checker `--mode fixed`); sin captura real todavía |
| T15 Distancias conocidas | A5, A12 | ⏳ PENDIENTE hardware | Comandos preparados para dist15/20/40/60/80 + `--compare` con fixed30 como dist30; sin capturas reales todavía |
| T16 Casos límite | A8 (+A7) | ⏳ PENDIENTE hardware · procedimiento listo | `bench_captures.sh --extended`: `no-target.log` 4 s (modo no-target) y `close10.log` 4 s a 8–10 cm (modo close); dry-run verificado |
| T17 Escalón | A9 | ⏳ PENDIENTE hardware · procedimiento listo | Captura manual `step.log` (3 s estable a 20 cm → mover a 60 cm → 4 s estable, Ctrl-C) + checker `--mode step`; dry-run verificado |
| T18 Robustez/LED | A10, A11 | ⏳ PENDIENTE hardware · checklist listo | Manual: cerrar/reabrir terminal sin desenchufar (t= continúa), retirar blanco de golpe, LED apagado durante T13–T18; instrucciones impresas por el script |
| T19 Cierre | A1–A12 | ⏳ Registro actualizado · veredicto pendiente | Este fichero es el registro vivo: veredicto por criterio abajo. La etapa **no** se cierra hasta tener evidencias de banco |

## Veredicto formal por criterio (a la fecha, sin hardware)

| Criterio | PC/sintético | Banco (formal) | Pendiente para cerrar |
|----------|--------------|----------------|------------------------|
| A1 Eléctrica | — | ⏳ | Medidas T03 con multímetro (puerta previa) |
| A2 Arranque | ✅ código (banner/filtro) | ⏳ | `boot.log` real (T13) |
| A3 Cadencia | ✅ sintético (fixed) | ⏳ | `fixed30.log` real (T14) |
| A4 Formato | ✅ sintético | ⏳ | ídem (T14) |
| A5 Monotonía | ✅ sintético (compare) | ⏳ | dist20/40/80 reales (T15) |
| A6 Estabilidad | ✅ sintético (pp≤50) | ⏳ | `fixed30.log` real (T14) |
| A7 Consistencia cm | ✅ sintético | ⏳ | Recomputo sobre capturas reales (T14/T16) |
| A8 Estados límite | ✅ sintético | ⏳ | `no-target.log` + `close10.log` (T16) |
| A9 Escalón | ✅ sintético | ⏳ | `step.log` real (T17) |
| A10 Robustez | — | ⏳ | Checklist manual T18 |
| A11 Sin LED | ✅ sin GPIO en código | ⏳ | Observación en banco T13–T18 |
| A12 Datos | ✅ sintético (compare) | ⏳ | dist{15,20,30,40,60,80}.log reales (T15) |

## Pendiente de hardware (sesión de banco)

1. **A1 (T03):** montar divisor 10 kΩ/10 kΩ + 100 nF, medir con multímetro
   VCC del sensor y tensión en GP26 (sin blanco, 10 cm, ~5 cm). Anotar aquí.
2. **T05–T10 en placa:** grabar el `.uf2` actual (BOOTSEL) y capturar:
   arranque (banner + primer `v` sin rampa), blanco fijo (cadencia ~10 Hz
   y formato `t=/raw=/v=/d=`), sin blanco (`OUT`), blanco pegado
   (`TOO_CLOSE`) y contraste `v/2` con multímetro en GP26.
3. Ejecutar `bash tools/bench_captures.sh --extended` (o a mano):
   boot.log (T13), fixed30.log 12 s (T14), dist{15,20,40,60,80}.log (T15),
   no-target.log + close10.log (T16) y step.log manual (T17),
   analizando cada captura con `check_capture.py`.
4. **T18 manual:** con captura en marcha, cerrar el terminal 3 s y
   reabrirlo sin desenchufar (comprobar que `t=` continúa), retirar el
   blanco de golpe y confirmar LED apagado durante toda la sesión.
5. **T19:** volcar valores y veredictos A1–A12 en la tabla de arriba y
   solo entonces declarar la etapa cerrada (o abrir corrección/regresión:
   repetir al menos T14+T15+T17 si hubo cambios de código).
