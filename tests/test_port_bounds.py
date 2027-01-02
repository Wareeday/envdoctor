"""Exercise the CLI's port validation with synthetic decimal strings."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class PortBoundsTests(unittest.TestCase):
    def test_port_bounds_independent_of_digit_conversion_limit(self):
        cases = (
            ("minimum", "1", 0),
            ("maximum", "65535", 0),
            ("above maximum", "65536", 1),
            ("zero", "0", 1),
            ("leading zeros", "00080", 0),
            ("long valid padded", "0" * 5000 + "65535", 0),
            ("long invalid padded", "0" * 5000 + "65536", 1),
            ("long zero", "0" * 5000, 1),
            ("long out of range", "9" * 5000, 1),
            ("non-ascii digit", "１", 1),
            ("signed", "+80", 1),
            ("quoted spaces", '" 80 "', 1),
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\n", encoding="utf-8")
            (root / "envdoctor.toml").write_text('[types]\nPORT="port"\n', encoding="utf-8")
            for name, value, code in cases:
                (root / ".env").write_text(f"PORT={value}\n", encoding="utf-8")
                expected = "OK" if code == 0 else "expected a port from 1 to 65535"
                for flags in ([], ["--json"]):
                    with self.subTest(name=name, flags=flags):
                        result = subprocess.run(
                            ["envdoctor", "check", *flags], cwd=root,
                            capture_output=True, text=True,
                        )
                        self.assertEqual(result.returncode, code, result.stderr)
                        self.assertEqual(result.stderr, "")
                        if flags:
                            self.assertEqual(json.loads(result.stdout), {"PORT": expected})
                        else:
                            self.assertEqual(result.stdout, f"{'PORT':<20} {expected}\n")
