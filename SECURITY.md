# Security

## Reporting a problem

Please use GitHub's **private vulnerability reporting** for this repository (Security tab → "Report a vulnerability") rather than a public issue. This is a student project maintained in spare time, so there's no guaranteed response time.

## What's in place

- CI runs ruff's security rules (flake8-bandit) and `pip-audit` on the installed dependencies.
- Programs run in a VM with no file, network or system access: the only built-ins are `print`, `len`, `str`, `type`, `push`, `pop`, `floor` and `clock`.
- Limits stop runaway programs: at most 2,000 nested calls, strings and lists up to 10 million items, `--max-steps N` to cap instructions, and deeply nested code gives an error instead of crashing Python.

Dependabot checks for updates to dependencies and GitHub Actions every week.
