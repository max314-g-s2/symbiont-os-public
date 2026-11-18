#!/usr/bin/env bash
# bootstrap.sh: entry point run on the SymbiontOS box (Plan Section 5).
#
# Checks for a usable python3 and starts symbiont-install with the arguments given, e.g.
#   sudo ./bootstrap.sh --config /opt/symbiont/config.json --phase all
#
# Deliberately small: CLAUDE.md allows bash only for wrappers and forbids `set -e`
# (gotchas 15 and 16); all real work happens in Python.
# TODO(S15): unpack the release tarball here once its format is defined.
# TODO(S10): the Companion starts this detached (systemd-run) so an SSH drop cannot
#            kill a running phase (gotcha 36).
set -u

if [ "$(id -u)" -ne 0 ]; then
    echo "bootstrap.sh: run as root, e.g. sudo ./bootstrap.sh --phase preflight" >&2
    exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
    echo "bootstrap.sh: python3 not found (Ubuntu Server ships it by default)" >&2
    exit 2
fi

# The installer targets the Python of Ubuntu Server 24.04 (3.12).
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)'; then
    echo "bootstrap.sh: python3 >= 3.12 required, found: $(python3 -V 2>&1)" >&2
    exit 2
fi

here="$(cd -- "$(dirname -- "$0")" && pwd -P)" || exit 2
export PYTHONPATH="${here}/installer${PYTHONPATH:+:${PYTHONPATH}}"

# -P: do not put the current directory on sys.path (the installer runs as root).
exec python3 -P -m symbiont_install "$@"
