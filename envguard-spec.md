# EnvGuard — `.env` Validator Library Specification

**Package Name:** `envguard`
**Target Python:** 3.8+
**License:** MIT
**Scope:** v1.0.0

---

## 1. Overview

`envguard` is a zero-dependency Python library that validates `.env` files against a declared schema,
detects common configuration mistakes, and integrates into CI/CD pipelines and pre-commit hooks.
It fills the gap between `python-dotenv` (which only *loads* values) and full framework-level
settings validators like `pydantic-settings` (which is heavyweight and opinionated).

---

## 2. Core Goals

| Goal | Description |
|---|---|
| Schema validation | All required keys exist and match declared types |
| Secret strength | Warn on weak/default secrets |
| Drift detection | Compare `.env` against `.env.example` or across multiple env files |
| Zero deps | Pure stdlib only for the core library |
| CI-friendly | Exit codes, machine-readable output, pre-commit hook support |
| Developer-friendly | Clear, colourised terminal output with fix hints |

---

## 3. File Structure

```
envguard/
├── src/
│   └── envguard/
│       ├── __init__.py          # Public API surface
│       ├── parser.py            # .env and schema file parsing
│       ├── validator.py         # Core validation logic
│       ├── rules/
│       │   ├── __init__.py
│       │   ├── type_rules.py    # Type coercion & checking
│       │   ├── secret_rules.py  # Secret strength heuristics
│       │   └── drift_rules.py   # Cross-file comparison
│       ├── reporter.py          # Output formatting (terminal, JSON)
│       └── cli.py               # Command-line entry point
├── tests/
│   ├── test_parser.py
│   ├── test_validator.py
│   ├── test_rules/
│   │   ├── test_type_rules.py
│   │   ├── test_secret_rules.py
│   │   └── test_drift_rules.py
│   └── fixtures/
│       ├── valid.env
│       ├── invalid.env
│       └── schema.toml
├── pyproject.toml
├── README.md
└── LICENSE
```

---

## 4. Schema File Format

The schema is declared in a `.env.schema.toml` file (or `.env.schema.json` as an alternative).
TOML is the primary format — readable, standard, and widely supported.

### 4.1 Example Schema

```toml
# .env.schema.toml

[DATABASE_URL]
type     = "url"
required = true
description = "PostgreSQL connection string"

[PORT]
type     = "int"
required = true
range    = [1024, 65535]

[DEBUG]
type     = "bool"
required = false
default  = "false"

[JWT_SECRET]
type        = "str"
required    = true
secret      = true          # triggers secret strength checks
min_length  = 32

[ALLOWED_HOSTS]
type      = "list"           # comma-separated values
required  = false
default   = "localhost"

[LOG_LEVEL]
type    = "str"
required = false
choices = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
default = "INFO"

[RETRY_COUNT]
type    = "int"
required = false
default = "3"
range   = [1, 10]

[API_BASE_URL]
type     = "url"
required = true
schemes  = ["https"]         # only allow HTTPS URLs
```

### 4.2 Supported Types

| Type | Description | Example value |
|---|---|---|
| `str` | Plain string | `my-app` |
| `int` | Integer | `8080` |
| `float` | Float | `3.14` |
| `bool` | Boolean (`true/false/1/0/yes/no`) | `true` |
| `url` | Valid URL (http/https/postgres/etc.) | `https://api.example.com` |
| `email` | Valid email address | `admin@example.com` |
| `list` | Comma-separated list of strings | `host1,host2,host3` |
| `json` | Valid JSON string | `{"key":"value"}` |
| `path` | File or directory path (optional existence check) | `/var/log/app` |
| `uuid` | Valid UUID v4 | `550e8400-e29b-41d4-a716-446655440000` |

---

## 5. Public API

### 5.1 `validate()` — Primary Function

```python
from envguard import validate

result = validate(
    env_file=".env",                      # path to the .env file (required)
    schema=".env.schema.toml",            # path to schema (optional)
    example=".env.example",               # path to example file for drift check (optional)
    strict=False,                         # if True, extra undeclared keys are errors
    check_secrets=True,                   # run secret strength checks
    exit_on_fail=False,                   # if True, sys.exit(1) on any error
)

# result is a ValidationResult object
print(result.is_valid)       # bool
print(result.errors)         # list[ValidationError]
print(result.warnings)       # list[ValidationWarning]
print(result.summary())      # human-readable string
```

### 5.2 `ValidationResult`

```python
@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[ValidationError]
    warnings: list[ValidationWarning]
    env_file: str
    schema_file: str | None

    def summary(self) -> str: ...
    def to_dict(self) -> dict: ...
    def to_json(self) -> str: ...
    def raise_on_error(self) -> None: ...  # raises EnvGuardError if not valid
```

### 5.3 `ValidationError` and `ValidationWarning`

