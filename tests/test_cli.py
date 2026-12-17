import subprocess
import tempfile
import unittest
from pathlib import Path


class CheckTests(unittest.TestCase):
    def check(self, data, code, message, config='[types]\nPORT="integer"',
              template="PORT=\nTOKEN=\n"):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text(template)
            (root / ".env").write_text(data)
            (root / "envdoctor.toml").write_text(config)
            result = subprocess.run(["envdoctor", "check"], cwd=root,
                                    capture_output=True, text=True)
            output = result.stdout + result.stderr
            self.assertNotIn("private123", output)
            self.assertEqual(result.returncode, code, output)
            self.assertIn(message, output)
            return result.stdout

    def test_valid(self):
        self.check("export PORT=80\nTOKEN='private123 # ok'", 0, "OK")

    def test_aligns_result_column_with_a_long_template_key(self):
        long_key = "EXAMPLE_SERVICE_ACCESS_MODE"
        output = self.check("PORT=80\nTOKEN=ok\n", 1, "missing",
                            template=f"PORT=\n{long_key}=\nTOKEN=\n")
        self.assertEqual(output.splitlines(), [
            f"{'PORT':<{len(long_key)}} OK",
            f"{long_key} missing",
            f"{'TOKEN':<{len(long_key)}} OK",
        ])

    def test_keeps_minimum_width_for_short_template_keys(self):
        output = self.check("PORT=80\nTOKEN=ok\nEXTRA_LONG_UNREQUIRED_SETTING=ok\n",
                            0, "OK")
        self.assertEqual(output.splitlines(), [f"{key:<20} OK" for key in ("PORT", "TOKEN")])

    def test_missing(self):
        self.check("PORT=80", 1, "missing")

    def test_empty(self):
        self.check("PORT=80\nTOKEN=", 1, "empty")

    def test_integer(self):
        self.check("PORT=private123", 1, "expected an integer")

    def test_boolean(self):
        self.check("TOKEN=private123", 1, "expected a boolean", '[types]\nTOKEN="boolean"')

    def test_duplicate_identifies_key_and_file_without_values(self):
        for flag, name in [("--example", "sample config"), ("--env", "local config")]:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / ".env.example").write_text("REGION=\n")
                (root / name).write_text("REGION=first_value\nPORT=80\nREGION=second_value\n")
                result = subprocess.run(
                    ["envdoctor", "check", flag, name], cwd=root,
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("Duplicate key", result.stderr)
                self.assertIn("REGION", result.stderr)
                self.assertIn(name, result.stderr)
                self.assertIn("line 3", result.stderr)
                self.assertNotIn("first_value", result.stderr)
                self.assertNotIn("second_value", result.stderr)

    def test_duplicate_names_the_key_and_file(self):
        # The key is useful; the file path locates the row. Values never show.
        self.check("PORT=80\nTOKEN=private123\nTOKEN=x", 2, "Duplicate key TOKEN in")
        self.check("PORT=80\nTOKEN=private123\nTOKEN=x", 2, ".env")

    def test_invalid_file(self):
        self.check("TOKEN='private123", 2, "Invalid entry")

    def test_invalid_config(self):
        self.check("", 2, "Invalid TOML", "private123=")

    def test_empty_config_keeps_required_key_checks(self):
        for config in ("", "# no rules yet\n"):
            with self.subTest(config=config):
                self.check("PORT=text\nTOKEN=private123", 0, "OK", config)
                self.check("PORT=text", 1, "missing", config)
                self.check("PORT=text\nTOKEN=", 1, "empty", config)

    def test_wrong_config_table(self):
        self.check("PORT=80\nTOKEN=private123", 2, "Expected a [types] table", "[typos]")

    def test_read_types_error_cases_and_valid_table(self):
        cases = [
            ("wrong_table", "[rules]\nPORT=\"integer\"\n", "[types]"),
            ("absent_key", "[types]\nEXTRA=\"string\"\n", "EXTRA"),
            ("unknown_type", "[types]\nPORT=\"float\"\n", "PORT"),
            ("non_string_rule", "[types]\nPORT=8080\n", "PORT"),
        ]
        for label, config, expected in cases:
            with self.subTest(case=label):
                self.check("PORT=80\nTOKEN=private123\n", 2, expected, config=config)

        # Valid [types] table still loads cleanly.
        self.check(
            "PORT=80\nENABLED=true\nTOKEN=private123\n",
            0,
            "OK",
            config='[types]\nPORT="integer"\nENABLED="boolean"\nTOKEN="string"\n',
            template="PORT=\nENABLED=\nTOKEN=\n",
        )
