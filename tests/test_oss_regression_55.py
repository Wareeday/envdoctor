import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from envdoctor import main


class ConfigTests(unittest.TestCase):
    def test_unknown_section_names_key_without_values(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            example = root / ".env.example"
            example.write_text("PORT=\n")
            config = root / "envdoctor.toml"
            config.write_text('[types]\nPORT="integer"\n[extra]\nTOKEN="private123"\n')
            argv = ["envdoctor", "check", "--example", str(example), "--config", str(config)]
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch("sys.argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
                code = main()

        self.assertEqual(code, 2)
        self.assertNotIn("private123", stdout.getvalue() + stderr.getvalue())
        assert "extra" in stderr.getvalue()
