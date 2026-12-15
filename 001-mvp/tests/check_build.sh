#!/usr/bin/env bash
# Verificación de build y Devicetree para la etapa 001-mvp (T01, T04, T05).
# Compila con el workspace Zephyr local, comprueba que el overlay ADC se
# aplicó en el Devicetree generado, que el .uf2 existe y que el código
# no toca GPIO (R8). No requiere hardware.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_DIR="$(cd "${APP_DIR}/.." && pwd)"
WORKSPACE="${ZEPHYR_WORKSPACE:-${HOME}/zephyrproject}"
WEST="${WEST:-${WORKSPACE}/.venv/bin/west}"
BUILD_DIR="${REPO_DIR}/build/001-mvp"
BOARD="rpi_pico/rp2040"

echo ">> west build -b ${BOARD} -S cdc-acm-console (app: ${APP_DIR})"
(cd "${WORKSPACE}" && "${WEST}" build -b "${BOARD}" -S cdc-acm-console \
    -p auto -d "${BUILD_DIR}" "${APP_DIR}")

UF2="${BUILD_DIR}/zephyr/zephyr.uf2"
test -s "${UF2}"
echo "PASS uf2 existe: ${UF2}"

DTS="${BUILD_DIR}/zephyr/zephyr.dts"
grep -Eq "io-channels = < *&adc 0x0 *>" "${DTS}"
echo "PASS overlay ADC aplicado (io-channels = <&adc 0> en zephyr.dts)"

grep -A8 "channel@0" "${DTS}" | grep -q 'zephyr,gain = "ADC_GAIN_1"'
grep -A8 "channel@0" "${DTS}" | grep -q 'zephyr,reference = "ADC_REF_INTERNAL"'
grep -A8 "channel@0" "${DTS}" | grep -q "zephyr,resolution = < 0xc >"
echo "PASS canal 0: ganancia 1, referencia interna, 12 bits"

grep -A8 "channel@0" "${DTS}" | grep -Eq "reg = < *0x0 *>"
echo "PASS canal ADC 0 presente en el Devicetree generado"

if grep -qi "gpio" "${APP_DIR}/src/main.c"; then
    echo "FAIL src/main.c no debe contener código GPIO en esta etapa (R8)"
    exit 1
fi
echo "PASS sin código GPIO en src/main.c (R8)"

# Chequeos estáticos del firmware T06-T10 (el comportamiento en placa
# se verifica en las capturas de T13-T17; aquí solo presencia de las
# piezas exigidas por la SPEC, como regresión rápida en PC).
MAIN="${APP_DIR}/src/main.c"
grep -q "adc_raw_to_millivolts_dt" "${MAIN}"
grep -q "DIVISOR_FACTOR_NUM" "${MAIN}"
echo "PASS conversión a mV referidos al sensor (T06/R5)"
grep -q "SHARP 2Y0A21 - etapa lectura en consola" "${MAIN}"
grep -q "median3" "${MAIN}"
grep -q "STARTUP_DELAY_MS" "${MAIN}"
echo "PASS banner, arranque y filtro mediana3+EMA (T07/R1/R3)"
grep -q "k_uptime_get" "${MAIN}"
grep -q "PRINT_EVERY_N_SAMPLES" "${MAIN}"
echo "PASS cadencia de impresión con t= (T08/R4)"
grep -q "OUT_MAX_MV" "${MAIN}"
grep -q "TOO_CLOSE_MIN_MV" "${MAIN}"
grep -q "pow" "${MAIN}"
echo "PASS clasificación por umbrales y fórmula cm (T09/R6)"
grep -q "d=ERR_ADC" "${MAIN}"
echo "PASS línea de error ERR_ADC (T10/R7)"

echo "check_build: OK"
