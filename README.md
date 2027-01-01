# EnvDoctor

Catch missing, blank and mistyped settings before starting a Python app.
Only template key names and results appear in the report.

## Try it with FastAPI

From the source checkout in a Python 3.11+ virtual environment, run

    python -m pip install . fastapi uvicorn
    cd examples/fastapi
    cp .env.example .env
    envdoctor check && python app.py

Open http://127.0.0.1:8000/ to see the demo. Stop the server, change PORT
to abc in .env and run the check again.

    APP_NAME             OK
    DEBUG                OK
    PORT                 expected a port from 1 to 65535

## Use in your project

Run `envdoctor --version` to see the installed version when reporting a bug.

Commit a .env.example with one entry such as PORT=8000 per required key.
Keep .env private. Optionally add envdoctor.toml in the working directory.

```toml
[types]
PORT = "port"
DEBUG = "boolean"
```

Every rule must reference a template key. Strings are the default.
Integers allow a sign and decimal digits. Booleans accept true, false,
1 and 0 regardless of case. Ports (`PORT = "port"`) are plain digits from 1 to
65535. Unquoted surrounding whitespace is trimmed; spaces inside quotes are kept.
A string containing only quoted spaces or tabs (for example `TOKEN="   "`)
is therefore non-empty and reports `OK` (exit 0 when all other checks pass).
An unquoted whitespace-only value or `TOKEN=""` reports `empty` (exit 1).
Non-empty whitespace still has to satisfy any configured integer, boolean or
port rule; it is not a valid value for those types.
Extra keys are ignored during comparison. Both files must have unique
ASCII identifiers (letters, digits and underscores, with no leading digit).
Quotes, comments and export follow python-dotenv syntax. Values are literal,
with no variable expansion or fallback to the process environment.

    envdoctor check --example .env.example --env .env --config envdoctor.toml

Use `--example -` to pipe a UTF-8 template into the check. The environment
file and type rules are still read from disk. Use `--example ./-` for a file
named `-`.

    printf 'PORT=\nDEBUG=\n' | envdoctor check --example -

Exit codes for CI are 0 for success, 1 for failed checks and 2 for input
or configuration errors. Run the command before starting your app.

If a reader such as `head` closes the pipe early, `envdoctor check` stops
printing quietly and keeps its check result (0 or 1). This also applies
to `--json`.

For a quick visual scan, use `envdoctor check --table` to see explicit
PASS/FAIL markers and a suggested fix next to each failing key:

```text
RESULT  KEY    ISSUE / HOW TO FIX
PASS    DEBUG  OK
FAIL    PORT   expected a port from 1 to 65535; use plain digits within that range
```

This report never displays values. The usual text output and JSON schema stay
unchanged; choose either `--table` or `--json`, not both. The same exit codes
and early pipe closure handling apply.

## Use in CI

Run the check before deploy so a missing key fails the build. CI never needs
real secrets: write dummy values for the keys in .env.example, then check.

```yaml
name: envdoctor
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install .
      - run: printf 'PORT=8000\nDEBUG=false\n' > .env
      - run: envdoctor check
```

Use `envdoctor check --json` when a CI script needs to read the report. Stdout
contains one JSON object mapping each template key to its status, for example
`{"PORT": "OK", "TOKEN": "missing"}`. Values are never included. Exit codes stay
the same, and input or configuration errors still go to stderr.

Use one dummy line per key in your own .env.example. The last step passes or
fails from the exit code of `envdoctor check`:

| Exit code | Meaning                                       | CI step |
|-----------|-----------------------------------------------|---------|
| 0         | Every required key is set and valid           | passes  |
| 1         | A key is missing, empty or has the wrong type | fails   |
| 2         | A usage error occurred, or an input or config file is unreadable or invalid | fails |

An unknown flag or a missing subcommand prints usage and the error to stderr.
`envdoctor check --help` prints help to stdout and exits 0.
