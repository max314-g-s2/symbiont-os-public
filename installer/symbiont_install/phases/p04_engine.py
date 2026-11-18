"""Phase 04_engine: Engine (symbiont-llm) (placeholder, implemented in S4).

What it does (Plan 4.1):
llama.cpp release binary for the backend, the ``symbiont-llm`` user, systemd units (router
chat instance, embeddings instance, optional reranker), ``--api-key-file``, systemd sandbox,
nftables uid rules. Detects the backend again (Vulkan, NVIDIA) after phase 01.

Verify: ``/v1/models`` answers with the key and refuses without it.

Gotchas: G3, G4, G5, G28 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class EnginePhase(PlaceholderPhase):
    id = "04_engine"
    name = "engine"
    title = "Engine (symbiont-llm)"
    session = "S4"


PHASE = EnginePhase
