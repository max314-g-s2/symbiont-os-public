"""Phase 09_security: Security layers (placeholder, implemented in S7).

What it does (Plan 4.1):
nftables engine restriction, tcpdump services, HMAC logger, sealing (client public key),
USBGuard, auditd rules, NVMe tamper baseline, KSM off, container ``no-new-privileges`` and
``cap_drop``, digest pins.

Verify: each layer's self-test.

Gotchas: G15, G16, G17, G18, G19, G20 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class SecurityPhase(PlaceholderPhase):
    id = "09_security"
    name = "security"
    title = "Security layers"
    session = "S7"


PHASE = SecurityPhase
