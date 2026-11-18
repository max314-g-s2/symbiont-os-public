"""Phase 10_airgap: Air-gap toggle (placeholder, implemented in S8).

What it does (Plan 4.1):
``symbiont-airgap`` with air-gap tests 1 to 12 and HMAC logging of transitions.

Verify: offline 12/12, online restores internet.

Gotchas: G16, G27 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class AirgapPhase(PlaceholderPhase):
    id = "10_airgap"
    name = "airgap"
    title = "Air-gap toggle"
    session = "S8"


PHASE = AirgapPhase