```python
@dataclass
class ValidationError:
    key: str
    code: str           # e.g. "MISSING_REQUIRED", "TYPE_MISMATCH", "INVALID_URL"
    message: str
    suggestion: str     # actionable fix hint

@dataclass
class ValidationWarning:
    key: str
    code: str           # e.g. "WEAK_SECRET", "MISSING_IN_EXAMPLE", "DEFAULT_VALUE"
    message: str
    suggestion: str
```

### 5.4 `load_and_validate()` — Drop-in for `python-dotenv`

Loads values into `os.environ` AND validates in one call:

```python
from envguard import load_and_validate

load_and_validate(
    env_file=".env",
    schema=".env.schema.toml",
    exit_on_fail=True      # recommended for app startup
)
```

### 5.5 `compare()` — Drift Detection

```python
from envguard import compare

drift = compare(".env.development", ".env.production")

print(drift.only_in_dev)    # keys present in dev but not prod
print(drift.only_in_prod)   # keys present in prod but not dev
print(drift.value_differs)  # keys present in both but with different values
```

### 5.6 `scan_secrets()` — Standalone Secret Checker

```python
from envguard import scan_secrets

findings = scan_secrets(".env")

for f in findings:
    print(f.key, f.severity, f.reason)
# JWT_SECRET   HIGH    Value is too short (8 chars, minimum 32 recommended)
# DB_PASSWORD  MEDIUM  Value matches common default password pattern
```

---

## 6. Validation Rules

### 6.1 Error Codes (Fatal)

| Code | Trigger |
|---|---|
| `MISSING_REQUIRED` | A `required = true` key is absent from `.env` |
| `TYPE_MISMATCH` | Value cannot be coerced to the declared type |
| `INVALID_URL` | URL is malformed or uses a disallowed scheme |
| `INVALID_EMAIL` | Email address fails RFC 5322 check |
| `INVALID_JSON` | JSON value fails to parse |
| `VALUE_NOT_IN_CHOICES` | Value not in the `choices` list |
| `OUT_OF_RANGE` | Numeric value outside declared `range` |
| `BELOW_MIN_LENGTH` | String shorter than `min_length` |
| `ABOVE_MAX_LENGTH` | String longer than `max_length` |
| `UNDECLARED_KEY` | Key exists in `.env` but not in schema (only in `strict` mode) |
| `PATH_NOT_FOUND` | Path value does not exist on filesystem (if `must_exist = true`) |

### 6.2 Warning Codes (Non-fatal)

| Code | Trigger |
|---|---|
| `WEAK_SECRET` | Secret value is short, low-entropy, or a known default |
| `DEFAULT_VALUE_IN_USE` | Value matches the schema's `default` — likely not set intentionally |
| `MISSING_IN_EXAMPLE` | Key is in `.env` but absent from `.env.example` |
| `MISSING_IN_ENV` | Key is in `.env.example` but absent from `.env` |
| `PLAINTEXT_SECRET_PATTERN` | Value matches patterns like `password123`, `secret`, `changeme` |
| `HTTP_NOT_HTTPS` | URL uses `http://` when schema declares `schemes = ["https"]` at warning level |
| `EMPTY_VALUE` | Key is present but value is empty string |

### 6.3 Secret Strength Heuristics (for `secret = true` keys)

1. **Length check** — minimum 32 characters recommended for secrets
2. **Entropy check** — Shannon entropy below threshold flags as weak
3. **Blocklist check** — matches against a built-in list of 200+ known bad values:
   `secret`, `password`, `changeme`, `1234`, `admin`, `test`, `example`, `placeholder`, etc.
4. **Pattern check** — sequential characters (`abcdefgh`), repeated chars (`aaaaaaaa`), keyboard walks (`qwerty`)
5. **All-same-case check** — `MYSECRETVALUE` is weaker than mixed case

---

## 7. CLI Interface

Installed as `envguard` command via `[project.scripts]`.

```bash
# Basic validation
envguard validate .env --schema .env.schema.toml

# Validate with example drift check
envguard validate .env --schema .env.schema.toml --example .env.example

# Strict mode — fail on undeclared keys
envguard validate .env --schema .env.schema.toml --strict

# Output as JSON (for CI consumption)
envguard validate .env --schema .env.schema.toml --format json

# Only check secrets, no schema required
envguard secrets .env

# Compare two env files
envguard compare .env.development .env.production

# Generate a schema scaffold from an existing .env
envguard scaffold .env > .env.schema.toml

# Check and exit with code 1 on failure (default in CI)
envguard validate .env --schema .env.schema.toml --exit-on-fail
```

### Exit Codes

| Code | Meaning |
|---|---|
| `0` | All checks passed |
| `1` | One or more errors found |
| `2` | One or more warnings found (no errors) |
| `3` | File not found or unreadable |

---

## 8. Output Format

### 8.1 Terminal (default)

