# EnvGuard v1.0.0 Release Checklist

Status of the work needed to ship `envguard` to PyPI as a production-ready
package. Items marked `[x]` are done; `[ ]` are outstanding.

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
- [ ] Replace placeholder URLs in `pyproject.toml` (`https://github.com/yourname/envguard`) with the real repo
- [ ] Replace placeholder author (`EnvGuard Contributors`) with real name/email
- [ ] Add `[project.urls]` entries for `Changelog` and `Documentation` once those exist
- [ ] Decide on `Development Status` classifier — currently `5 - Production/Stable`; only keep if we are confident at v1.0.0, otherwise drop to `4 - Beta`
- [ ] Verify `python_requires` and classifiers match the CI matrix
- [ ] Build sdist + wheel locally (`python -m build`) and inspect contents with `tar -tf` / `unzip -l` to confirm no stray cache files are shipped

### Release artefacts
- [ ] `CHANGELOG.md` with the v1.0.0 entry (Keep a Changelog format)
- [ ] `CONTRIBUTING.md` (how to set up dev env, run tests, open PRs)
- [ ] `SECURITY.md` (how to report vulnerabilities — important for a tool that reads secrets)
- [ ] `.pre-commit-hooks.yaml` at repo root so downstream users can wire `envguard` into their `.pre-commit-config.yaml` (spec §9 promises this; the YAML file itself is not yet in the repo)
- [ ] Optional: GitHub issue & PR templates under `.github/`
- [ ] Optional: `CODE_OF_CONDUCT.md`

### Publishing pipeline
- [ ] Add a `release.yml` workflow that builds + publishes to PyPI on tag push (`v*`). Prefer trusted publishing (OIDC) over an API token
- [ ] Reserve the `envguard` name on PyPI (check availability; if taken, pick a fallback)
- [ ] Reserve on TestPyPI and dry-run the upload there before going to PyPI proper
- [ ] Configure GitHub repo secrets / OIDC trust for PyPI
- [ ] Tag-protection rule on `v*` tags

### Manual release dry-run
- [ ] In a clean venv: `pip install dist/envguard-1.0.0-py3-none-any.whl`, then run `envguard validate` against the fixture `.env` to confirm the entry point works post-install
- [ ] Confirm `python -c "from envguard import validate, load_and_validate, compare, scan_secrets"` succeeds — public API is importable from a fresh install
- [ ] Confirm running on Python 3.8 (the floor) — easiest via `uv` or `pyenv`
- [ ] Confirm running on a vanilla Windows shell (no ANSI codes leaking through, ASCII markers render)

### Post-release follow-ups (not blockers)
- [ ] Publish a GitHub Release with notes mirroring the CHANGELOG entry
- [ ] Add a `docs/` site or expand README with the JSON schema example and `load_and_validate()` usage
- [ ] Announce — submit to Awesome Python / r/Python / appropriate channels
- [ ] Open tracking issues for v1.1 spec items not yet implemented (python-dotenv `dotenv_values()` interop, GitHub Actions example workflow as a separate doc)

## Open questions

- Repository URL / owner — needed before packaging metadata can be finalised
- Real maintainer name + email for `pyproject.toml` `authors`
- PyPI publishing identity (org account vs. personal)
- Whether to ship as `1.0.0` or cut a `1.0.0rc1` first via TestPyPI
