"""Validate local dotenv files without displaying values."""

import argparse
import re
import sys
import tomllib
from pathlib import Path

from dotenv.parser import parse_stream


def read_env(path):
    values = {}
    with path.open(encoding="utf-8-sig") as stream:
        for item in parse_stream(stream):
            key = item.key
            if key is None and not item.error:
                continue
            if item.error or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key or ""):
                raise ValueError(f"Invalid entry on line {item.original.line}")
            if key in values:
                # The key name is safe to show; values never are.
                raise ValueError(
                    f"Duplicate key {key} in {path} on line {item.original.line}"
                )
            values[key] = (item.value or "").strip()
    return _resolve_values(values)


_VAR_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _resolve_value(key, values, seen=()):
    if key in seen:
        return ""
    next_seen = (*seen, key)
    return _VAR_REF.sub(
        lambda m: _resolve_value(m.group(1), values, next_seen)
        if m.group(1) in values
        else "",
        values[key],
    ).strip()


def _resolve_values(values):
    return {key: _resolve_value(key, values) for key in values}


def read_types(path, template):
    if path is None:
        path = Path("envdoctor.toml")
        if not path.exists():
            return {}
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError:
        raise ValueError("Invalid TOML") from None
    if not config:
        return {}
    rules = config.get("types")
    if set(config) != {"types"} or not isinstance(rules, dict):
        raise ValueError("Expected a [types] table")
    for key, kind in rules.items():
        if key not in template:
            raise ValueError("A type rule references a key absent from the template")
        if kind not in ("integer", "boolean", "string"):
            raise ValueError(f"{key} requires integer, boolean or string as its type")
    return rules


def status(value, kind):
    if value is None:
        return "missing"
    if not value:
        return "empty"
    if kind == "integer" and not re.fullmatch(r"[+-]?[0-9]+", value):
        return "expected an integer"
    if kind == "boolean" and value.lower() not in ("true", "false", "1", "0"):
        return "expected a boolean"
    return "OK"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser("check", help="validate required keys and types")
    check.add_argument("--example", type=Path, default=Path(".env.example"))
    check.add_argument("--env", type=Path, default=Path(".env"))
    check.add_argument("--config", type=Path)
    args = parser.parse_args()
    source = "template"
    try:
        template = read_env(args.example)
        if not template:
            raise ValueError("No required keys found")
        source = "configuration"
        rules = read_types(args.config, template)
        source = "environment file"
        values = read_env(args.env)
    except OSError as error:
        print(f"{source}: {error.strerror}", file=sys.stderr)
        return 2
    except UnicodeError:
        print(f"{source}: expected UTF-8", file=sys.stderr)
        return 2
    except ValueError as error:
        print(f"{source}: {error}", file=sys.stderr)
        return 2

    key_width = max(20, max(map(len, template)))
    failed = False
    for key in template:
        result = status(values.get(key), rules.get(key))
        print(f"{key:<{key_width}} {result}")
        if result != "OK":
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
