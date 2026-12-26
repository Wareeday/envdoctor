import io
import tempfile
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import envdoctor


class ConfigBomTests(unittest.TestCase):
    def test_check_applies_types_with_utf8_bom(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as folder, chdir(folder):
            Path(".env.example").write_text("PORT=\n")
            Path(".env").write_text("PORT=private123\n")
            Path("envdoctor.toml").write_bytes(b'\xef\xbb\xbf[types]\nPORT="integer"\n')
            with (
                patch("sys.argv", ["envdoctor", "check"]),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                code = envdoctor.main()

        assert code == 1, stderr.getvalue()
        self.assertIn("expected an integer", stdout.getvalue())
        self.assertNotIn("private123", stdout.getvalue() + stderr.getvalue())
