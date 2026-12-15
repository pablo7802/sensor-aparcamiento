# Plan 001 — Etapa 1: solución sencilla y ejecución de pruebas

**Estado:** Aprobado · 2026-12-15
**Especificación:** [`SPEC.md`](SPEC.md) · **Constitución:** [`../CONSTITUTION.md`](../CONSTITUTION.md)
**Plataforma:** Raspberry Pi Pico (RP2040) + Zephyr RTOS + C
**Sensor:** SHARP 2Y0A21 F 4X B (versión analógica GP2Y0A21YK0F)

> Diseño de implementación de la especificación 001 (lectura del sensor
> en consola: raw + mV + cm aprox., filtrada a 10 Hz, estados
> `OUT`/`TOO_CLOSE`, sin LED) y procedimiento para comprobar los
> criterios de aceptación A1–A12 ejecutando las pruebas en banco.

---

## 1. Idea en una frase

Una aplicación Zephyr mínima —**un solo `main.c`**, sin hilos, sin módulos
propios y sin LED— construida copiando los patrones ya probados en el
entorno local: el ejemplo oficial `adc_dt` para el ADC y el *snippet*
`cdc-acm-console` para la consola USB.

## 2. Estructura: un `src/` por etapa

Cada etapa es una aplicación Zephyr autónoma y compilable por sí sola, en
la raíz del proyecto y en paralelo a su especificación. Es la estructura
estándar de Zephyr (como las muestras oficiales): `CMakeLists.txt` y
`prj.conf` en la raíz de la app y el código en `src/main.c`.
Se descarta un `src/` global compartido (mezclaría etapas), la raíz
absoluta `/src` (no portable; no existe en esta máquina) y guardar código
dentro de `specs/` (mezcla documentación con implementación).

```text
sensor-aparcamiento/
├── specs/                          # documentación
│   ├── CONSTITUTION.md
│   └── 001-mvp/
│       ├── SPEC.md
│       └── PLAN.md                 # este documento
├── 001-mvp/                        # ← app Zephyr de la etapa 1 (raíz de la app)
│   ├── CMakeLists.txt              # target_sources(app PRIVATE src/main.c)
│   ├── prj.conf                    # CONFIG_ADC=y, CONFIG_PRINTK=y
│   ├── boards/
│   │   └── rpi_pico.overlay        # canal ADC0/GP26
│   ├── src/
│   │   └── main.c                  # único fuente C (~180 líneas)
│   ├── tools/
│   │   ├── capture.py              # grabador de consola → fichero .log
│   │   └── check_capture.py        # verificador de criterios sobre los .log
│   ├── captures/                   # evidencia de las pruebas (.log)
│   └── tests/
│       └── RESULTS.md              # resultados A1–A12 con valores medidos
├── 002-<siguiente>/                # app de la etapa siguiente, ídem
│   └── src/main.c
└── build/
    └── 001-mvp/                    # artefactos generados de cada etapa
```

Cada etapa siguiente (`002-…`, …) tendrá su propia carpeta-app, construida
a partir de la anterior, con su `src/main.c`, sus herramientas y su
evidencia; sin código compartido hasta que una etapa futura justifique
extraerlo.

## 3. Devicetree: dos piezas ya probadas, cero inventiva

1. **Consola USB** — la aporta el *snippet* al compilar
   (`west build -S cdc-acm-console`): overlay con
   `chosen zephyr,console = &cdc_acm_uart0` sobre `&zephyr_udc0` y la
   configuración USB CDC. No se duplica nada en `prj.conf`.
2. **ADC** — overlay de la app idéntico al del ejemplo oficial
   `adc_dt/boards/rpi_pico.overlay` (Zephyr 4.5 local):

```dts
/ {
    zephyr,user {
        io-channels = <&adc 0>;
    };
};

&adc {
    #address-cells = <1>;
    #size-cells = <0>;

    channel@0 {
        reg = <0>;
        zephyr,gain = "ADC_GAIN_1";
        zephyr,reference = "ADC_REF_INTERNAL";
        zephyr,acquisition-time = <ADC_ACQ_TIME_DEFAULT>;
        zephyr,resolution = <12>;
    };
};
```

