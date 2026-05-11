# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
pip install -e .[dev]                              # install with dev tools (pytest, ruff, mypy)
pytest                                             # run full test suite
pytest --cov=envguard --cov-report=term-missing    # tests with coverage (CI uses this)
pytest tests/test_rules/test_type_rules.py         # single file
pytest tests/test_rules/test_type_rules.py::test_url_scheme_allowlist  # single test
ruff check .                                       # lint
mypy                                               # strict type check (configured to scan src/envguard)
envguard validate .env --schema .env.schema.toml   # exercise the CLI after install
```

Target runtimes are pinned by CI: Linux on Python 3.8 / 3.10 / 3.12 plus Windows on 3.12. Anything you write must run on 3.8.

## Architecture

The library is structured as a thin orchestration layer (`validator.py`) over three independent rule modules. The boundary the design defends:

- **Parsing produces dumb data** (`parser.py`) — `ParsedEnv` and `Schema` are plain dataclasses. The `.env` parser handles `export` prefixes, single/double-quoted values with escape sequences, and inline `# comments`. The schema parser accepts both `.env.schema.toml` (via a hand-rolled constrained TOML reader — top-level tables, scalar/bool/single-line-array values only) and `.env.schema.json`. The TOML subset is deliberate: it keeps the package stdlib-only on Python 3.8, where `tomllib` does not exist. If users hit the subset's limits the parser raises `EnvGuardParseError` directing them to JSON.
- **Rules are pure functions** (`rules/type_rules.py`, `rules/secret_rules.py`, `rules/drift_rules.py`). Each type checker returns `None` on success or a `(code, message, suggestion)` tuple on failure. They never raise on bad values and never know about `ValidationError` — the validator wraps results.
- **`validator.validate()` is the only place that assembles `ValidationError`/`ValidationWarning`.** It walks the schema (not the env), so missing-required is detected; extra keys are only errors under `strict=True` via `_check_undeclared`. When no schema is supplied, it still runs secret heuristics on keys whose names look like credentials per `_looks_like_secret_key` — that helper deliberately omits bare `API` because it false-flags `API_BASE_URL`.
- **Reporter is the only I/O.** `reporter.py` is the single module that touches `sys.stdout`, env vars (`NO_COLOR`, `ENVGUARD_FORCE_COLOR`), or ANSI codes. Output markers are ASCII (`[X]`, `[!]`, `[OK]`) rather than emoji — the spec showed emoji but the implemented reporter intentionally uses plain ASCII to render reliably on Windows terminals.

Public surface is re-exported from `src/envguard/__init__.py`: `validate`, `load_and_validate`, `compare`, `scan_secrets`, and the result/finding dataclasses. The CLI entry point is wired in `pyproject.toml` as `envguard = "envguard.cli:main"`.

### Adding a new validation rule

A new type checker is one function in `rules/type_rules.py` returning `CheckResult` plus an entry in the `CHECKERS` dict. A new constraint extends `check_constraints` and adds a field to `SchemaEntry` in `parser.py` (and the corresponding field assignment in `_build_schema`). A new error/warning code only needs to be emitted from the validator — `reporter.py` formats by code-as-string and requires no changes.

### Exit code contract

The CLI exit codes are part of the public API and asserted by CI/pre-commit users: `0` pass, `1` errors, `2` warnings-only, `3` file unreadable. Don't conflate these — `validator.validate(exit_on_fail=True)` only exits on `1` (errors); warning-only `2` is the CLI's responsibility.

## Conventions

- **Python 3.8 compatibility is enforced** by `ruff` (`target-version = "py38"`) and `mypy` (`python_version = "3.8"`). `UP006/UP007/UP035/UP045` are ignored so `typing.List/Dict/Optional/Union` stay — do not switch to PEP 604 `X | Y` or built-in generics.
- **Zero runtime dependencies.** `dependencies = []` in `pyproject.toml` is load-bearing — it's why the TOML subset parser exists. Do not add a runtime dep without a discussion; dev tooling (`pytest`, `ruff`, `mypy`) is fine.
- **`mypy --strict`** runs in CI against `src/envguard`. New code must type-check cleanly.
