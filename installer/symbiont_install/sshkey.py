"""OpenSSH public keys: the unlock key of D59 and the host keys of the initramfs (phase 03).

A public-key line is ``<type> <base64 body> [comment]``. The body is the SSH wire encoding of the
key, which starts with the key type as a length-prefixed string; a body whose embedded type
differs from the stated one is not a key of that type. The accepted types are the five that
dropbear-initramfs's own hook accepts for its ``authorized_keys`` (``hooks/dropbear`` of
2022.83-4); the FIDO ``sk-`` types are refused because that hook reports a file holding only
such a key as invalid (T03 plan review, R10).

The SHA256 fingerprint is the one OpenSSH prints: ``SHA256:`` and the unpadded base64 of the
SHA-256 of the body.

Error messages never repeat the key line (D59: "the loader names the key in its error").
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import struct
from dataclasses import dataclass

KEY_TYPES = (
    "ssh-ed25519",
    "ssh-rsa",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
)


class PublicKeyError(ValueError):
    """The text is not one OpenSSH public-key line of an accepted type."""


@dataclass(frozen=True)
class PublicKey:
    type: str
    body: str  # base64, as written in the line
    comment: str | None = None

    @property
    def blob(self) -> bytes:
        return base64.b64decode(self.body)

    def line(self) -> str:
        """``<type> <body>`` without the comment."""
        return f"{self.type} {self.body}"

    def fingerprint(self) -> str:
        return fingerprint_sha256(self.blob)


def fingerprint_sha256(blob: bytes) -> str:
    digest = base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii")
    return "SHA256:" + digest.rstrip("=")


def _embedded_type(blob: bytes) -> str | None:
    if len(blob) < 4:
        return None
    (length,) = struct.unpack(">I", blob[:4])
    if length == 0 or len(blob) < 4 + length:
        return None
    try:
        return blob[4 : 4 + length].decode("ascii")
    except UnicodeDecodeError:
        return None


def parse_public_key(text: str) -> PublicKey:
    """Parse one public-key line.

    Raise :class:`PublicKeyError` with a reason that reads after "it" and holds no key material.
    """
    if not isinstance(text, str):
        raise PublicKeyError("must be a string")
    line = text.strip()
    if not line:
        raise PublicKeyError("is empty")
    if "\n" in line or "\r" in line:
        raise PublicKeyError("must be a single line")
    fields = line.split(None, 2)
    key_type = fields[0]
    if key_type not in KEY_TYPES:
        if key_type.startswith("sk-"):
            raise PublicKeyError("is a FIDO (sk-) key, which dropbear in the initramfs refuses")
        raise PublicKeyError(
            "must start with a key type (one of " + ", ".join(KEY_TYPES) + "), without options"
        )
    if len(fields) < 2:
        raise PublicKeyError("has no key body after its type")
    body = fields[1]
    try:
        blob = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        raise PublicKeyError("has a key body that is not valid base64") from None
    if _embedded_type(blob) != key_type:
        raise PublicKeyError("has a key body that does not hold a key of the stated type")
    comment = fields[2].strip() if len(fields) == 3 and fields[2].strip() else None
    return PublicKey(type=key_type, body=body, comment=comment)
