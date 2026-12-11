"""Preserve the strict bare-origin CLI contract without credentials or network."""
from pathlib import Path
import subprocess
import sys
from unittest import TestCase


CLIENT = Path(__file__).resolve().parents[1] / "runai-scientific-gateway" / "nextflow" / "v1" / "client.py"


class NextflowOriginTest(TestCase):
    def test_preflight_origin(self):
        cases = (
            ("https://sciai.invalid/", "https://sciai.invalid"),
            ("https://[::1]:8443", "https://[::1]:8443"),
            ("https://sciai.invalid/?example=synthetic", None),
            ("https://sciai.invalid?", None),
            ("https://@sciai.invalid", None),
            ("https://sciai.invalid:bad", None),
            ("https://[::1]extra:8443", None),
            ("https://sciai.invalid\n", None),
            ("https://sciai\x80.invalid", None),
            ("", None),
        )
        for value, expected in cases:
            with self.subTest(origin=value):
                result = subprocess.run(
                    [sys.executable, str(CLIENT), "preflight-origin"],
                    capture_output=True, text=True, timeout=10,
                    env={"SCIENTIFIC_AI_URL": value},
                )
                if expected is None:
                    self.assertEqual(result.returncode, 65)
                    self.assertEqual(result.stdout, "")
                    self.assertEqual(result.stderr, "Set SCIENTIFIC_AI_URL to a bare HTTPS origin\n")
                else:
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(result.stdout, expected + "\n")