La placa ya selecciona por defecto el *pinctrl* del ADC (incluye GP26),
así que no hay que tocar pines. **Primera comprobación tras compilar:**
que el `zephyr.dts` generado contiene `io-channels = <&adc 0>`; si el
overlay no se aplicara, se renombra a `boards/rpi_pico_rp2040.overlay`.

`prj.conf` mínimo: `CONFIG_ADC=y` y `CONFIG_PRINTK=y` (el snippet añade
serie/consola/USB). Sin shell ni logging que ensucie la salida.

## 4. `src/main.c`: flujo completo

```text
main()
 ├─ spec = ADC_DT_SPEC_GET_BY_IDX(zephyr_user, 0)       // canal único
 ├─ adc_is_ready_dt / adc_channel_setup_dt              // si falla: FATAL + bucle con sleep
 ├─ adc_sequence_init_dt                                // buffer único, reutilizado
 ├─ printk(banner ×2)
 ├─ k_sleep(100 ms); leer y descartar 1 muestra         // R1
 ├─ leer 1 muestra → inicializar filtro con ella        // sin rampa desde 0
 └─ while (1) {
      err = adc_read_dt()
      si err → printk línea ERR_ADC (inmediata)          // R7
      si ok  → pin_mv = adc_raw_to_millivolts_dt()
               v_sensor = pin_mv × 2                     // divisor, único sitio (R5)
               v_filt = median3+EMA(v_sensor)            // R3, aritmética entera
      cada 2ª muestra (100 ms) → printk línea            // R4
      k_sleep(50 ms)
    }
```

Detalles que lo mantienen sencillo y robusto:

- **Todo entero** en filtrado y clasificación; solo el cm usa `pow()`
  (una vez cada 100 ms y sin imprimir flotantes: no hace falta
  `CONFIG_CBPRINTF_FP_SUPPORT`).
- Filtro: historia de 3 tensiones, mediana por ordenación y EMA
  `(3·mediana + 7·EMA)/10`. Al inicializar, historia y EMA parten de la
  primera muestra válida.
- Clasificación sobre `v_filt`: `≤400 mV → OUT`, `≥2300 mV → TOO_CLOSE`;
  en el resto, `d = (int)(27.86·pow(v/1000.0, -1.15) + 0.5)` cm.
  Si `v ≤ 0` nunca se calcula (R6).
- Sin espera de DTR ni de terminal: si la consola no está abierta, como
  mucho se pierden líneas (patrón ya usado en la app local `consola`).
  La robustez ante el cierre del terminal se *demuestra* en A10.
- Sin LED: no hay código GPIO; el LED integrado ni se configura (R8).
- Constantes agrupadas arriba con comentarios de origen (R9): periodos
  (50 ms / 2), α = 3/10, factor de divisor ×2, umbrales 400/2300 mV y
  coeficientes 27.86 / −1.15.

### Compilación y grabación (sin herramientas nuevas)

En este PC no hay `picotool` ni `openocd`, así que se usa el método
BOOTSEL, el más simple:

```bash
cd /home/pablo/zephyrproject
.venv/bin/west build -b rpi_pico/rp2040 -S cdc-acm-console -p auto \
    -d /home/pablo/sensor-aparcamiento/build/001-mvp \
    /home/pablo/sensor-aparcamiento/001-mvp
# Grabar: Pico en BOOTSEL (botón + USB) → copiar
# build/001-mvp/zephyr/zephyr.uf2 a la unidad RP2040; la placa se reinicia sola.
```

## 5. Herramientas de prueba

Dos scripts pequeños (`pyserial` 3.5 ya está instalado en este PC):

### 5.1 `001-mvp/tools/capture.py` — grabador de consola

- Abre el puerto (`/dev/ttyACM0` por defecto; se confirma con
  `ls /dev/ttyACM*` tras enchufar la Pico) y escribe cada línea recibida
  en el `.log` indicado, con *flush* por línea.
- `--seconds N`: parada automática para capturas temporizadas.
- `--wait-port`: espera a que aparezca el puerto (ideal para capturar el
  banner enchufando tras lanzar la captura).
- Sin `--seconds`: parada manual con Ctrl-C (cierra el puerto al salir).

### 5.2 `001-mvp/tools/check_capture.py` — verificador (solo stdlib)

Opera sobre `.log` ya grabados. Por captura verifica y reporta:

