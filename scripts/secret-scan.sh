#!/usr/bin/env bash
# secret-scan.sh: scan the whole git history for secrets (D8, D14).
#
# Run before every push and before the repository is made public. CI runs the same
# scan (gitleaks job in .github/workflows/lint.yml). Needs gitleaks >= 8.19, which
# provides the `git` subcommand.
set -u

if ! command -v gitleaks >/dev/null 2>&1; then
    echo "secret-scan.sh: gitleaks not found; see https://github.com/gitleaks/gitleaks/releases" >&2
    exit 2
fi

repo_root="$(git rev-parse --show-toplevel)" || exit 2
exec gitleaks git --redact --verbose --log-opts="--all" "$repo_root"
