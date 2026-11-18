"""Phase 12_verify: Full verification (placeholder, implemented in S8).

What it does (Plan 4.1):
Full verification suite, JSON report, install report for the Companion.

Verify: report delivered.

Gotchas: G27 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class VerifyPhase(PlaceholderPhase):
    id = "12_verify"
    name = "verify"
    title = "Full verification"
    session = "S8"


PHASE = VerifyPhase
