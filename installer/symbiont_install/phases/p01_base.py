"""Phase 01_base: Base system (placeholder, implemented in S3).

What it does (Plan 4.1):
Packages, HWE stack, snapd purge, sysctl, CPU governor, groups, ``symbiont-*`` users. Repairs
a half-configured dpkg (``dpkg --configure -a``) before any package work.

Verify: ``dpkg -l`` and sysctl readback.

Gotchas: G17, G36 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class BasePhase(PlaceholderPhase):
    id = "01_base"
    name = "base"
    title = "Base system"
    session = "S3"


PHASE = BasePhase
