# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
pip install -e .[dev]                              # install with dev tools (pytest, ruff, mypy)
pytest                                             # run full test suite
pytest --cov=envguard --cov-report=term-missing --cov-fail-under=97  # exactly what CI runs
pytest tests/test_rules/test_type_rules.py         # single file
pytest tests/test_rules/test_type_rules.py::test_url_scheme_allowlist  # single test
ruff check .                                       # lint
mypy                                               # strict type check (configured to scan src/envguard)
envguard validate .env --schema .env.schema.toml   # exercise the CLI after install
```

CI enforces **97% coverage** (`--cov-fail-under=97`), so a new branch without a test fails the build even when every test passes locally.

Target runtimes are pinned by CI: Linux on Python 3.8 / 3.10 / 3.12 plus Windows on 3.12. Anything you write must run on 3.8.

The CLI has four subcommands — `validate`, `secrets`, `compare`, `scaffold` — all of which accept `--format terminal|json` except `scaffold`, which writes a starter TOML schema to stdout.

## Architecture

The library is structured as a thin orchestration layer (`validator.py`) over three independent rule modules. The boundary the design defends:

- **Parsing produces dumb data** (`parser.py`) — `ParsedEnv` and `Schema` are plain dataclasses. The `.env` parser handles `export` prefixes, single/double-quoted values with escape sequences, and inline `# comments`. The schema parser accepts both `.env.schema.toml` (via a hand-rolled constrained TOML reader — top-level tables, scalar/bool/single-line-array values only) and `.env.schema.json`. The TOML subset is deliberate: it keeps the package stdlib-only on Python 3.8, where `tomllib` does not exist. If users hit the subset's limits the parser raises `EnvGuardParseError` directing them to JSON.
- **Rules are pure functions** (`rules/type_rules.py`, `rules/secret_rules.py`, `rules/drift_rules.py`). Each type checker returns `None` on success or a `(code, message, suggestion)` tuple on failure. They never raise on bad values and never know about `ValidationError` — the validator wraps results.
- **`validator.validate()` is the only place that assembles `ValidationError`/`ValidationWarning`.** It walks the schema (not the env), so missing-required is detected; extra keys are only errors under `strict=True` via `_check_undeclared`. When no schema is supplied, it still runs secret heuristics on keys whose names look like credentials per `_looks_like_secret_key` — that helper deliberately omits bare `API` because it false-flags `API_BASE_URL`.
- **Reporter is the only I/O.** `reporter.py` is the single module that touches `sys.stdout`, env vars (`NO_COLOR`, `ENVGUARD_FORCE_COLOR`), or ANSI codes. Output markers are ASCII (`[X]`, `[!]`, `[OK]`) rather than emoji — the spec showed emoji but the implemented reporter intentionally uses plain ASCII to render reliably on Windows terminals.

Public surface is re-exported from `src/envguard/__init__.py`: `validate`, `load_and_validate`, `compare`, `scan_secrets`, and the result/finding dataclasses. The CLI entry point is wired in `pyproject.toml` as `envguard = "envguard.cli:main"`.

### Packaging identity

The PyPI **distribution** is `dotenv-lint`; the **import package and CLI command** are both `envguard`. `envguard` and its near-variants were unavailable on PyPI, so users `pip install dotenv-lint` but then `import envguard` / run `envguard`. Never rename one to match the other — the split is intentional and documented in `README.md`.

### Adding a new validation rule

A new type checker is one function in `rules/type_rules.py` returning `CheckResult` plus an entry in the `CHECKERS` dict. A new constraint extends `check_constraints` and adds a field to `SchemaEntry` in `parser.py` (and the corresponding field assignment in `_build_schema`). A new error/warning code only needs to be emitted from the validator — `reporter.py` formats by code-as-string and requires no changes.

### Exit code contract

The CLI exit codes are part of the public API and asserted by CI/pre-commit users: `0` pass, `1` errors, `2` warnings-only, `3` file unreadable. Don't conflate these — `validator.validate(exit_on_fail=True)` only exits on `1` (errors); warning-only `2` is the CLI's responsibility. `3` is produced solely by `cli.main`'s outer `except` block, which converts `FileNotFoundError` / `EnvGuardParseError` / `OSError` into that code — rule and validator modules must let those propagate rather than catching them.

### Releasing

Version strings are duplicated in **four** files and must be bumped together: `pyproject.toml`, `src/envguard/__init__.py` (`__version__`), `src/envguard/cli.py` (`_VERSION`, backs `--version`), and `src/envguard/reporter.py` (`_VERSION`, printed in the terminal header). Also update `CHANGELOG.md` and the `rev:` pin in the `README.md` pre-commit snippet.

Publishing is automated in `.github/workflows/release.yml` via PyPI Trusted Publishing (OIDC) — there are no API tokens. Pushing a full version tag (`v1.2.3`) publishes to PyPI; a manual `workflow_dispatch` defaults to TestPyPI. Both rely on GitHub environments named `pypi` / `testpypi`.

### GitHub Action

`action.yml` at the repo root is a composite action (`uses: FaraiMacheka/envguard@v1`). It installs the envguard source from its own checkout (`$GITHUB_ACTION_PATH`) into a private virtualenv, so the action ref *is* the envguard version — it does not pull from PyPI. Inputs reach the script through `env:`, never by `${{ }}` interpolation inside `run:`; keep it that way, since interpolation would allow shell injection. The CLI's exit-code contract is preserved in the `exit-code` output, but the step itself treats `2` (warnings only) as success unless `fail-on-warnings` is `"true"`. The `action` job in `ci.yml` exercises it via `uses: ./` on Linux, Windows and macOS.

Consumers pin to the moving major tag `v1`, so after each release move it: `git tag -f v1 vX.Y.Z && git push -f origin v1`. The release workflow's tag filter is deliberately `v[0-9]+.[0-9]+.[0-9]+` rather than `v*` so that pushing `v1` can never publish to PyPI — do not loosen it.

## Conventions

- **Python 3.8 compatibility is enforced** by `ruff` (`target-version = "py38"`) for syntax and by the **Python 3.8 CI test leg** for runtime/stdlib behaviour — *not* by mypy. Modern mypy refuses to target 3.8 (2.x requires `python_version >= 3.10`, 1.20 requires `>= 3.9`) and silently falls back to the running interpreter, so `[tool.mypy] python_version` is set to `"3.10"`: the oldest target mypy accepts, which still guards against 3.11+/3.12-only typing and stdlib APIs. Raise it only if a future mypy forces it; never mistake it for the package's supported floor, which stays at 3.8 via `requires-python`. `UP006/UP007/UP035/UP045` are ignored so `typing.List/Dict/Optional/Union` stay (`UP045` requires **ruff >= 0.9** — older ruff aborts the whole run with `Unknown rule selector`, which is why the dev extra pins that floor) — do not switch to PEP 604 `X | Y` or built-in generics in runtime positions. Every module that contains code starts with `from __future__ import annotations`, which is what makes the few lowercase built-in generics that do appear in pure annotations (e.g. `_infer_type() -> tuple[str, str]` in `cli.py`) legal on 3.8; the same syntax outside an annotation would raise at import time on 3.8.
- **Zero runtime dependencies.** `dependencies = []` in `pyproject.toml` is load-bearing — it's why the TOML subset parser exists. Do not add a runtime dep without a discussion; dev tooling (`pytest`, `ruff`, `mypy`) is fine.
- **`mypy --strict`** runs in CI against `src/envguard`. New code must type-check cleanly.
