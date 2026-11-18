"""Phase 05_models: Models (placeholder, implemented in S4).

What it does (Plan 4.1):
Manifest download with sha256, resumable, per tier; preset INI.

Verify: each default model loads and answers a known-answer prompt.

Gotchas: G4, G5 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class ModelsPhase(PlaceholderPhase):
    id = "05_models"
    name = "models"
    title = "Models"
    session = "S4"


PHASE = ModelsPhase
