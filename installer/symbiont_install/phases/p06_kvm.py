"""Phase 06_kvm: KVM and libvirt (placeholder, implemented in S5).

What it does (Plan 4.1):
libvirt networks with static reservations, default network removed, base image via
``virt-customize``, hardened domain XML, both VMs up, host SSH key injected. The Vault network
never gets a forward element.

Verify: ``virsh list``, SSH by key to both VMs.

Gotchas: G6, G25, G26 (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class KvmPhase(PlaceholderPhase):
    id = "06_kvm"
    name = "kvm"
    title = "KVM and libvirt"
    session = "S5"


PHASE = KvmPhase
