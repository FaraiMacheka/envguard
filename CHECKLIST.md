# EnvGuard v1.0.0 Release Checklist

Status of the work needed to ship `envguard` to PyPI as a production-ready
package. Items marked `[x]` are done; `[ ]` are outstanding.

> ## Resume here
>
> **Parked on:** TestPyPI dry-run failed with `400 Non-user identities cannot
> create new projects` — the OIDC handshake worked, so the pending publisher
> trust is wired up, but the **PyPI Project Name** field in the pending
> publisher does not match the metadata name `dotenv-lint`.
>
> **First action on resume:**
> 1. Open https://test.pypi.org/manage/account/publishing/ and confirm the
>    pending publisher row for `release.yml` on `FaraiMacheka/envguard` has
>    **PyPI Project Name = `dotenv-lint`** (exact: lowercase, hyphen). If it
>    reads `envguard`, `py-envguard`, `dotenv_lint`, etc., delete and re-add.
> 2. Apply the same fix at https://pypi.org/manage/account/publishing/
>    (environment `pypi` instead of `testpypi`).
> 3. Re-trigger the TestPyPI publish: GitHub web UI → Actions → Release →
>    Run workflow → target=`testpypi`.
> 4. Once green, follow the **Manual release dry-run** section below, then
>    tag `v1.0.0` to trigger the PyPI publish.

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

## To do before publishing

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
- [ ] Build sdist + wheel locally (`python -m build`) and inspect contents to confirm no stray cache files are shipped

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
- [~] Pending publishers registered on https://pypi.org and https://test.pypi.org — OIDC trust works, but the *PyPI Project Name* field on at least one entry does not match `dotenv-lint`. Fix per the **Resume here** block above before the next attempt.
- [ ] Tag-protection rule on `v*` tags so only maintainers can trigger a publish

### Manual release dry-run
- [x] Build sdist + wheel locally — `python -m build` produces `dotenv_lint-1.0.0-py3-none-any.whl` and `.tar.gz`; wheel contents inspected, no stray cache files
- [ ] In a clean venv: `pip install dist/dotenv_lint-1.0.0-py3-none-any.whl`, then run `envguard validate` against the fixture `.env` to confirm the entry point works post-install
- [ ] Confirm `python -c "from envguard import validate, load_and_validate, compare, scan_secrets"` succeeds — public API is importable from a fresh install
- [ ] Confirm running on Python 3.8 (the floor) — easiest via `uv` or `pyenv`
- [ ] After fixing the pending-publisher name, re-trigger `release.yml` with `target=testpypi` and install with `pip install -i https://test.pypi.org/simple/ dotenv-lint==1.0.0` before tagging `v1.0.0`

### Post-release follow-ups (not blockers)
- [ ] Publish a GitHub Release with notes mirroring the CHANGELOG entry
- [ ] Add a `docs/` site or expand README with the JSON schema example and `load_and_validate()` usage
- [ ] Announce — submit to Awesome Python / r/Python / appropriate channels
- [ ] Open tracking issues for v1.1 spec items not yet implemented (python-dotenv `dotenv_values()` interop, GitHub Actions example workflow as a separate doc)
- [ ] Fix the known TOML-subset bug: `_strip_toml_inline_comment` is guarded by `_starts_with_quote(raw_line)` which never fires for the schema syntax we accept, so `key = "has # inside"` would be miscut. Either make the comment stripper run unconditionally, or remove the dead branch.

## Open questions

- Whether to ship as `1.0.0` directly or cut `1.0.0rc1` first via TestPyPI
  (TestPyPI dry-run not yet completed — see **Resume here**)
