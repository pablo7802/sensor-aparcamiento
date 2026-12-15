#!/usr/bin/env python3
"""Verificador de capturas de consola de la etapa 001-mvp.

Analiza ficheros .log grabados con tools/capture.py y comprueba los
criterios de aceptación de la SPEC sobre ellos:

  A3 cadencia (~10 líneas/s)          --mode fixed
  A4 formato estricto de línea        (todos los modos)
  A5 monotonía entre distancias       --compare
  A6 estabilidad (pico a pico de v)   --mode fixed
  A7 coherencia estado<->v y cm      (todos los modos)
  A8 estados límite OUT/TOO_CLOSE     --mode no-target / close
  A9 escalón 20->60 cm                --mode step
  A12 medianas por distancia          --compare (salida informativa)

Ejemplos:
    python3 check_capture.py captures/fixed30.log --mode fixed --skip-s 2
    python3 check_capture.py captures/no-target.log --mode no-target
    python3 check_capture.py captures/close10.log --mode close
    python3 check_capture.py captures/step.log --mode step
    python3 check_capture.py --compare 15:captures/dist15.log \
        20:captures/dist20.log 30:captures/fixed30.log --skip-s 2

Código de salida: 0 = todo PASS, 1 = algún FAIL, 2 = error de uso/E-S.
"""

import argparse
import math
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

BANNER_LINES = {
    "SHARP 2Y0A21 - etapa lectura en consola - GP26/ADC0 divisor 1/2",
    "cm: APROX (sin calibrar) | filtrado: mediana3+EMA a 10 Hz",
}

# Ojo: en las líneas de error el campo es v=ERR (sin mV), como en la SPEC §2.1.
LINE_RE = re.compile(
    r"^t=(\d+)ms raw=(\d+|ERR) v=(\d+mV|ERR) d=(\d+cm|OUT|TOO_CLOSE|ERR_ADC)$"
)

OUT_MAX_MV = 400        # SPEC §2.1 (provisional, hoja de datos)
TOO_CLOSE_MIN_MV = 2300  # SPEC §2.1 (provisional, hoja de datos)
RAW_MAX = 4095          # ADC de 12 bits
CM_COEF = 27.86         # SPEC R6 (provisional, sin calibrar)
CM_EXP = -1.15


def expected_cm(v_mv):
    """Cm provisional según SPEC R6, redondeo como el firmware (+0.5)."""
    return math.floor(CM_COEF * (v_mv / 1000.0) ** CM_EXP + 0.5)


@dataclass
class Sample:
    t_ms: int
    raw: int | None      # None en líneas ERR_ADC
    v_mv: int | None     # None en líneas ERR_ADC
    kind: str            # 'VALID' | 'OUT' | 'TOO_CLOSE' | 'ERR_ADC'
    cm: int | None


@dataclass
class ParseResult:
    samples: list
    banner_lines: int
    bad_lines: list      # (nº de línea, texto)


def parse_log(path):
    samples = []
    banner_lines = 0
    bad_lines = []
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    for lineno, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        if line in BANNER_LINES:
            banner_lines += 1
            continue
        m = LINE_RE.match(line)
        if not m:
            bad_lines.append((lineno, line))
            continue
        t_ms, raw_s, v_s, d_s = m.groups()
        raw_val = None if raw_s == "ERR" else int(raw_s)
        v_val = None if v_s == "ERR" else int(v_s[:-2])  # quitar "mV"
        if d_s == "ERR_ADC":
            samples.append(Sample(int(t_ms), raw_val, v_val, "ERR_ADC", None))
        elif d_s == "OUT":
            samples.append(Sample(int(t_ms), raw_val, v_val, "OUT", None))
        elif d_s == "TOO_CLOSE":
            samples.append(Sample(int(t_ms), raw_val, v_val, "TOO_CLOSE", None))
        else:
            samples.append(
                Sample(int(t_ms), raw_val, v_val, "VALID", int(d_s[:-2]))
            )
    return ParseResult(samples, banner_lines, bad_lines)


