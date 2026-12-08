# EnvGuard v1.0.0 Release Checklist

**Status: shipped 2026-05-11.**
[PyPI](https://pypi.org/project/dotenv-lint/1.0.0/) ·
[Release notes](https://github.com/FaraiMacheka/envguard/releases/tag/v1.0.0) ·
[Tag](https://github.com/FaraiMacheka/envguard/tree/v1.0.0)

Historical record of the work that took `envguard` from spec to a
production-ready package on PyPI. Items marked `[x]` are done; `[ ]` items
are post-release follow-ups that did not block v1.0.0.

## Done

### Library core
- [x] `parser.py` — `.env` parser (quotes, escapes, `export`, inline comments)
- [x] `parser.py` — TOML schema reader (stdlib-only subset) and JSON schema reader
- [x] `validator.py` — orchestration assembling `ValidationResult`
- [x] `rules/type_rules.py` — `str`, `int`, `float`, `bool`, `url`, `email`, `list`, `json`, `path`, `uuid`
- [x] `rules/type_rules.py` — constraints: `choices`, `range`, `min_length`, `max_length`, `schemes`, `must_exist`
- [x] `rules/secret_rules.py` — five heuristics (length, entropy, blocklist, pattern, all-same-case)
- [x] `rules/drift_rules.py` — `compare()` across env files
- [x] `reporter.py` — terminal output (ASCII markers, `NO_COLOR` / `ENVGUARD_FORCE_COLOR`) and JSON
- [x] `cli.py` — `validate`, `secrets`, `compare`, `scaffold` subcommands
- [x] Public API re-exports in `src/envguard/__init__.py`
- [x] `load_and_validate()` (v1.1 feature, already landed)

### Quality / CI
- [x] `pyproject.toml` with zero runtime deps, py3.8 floor, hatchling build
- [x] `ruff` configured (`py38` target, UP006/007/035/045 ignored)
- [x] `mypy --strict` configured against `src/envguard`
- [x] GitHub Actions CI: lint + mypy job, test matrix (Linux py3.8/3.10/3.12 + Windows py3.12)
- [x] Test suite scaffolded: `test_parser.py`, `test_validator.py`, `test_cli.py`, `test_rules/*`
- [x] Fixture files (`valid.env`, `invalid.env`, `schema.toml`)
- [x] `README.md` with install, quick start, exit-code table, schema format
- [x] `LICENSE` (MIT)
- [x] `CLAUDE.md` (architecture / contributor guide for AI assistants)

## Pre-release work (completed)

### Tests & coverage
- [x] Coverage at 98% (124 tests, all passing). Live code paths covered; remaining 19 lines are defensive/unreachable (cli help fallthrough, urlparse exception in scaffold, env fallback dead branch, `_strip_toml_inline_comment` for a quoted-key form the parser doesn't accept)
- [x] CI enforces `--cov-fail-under=97` so regressions break the build
- [ ] Verify Windows-specific paths in `path` type tests behave on the `windows-latest` runner (currently only smoke-checked on local Windows; CI matrix already includes `windows-latest` / py3.12)
- [x] Smoke-test the four exit codes (`0`, `1`, `2`, `3`) from the CLI in `test_cli.py`

### Packaging metadata
- [x] Real URLs in `pyproject.toml` (`https://github.com/FaraiMacheka/envguard`)
- [x] Real author + email (`Farai Macheka <farai.m.macheka@gmail.com>`)
- [x] `[project.urls]` includes `Changelog`
- [x] `Development Status :: 4 - Beta` (was `5 - Production/Stable` — dropped pending first real-world usage)
- [x] `python_requires = ">=3.8"` matches CI matrix
- [x] Build sdist + wheel locally (`python -m build`) and inspect contents to confirm no stray cache files are shipped (also covered by the dry-run build below)

### Release artefacts
- [x] `CHANGELOG.md` with the v1.0.0 entry (Keep a Changelog format)
- [x] `SECURITY.md` (private disclosure + threat-model notes about values leaking into error messages)
- [x] `.pre-commit-hooks.yaml` at repo root; README documents the consumer config
- [ ] `CONTRIBUTING.md` (how to set up dev env, run tests, open PRs)
- [ ] Optional: GitHub issue & PR templates under `.github/`
- [ ] Optional: `CODE_OF_CONDUCT.md`

### Publishing pipeline
- [x] `release.yml` workflow: builds on tag push, publishes to PyPI via OIDC trusted publishing; manual dispatch publishes to TestPyPI
- [x] PyPI distribution name decided: **`dotenv-lint`** (`envguard` is taken; `py-envguard` was rejected by PyPI's name-similarity filter). Import name + CLI command stay as `envguard`.
- [x] GitHub environments `pypi` and `testpypi` created (Settings → Environments). Confirmed working — the workflow reached the `pypa/gh-action-pypi-publish` step.
- [x] Pending publishers registered on https://pypi.org and https://test.pypi.org for project `dotenv-lint` — account-level pending publisher entries (not project-scoped to the old `py-envguard` slot on TestPyPI). TestPyPI dry-run upload succeeded.
- [ ] Tag-protection rule on `v*` tags so only maintainers can trigger a publish

### Manual release dry-run
- [x] Build sdist + wheel locally — `python -m build` produces `dotenv_lint-1.0.0-py3-none-any.whl` and `.tar.gz`; wheel contents inspected, no stray cache files
- [x] In a clean venv: installed `dotenv-lint==1.0.0` from TestPyPI and ran `envguard validate` against `tests/fixtures/valid.env` (exit 0) and `invalid.env` (exit 1) — entry point works post-install
- [x] Confirmed `python -c "from envguard import validate, load_and_validate, compare, scan_secrets"` succeeds — public API importable from a fresh install
- [ ] Confirm running on Python 3.8 (the floor) — local smoke was on 3.10; CI matrix already exercises 3.8 on Linux
- [x] Re-triggered `release.yml` with `target=testpypi` after registering the account-level pending publisher and installed `dotenv-lint==1.0.0` from TestPyPI before tagging `v1.0.0`

### Post-release follow-ups (not blockers)
- [x] Publish a GitHub Release with notes mirroring the CHANGELOG entry — https://github.com/FaraiMacheka/envguard/releases/tag/v1.0.0
- [ ] Add a `docs/` site or expand README with the JSON schema example and `load_and_validate()` usage
- [ ] Announce — submit to Awesome Python / r/Python / appropriate channels
- [ ] Open tracking issues for v1.1 spec items not yet implemented (python-dotenv `dotenv_values()` interop, GitHub Actions example workflow as a separate doc)
- [x] Fix the known TOML-subset bug: `_strip_toml_inline_comment` was guarded by `_starts_with_quote(raw_line)` which never fired for the schema syntax we accept, so `key = "has # inside"` was miscut. The comment stripper now runs unconditionally and is escape-aware (fixed after v1.0.0; see `[Unreleased]` in `CHANGELOG.md`).

## Open questions

- ~~Whether to ship as `1.0.0` directly or cut `1.0.0rc1` first via TestPyPI~~
  Resolved: shipping `1.0.0` directly. TestPyPI dry-run of `dotenv-lint==1.0.0` succeeded (install, CLI entry point, public API import all verified).
