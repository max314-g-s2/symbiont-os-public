"""symbiont_install: the SymbiontOS installer (``symbiont-install``).

Runs on the box as root: ``sudo python3 -m symbiont_install --config /opt/symbiont/config.json``.
Standard library only (D7). Phases are idempotent (``check()`` before ``run()``), report progress
as JSON lines on stdout and record their state in ``state.json`` (Plan Section 6).
"""

__version__ = "0.1.0.dev0"
