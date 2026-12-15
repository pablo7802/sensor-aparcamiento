# Sensor de aparcamiento

Sensor de distancia con **SHARP 2Y0A21** sobre **Raspberry Pi Pico
(RP2040)**, firmware en **C** con **Zephyr RTOS**. Desarrollo por etapas
autónomas y compilables, cada una con su especificación y su app.

## Estructura

```text
sensor-aparcamiento/
├── specs/                  # documentación del proyecto
│   ├── CONSTITUTION.md     # decisiones de arquitectura v1
│   ├── ROADMAP.md          # alcance final (laboratorio) y etapas previstas
│   └── 001-mvp/            # etapa 1: lectura del sensor en consola
│       ├── SPEC.md
│       ├── PLAN.md
│       └── TASKS.md
├── 001-mvp/                # app Zephyr de la etapa 1
│   ├── CMakeLists.txt
│   ├── prj.conf
│   ├── boards/             # overlay ADC0/GP26
│   ├── src/main.c          # firmware: ADC + filtro + consola 10 Hz
│   ├── tools/              # capture.py, check_capture.py, bench_captures.sh
│   ├── captures/           # evidencia de banco (.log)
│   └── tests/              # run_all.sh, check_build.sh, RESULTADOS
└── 002-<siguiente>/        # etapas futuras (calibración, LED…)
```

## Estado

- **Etapa 001-mvp: código y herramientas completos; pendiente la
  sesión de banco** (puerta eléctrica A1 y capturas T13–T18).
  Detalle y veredictos en `001-mvp/tests/RESULTS.md`.
- Siguiente etapa prevista tras cerrar 001: **calibración** tensión→cm
  con las capturas de distancias conocidas.
- **Alcance final: solo laboratorio**, con un único sensor y aviso por
  LED (sin buzzer, sin multi-sensor ni vehículo) — ver
  [`specs/ROADMAP.md`](specs/ROADMAP.md).

## Compilar y probar (sin hardware)

Desde el workspace Zephyr local:

```bash
cd <workspace>/zephyrproject
.venv/bin/west build -b rpi_pico/rp2040 -S cdc-acm-console -p auto \
    -d ../sensor-aparcamiento/build/001-mvp \
    ../sensor-aparcamiento/001-mvp
# Grabar: BOOTSEL + copiar build/001-mvp/zephyr/zephyr.uf2
```

Regresión en PC (tests de herramientas + build + chequeos DTS):

```bash
cd 001-mvp
bash tests/run_all.sh
```

## Banco

Con la Pico grabada y el sensor montado (divisor 10 kΩ/10 kΩ → GP26,
verificar A1 con multímetro antes de alimentar):

```bash
cd 001-mvp
bash tools/bench_captures.sh --extended   # T13–T17 guiadas; T18 manual
```

Cada captura se analiza con `tools/check_capture.py`; los resultados se
registran en `001-mvp/tests/RESULTS.md`.
