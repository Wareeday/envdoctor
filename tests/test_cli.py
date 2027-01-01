import json
import os
import subprocess
import tempfile
import unittest
from importlib.metadata import version
from pathlib import Path


class VersionTests(unittest.TestCase):
    def test_version_without_project_files(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(["envdoctor", "--version"], cwd=folder,
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"envdoctor {version('getenvdoctor')}\n")
        self.assertEqual(result.stderr, "")


class FastAPIExampleTests(unittest.TestCase):
    def test_check_validates_example_port(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "fastapi"
        template = (example / ".env.example").read_bytes()
        config = (example / "envdoctor.toml").read_bytes()
        invalid = "expected a port from 1 to 65535"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_bytes(template)
            (root / "envdoctor.toml").write_bytes(config)
            for port, code, status in (
                (b"8000", 0, "OK"),
                (b"0", 1, invalid),
                (b"99999", 1, invalid),
                (b"abc", 1, invalid),
            ):
                with self.subTest(port=port):
                    (root / ".env").write_bytes(template.replace(b"PORT=8000", b"PORT=" + port))
                    result = subprocess.run(["envdoctor", "check"], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(result.stdout.splitlines()[-1], f"{'PORT':<20} {status}")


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

    def test_example_from_stdin(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "envdoctor.toml").write_text('[types]\nPORT="port"\n')
            template = b'\xef\xbb\xbfPORT=\r\nLABEL="first\nsecond" # comment\n'
            for data, code, expected in [
                ("PORT=8080\nLABEL=dummy\n", 0, {"PORT": "OK", "LABEL": "OK"}),
                ("PORT=0\n", 1, {"PORT": "expected a port from 1 to 65535", "LABEL": "missing"}),
            ]:
                with self.subTest(code=code):
                    (root / ".env").write_text(data)
                    result = subprocess.run(
                        ["envdoctor", "check", "--example", "-", "--json"],
                        cwd=root, input=template, capture_output=True,
                    )
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(result.stderr, b"")
                    self.assertEqual(json.loads(result.stdout), expected)

    def test_bad_stdin_template_reports_only_the_error(self):
        for data, message in [
            (b"", b"No required keys found"),
            (b"PORT=dummy\nPORT=\n", b"Duplicate key PORT in stdin on line 2"),
            (b"PORT=dummy\xff", b"expected UTF-8 in stdin"),
        ]:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as folder:
                result = subprocess.run(
                    ["envdoctor", "check", "--example", "-"],
                    cwd=folder, input=data, capture_output=True,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertIn(message, result.stderr)
                self.assertNotIn(b"dummy", result.stderr)

    def test_explicit_path_to_a_template_named_dash(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "-").write_text("LABEL=\n")
            (root / ".env").write_text("LABEL=dummy\n")
            result = subprocess.run(
                ["envdoctor", "check", "--example", "./-", "--json"],
                cwd=root, input=b"", capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {"LABEL": "OK"})

    def test_json_reports_only_required_keys_and_statuses(self):
        dummy = "never_print_this_test_value"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\nTOKEN=\n")
            (root / "envdoctor.toml").write_text('[types]\nPORT="integer"\n')
            for data, code, expected in [
                (f"PORT=8080\nTOKEN={dummy}\nEXTRA={dummy}\n", 0,
                 {"PORT": "OK", "TOKEN": "OK"}),
                (f"PORT={dummy}\n", 1,
                 {"PORT": "expected an integer", "TOKEN": "missing"}),
                ("PORT=8080\nTOKEN=\n", 1, {"PORT": "OK", "TOKEN": "empty"}),
            ]:
                with self.subTest(expected=expected):
                    (root / ".env").write_text(data)
                    result = subprocess.run(["envdoctor", "check", "--json"], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(result.stderr, "")
                    self.assertNotIn(dummy, result.stdout)
                    self.assertEqual(len(result.stdout.strip().splitlines()), 1)
                    self.assertEqual(json.loads(result.stdout), expected)

    def test_table_shows_status_and_fix_without_values(self):
        dummy = "never_print_this_test_value"
        long_key = "LONG_REQUIRED_SETTING_NAME"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text(
                f"PASSING=\n{long_key}=\nEMPTY=\nCOUNT=\nPORT=\nDEBUG=\nREGION=\n"
            )
            (root / ".env").write_text(
                f"PASSING={dummy}\nEMPTY=\nCOUNT={dummy}\nPORT=0\nDEBUG={dummy}\nregion={dummy}\n"
            )
            (root / "envdoctor.toml").write_text(
                '[types]\nCOUNT="integer"\nPORT="port"\nDEBUG="boolean"\n'
            )
            result = subprocess.run(["envdoctor", "check", "--table"], cwd=root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertNotIn(dummy, result.stdout)
            rows = [line.split(maxsplit=2) for line in result.stdout.splitlines()]
            self.assertEqual(rows, [
                ["RESULT", "KEY", "ISSUE / HOW TO FIX"],
                ["PASS", "PASSING", "OK"],
                ["FAIL", long_key, "missing; add the required key to the environment file"],
                ["FAIL", "EMPTY", "empty; set a non-empty value"],
                ["FAIL", "COUNT", "expected an integer; use decimal digits with an optional sign"],
                ["FAIL", "PORT", "expected a port from 1 to 65535; use plain digits within that range"],
                ["FAIL", "DEBUG", "expected a boolean; use true, false, 1 or 0"],
                ["FAIL", "REGION", "key case mismatch; match the template key's capitalization"],
            ])
            (root / ".env").write_text(
                f"PASSING={dummy}\n{long_key}=ok\nEMPTY=ok\nCOUNT=3\nPORT=3000\nDEBUG=false\nREGION=ok\n"
            )
            result = subprocess.run(["envdoctor", "check", "--table"], cwd=root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertNotIn(dummy, result.stdout)
            self.assertTrue(all(line.startswith("PASS ") for line in result.stdout.splitlines()[1:]))

    def test_table_does_not_mix_json_or_report_input_errors_on_stdout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\n")
            for flags in (["--table"], ["--table", "--json"]):
                with self.subTest(flags=flags):
                    result = subprocess.run(["envdoctor", "check", *flags], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("environment file:" if len(flags) == 1 else "not allowed",
                                  result.stderr)

    def test_json_keeps_input_errors_on_stderr(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\n")
            result = subprocess.run(["envdoctor", "check", "--json"], cwd=root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("environment file:", result.stderr)
            self.assertIn(".env", result.stderr)

    def test_closed_report_pipe_keeps_the_check_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for count, code in [(2048, 0), (1, 1)]:
                keys = "".join(f"KEY_{i}=ok\n" for i in range(count))
                (root / ".env.example").write_text(keys)
                (root / ".env").write_text(keys if code == 0 else "")
                for flags in [[], ["--json"], ["--table"]]:
                    with self.subTest(count=count, flags=flags):
                        reader, writer = os.pipe()
                        os.close(reader)
                        with os.fdopen(writer, "wb") as output:
                            result = subprocess.run(
                                ["envdoctor", "check", *flags], cwd=root,
                                stdout=output, stderr=subprocess.PIPE, text=True,
                            )
                        self.assertEqual(result.returncode, code, result.stderr)
                        self.assertEqual(result.stderr, "")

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

    def test_quoted_spaces_are_kept_but_unquoted_ones_are_trimmed(self):
        self.check('PORT=  80  \nTOKEN="   "', 0, "OK", '[types]\nPORT="integer"')
        self.check('PORT=80\nTOKEN="  hi  "', 0, "OK")
        self.check('PORT=80\nTOKEN=   ', 1, "empty")

    def test_whitespace_only_values_follow_literal_string_policy(self):
        cases = (
            ('"   "', 0, "OK"),
            ("'\t'", 0, "OK"),
            ('"\t"', 0, "OK"),
            ('""', 1, "empty"),
            ("   ", 1, "empty"),
            ("\t", 1, "empty"),
        )
        for config in ("", '[types]\nTOKEN="string"\n'):
            for value, code, status in cases:
                with self.subTest(config=config, value=value):
                    output = self.check(f"TOKEN={value}\n", code, status,
                                        config=config, template="TOKEN=\n")
                    self.assertEqual(output, f"{'TOKEN':<20} {status}\n")

        for kind, status in (
            ("integer", "expected an integer"),
            ("boolean", "expected a boolean"),
            ("port", "expected a port from 1 to 65535"),
        ):
            for value in ('"   "', "'\t'"):
                with self.subTest(kind=kind, value=value):
                    output = self.check(f"TOKEN={value}\n", 1, status,
                                        config=f'[types]\nTOKEN="{kind}"\n',
                                        template="TOKEN=\n")
                    self.assertEqual(output, f"{'TOKEN':<20} {status}\n")

    def test_quoted_multiline_value_with_trailing_comment(self):
        output = self.check('TOKEN="private123\n# still part of the value" # comment\nPORT=80\n',
                            0, "OK")
        self.assertNotIn("still part", output)
        self.assertEqual(output.splitlines(), [f"{key:<20} OK" for key in ("PORT", "TOKEN")])

    def test_missing(self):
        self.check("PORT=80", 1, "missing")

    def test_empty(self):
        self.check("PORT=80\nTOKEN=", 1, "empty")

    def test_integer(self):
        self.check("PORT=private123", 1, "expected an integer")

    def test_port_accepts_1_to_65535(self):
        for port in ("1", "8080", "65535", " 80 "):
            with self.subTest(port=port):
                self.check(f"PORT={port}\nTOKEN=x", 0, "OK", '[types]\nPORT="port"')

    def test_port_rejects_values_outside_1_to_65535(self):
        for port in ("-5", "0", "65536", "99999", "http", "80.5", "+80"):
            with self.subTest(port=port):
                self.check(f"PORT={port}\nTOKEN=x", 1, "expected a port from 1 to 65535",
                           '[types]\nPORT="port"')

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

    def test_type_rule_names_absent_key(self):
        self.check("PORT=80\nTOKEN=x", 2, "absent from the template",
                   config='[types]\nMISSING="integer"')

    def test_type_rule_names_case_mismatch_key(self):
        self.check("PORT=80\nTOKEN=x", 2, "'port'",
                   config='[types]\nport="port"')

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

    def test_invalid_config_names_path_and_line_without_values(self):
        secret = "SUPER_SECRET_VALUE_999"
        for flag, name in [(None, "envdoctor.toml"), ("--config", "custom types.toml")]:
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / ".env.example").write_text("PORT=\n")
                (root / ".env").write_text("PORT=80\n")
                (root / name).write_text(
                    f'[types]\nPORT="integer"\nBAD="{secret}" trailing\n'
                )
                cmd = ["envdoctor", "check"]
                if flag:
                    cmd.extend([flag, name])
                result = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("Invalid TOML", result.stderr)
                self.assertIn(name, result.stderr)
                self.assertIn("line 3", result.stderr)
                self.assertNotIn(secret, result.stderr)

    def test_empty_config_keeps_required_key_checks(self):
        for config in ("", "# no rules yet\n"):
            with self.subTest(config=config):
                self.check("PORT=text\nTOKEN=private123", 0, "OK", config)
                self.check("PORT=text", 1, "missing", config)
                self.check("PORT=text\nTOKEN=", 1, "empty", config)

    def test_unreadable_file_names_the_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("PORT=\n")
            (root / ".env").write_text("PORT=80\n")
            cases = [
                (["--example", "nope-example.env"], "template", "nope-example.env"),
                (["--config", "nope.toml"], "configuration", "nope.toml"),
                (["--env", "nope.env"], "environment file", "nope.env"),
            ]
            for args, source, name in cases:
                with self.subTest(args=args):
                    result = subprocess.run(["envdoctor", "check", *args], cwd=root,
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertTrue(result.stderr.startswith(f"{source}: "), result.stderr)
                    self.assertIn(name, result.stderr)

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

    def test_duplicate_extra_key_ignored(self):
        self.check("PORT=80\nTOKEN=secret\nEXTRA=1\nEXTRA=2", 0, "PORT")

    def test_duplicate_required_key_fails(self):
        self.check("PORT=80\nPORT=90\nTOKEN=secret", 2, "Duplicate key PORT")
