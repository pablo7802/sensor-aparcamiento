#!/usr/bin/env python3
"""Pruebas automáticas de tools/capture.py (T02).

Sin hardware: usan un par pseudo-terminal (pty) como puerto serie
sustituto. Ejecutar con:  python3 -m unittest discover -s tests -v
"""

import os
import pty
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
CAPTURE = TOOLS_DIR / "capture.py"


def run_capture(*args, timeout=15):
    return subprocess.run(
        [sys.executable, str(CAPTURE), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


class TestCaptureTool(unittest.TestCase):
    def test_help_shows_options(self):
        result = run_capture("--help")
        self.assertEqual(result.returncode, 0)
        for option in ("--port", "--out", "--seconds", "--wait-port"):
            self.assertIn(option, result.stdout)

    def test_missing_port_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_capture(
                "--port", str(Path(tmp) / "ttyACM99-nope"),
                "--out", str(Path(tmp) / "out.log"),
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("error:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_captures_lines_from_pty(self):
        master_fd, slave_fd = pty.openpty()
        slave_name = os.ttyname(slave_fd)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_log = Path(tmp) / "nested" / "cap.log"
                proc = subprocess.Popen(
                    [
                        sys.executable, str(CAPTURE),
                        "--port", slave_name,
                        "--out", str(out_log),
                        "--seconds", "2",
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                time.sleep(0.5)  # tiempo a que capture.py abra el puerto
                os.write(master_fd, b"primera linea\nsegunda linea\n")
                _, stderr = proc.communicate(timeout=15)
                self.assertEqual(proc.returncode, 0, stderr)
                content = out_log.read_text(encoding="utf-8")
        finally:
            os.close(master_fd)
            os.close(slave_fd)
        self.assertIn("primera linea", content)
        self.assertIn("segunda linea", content)


if __name__ == "__main__":
    unittest.main()
