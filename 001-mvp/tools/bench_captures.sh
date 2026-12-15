#!/usr/bin/env bash
# Capturas de banco guiadas para T13 (boot), T14 (fija 30 cm),
# T15 (distancias conocidas) y, con --extended, T16 (límites) y
# T17 (escalón) de la etapa 001-mvp. T18 (robustez/LED) es manual:
# el script imprime sus instrucciones al final.
#
# Requiere la sesión de banco real: Pico grabada con el .uf2 actual,
# sensor montado con divisor y puerta A1 superada (RESULTS.md).
# Uso:
#   bash tools/bench_captures.sh [--port /dev/ttyACM0] [--extended] [--dry-run]
# --dry-run imprime los comandos sin ejecutarlos ni preguntar nada.
set -euo pipefail

PORT="/dev/ttyACM0"
DRY_RUN=0
EXTENDED=0
while [ $# -gt 0 ]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --extended) EXTENDED=1; shift ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help)
            echo "Uso: bash tools/bench_captures.sh [--port /dev/ttyACM0] [--extended] [--dry-run]"
            exit 0 ;;
        *) echo "error: opción desconocida: $1" >&2; exit 2 ;;
    esac
done

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${APP_DIR}"

run() {
    if [ "${DRY_RUN}" -eq 1 ]; then
        echo "+ $*"
    else
        "$@"
    fi
}

prompt() {
    if [ "${DRY_RUN}" -eq 0 ]; then
        printf '\n>>> %s\n>>> ENTER para continuar... ' "$1"
        read -r _
    else
        echo ">>> $1"
    fi
}

cap() { # cap <fichero> <segundos-extra...>
    local out="$1"; shift
    run python3 tools/capture.py --port "${PORT}" --out "${out}" "$@"
}

prompt "T13 boot: lanza la captura y reconecta el USB de la Pico para ver el banner; Ctrl-C tras ~10 líneas"
cap captures/boot.log --wait-port

prompt "T14: coloca el blanco mate y perpendicular a 30 cm y espera 2 s"
cap captures/fixed30.log --seconds 12
run python3 tools/check_capture.py captures/fixed30.log --mode fixed --skip-s 2

for dist in 15 20 40 60 80; do
    prompt "T15: coloca el blanco a ${dist} cm (cinta desde la cara del sensor) y espera 2 s"
    cap "captures/dist${dist}.log" --seconds 6
done

run python3 tools/check_capture.py --compare \
    15:captures/dist15.log \
    20:captures/dist20.log \
    30:captures/fixed30.log \
    40:captures/dist40.log \
    60:captures/dist60.log \
    80:captures/dist80.log \
    --skip-s 2

if [ "${EXTENDED}" -eq 1 ]; then
    prompt "T16 sin blanco: retira el blanco (>1 m o espacio abierto)"
    cap captures/no-target.log --seconds 4
    run python3 tools/check_capture.py captures/no-target.log --mode no-target

    prompt "T16 cerca: coloca el blanco a 8-10 cm sin tocar el sensor"
    cap captures/close10.log --seconds 4
    run python3 tools/check_capture.py captures/close10.log --mode close

    prompt "T17 escalon: la captura es MANUAL. Deja el blanco estable a 20 cm, ENTER, mueve a 60 cm, espera 4 s y Ctrl-C"
    cap captures/step.log
    run python3 tools/check_capture.py captures/step.log --mode step
fi

echo ">> T18 manual (sin script): con una captura en marcha, cierra el terminal 3 s y reábrelo;"
echo ">> retira el blanco de golpe; verifica que t= continua (sin reinicio) y que el LED sigue apagado (A10/A11)."
echo ">> Desenchufar el USB reinicia la Pico: anotarlo aparte, no cuenta como fallo de A10."
echo "Capturas terminadas. Revisar evidencias con check_capture.py y anotar en tests/RESULTS.md."
