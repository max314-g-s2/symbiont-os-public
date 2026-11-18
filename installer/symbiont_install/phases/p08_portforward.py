"""Phase 08_portforward: Port forwarding (placeholder, implemented in S6).

What it does (Plan 4.1):
Host DNAT and MASQUERADE after libvirtd, or libvirt's nftables backend where available.

Verify: the Vault, Studio and Deep Research ports are reachable from the Fedora host.

Gotchas: G6, G7, G26 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class PortforwardPhase(PlaceholderPhase):
    id = "08_portforward"
    name = "portforward"
    title = "Port forwarding"
    session = "S6"


PHASE = PortforwardPhase
