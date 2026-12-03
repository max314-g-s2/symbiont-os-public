# Contributing to SymbiontOS

Read [CLAUDE.md](CLAUDE.md) first. Its non-negotiables apply to human and AI contributors alike.

## Two repositories

The work is done in a private repository. The public repository `max314-g-s2/symbiont-os-public`
receives its `main` by the maintainer's push after a merge (D131 in
[docs/decision_log.md](docs/decision_log.md)). Pull requests are switched off there: a commit
merged there would be missing in the private `main`, and the next push would be refused. Issues
there are open to invited collaborators only. For everyone else the public repository is
read-only today. Security reports have their own channels: [SECURITY.md](SECURITY.md).

The workflow below is the one of the private repository.

## Workflow

- Work on a feature branch and open a pull request against `main`; nothing is pushed to `main`
  directly. Pull requests are merged by squash.
- Keep commits small and messages factual. Reference the plan section, phase or gotcha number
  (see [docs/troubleshooting.md](docs/troubleshooting.md)) that motivates the change.
- Every change to hardware detection, templating or state handling comes with a unit test.

## Rules for code

- The installer (`installer/`) uses the Python 3 standard library only and must run on the
  Python shipped with Ubuntu Server 24.04 (3.12).
- No machine-specific literals in code: interface names, IP addresses, hostnames, usernames,
  keys and model paths come from `config.json` or from detection. Product defaults such as the
  default subnets live only in `installer/symbiont_install/defaults.py`.
- No secrets anywhere in the repository: not in code, docs, test fixtures or commit history.
  Secrets are generated per install. gitleaks runs in CI.
- Bash only for small wrappers, and never `set -e` with pipelines. Call subprocesses from Python
  and check return codes explicitly.
- Test fixtures that imitate command output must not contain real serial numbers, MAC addresses
  or IP addresses. Use the documentation ranges (MAC `00:00:5e:00:53:xx`, IPv4 `192.0.2.0/24`).

## Local checks

The development tools are pinned in `requirements-dev.txt`, the same file CI uses:

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements-dev.txt
```

Then run what CI runs:

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

```bash
cd installer && ../.venv/bin/python -m pytest -q
```

```bash
git ls-files -z '*.sh' | xargs -0 -r .venv/bin/shellcheck
```

```bash
.venv/bin/python scripts/check-compose.py --render-only
```

The installer tests are plain `unittest` test cases, so `python3 -m unittest discover -s tests -t .`
inside `installer/` also works without any tools installed. Before pushing, run
`scripts/secret-scan.sh` (needs a local gitleaks).

## License

By contributing you agree that your contributions are licensed under the
[Apache License 2.0](LICENSE), the license of this repository.
