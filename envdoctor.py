"""Validate local dotenv files without displaying values."""

import argparse
import json
import os
import re
import sys
import tomllib
from pathlib import Path

from dotenv.parser import parse_stream


DEFAULT_CONFIG = Path("envdoctor.toml")


def read_env(path, required_keys=None):
    values = {}
    if path is None:
        if sys.stdin is None:
            raise ValueError("stdin is unavailable")
        path = "stdin"
        # Use the same strict UTF-8 decoding as files without closing stdin.
        stream = open(sys.stdin.fileno(), encoding="utf-8-sig", closefd=False)
    else:
        stream = path.open(encoding="utf-8-sig")
    with stream:
        for item in parse_stream(stream):
            key = item.key
            if key is None and not item.error:
                continue
            if item.error or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key or ""):
                raise ValueError(f"Invalid entry in {path} on line {item.original.line}")
            if key in values and (required_keys is None or key in required_keys):
                # The key name is safe to show; values never are.
                raise ValueError(
                    f"Duplicate key {key} in {path} on line {item.original.line}"
                )
            values[key] = item.value or ""
    return values


def read_types(path, template):
    if path is None:
        path = DEFAULT_CONFIG
        if not path.exists():
            return {}
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"Invalid TOML in {path}: {error}") from None
    if not config:
        return {}
    for key in config:
        if key != "types":
            raise ValueError(f"Expected a [types] table only, got unexpected key {key!r}")
    rules = config.get("types")
    if not isinstance(rules, dict):
        raise ValueError("Expected a [types] table")
    for key, kind in rules.items():
        if key not in template:
            raise ValueError(
                f"type rule for {key!r} references a key absent from the template"
            )
        if kind not in ("integer", "boolean", "string", "port"):
            raise ValueError(f"{key} requires integer, boolean, port or string as its type")
    return rules


def status(value, kind):
    if value is None:
        return "missing"
    if not value:
        return "empty"
    if kind == "integer" and not re.fullmatch(r"[+-]?[0-9]+", value):
        return "expected an integer"
    if kind == "port" and not (re.fullmatch(r"[0-9]+", value) and 1 <= int(value) <= 65535):
        return "expected a port from 1 to 65535"
    if kind == "boolean" and value.lower() not in ("true", "false", "1", "0"):
        return "expected a boolean"
    return "OK"


def print_table(results):
    fixes = {
        "missing": "add the required key to the environment file",
        "empty": "set a non-empty value",
        "expected an integer": "use decimal digits with an optional sign",
        "expected a port from 1 to 65535": "use plain digits within that range",
        "expected a boolean": "use true, false, 1 or 0",
        "key case mismatch": "match the template key's capitalization",
    }
    key_width = max(3, max(map(len, results)))
    print(f"{'RESULT':<6}  {'KEY':<{key_width}}  ISSUE / HOW TO FIX")
    for key, result in results.items():
        if result == "OK":
            print(f"{'PASS':<6}  {key:<{key_width}}  OK")
        else:
            fix = fixes.get(result, "review the required key and configured type")
            print(f"{'FAIL':<6}  {key:<{key_width}}  {result}; {fix}")


class _ShowVersion(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        from importlib import metadata

        try:
            release = metadata.version("getenvdoctor")
        except metadata.PackageNotFoundError:
            # Running directly from a source checkout without an installation.
            try:
                with Path(__file__).with_name("pyproject.toml").open("rb") as stream:
                    project = tomllib.load(stream)["project"]
                release = project["version"] if project["name"] == "getenvdoctor" else None
            except (OSError, tomllib.TOMLDecodeError, KeyError, TypeError):
                release = None
            if not isinstance(release, str) or not release:
                parser.error("version unavailable without package metadata")
        print(f"envdoctor {release}")
        parser.exit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action=_ShowVersion, nargs=0,
                        help="show the EnvDoctor version and exit")
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser(
        "check", help="validate required keys and types",
        description=(
            "Every entry must parse and have a valid key name, even if the key "
            "is absent from the template. Extra keys in the environment file "
            "are ignored during comparison and may repeat."
        ),
    )
    check.add_argument("--example", default=".env.example",
                       help="template path (default: .env.example), or - for stdin")
    check.add_argument("--env", type=Path, default=Path(".env"))
    check.add_argument("--config", type=Path)
    output = check.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true",
                        help="output template keys and statuses as JSON")
    output.add_argument("--table", action="store_true",
                        help="show pass/fail and how to fix each failing key")
    args = parser.parse_args()
    source = "template"
    template_path = None if args.example == "-" else Path(args.example)
    source_path = template_path or "stdin"
    try:
        template = read_env(template_path)
        if not template:
            raise ValueError("No required keys found")
        source = "configuration"
        source_path = args.config if args.config is not None else DEFAULT_CONFIG
        rules = read_types(args.config, template)
        source = "environment file"
        source_path = args.env
        values = read_env(args.env, required_keys=template)
    except OSError as error:
        detail = error.strerror
        if error.filename is not None:
            detail = f"{detail}: {error.filename}"
        print(f"{source}: {detail}", file=sys.stderr)
        return 2
    except UnicodeError:
        print(f"{source}: expected UTF-8 in {source_path}", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"{source}: {error}", file=sys.stderr)
        return 2

    folded_keys = {key.casefold() for key in values}
    results = {}
    for key in template:
        if key not in values and key.casefold() in folded_keys:
            results[key] = "key case mismatch"
        else:
            results[key] = status(values.get(key), rules.get(key))
    try:
        if args.json:
            print(json.dumps(results))
        elif args.table:
            print_table(results)
        else:
            key_width = max(20, max(map(len, template)))
            for key, result in results.items():
                print(f"{key:<{key_width}} {result}")
        sys.stdout.flush()
    except BrokenPipeError:
        # Python flushes stdout again at shutdown, even if the reader has left.
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
    return int(any(result != "OK" for result in results.values()))


if __name__ == "__main__":
    sys.exit(main())
