from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path

from symbiont_install import defaults
from symbiont_install.config import ConfigError, Secret, load_config, parse_config
from tests.helpers import TEST_UNLOCK_PUBKEY, ssh_key_body

# Test values only. Passwords contain spaces so that no secret scanner mistakes them for keys.
# The unlock key is required with the default luks_unlock "ssh" (D59).
MINIMAL = {
    "server_name": "Research Box",
    "admin_username": "researcher",
    "admin_password": "correct horse battery staple",
    "timezone": "Europe/Berlin",
    "features": {"unlock_pubkey": TEST_UNLOCK_PUBKEY},
}
PNG_1PX = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16).decode("ascii")


def cfg(**changes):
    data = dict(MINIMAL)
    data.update(changes)
    return data


class ParseConfigTest(unittest.TestCase):
    def test_minimal_config_gets_section_6_defaults(self) -> None:
        c = parse_config(MINIMAL)
        self.assertEqual(c.lan_iface, "auto")
        self.assertEqual(c.wan_iface, "auto")
        self.assertEqual(c.lan_subnet, defaults.LAN_SUBNET)
        self.assertEqual(c.backend, "auto")
        self.assertEqual(c.vm_ram_gb, 4)  # D54, D112 (T06a)
        self.assertTrue(c.features.deep_research)
        self.assertEqual(c.features.luks_unlock, "ssh")
        self.assertEqual(c.library.pdf_engine, "paddleocr-vl")
        self.assertEqual(c.library.split_level, "h1")
        self.assertEqual(c.library.ocr_default, "auto")
        self.assertEqual((c.instance_names.vault, c.instance_names.studio), ("Vault", "Studio"))
        self.assertEqual(c.network_mode, "appliance")
        self.assertEqual(c.preflight_waivers, ())
        self.assertIsNone(c.wifi)

    def test_special_characters_survive_unchanged(self) -> None:
        # G38: spaces, quotes, backslashes, dollar signs and non-ASCII must pass through.
        password = "pa ss \"quoted\" 'single' $HOME \\back ünï€ode"
        name = 'Gödel\'s "Box" ☕'
        c = parse_config(cfg(admin_password=password, server_name=name))
        self.assertEqual(c.admin_password.reveal(), password)
        self.assertEqual(c.server_name, name)

    def test_secrets_never_appear_in_repr(self) -> None:
        c = parse_config(cfg(wifi={"ssid": "Lab Net", "psk": "dummy psk phrase"}))
        text = repr(c) + str(c)
        self.assertNotIn("correct horse", text)
        self.assertNotIn("dummy psk phrase", text)
        self.assertEqual(
            sorted(c.secrets()), sorted(["correct horse battery staple", "dummy psk phrase"])
        )
        self.assertEqual(str(Secret("x y z")), "Secret('***')")

    def test_all_problems_are_reported_together(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            parse_config({"admin_pasword": "typo here"})
        errors = "\n".join(ctx.exception.errors)
        for expected in (
            "unknown key 'admin_pasword'",
            "server_name: required",
            "admin_username: required",
            "admin_password: required",
            "timezone: required",
        ):
            self.assertIn(expected, errors)

    def test_invalid_values_are_rejected(self) -> None:
        cases = {
            "backend": cfg(backend="rocm"),
            "luks_unlock": cfg(features={"luks_unlock": "keyfile"}),
            "deep_research": cfg(features={"deep_research": "yes"}),
            "pdf_engine": cfg(library={"pdf_engine": "nougat"}),
            "unknown key 'colour'": cfg(library={"colour": "blue"}),
            "network_mode": cfg(network_mode="server"),
            "vm_ram_gb": cfg(vm_ram_gb=0),
            "admin_username": cfg(admin_username="first last"),
            "timezone": cfg(timezone="Mars/Olympus_Mons"),
            "lan_iface": cfg(lan_iface="bad/name"),
            "must differ": cfg(lan_iface="eth1", wan_iface="eth1"),
            "wifi.psk": cfg(wifi={"ssid": "Lab Net", "psk": "short"}),
            "wifi.ssid": cfg(wifi={"psk": "dummy psk phrase"}),
            "avatar_png_b64: not a PNG": cfg(avatar_png_b64=base64.b64encode(b"GIF89a").decode()),
            "avatar_png_b64: not valid base64": cfg(avatar_png_b64="%%%"),
            "preflight_waivers": cfg(preflight_waivers="tpm"),
        }
        for expected, data in cases.items():
            with self.subTest(expected), self.assertRaises(ConfigError) as ctx:
                parse_config(data)
            self.assertIn(expected, "\n".join(ctx.exception.errors))

    def test_username_with_colon_is_rejected(self) -> None:
        # The username goes into an htpasswd file, where ':' separates the fields.
        with self.assertRaises(ConfigError):
            parse_config(cfg(admin_username="a:b"))

    def test_username_must_be_lowercase(self) -> None:
        # Console login, htpasswd user and internal address local part are the same string.
        for bad in ("Researcher", "resEarcher", "RESEARCHER", "jürgen", "_lab", ".lab", "-lab"):
            with self.subTest(username=bad), self.assertRaises(ConfigError) as ctx:
                parse_config(cfg(admin_username=bad))
            self.assertIn("admin_username: must be lowercase", str(ctx.exception))

    def test_username_is_rejected_not_silently_lowercased(self) -> None:
        with self.assertRaises(ConfigError):
            parse_config(cfg(admin_username="Alice"))

    def test_valid_usernames_and_length_limit(self) -> None:
        for good in ("r", "researcher", "dr.jane_doe-2", "0lab", "a" * 64):
            with self.subTest(username=good):
                self.assertEqual(parse_config(cfg(admin_username=good)).admin_username, good)
        with self.assertRaises(ConfigError):
            parse_config(cfg(admin_username="a" * 65))

    def test_password_needs_at_least_12_characters(self) -> None:
        short = "eleven char"  # 11 characters
        with self.assertRaises(ConfigError) as ctx:
            parse_config(cfg(admin_password=short))
        message = str(ctx.exception)
        self.assertIn("admin_password: must be at least 12 characters long", message)
        self.assertNotIn(short, message)
        self.assertEqual(
            parse_config(cfg(admin_password="twelve chars")).admin_password.reveal(),
            "twelve chars",
        )

    def test_password_length_counts_characters_not_bytes(self) -> None:
        # G38: 12 non-ASCII characters are 12 characters, though they are 24+ UTF-8 bytes.
        twelve = "ünïcödé ßäö€"
        self.assertEqual(len(twelve), 12)
        self.assertEqual(parse_config(cfg(admin_password=twelve)).admin_password.reveal(), twelve)
        with self.assertRaises(ConfigError):
            parse_config(cfg(admin_password=twelve[:11]))

    def test_lan_subnet_rules(self) -> None:
        self.assertEqual(parse_config(cfg(lan_subnet="172.20.0.0/24")).lan_subnet, "172.20.0.0/24")
        for bad, expected in (
            ("not-a-net", "not an IPv4 network"),
            ("8.8.8.0/24", "not a private network"),
            ("172.20.0.0/30", "too small"),
            (defaults.VAULT_SUBNET, "overlaps the Vault"),
            ("172.20.0.1/24", "not an IPv4 network"),  # host bits set
        ):
            with self.subTest(bad), self.assertRaises(ConfigError) as ctx:
                parse_config(cfg(lan_subnet=bad))
            self.assertIn(expected, str(ctx.exception))

    def test_optional_values_are_accepted(self) -> None:
        c = parse_config(
            cfg(
                avatar_png_b64=PNG_1PX,
                lan_iface="eth0",
                wan_iface="eth1",
                backend="vulkan",
                models=["fast"],
                features={"luks_unlock": "tpm", "deep_research": False},
                instance_names={"vault": "Tresor"},
                preflight_waivers=["tpm"],
            )
        )
        self.assertEqual(c.features.luks_unlock, "tpm")
        self.assertFalse(c.features.deep_research)
        self.assertEqual(c.instance_names.vault, "Tresor")
        self.assertEqual(c.instance_names.studio, "Studio")
        self.assertEqual(c.models, ("fast",))
        self.assertEqual(c.preflight_waivers, ("tpm",))
        self.assertNotIn(PNG_1PX, repr(c))


class BackendAndModelsTest(unittest.TestCase):
    """T04: sycl leaves the backends (D50); the models rule (D71)."""

    def test_sycl_is_refused_with_its_message(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            parse_config(cfg(backend="sycl"))
        self.assertEqual(
            ctx.exception.errors,
            ["backend: 'sycl' is not available: this version has no SYCL backend (D50)"],
        )

    def test_the_four_backends_load(self) -> None:
        for backend in ("auto", "vulkan", "cuda", "cpu"):
            with self.subTest(backend=backend):
                self.assertEqual(parse_config(cfg(backend=backend)).backend, backend)

    def test_absent_and_empty_models_are_the_empty_selection(self) -> None:
        self.assertEqual(parse_config(MINIMAL).models, ())
        self.assertEqual(parse_config(cfg(models=[])).models, ())

    def test_a_name_the_manifest_does_not_hold_is_a_config_error(self) -> None:
        with self.assertRaises(ConfigError) as ctx:
            parse_config(cfg(models=["fast", "llama-70b"]))
        self.assertEqual(len(ctx.exception.errors), 1)
        message = str(ctx.exception)
        self.assertIn("models: 'llama-70b' is not an entry of the model manifest", message)
        self.assertIn("fast, fast-vision, deep, deep-moe, embed, rerank, qwen3-32b", message)

    def test_a_repeated_name_loads(self) -> None:
        # A4: no further rule enters the loader; select() takes the entry once.
        self.assertEqual(parse_config(cfg(models=["deep", "deep"])).models, ("deep", "deep"))


class UnlockPubkeyTest(unittest.TestCase):
    """D59: features.unlock_pubkey, one OpenSSH public-key line, required with luks_unlock ssh."""

    def features(self, **values):
        return cfg(features=values)

    def test_accepted_forms(self) -> None:
        for key_type in ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp521"):
            for comment in ("", " box@lab", " a comment with spaces"):
                line = f"{key_type} {ssh_key_body(key_type)}{comment}"
                with self.subTest(key_type=key_type, comment=comment):
                    c = parse_config(self.features(unlock_pubkey=line))
                    self.assertEqual(c.features.unlock_pubkey, line)

    def test_required_with_ssh_and_named_in_the_error(self) -> None:
        for features in ({}, {"luks_unlock": "ssh"}):
            with self.subTest(features=features), self.assertRaises(ConfigError) as ctx:
                parse_config(cfg(features=features))
            self.assertIn("features.unlock_pubkey: required", str(ctx.exception))

    def test_not_needed_with_tpm(self) -> None:
        c = parse_config(self.features(luks_unlock="tpm"))
        self.assertIsNone(c.features.unlock_pubkey)

    def test_malformed_lines_are_refused_without_echo(self) -> None:
        body = ssh_key_body("ssh-ed25519")
        bad = {
            "no body": "ssh-ed25519",
            "unknown type": f"ssh-dss {body}",
            "options first": f'command="x" ssh-ed25519 {body}',
            "not base64": "ssh-ed25519 %%%%notbase64%%%%",
            "type differs": f"ssh-rsa {body}",
            "two lines": f"ssh-ed25519 {body}\nssh-ed25519 {body}",
            "fido": f"sk-ssh-ed25519@openssh.com {ssh_key_body('sk-ssh-ed25519@openssh.com')}",
        }
        for label, line in bad.items():
            with self.subTest(label), self.assertRaises(ConfigError) as ctx:
                parse_config(self.features(unlock_pubkey=line))
            message = str(ctx.exception)
            self.assertIn("features.unlock_pubkey", message)
            self.assertNotIn(body, message)


class LoadConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, text: str, mode: int = 0o600) -> None:
        self.path.write_text(text, encoding="utf-8")
        os.chmod(self.path, mode)

    def test_loads_owner_only_file(self) -> None:
        self.write(json.dumps(MINIMAL, ensure_ascii=False))
        self.assertEqual(load_config(self.path).admin_username, "researcher")

    def test_refuses_group_or_world_readable_file(self) -> None:
        for mode in (0o640, 0o604, 0o644):
            with self.subTest(mode=oct(mode)):
                self.write(json.dumps(MINIMAL), mode)
                with self.assertRaises(ConfigError) as ctx:
                    load_config(self.path)
                self.assertIn("must be mode 600", str(ctx.exception))

    def test_missing_file(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(self.path)

    def test_duplicate_keys_are_rejected(self) -> None:
        self.write('{"server_name": "a", "server_name": "b"}')
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.path)
        self.assertIn("duplicate key 'server_name'", str(ctx.exception))

    def test_invalid_json(self) -> None:
        self.write("{")
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.path)
        self.assertIn("invalid JSON", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
