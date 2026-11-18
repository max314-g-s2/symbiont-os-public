"""Phase 11_console: Symbiont Console (placeholder, implemented in S9).

What it does (Plan 4.1):
Console service, self-signed certificate, sudo allowlist, admin credentials.

Verify: login works, ``/status`` answers.

Gotchas: G37 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class ConsolePhase(PlaceholderPhase):
    id = "11_console"
    name = "console"
    title = "Symbiont Console"
    session = "S9"


PHASE = ConsolePhase
