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

    def test_invalid_entry_names_selected_file_and_line(self):
        for flag, source in [("--env", "environment file"), ("--example", "template")]:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / ".env.example").write_text("PORT=\n")
                name = "local config"
                (root / name).write_text("PORT=80\nbad entry = sample_value\n")
                result = subprocess.run(
                    ["envdoctor", "check", flag, name], cwd=root,
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, f"{source}: Invalid entry in {name} on line 2\n")

    def test_invalid_utf8_names_the_selected_file_without_values(self):
        cases = (
            (["--env", "local settings.env"], "local settings.env", "environment file"),
            (["--example", "sample settings.env"], "sample settings.env", "template"),
            (["--config", "local rules.toml"], "local rules.toml", "configuration"),
            ([], "envdoctor.toml", "configuration"),
        )
        for options, name, source in cases:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / ".env.example").write_text("PORT=\n")
                (root / ".env").write_text("PORT=80\n")
                (root / name).write_bytes(b"PORT=private123\xff\n")
                result = subprocess.run(
                    ["envdoctor", "check", *options], cwd=root,
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, f"{source}: expected UTF-8 in {name}\n")
                self.assertNotIn("private123", result.stderr)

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

    def test_main_exit_codes_0_1_and_2_never_print_values(self):
        secret = "TOP_SECRET_VALUE_DO_NOT_PRINT"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\nSECRET=\n")
            (root / "envdoctor.toml").write_text('[types]\nPORT="integer"\n')

            # Exit 0: every key valid
            (root / ".env").write_text(f"PORT=8080\nSECRET={secret}\n")
            res = subprocess.run(["envdoctor", "check"], cwd=root, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0)
            self.assertNotIn(secret, res.stdout + res.stderr)
            self.assertNotIn("8080", res.stdout + res.stderr)

            # Exit 1: missing, blank, wrong type
            for bad_env in (
                f"PORT=8080\n",
                f"PORT=8080\nSECRET=\n",
                f"PORT={secret}\nSECRET=ok\n",
            ):
                (root / ".env").write_text(bad_env)
                res = subprocess.run(["envdoctor", "check"], cwd=root, capture_output=True, text=True)
                self.assertEqual(res.returncode, 1)
                self.assertNotIn(secret, res.stdout + res.stderr)

            # Exit 2: unreadable / missing file or invalid config
            (root / ".env").write_text(f"PORT=8080\nSECRET={secret}\n")
            (root / "envdoctor.toml").write_text("bad = [")
            res = subprocess.run(["envdoctor", "check"], cwd=root, capture_output=True, text=True)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
            self.assertNotIn(secret, res.stderr)

            (root / ".env").unlink()
            (root / "envdoctor.toml").unlink()
            res = subprocess.run(["envdoctor", "check"], cwd=root, capture_output=True, text=True)
            self.assertEqual(res.returncode, 2)
            self.assertEqual(res.stdout, "")
