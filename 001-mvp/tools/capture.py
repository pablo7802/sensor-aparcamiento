#!/usr/bin/env python3
"""Grabador de consola serie para las pruebas de la etapa 001-mvp.

Abre un puerto serie (USB CDC de la Pico: /dev/ttyACMn) y vuelca cada
línea recibida a un fichero .log, con flush por línea, para que el
verificador (check_capture.py) pueda analizarla después.

Ejemplos:
    # Captura de 12 s a 30 cm
    python3 capture.py --port /dev/ttyACM0 --out captures/fixed30.log --seconds 12

    # Esperar a que la Pico aparezca (capturar el banner tras enchufar)
    python3 capture.py --port /dev/ttyACM0 --out captures/boot.log --wait-port

Sin --seconds la captura termina con Ctrl-C.
"""

import argparse
import sys
import time
from pathlib import Path

import serial


def open_port(args):
    """Abre el puerto serie; reintenta si se pide --wait-port."""
    deadline = time.monotonic() + args.wait_timeout if args.wait_port else None
    while True:
        try:
            return serial.Serial(args.port, baudrate=args.baud, timeout=0.2)
        except (serial.SerialException, OSError) as exc:
            if deadline is not None and time.monotonic() < deadline:
                time.sleep(0.25)
                continue
            print(f"error: cannot open port {args.port}: {exc}", file=sys.stderr)
            raise SystemExit(2)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Capture serial console lines to a .log file."
    )
    parser.add_argument(
        "--port", default="/dev/ttyACM0", help="serial port (default: %(default)s)"
    )
    parser.add_argument(
        "--baud", type=int, default=115200, help="baud rate (default: %(default)s)"
    )
    parser.add_argument(
        "--out", required=True, help="output .log file (parent dirs are created)"
    )
    parser.add_argument(
        "--seconds",
        type=float,
        default=None,
        help="stop after N seconds (default: until Ctrl-C)",
    )
    parser.add_argument(
        "--wait-port",
        action="store_true",
        help="retry opening the port until it appears (boot capture)",
    )
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=30.0,
        help="seconds to wait for the port with --wait-port (default: %(default)s)",
    )
    args = parser.parse_args(argv)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ser = open_port(args)
    lines = 0
    started = time.monotonic()
    try:
        with open(out_path, "w", encoding="utf-8") as out:
            while True:
                if args.seconds is not None and time.monotonic() - started >= args.seconds:
                    break
                raw = ser.readline()
                if not raw:
                    continue
                out.write(raw.decode("utf-8", errors="replace").rstrip("\r\n") + "\n")
                out.flush()
                lines += 1
    except KeyboardInterrupt:
        print("capture stopped by user", file=sys.stderr)
    finally:
        ser.close()

    print(f"captured {lines} lines -> {out_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
