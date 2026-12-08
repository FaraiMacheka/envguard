# Changelog

All notable changes to envguard are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.2] - 2026-12-08

### Added
- GitHub Action (`action.yml`): `uses: FaraiMacheka/envguard@v1` validates a
  `.env` file in CI on Linux, macOS and Windows runners. Warnings alone do
  not fail the step unless `fail-on-warnings` is `"true"`.
- `Funding` project URL and a Support section in the README.

### Changed
- The release workflow now publishes only on full version tags (`v1.2.3`),
  so the moving `v1` tag used by the Action cannot trigger a PyPI publish.

## [1.0.1] - 2026-12-08

### Fixed
- TOML schemas: a `#` inside a quoted string (e.g. `description = "see #12"`
  or `choices = ["#fff"]`) no longer truncates the line and fails with a
  misleading "unterminated string" error.
- TOML schemas: an escaped quote inside an array item (`["a\"b", "c"]`) no
  longer merges the items into one string.
- TOML schemas: trailing content after a string (`x = "a" "b"`) is now
  rejected instead of being silently folded into the value.
- `.env` files: an escaped quote inside a double-quoted value
  (`FOO="say \"hi\""`) no longer truncates the value at the escape.
- `.env` and schema files saved with a UTF-8 byte-order mark (common with
  Windows editors) now parse instead of failing on the first line.
- JSON schemas: malformed JSON, or a top-level value that is not an object,
  now reports a parse error with exit code `3` instead of a Python traceback.

## [1.0.0] - 2026-05-11

Initial release.

### Added
- `validate()` Python API and `envguard validate` CLI subcommand
- Schema format with TOML and JSON support
- Ten built-in types: `str`, `int`, `float`, `bool`, `url`, `email`, `list`,
  `json`, `path`, `uuid`
- Constraints: `required`, `default`, `description`, `secret`, `choices`,
  `range`, `schemes`, `min_length`, `max_length`, `must_exist`
- Five secret-strength heuristics (length, Shannon entropy, blocklist of
  ~80 known weak values, sequential / repeated / keyboard-walk patterns,
  all-same-case)
- `compare()` API and `envguard compare` for drift detection across env files
- `scan_secrets()` API and `envguard secrets` for standalone secret checks
- `envguard scaffold` for generating starter schemas from an existing `.env`
- `load_and_validate()` as a drop-in for `python-dotenv`
- Terminal output with `NO_COLOR` / `ENVGUARD_FORCE_COLOR` support
- JSON output (`--format json`) for CI consumption
- Pre-commit hook support via `.pre-commit-hooks.yaml`
- CI matrix on Linux (Python 3.8 / 3.10 / 3.12) and Windows (Python 3.12)
- Test suite at 98% coverage, enforced via `--cov-fail-under=97`
- `mypy --strict` clean against the public surface

### Exit codes (public contract)
- `0` — all checks passed
- `1` — one or more errors
- `2` — warnings only, no errors
- `3` — file not found or unreadable

[Unreleased]: https://github.com/FaraiMacheka/envguard/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/FaraiMacheka/envguard/releases/tag/v1.0.2
[1.0.1]: https://github.com/FaraiMacheka/envguard/releases/tag/v1.0.1
[1.0.0]: https://github.com/FaraiMacheka/envguard/releases/tag/v1.0.0