def coherence_errors(result):
    """Errores A7: estado <-> v, cm recomputado, rangos y monotonía de t."""
    errors = []
    prev_t = None
    for s in result.samples:
        where = f"t={s.t_ms}ms"
        if prev_t is not None and s.t_ms < prev_t:
            errors.append(f"{where}: t decrece respecto a la línea anterior")
        prev_t = s.t_ms

        if s.kind == "ERR_ADC":
            if s.raw is not None or s.v_mv is not None:
                errors.append(f"{where}: ERR_ADC debe llevar raw=ERR v=ERR")
            continue

        if s.raw is None or s.v_mv is None:
            errors.append(f"{where}: línea no-ERR con raw/v vacíos")
            continue
        if not (0 <= s.raw <= RAW_MAX):
            errors.append(f"{where}: raw={s.raw} fuera de 0..{RAW_MAX}")

        if s.v_mv <= OUT_MAX_MV:
            if s.kind != "OUT":
                errors.append(f"{where}: v={s.v_mv}<=400 debe ser OUT, es {s.kind}")
        elif s.v_mv >= TOO_CLOSE_MIN_MV:
            if s.kind != "TOO_CLOSE":
                errors.append(
                    f"{where}: v={s.v_mv}>=2300 debe ser TOO_CLOSE, es {s.kind}"
                )
        else:
            if s.kind != "VALID":
                errors.append(
                    f"{where}: v={s.v_mv} en rango pero estado {s.kind}"
                )
            else:
                expected = expected_cm(s.v_mv)
                if abs(s.cm - expected) > 1:
                    errors.append(
                        f"{where}: d={s.cm}cm, recomputado {expected}cm (±1)"
                    )
    return errors


def cadence_info(samples):
    """(líneas/s, mediana Δt ms, span s) sobre las muestras periódicas."""
    if len(samples) < 2:
        return None
    span_s = (samples[-1].t_ms - samples[0].t_ms) / 1000.0
    if span_s <= 0:
        return None
    rate = (len(samples) - 1) / span_s
    deltas = [b.t_ms - a.t_ms for a, b in zip(samples, samples[1:])]
    return rate, statistics.median(deltas), span_s


def voltage_stats(samples, skip_s):
    """Estadísticas de v descartando los primeros skip_s segundos."""
    if not samples:
        return None
    t0 = samples[0].t_ms
    values = [
        s.v_mv
        for s in samples
        if s.v_mv is not None and s.t_ms >= t0 + int(skip_s * 1000)
    ]
    if not values:
        return None
    return {
        "n": len(values),
        "median": statistics.median(values),
        "min": min(values),
        "max": max(values),
        "peak_to_peak": max(values) - min(values),
    }


def fmt_median(value):
    return str(int(value)) if float(value).is_integer() else str(value)


class Report:
    def __init__(self):
        self.failures = 0

    def check(self, ok, label, detail):
        print(f"{'PASS' if ok else 'FAIL'} {label}: {detail}")
        if not ok:
            self.failures += 1
        return ok


def check_generic(report, label, result):
    """A4 (formato) + A7 (coherencia) sobre una captura ya parseada."""
    ok_format = report.check(
        not result.bad_lines and len(result.samples) > 0,
        f"A4 formato [{label}]",
        f"{len(result.samples)} líneas periódicas, "
        f"{result.banner_lines} de banner, "
        f"{len(result.bad_lines)} fuera de patrón"
        + (
            f" (ej.: línea {result.bad_lines[0][0]}: {result.bad_lines[0][1]!r})"
            if result.bad_lines
            else ""
        ),
    )
    errors = coherence_errors(result)
    ok_coherence = report.check(
        not errors,
        f"A7 coherencia/cm [{label}]",
        "sin errores" if not errors else f"{len(errors)} errores (ej.: {errors[0]})",
    )
    return ok_format and ok_coherence


