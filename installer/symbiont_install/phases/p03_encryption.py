"""Phase 03_encryption: Disk unlock at boot (placeholder, implemented in S3).

What it does (Plan 4.1):
``dropbear-initramfs`` with the LAN address set statically in the initramfs, the Companion's
unlock public key, the dropbear host key pinned in the install report; optional TPM2
enrolment with ``systemd-cryptenroll`` (D16).

Verify: reboot, Companion unlock dialog, box comes up without keyboard.

Gotchas: none catalogued (docs/troubleshooting.md).
"""

from __future__ import annotations

from symbiont_install.phases.base import PlaceholderPhase


class EncryptionPhase(PlaceholderPhase):
    id = "03_encryption"
    name = "encryption"
    title = "Disk unlock at boot"
    session = "S3"


PHASE = EncryptionPhase
