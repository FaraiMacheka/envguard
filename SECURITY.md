# Security Policy

## Reporting a vulnerability

If you find a security issue in `envguard`, please report it privately
by emailing **farai.m.macheka@gmail.com** rather than opening a public GitHub
issue.

Please include:

- A description of the issue and its impact
- Steps to reproduce
- Affected version(s)
- Any suggested mitigation (optional)

We aim to acknowledge reports within **5 working days** and to ship a
patched release within **30 days** of confirmation. If you'd like to be
credited in the CHANGELOG, let us know in your report.

## Supported versions

| Version | Supported |
|---------|-----------|
| 1.0.x   | Yes       |
| < 1.0   | No        |

## Threat model and known behaviour

`envguard` is a development / CI tool that reads `.env` and schema files
from the local filesystem. It does **not** send data over the network,
write to disk outside `os.environ` (via `load_and_validate()`), or
execute values it reads.

A few behaviours worth being aware of when running in shared CI logs:

- **Error messages include values.** Codes like `TYPE_MISMATCH`,
  `VALUE_NOT_IN_CHOICES`, and `OUT_OF_RANGE` print the offending value
  verbatim so that authors can fix the input. This applies even to keys
  marked `secret = true` in the schema. If a malformed secret value ends
  up in a CI log, treat it as exposed and rotate it.
- **`scan_secrets` and the `WEAK_SECRET` warning do not print the value
  itself** — only the key name and the reason (e.g. "is only 8
  characters"). The plaintext is never echoed back by the secret-strength
  checks.
- **`load_and_validate()` writes values into `os.environ`** of the
  current process. Downstream code that re-emits environment variables
  (debug dumps, exception handlers) may surface those values.

If any of this is a concern for your environment, use `--format json`
and filter the output before sending it to a shared sink, or run with
`--exit-on-fail` so that errors fail the job without printing the
detailed message to a public log.
