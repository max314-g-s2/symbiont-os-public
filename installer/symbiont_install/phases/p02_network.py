"""Phase 02_network: Network (placeholder, implemented in S3).

What it does (Plan 4.1):
Netplan from the confirmed LAN and WAN interfaces, networkd carrier override, dnsmasq
(``bind-interfaces``, ``.lan``), Unbound with logging, resolv.conf lock, nftables base, Wi-Fi
``.link`` rename rule if a USB adapter is present.

Verify: DHCP lease to the Fedora host, DNS resolves, nftables loaded.

Gotchas: G8, G9, G10, G11, G12, G13, G14 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class NetworkPhase(PlaceholderPhase):
    id = "02_network"
    name = "network"
    title = "Network"
    session = "S3"


PHASE = NetworkPhase