- **A4:** regex estricta
  `^t=(\d+)ms raw=(\d+|ERR) v=(\d+|ERR)mV d=(\d+cm|OUT|TOO_CLOSE|ERR_ADC)$`;
  solo se toleran fuera de patrón las 2 líneas exactas del banner.
- **A3:** cadencia: nº de líneas y media entre primer y último `t=`
  (aceptar 9–11 líneas/s), más mediana de Δt.
- **A7:** recomputa el cm desde `v` con la fórmula provisional (exigir
  el `d` impreso ±1 cm) y la coherencia de estados
  (`OUT` ⇔ `v≤400`, `TOO_CLOSE` ⇔ `v≥2300`, líneas `ERR` completas).
- **A6:** tras descartar los primeros 2 s (por `t`), estadísticas de
  `v`: mediana, mín, máx y pico a pico (aceptar ≤50 mV).
- **A5/A12:** modo comparativo con varios ficheros etiquetados por
  distancia (`--compare 20:captures/dist20.log 40:… 80:…`): imprime la
  mediana de `v` por distancia y exige decrecimiento estricto al crecer
  la distancia.
- **A9:** modo *step*: con la captura empezando estable a 20 cm y
  terminando estable a 60 cm, toma como bandas inicial/final la mediana
  de `v` de los primeros/últimos 2 s ±100 mV y mide desde la última
  línea en banda inicial hasta la primera línea en banda final sostenida
  (exigir ≤1000 ms).

Salida: una línea `PASS/FAIL` por comprobación, con los valores medidos,
y código de salida ≠ 0 si algo falla (los números se copian a
`tests/RESULTS.md`).

## 6. Procedimiento de ejecución (runbook)

**Fase 0 — Build y chequeos estáticos** *(sin hardware)*
`west build` limpio; en el `zephyr.dts` generado comprobar
`io-channels`, canal 0 (ganancia 1, REF_INTERNAL, 12 bits) y consola CDC
del snippet. Sin esto, no se sigue.

**Fase 1 — Eléctrica (A1), antes de fiarse del software**
Montaje: sensor VCC→VBUS, GND común, Vo→divisor 10 kΩ/10 kΩ→GP26,
100 nF a GND. Con multímetro: VCC en el conector del sensor (4,5–5,5 V) y
tensión en GP26 sin blanco, a 10 cm y acercando la mano a ~5 cm:
**nunca >3,3 V**. Anotar los tres valores. Si GP26 supera 3,3 V: parar y
revisar el divisor.

**Fase 2 — Grabación y arranque (A2)**
Grabar por BOOTSEL. Lanzar `capture.py --wait-port` y desenchufar/enchufar
el USB de la Pico (no hay botón de reset): el puerto aparece y la captura
recoge el banner desde el primer instante. Comprobar que el primer valor
ya viene filtrado (sin rampa desde 0).

**Fase 3 — Captura fija y formato (A3, A4, A6, A7)**
Blanco mate y perpendicular a **30 cm**, captura de 12 s.
`check_capture.py --mode fixed --skip-s 2`: cadencia 10 Hz, formato sin
líneas extrañas, `v` pico a pico ≤50 mV tras el asentamiento, y cm
recomputado coincidente en todas las líneas válidas.

**Fase 4 — Distancias conocidas (A5, A12)**
Para 15, 20, 40, 60 y 80 cm (el 30 ya está hecho): cinta desde la cara
frontal del sensor al plano del blanco, blanco grande y mate,
perpendicular; esperar ≥2 s con el blanco quieto y capturar 6 s.
Comparar medianas con `--compare`: `v` debe decrecer al aumentar la
distancia. (A 80 cm puede salir `OUT`; se juzga la mediana de `v`, no
el cm.)

**Fase 5 — Estados límite (A8)**
a) Sin blanco: retirar el blanco >1 m o apuntar a espacio abierto, 4 s →
todo `OUT` con `v≤400 mV`.
b) Cerca: blanco a 8–10 cm, 4 s → se verifica la correspondencia línea a
línea (`TOO_CLOSE` ⇔ `v≥2300 mV`). Si a 8 cm la tensión *baja* por la no
monotonicidad del sensor, se anota como limitación observada, no como
fallo del código.

