#!/usr/bin/env bash
# Regresión completa en PC de la etapa 001-mvp:
# 1) tests unitarios de herramientas (capture.py, check_capture.py,
#    bench_captures.sh en seco) con fixtures sintéticos.
# 2) build de firmware y chequeos estáticos/DTS (check_build.sh).
# No requiere hardware; las pruebas en banco T13-T18 van aparte.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${APP_DIR}"

echo "== tests de herramientas =="
python3 -m unittest discover -s tests -v

echo "== build de firmware =="
bash tests/check_build.sh

echo "run_all: OK"
