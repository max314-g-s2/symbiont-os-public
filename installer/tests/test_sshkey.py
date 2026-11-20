"""OpenSSH public-key lines (D59) and SHA256 fingerprints (phase 03)."""

from __future__ import annotations

import base64
import hashlib
import unittest

from symbiont_install import sshkey
from tests.helpers import ssh_key_body


class ParseTest(unittest.TestCase):
    def test_the_five_types_of_the_dropbear_hook(self) -> None:
        self.assertEqual(
            sshkey.KEY_TYPES,
            (
                "ssh-ed25519",
                "ssh-rsa",
                "ecdsa-sha2-nistp256",
                "ecdsa-sha2-nistp384",
                "ecdsa-sha2-nistp521",
            ),
        )
        for key_type in sshkey.KEY_TYPES:
            with self.subTest(key_type=key_type):
                key = sshkey.parse_public_key(f"{key_type} {ssh_key_body(key_type)}")
                self.assertEqual(key.type, key_type)
                self.assertIsNone(key.comment)

    def test_comment_is_kept_apart_and_dropped_from_the_line(self) -> None:
        body = ssh_key_body("ssh-ed25519")
        key = sshkey.parse_public_key(f"  ssh-ed25519 {body} user@host and more  \n")
        self.assertEqual(key.comment, "user@host and more")
        self.assertEqual(key.line(), f"ssh-ed25519 {body}")

    def test_fido_types_are_refused(self) -> None:
        for key_type in ("sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com"):
            with self.subTest(key_type=key_type), self.assertRaises(sshkey.PublicKeyError) as ctx:
                sshkey.parse_public_key(f"{key_type} {ssh_key_body(key_type)}")
            self.assertIn("FIDO", str(ctx.exception))

    def test_refusals_hold_no_key_material(self) -> None:
        body = ssh_key_body("ssh-ed25519")
        for line in (
            "",
            "ssh-ed25519",
            f"ssh-rsa {body}",
            f"no-pty ssh-ed25519 {body}",
            "ssh-ed25519 not*base64",
            f"ssh-ed25519 {body}\nssh-ed25519 {body}",
            f"ssh-ed25519 {base64.b64encode(b'xx').decode()}",
        ):
            with self.subTest(line=line[:20]), self.assertRaises(sshkey.PublicKeyError) as ctx:
                sshkey.parse_public_key(line)
            self.assertNotIn(body, str(ctx.exception))


class FingerprintTest(unittest.TestCase):
    def test_openssh_form(self) -> None:
        blob = b"\x00\x00\x00\x0bssh-ed25519" + b"\x00\x00\x00\x20" + bytes(range(32))
        expected = base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
        self.assertEqual(sshkey.fingerprint_sha256(blob), "SHA256:" + expected)
        self.assertFalse(sshkey.fingerprint_sha256(blob).endswith("="))
        key = sshkey.parse_public_key("ssh-ed25519 " + base64.b64encode(blob).decode())
        self.assertEqual(key.fingerprint(), "SHA256:" + expected)


if __name__ == "__main__":
    unittest.main()
