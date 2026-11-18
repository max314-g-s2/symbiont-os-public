"""Phase 07_vm_stacks: Vault and Studio stacks (placeholder, implemented in S6).

What it does (Plan 4.1):
Vault: nginx (login and trusted header), Open WebUI, Docling, PaddleOCR layout service,
``symbiont-ingest``. Studio: the same plus SearXNG, Valkey and Local Deep Research. Images reach
the Vault offline; RAG settings, bypass toggles, RAG templates, model profiles, avatar.

Verify: both UIs log in with the wizard username.

Gotchas: G1, G2, G21, G22, G23, G24, G29, G31, G32 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class VmStacksPhase(PlaceholderPhase):
    id = "07_vm_stacks"
    name = "vm-stacks"
    title = "Vault and Studio stacks"
    session = "S6"


PHASE = VmStacksPhase
