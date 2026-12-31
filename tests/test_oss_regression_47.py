import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from envdoctor import main


class PlaceholderTests(unittest.TestCase):
    def test_placeholder_warnings_are_advisory_and_hide_values(self):
        with tempfile.TemporaryDirectory() as folder:
            example = Path(folder) / ".env.example"
            env = Path(folder) / ".env"
            example.write_text("TOKEN=\nURL=\nNAME=changeme\n")
            env.write_text("TOKEN=your-key-here\nURL=https://example.org/ChangeMe\nNAME=demo\n")
            argv = ["envdoctor", "check", "--example", str(example), "--env", str(env), "--json"]
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch("sys.argv", argv), redirect_stdout(stdout), redirect_stderr(stderr):
                code = main()

        assert json.loads(stdout.getvalue()) == {
            "TOKEN": "warning: placeholder",
            "URL": "warning: placeholder",
            "NAME": "OK",
        }
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(code, 0)