```
envguard v1.0.0 — validating .env against .env.schema.toml

  ❌  MISSING_REQUIRED     DATABASE_URL is required but not set
       → Add DATABASE_URL to your .env file

  ❌  TYPE_MISMATCH        PORT must be an int, got "eighty"
       → Change PORT value to a valid integer, e.g. PORT=8080

  ⚠️   WEAK_SECRET          JWT_SECRET is only 8 characters (minimum 32 recommended)
       → Generate a strong secret: python -c "import secrets; print(secrets.token_hex(32))"

  ⚠️   MISSING_IN_EXAMPLE   STRIPE_KEY exists in .env but not in .env.example
       → Add STRIPE_KEY= (empty) to .env.example so team members know it's needed

  ✅  ALLOWED_HOSTS        valid list
  ✅  LOG_LEVEL            valid choice (INFO)
  ✅  DEBUG                valid bool

─────────────────────────────────────────────
  2 error(s)   2 warning(s)   3 passed
  Status: FAILED
```

### 8.2 JSON (for CI)

```json
{
  "valid": false,
  "env_file": ".env",
  "schema_file": ".env.schema.toml",
  "errors": [
    {
      "key": "DATABASE_URL",
      "code": "MISSING_REQUIRED",
      "message": "DATABASE_URL is required but not set",
      "suggestion": "Add DATABASE_URL to your .env file"
    }
  ],
  "warnings": [
    {
      "key": "JWT_SECRET",
      "code": "WEAK_SECRET",
      "message": "JWT_SECRET is only 8 characters (minimum 32 recommended)",
      "suggestion": "Generate a strong secret: python -c \"import secrets; print(secrets.token_hex(32))\""
    }
  ],
  "summary": {
    "errors": 1,
    "warnings": 1,
    "passed": 5
  }
}
```

---

## 9. Pre-commit Hook Integration

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/yourname/envguard
    rev: v1.0.0
    hooks:
      - id: envguard
        args: ["--schema", ".env.schema.toml", "--exit-on-fail"]
```

---

## 10. `scaffold` Command — Schema Generator

The `envguard scaffold .env` command inspects an existing `.env` and auto-generates
a starter schema with inferred types:

```bash
envguard scaffold .env
```

Output written to stdout (pipe to a file):
```toml
# Auto-generated by envguard scaffold — review and refine before committing

[DATABASE_URL]
type     = "url"       # inferred from value format
required = true
description = ""

[PORT]
type     = "int"       # inferred: value "8080" looks like an int
required = true

[DEBUG]
type    = "bool"       # inferred: value "true"
required = false
default = "false"

[JWT_SECRET]
type      = "str"
required  = true
secret    = true       # inferred: key name contains "SECRET"
min_length = 32
```

Inference rules:
- Key name contains `SECRET`, `KEY`, `TOKEN`, `PASSWORD`, `PASS` → `secret = true`
- Value is `true`/`false`/`yes`/`no`/`1`/`0` → `type = "bool"`
- Value is a valid integer string → `type = "int"`
- Value is a valid URL → `type = "url"`
- Value is a valid email → `type = "email"`
- Value contains commas → `type = "list"`
- Otherwise → `type = "str"`

---

## 11. Development Roadmap

### v1.0.0 — Core
- `.env` parsing
- Schema validation (TOML)
- All error/warning codes above
- Terminal + JSON output
- CLI (`validate`, `secrets`, `compare`, `scaffold`)
- Pre-commit hook support
- 90%+ test coverage

### v1.1.0 — Integrations
- JSON schema format (`.env.schema.json`) as alternative
- `load_and_validate()` public API
- `python-dotenv` interop (accept `dotenv_values()` dict as input)
- GitHub Actions example workflow

### v1.2.0 — Power Features
- Multi-env comparison (`development`, `staging`, `production` all at once)
- Regex pattern validation (`pattern = "^[A-Z]{3}-\\d{4}$"`)
- Optional key groups (`group = "database"`) for selective validation
- Watch mode (`envguard watch .env`) — re-validates on file change

### v2.0.0 — Pydantic Plugin
- Optional `pydantic-settings` bridge: generate Pydantic model from schema file
- FastAPI/Django settings integration examples

---

## 12. Testing Strategy

| Layer | Tool | Target |
|---|---|---|
| Unit tests | `pytest` | Each rule, parser edge cases |
| Integration tests | `pytest` | Full validation pipeline end-to-end |
| CLI tests | `pytest` + `subprocess` | All CLI commands and exit codes |
| Fixture files | static `.env` + schema files | Deterministic, reproducible |
| Coverage | `pytest-cov` | Minimum 90% |
| Linting | `ruff` | Code style |
| Type checking | `mypy` | Strict mode |

---

## 13. `pyproject.toml` Scaffold

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "envguard"
version = "1.0.0"
description = "Validate .env files against a schema with secret strength checking"
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.8"
dependencies = []    # zero runtime dependencies

[project.optional-dependencies]
dev = ["pytest", "pytest-cov", "ruff", "mypy"]

[project.scripts]
envguard = "envguard.cli:main"

[project.urls]
Homepage   = "https://github.com/yourname/envguard"
Repository = "https://github.com/yourname/envguard"
Issues     = "https://github.com/yourname/envguard/issues"

[tool.ruff]
line-length = 88
target-version = "py38"

[tool.mypy]
strict = true
python_version = "3.8"
```
