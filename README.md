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
    PORT                 expected an integer

## Use in your project

Run `envdoctor --version` to see the installed version when reporting a bug.

Commit a .env.example with one entry such as PORT=8000 per required key.
Keep .env private. Optionally add envdoctor.toml in the working directory.

```toml
[types]
PORT = "integer"
DEBUG = "boolean"
```

Every rule must reference a template key. Strings are the default.
Integers allow a sign and decimal digits. Booleans accept true, false,
1 and 0 regardless of case. Surrounding whitespace is trimmed.
Extra keys are ignored during comparison. Both files must have unique
ASCII identifiers (letters, digits and underscores, with no leading digit).
Quotes, comments and export follow python-dotenv syntax. Values are literal,
with no variable expansion or fallback to the process environment.

    envdoctor check --example .env.example --env .env --config envdoctor.toml

Exit codes for CI are 0 for success, 1 for failed checks and 2 for input
or configuration errors. Run the command before starting your app.