**Fase 6 — Escalón (A9)**
Captura continua: 3 s estable a 20 cm → mover el blanco a 60 cm → 4 s
estable. `check_capture.py --mode step` mide el tiempo de transición
entre bandas (≤1 s).

**Fase 7 — Robustez y LED (A10, A11)**
Con la captura en marcha: cerrar el terminal 3 s, reabrirlo y seguir
capturando; retirar el blanco de golpe. Se verifica que el sistema no se
cuelga ni reinicia (en la nueva captura, `t=` continúa, no vuelve a
valores pequeños) y que el LED integrado permanece apagado todo el rato.
Desenchufar el cable USB equivale a reinicio (banner y `t` desde cero):
se anota aparte y no cuenta como fallo de A10.

**Fase 8 — Registro**
Rellenar `001-mvp/tests/RESULTS.md`: por criterio A1–A12, método, valores
medidos (p. ej. «GP26@10 cm = 1,18 V», «pico a pico @30 cm = 23 mV»,
«mediana v: 20 cm→… mV»), fichero de evidencia y veredicto. Si A6 falla
por ruido, se registra la dispersión real y se decide el ajuste de α
antes de la etapa siguiente.

**Regresión tras cualquier cambio de código/configuración:** repetir al
menos Fase 0 + Fase 3 + Fase 4 (comparativa) + Fase 6. Si cambia el
cableado, repetir además la Fase 1.

## 7. Matriz criterio → prueba → evidencia

| Criterio | Prueba | Herramienta / evidencia | Umbral |
|----------|--------|------------------------|--------|
| A1 Eléctrica | Fase 1, multímetro | Valores anotados en `RESULTS.md` | VCC 4,5–5,5 V; GP26 ≤3,3 V siempre |
| A2 Arranque | Fase 2 | `captures/boot.log` (cabecera) | Banner visible; sin rampa desde 0 |
| A3 Cadencia | Fase 3 | `check_capture.py` sobre `fixed30.log` | 9–11 líneas/s según `t=` |
| A4 Formato | Fase 3 | `check_capture.py` (regex) | 0 líneas fuera de patrón salvo banner |
| A5 Monotonía | Fase 4 | `--compare` dist20/40/80 | Medianas `v` estrictamente decrecientes |
| A6 Estabilidad | Fase 3 | `check_capture.py --skip-s 2` | Pico a pico `v` ≤50 mV en 10 s @30 cm |
| A7 Consistencia cm | Fases 3–5 | `check_capture.py` (recálculo) | `d` impreso = recomputado ±1 cm |
| A8 Estados límite | Fase 5 | `no-target.log`, `close10.log` + checker | `OUT`⇔`v≤400`; `TOO_CLOSE`⇔`v≥2300` |
| A9 Escalón | Fase 6 | `check_capture.py --mode step` | Transición 20→60 cm ≤1000 ms |
| A10 Robustez | Fase 7 | Dos capturas antes/después; continuidad de `t=` | Sin cuelgue ni reinicio al cerrar/abrir terminal |
| A11 Sin LED | Fases 2–7 | Observación directa | LED integrado apagado en todo momento |
| A12 Datos calibración | Fase 4 | `captures/dist{15,20,30,40,60,80}.log` | Medianas estables por posición, reutilizables |

## 8. Trazabilidad

| Origen | Decisión reflejada en este plan |
|--------|---------------------------------|
| Especificación 001 §2 (R1–R9) | `main.c` único: arranque con descarte, muestreo 50 ms, mediana3+EMA, impresión 10 Hz, conversión única, estados por umbrales, sin LED |
| Especificación 001 §2.1 | Formato de líneas y banner que el verificador comprueba con regex |
| Especificación 001 §4 (A1–A12) | Fases 0–8 del runbook y matriz del §7 |
| Constitución §3 | Devicetree para el hardware, API ADC de Zephyr, hilo único con `k_sleep`; las capas completas se simplifican en esta etapa a funciones en un solo fichero |
| Constitución §4 | Muestreo 20 Hz alineado con la respuesta del sensor, filtrado mediana+EMA, conversión no lineal V→cm |
| Corrección de estructura | Un `src/` por etapa: la app vive en `001-mvp/` con su `src/main.c`; las etapas siguientes tendrán su propia carpeta-app |
