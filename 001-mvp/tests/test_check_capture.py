#!/usr/bin/env python3
"""Fixtures sintéticos para tools/check_capture.py (T11/T12).

Generan logs con valores conocidos y comprueban el veredicto del
verificador. No usan hardware. Ejecutar:
    python3 -m unittest discover -s tests -v
"""

import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
CHECK = TOOLS_DIR / "check_capture.py"
BENCH_SCRIPT = TOOLS_DIR / "bench_captures.sh"

BANNER = (
    "SHARP 2Y0A21 - etapa lectura en consola - GP26/ADC0 divisor 1/2\n"
    "cm: APROX (sin calibrar) | filtrado: mediana3+EMA a 10 Hz\n"
)


def expected_cm(v_mv):
    return math.floor(27.86 * (v_mv / 1000.0) ** -1.15 + 0.5)


def line_for(t_ms, v_mv):
    """Línea coherente con la SPEC para una tensión de sensor dada."""
    raw = max(0, min(4095, round((v_mv / 2) * 4095 / 3300)))
    if v_mv <= 400:
        d = "OUT"
    elif v_mv >= 2300:
        d = "TOO_CLOSE"
    else:
        d = f"{expected_cm(v_mv)}cm"
    return f"t={t_ms}ms raw={raw} v={v_mv}mV d={d}"


def make_log(path, samples, banner=True, extra_lines=()):
    """samples: lista de (t_ms, v_mv). Escribe el log y devuelve la ruta."""
    lines = [BANNER] if banner else []
    lines += [line_for(t, v) for t, v in samples]
    lines += list(extra_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_checker(*args):
    return subprocess.run(
        [sys.executable, str(CHECK), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


class TestCheckCapture(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_fixed_log_passes(self):
        samples = [(1000 + 100 * i, 1200 + (i % 5) * 10) for i in range(120)]
        log = make_log(self.tmp / "fixed.log", samples)
        result = run_checker(str(log), "--mode", "fixed", "--skip-s", "2")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for label in ("A3", "A4", "A6", "A7"):
            self.assertIn(f"PASS {label}", result.stdout)

    def test_bad_format_fails_a4(self):
        log = make_log(
            self.tmp / "bad.log",
            [(1000, 1200)],
            extra_lines=["esto no es una línea válida"],
        )
        result = run_checker(str(log))
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL A4", result.stdout)

    def test_incoherent_out_fails_a7(self):
        log = self.tmp / "incoherent.log"
        log.write_text(BANNER + "t=1000ms raw=250 v=500mV d=OUT\n", encoding="utf-8")
        result = run_checker(str(log))
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL A7", result.stdout)

    def test_wrong_cm_fails_a7(self):
        # 1204 mV son ~23 cm según la fórmula, no 34 cm.
        log = self.tmp / "wrongcm.log"
        log.write_text(BANNER + "t=1000ms raw=923 v=1204mV d=34cm\n", encoding="utf-8")
        result = run_checker(str(log))
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL A7", result.stdout)

    def test_err_line_is_valid(self):
        samples = [(1000 + 100 * i, 1200) for i in range(20)]
        log = make_log(
            self.tmp / "err.log",
            samples,
            extra_lines=["t=3050ms raw=ERR v=ERR d=ERR_ADC"],
        )
        result = run_checker(str(log))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS A7", result.stdout)

    def test_unstable_fixed_fails_a6(self):
        samples = [(1000 + 100 * i, 1000 if i % 2 == 0 else 1200) for i in range(120)]
        log = make_log(self.tmp / "unstable.log", samples)
        result = run_checker(str(log), "--mode", "fixed", "--skip-s", "2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL A6", result.stdout)

    def test_no_target_and_close_modes(self):
        far = make_log(
            self.tmp / "far.log", [(1000 + 100 * i, 390) for i in range(40)]
        )
        result = run_checker(str(far), "--mode", "no-target")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("PASS A8", result.stdout)

        close = make_log(
            self.tmp / "close.log", [(1000 + 100 * i, 2400) for i in range(40)]
        )
        result = run_checker(str(close), "--mode", "close")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("PASS A8", result.stdout)

    def test_compare_monotonic_pass_and_fail(self):
        def dist_log(name, v):
            return make_log(
                self.tmp / name, [(1000 + 100 * i, v) for i in range(60)]
            )

        ok = run_checker(
            "--compare",
            f"20:{dist_log('d20.log', 1700)}",
            f"40:{dist_log('d40.log', 900)}",
            f"80:{dist_log('d80.log', 410)}",
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("PASS A5", ok.stdout)

        bad = run_checker(
            "--compare",
            f"20:{dist_log('e20.log', 900)}",
            f"40:{dist_log('e40.log', 1700)}",
        )
        self.assertEqual(bad.returncode, 1)
        self.assertIn("FAIL A5", bad.stdout)

    def test_step_detected_within_1s(self):
        samples = []
        for i in range(30):  # 3 s estable en banda inicial (~1600 mV)
            samples.append((1000 + 100 * i, 1600))
        for j, v in enumerate((1400, 1100, 850, 720)):  # transición ~300 ms
            samples.append((4000 + 100 * j, v))
        for i in range(40):  # estable en banda final (~700 mV)
            samples.append((4400 + 100 * i, 700))
        log = make_log(self.tmp / "step.log", samples)
        result = run_checker(str(log), "--mode", "step")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS A9", result.stdout)

    def test_missing_file_fails_cleanly(self):
        result = run_checker(str(self.tmp / "nope.log"))
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)


class TestBenchScript(unittest.TestCase):
    def test_syntax_and_dry_run(self):
        syntax = subprocess.run(
            ["bash", "-n", str(BENCH_SCRIPT)], capture_output=True, text=True
        )
        self.assertEqual(syntax.returncode, 0, syntax.stderr)

        result = subprocess.run(
            ["bash", str(BENCH_SCRIPT), "--dry-run"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for expected in (
            "captures/boot.log",
            "captures/fixed30.log",
            "captures/dist15.log",
            "captures/dist80.log",
            "--mode fixed",
            "--compare",
        ):
            self.assertIn(expected, result.stdout)

    def test_extended_dry_run_covers_t16_t17_t18(self):
        result = subprocess.run(
            ["bash", str(BENCH_SCRIPT), "--dry-run", "--extended"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for expected in (
            "captures/no-target.log",
            "--mode no-target",
            "captures/close10.log",
            "--mode close",
            "captures/step.log",
            "--mode step",
            "T18 manual",
        ):
            self.assertIn(expected, result.stdout)


if __name__ == "__main__":
    unittest.main()