def check_one_file(path, mode, skip_s, max_pp_mv):
    report = Report()
    result = parse_log(path)
    label = str(path)
    check_generic(report, label, result)

    cadence = cadence_info(result.samples)
    if cadence:
        rate, median_dt, span_s = cadence
        print(
            f"INFO cadence [{label}]: {rate:.1f} líneas/s, "
            f"Δt mediano {median_dt} ms, span {span_s:.1f} s"
        )

    if mode == "fixed":
        ok_rate = cadence is not None and 9.0 <= cadence[0] <= 11.0 and cadence[2] >= 5.0
        report.check(
            ok_rate,
            f"A3 cadencia [{label}]",
            "9–11 líneas/s en ventana ≥5 s"
            if ok_rate
            else f"fuera de 9–11 líneas/s o ventana corta: {cadence}",
        )
        stats = voltage_stats(result.samples, skip_s)
        if stats is None or stats["n"] < 10:
            report.check(False, f"A6 estabilidad [{label}]", "muestras insuficientes tras skip")
        else:
            report.check(
                stats["peak_to_peak"] <= max_pp_mv,
                f"A6 estabilidad [{label}]",
                f"n={stats['n']} tras {skip_s}s, mediana={fmt_median(stats['median'])}mV, "
                f"min={stats['min']}mV, max={stats['max']}mV, "
                f"pico a pico={stats['peak_to_peak']}mV <= {max_pp_mv}mV",
            )
    elif mode == "distance":
        stats = voltage_stats(result.samples, skip_s)
        if stats is None or stats["n"] < 10:
            report.check(False, f"A12 datos [{label}]", "muestras insuficientes tras skip")
        else:
            print(
                f"INFO stats [{label}]: n={stats['n']} tras {skip_s}s, "
                f"mediana={fmt_median(stats['median'])}mV, "
                f"pico a pico={stats['peak_to_peak']}mV"
            )
            report.check(True, f"A12 datos [{label}]", "captura utilizable para calibrar")
    elif mode == "no-target":
        values = [s for s in result.samples if s.v_mv is not None]
        ok = len(values) >= 10 and all(s.kind == "OUT" for s in values)
        report.check(
            ok,
            f"A8 sin blanco [{label}]",
            f"{len(values)} muestras con v, todas OUT" if ok
            else "se esperaba OUT en todas las muestras con v",
        )
    elif mode == "close":
        closes = [s for s in result.samples if s.kind == "TOO_CLOSE"]
        values = [s for s in result.samples if s.v_mv is not None]
        ok = len(values) >= 10 and len(closes) >= 1
        report.check(
            ok,
            f"A8 cerca [{label}]",
            f"{len(closes)} líneas TOO_CLOSE de {len(values)} con v" if ok
            else "no se vio TOO_CLOSE (revisar no monotonicidad cerca, SPEC §3)",
        )
    elif mode == "step":
        check_step(report, label, result)
    return report.failures


def check_step(report, label, result):
    values = [s for s in result.samples if s.v_mv is not None]
    if len(values) < 20:
        report.check(False, f"A9 escalón [{label}]", "muestras insuficientes")
        return
    t0 = values[0].t_ms
    t_end = values[-1].t_ms
    initial = [s.v_mv for s in values if s.t_ms < t0 + 2000]
    final = [s.v_mv for s in values if s.t_ms >= t_end - 2000]
    if not initial or not final:
        report.check(False, f"A9 escalón [{label}]", "sin ventanas inicial/final de 2 s")
        return
    ref_in = statistics.median(initial)
    ref_out = statistics.median(final)
    if abs(ref_out - ref_in) < 200:
        report.check(
            False,
            f"A9 escalón [{label}]",
            f"bandas demasiado parecidas (inicial={fmt_median(ref_in)}mV, final={fmt_median(ref_out)}mV)",
        )
        return

    def in_band(v, ref):
        return abs(v - ref) <= 100

    first_final = None
    for i, s in enumerate(values):
        if in_band(s.v_mv, ref_out) and all(
            in_band(x.v_mv, ref_out) for x in values[i:i + 5]
        ):
            first_final = i
            break
    if first_final is None:
        report.check(False, f"A9 escalón [{label}]", "nunca entra sostenido en la banda final")
        return
    last_initial = None
    for s in values[:first_final]:
        if in_band(s.v_mv, ref_in):
            last_initial = s
    if last_initial is None:
        report.check(False, f"A9 escalón [{label}]", "no se vio la banda inicial estable")
        return
    elapsed = values[first_final].t_ms - last_initial.t_ms
    report.check(
        elapsed <= 1000,
        f"A9 escalón [{label}]",
        f"transición {fmt_median(ref_in)}mV->{fmt_median(ref_out)}mV en {elapsed} ms <= 1000 ms",
    )


def check_compare(specs, skip_s):
    report = Report()
    rows = []
    for spec in specs:
        dist_s, sep, path = spec.partition(":")
        if not sep:
            print(f"error: --compare espera DIST:RUTA, recibido {spec!r}", file=sys.stderr)
            return 2
        try:
            dist = int(dist_s)
        except ValueError:
            print(f"error: distancia no numérica en {spec!r}", file=sys.stderr)
            return 2
        result = parse_log(path)
        check_generic(report, str(path), result)
        stats = voltage_stats(result.samples, skip_s)
        if stats is None or stats["n"] < 10:
            report.check(False, f"A12 datos [{path}]", "muestras insuficientes tras skip")
            continue
        rows.append((dist, stats))
        print(
            f"INFO dist={dist}cm [{path}]: n={stats['n']} tras {skip_s}s, "
            f"mediana={fmt_median(stats['median'])}mV, pico a pico={stats['peak_to_peak']}mV"
        )

    rows.sort(key=lambda r: r[0])
    monotonic = all(
        rows[i][1]["median"] > rows[i + 1][1]["median"]
        for i in range(len(rows) - 1)
    ) and len(rows) >= 2
    detail = ", ".join(
        f"{d}cm->{fmt_median(st['median'])}mV" for d, st in rows
    )
    report.check(
        monotonic,
        "A5 monotonía (--compare)",
        f"medianas decrecientes con la distancia: {detail}",
    )
    return report.failures


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verifica capturas de consola de la etapa 001-mvp."
    )
    parser.add_argument("log", nargs="?", help="fichero .log a verificar")
    parser.add_argument(
        "--mode",
        choices=("generic", "fixed", "distance", "no-target", "close", "step"),
        default="generic",
        help="comprobaciones según el tipo de captura (default: %(default)s)",
    )
    parser.add_argument(
        "--skip-s", type=float, default=2.0,
        help="segundos iniciales a descartar en estadísticas (default: %(default)s)",
    )
    parser.add_argument(
        "--max-pp-mv", type=int, default=50,
        help="pico a pico máximo de v en modo fixed/A6 (default: %(default)s)",
    )
    parser.add_argument(
        "--compare",
        nargs="+",
        metavar="DIST:RUTA",
        help="compara medianas de v entre varias capturas etiquetadas por distancia",
    )
    args = parser.parse_args(argv)

    try:
        if args.compare:
            if args.log:
                parser.error("con --compare no se pasa un LOG posicional")
            failures = check_compare(args.compare, args.skip_s)
        else:
            if not args.log:
                parser.error("falta LOG (o usa --compare DIST:RUTA ...)")
            failures = check_one_file(args.log, args.mode, args.skip_s, args.max_pp_mv)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print("OVERALL " + ("PASS" if failures == 0 else f"FAIL ({failures} comprobaciones)"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
