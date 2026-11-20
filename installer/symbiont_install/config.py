"""``config.json``: loading, defaults and validation (Plan Section 6).

The Companion writes ``config.json`` from the wizard and uploads it; secrets are never passed on
the command line. This module applies the Section 6 defaults, rejects unknown keys (a typo must
not silently fall back to a default), rejects duplicate keys, and refuses a file that group or
others can read, because the file holds the admin password and the Wi-Fi passphrase.

Two keys go beyond the Section 6 list and are flagged for review: ``network_mode`` (Plan
Section 3; only ``appliance`` in v0.1, D17) and ``preflight_waivers`` (the check ids phase 00 may
waive, Plan 4.1 "or are explicitly waived").

Secret values are wrapped in :class:`Secret`, whose ``repr`` and ``str`` never show them, and
:meth:`Config.secrets` feeds them to the progress and log redactor. Values are kept byte for byte:
spaces, quotes and non-ASCII characters in names and passwords must survive (G38).
"""

from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import re
import stat
import zoneinfo
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from symbiont_install import defaults, manifest, sshkey

# D50: SYCL is not in v0.1; the loader refuses it as it refuses network_mode: server.
BACKENDS = ("auto", "vulkan", "cuda", "cpu")
REFUSED_BACKENDS = {"sycl": "this version has no SYCL backend (D50)"}
LUKS_UNLOCK = ("ssh", "tpm")
PDF_ENGINES = ("paddleocr-vl", "docling")
SPLIT_LEVELS = ("h1", "h2", "h3", "h4", "h5", "h6")
OCR_MODES = ("auto", "force", "off")

# One string is the Console login, the nginx htpasswd user and the local part of Open WebUI's
# internal address (D15). The Companion lowercases what the user types; accepting lowercase only
# keeps all three identical. No ':' (the htpasswd field separator).
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
# Counted in characters (code points), so non-ASCII passwords are not penalised (G38).
MIN_PASSWORD_LENGTH = 12
# Linux interface names: at most 15 bytes, no '/', no whitespace.
IFACE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class ConfigError(Exception):
    """config.json is missing, unreadable, unsafe or invalid. ``errors`` lists every problem."""

    def __init__(self, errors: list[str] | str) -> None:
        self.errors = [errors] if isinstance(errors, str) else list(errors)
        super().__init__("; ".join(self.errors))


class Secret:
    """A secret string that does not print itself."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret('***')"

    __str__ = __repr__

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Secret) and other._value == self._value

    def __hash__(self) -> int:
        return hash(self._value)


@dataclass(frozen=True)
class Wifi:
    ssid: str
    psk: Secret


@dataclass(frozen=True)
class Features:
    sealing_pubkey: str | None = None
    deep_research: bool = True
    luks_unlock: str = "ssh"
    # D59: the public key that may unlock the disk at boot (one OpenSSH line); required with ssh.
    unlock_pubkey: str | None = None


@dataclass(frozen=True)
class Library:
    pdf_engine: str = "paddleocr-vl"
    split_level: str = "h1"
    ocr_default: str = "auto"


@dataclass(frozen=True)
class InstanceNames:
    vault: str = defaults.INSTANCE_NAMES["vault"]
    studio: str = defaults.INSTANCE_NAMES["studio"]


@dataclass(frozen=True)
class Config:
    server_name: str
    admin_username: str
    admin_password: Secret
    timezone: str
    avatar_png_b64: str | None = field(default=None, repr=False)
    lan_iface: str = "auto"
    wan_iface: str = "auto"
    lan_subnet: str = defaults.LAN_SUBNET
    wifi: Wifi | None = None
    backend: str = "auto"
    models: tuple[str, ...] = ()
    vm_ram_gb: int = defaults.VM_RAM_GB
    features: Features = Features()
    library: Library = Library()
    instance_names: InstanceNames = InstanceNames()
    network_mode: str = "appliance"
    preflight_waivers: tuple[str, ...] = ()

    def secrets(self) -> list[str]:
        """Values masked wherever they occur: the admin password and the Wi-Fi password, the
        latter also as the netplan file writes it (T03 plan review, R7 c)."""
        values = [self.admin_password.reveal()]
        if self.wifi is not None:
            psk = self.wifi.psk.reveal()
            values += [psk, yaml_quoted(psk)[1:-1]]
        return list(dict.fromkeys(values))

    def redacted_words(self) -> list[str]:
        """Names masked as whole words: the Wi-Fi network's, raw and as the YAML writes it."""
        if self.wifi is None:
            return []
        return list(dict.fromkeys([self.wifi.ssid, yaml_quoted(self.wifi.ssid)[1:-1]]))


def yaml_quoted(value: str) -> str:
    """A YAML double-quoted scalar for any string: JSON's string syntax is valid YAML, and only
    quotes, backslashes and control characters are escaped, so names keep their characters (G38).
    """
    return json.dumps(value, ensure_ascii=False)


# --- loading ---------------------------------------------------------------------------------


def load_config(path: Path | str) -> Config:
    """Read, check and validate ``config.json``."""
    path = Path(path)
    try:
        st = path.stat()
    except FileNotFoundError:
        raise ConfigError(f"{path}: not found") from None
    if not stat.S_ISREG(st.st_mode):
        raise ConfigError(f"{path}: not a regular file")
    if st.st_mode & 0o077:
        raise ConfigError(
            f"{path}: mode {stat.S_IMODE(st.st_mode):03o} lets group or others read it; "
            "it holds secrets and must be mode 600"
        )
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f, object_pairs_hook=_reject_duplicates)
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"{path}: cannot read: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from exc
    except ValueError as exc:  # duplicate key
        raise ConfigError(f"{path}: {exc}") from exc
    return parse_config(data)


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


# --- validation ------------------------------------------------------------------------------

TOP_LEVEL = {
    "server_name",
    "admin_username",
    "admin_password",
    "avatar_png_b64",
    "timezone",
    "lan_iface",
    "wan_iface",
    "lan_subnet",
    "wifi",
    "backend",
    "models",
    "vm_ram_gb",
    "features",
    "library",
    "instance_names",
    "network_mode",
    "preflight_waivers",
}


class _Checker:
    def __init__(self) -> None:
        self.errors: list[str] = []

    def fail(self, msg: str) -> None:
        self.errors.append(msg)

    def obj(self, data: Any, where: str, allowed: set[str]) -> dict[str, Any]:
        if not isinstance(data, dict):
            self.fail(f"{where}: must be an object")
            return {}
        for key in sorted(set(data) - allowed):
            self.fail(f"{where}: unknown key {key!r}")
        return data

    def string(
        self, data: dict[str, Any], key: str, where: str, *, required: bool, default: Any = None
    ) -> Any:
        if key not in data:
            if required:
                self.fail(f"{where}{key}: required")
            return default
        value = data[key]
        if not isinstance(value, str) or value == "":
            self.fail(f"{where}{key}: must be a non-empty string")
            return default
        return value

    def choice(
        self, data: dict[str, Any], key: str, where: str, options: tuple[str, ...], default: str
    ) -> str:
        value = data.get(key, default)
        if value not in options:
            self.fail(f"{where}{key}: {value!r} is not one of {', '.join(options)}")
            return default
        return value

    def boolean(self, data: dict[str, Any], key: str, where: str, default: bool) -> bool:
        value = data.get(key, default)
        if not isinstance(value, bool):
            self.fail(f"{where}{key}: must be true or false")
            return default
        return value

    def str_list(self, data: dict[str, Any], key: str, where: str) -> tuple[str, ...]:
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            self.fail(f"{where}{key}: must be a list of non-empty strings")
            return ()
        return tuple(value)


def parse_config(data: Any) -> Config:
    """Validate a decoded config object and apply the Section 6 defaults."""
    c = _Checker()
    top = c.obj(data, "config", TOP_LEVEL)

    server_name = c.string(top, "server_name", "", required=True)
    admin_username = c.string(top, "admin_username", "", required=True)
    if admin_username is not None and not USERNAME_RE.match(admin_username):
        c.fail(
            "admin_username: must be lowercase: 1 to 64 characters from a-z, 0-9, '.', '_' "
            "and '-', starting with a letter or digit"
        )
    password = c.string(top, "admin_password", "", required=True)
    if password is not None and len(password) < MIN_PASSWORD_LENGTH:
        # Never echo the password or its length.
        c.fail(f"admin_password: must be at least {MIN_PASSWORD_LENGTH} characters long")
    timezone = c.string(top, "timezone", "", required=True)
    if timezone is not None:
        try:
            zoneinfo.ZoneInfo(timezone)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            c.fail(f"timezone: unknown time zone {timezone!r}")

    avatar = c.string(top, "avatar_png_b64", "", required=False)
    if avatar is not None:
        try:
            if not base64.b64decode(avatar, validate=True).startswith(PNG_MAGIC):
                c.fail("avatar_png_b64: not a PNG image")
        except (binascii.Error, ValueError):
            c.fail("avatar_png_b64: not valid base64")

    ifaces = {}
    for key in ("lan_iface", "wan_iface"):
        value = c.string(top, key, "", required=False, default="auto")
        if value != "auto" and not IFACE_RE.match(value):
            c.fail(f"{key}: {value!r} is not 'auto' or a valid interface name")
        ifaces[key] = value
    if ifaces["lan_iface"] != "auto" and ifaces["lan_iface"] == ifaces["wan_iface"]:
        c.fail("lan_iface and wan_iface must differ")

    lan_subnet = c.string(top, "lan_subnet", "", required=False, default=defaults.LAN_SUBNET)
    _check_lan_subnet(c, lan_subnet)

    wifi = None
    if "wifi" in top:
        w = c.obj(top["wifi"], "wifi", {"ssid", "psk"})
        ssid = c.string(w, "ssid", "wifi.", required=True)
        psk = c.string(w, "psk", "wifi.", required=True)
        if ssid is not None and len(ssid.encode("utf-8")) > 32:
            c.fail("wifi.ssid: longer than 32 bytes")
        if psk is not None and not 8 <= len(psk) <= 63:
            c.fail("wifi.psk: a WPA passphrase has 8 to 63 characters")
        if ssid is not None and psk is not None:
            wifi = Wifi(ssid=ssid, psk=Secret(psk))

    backend = top.get("backend", "auto")
    if isinstance(backend, str) and backend in REFUSED_BACKENDS:
        c.fail(f"backend: {backend!r} is not available: {REFUSED_BACKENDS[backend]}")
        backend = "auto"
    else:
        backend = c.choice(top, "backend", "", BACKENDS, "auto")
    models = c.str_list(top, "models", "")
    _check_models(c, models)

    vm_ram_gb = top.get("vm_ram_gb", defaults.VM_RAM_GB)
    if isinstance(vm_ram_gb, bool) or not isinstance(vm_ram_gb, int) or vm_ram_gb < 1:
        c.fail("vm_ram_gb: must be a positive integer")
        vm_ram_gb = defaults.VM_RAM_GB

    f = c.obj(
        top.get("features", {}),
        "features",
        {"sealing_pubkey", "deep_research", "luks_unlock", "unlock_pubkey"},
    )
    luks_unlock = c.choice(f, "luks_unlock", "features.", LUKS_UNLOCK, "ssh")
    unlock_pubkey = c.string(f, "unlock_pubkey", "features.", required=luks_unlock == "ssh")
    if unlock_pubkey is not None:
        try:
            sshkey.parse_public_key(unlock_pubkey)
        except sshkey.PublicKeyError as exc:
            # The error names the key, never the line (D59).
            c.fail(f"features.unlock_pubkey: not an OpenSSH public key line: it {exc}")
            unlock_pubkey = None
    features = Features(
        sealing_pubkey=c.string(f, "sealing_pubkey", "features.", required=False),
        deep_research=c.boolean(f, "deep_research", "features.", True),
        luks_unlock=luks_unlock,
        unlock_pubkey=unlock_pubkey,
    )

    lib = c.obj(top.get("library", {}), "library", {"pdf_engine", "split_level", "ocr_default"})
    library = Library(
        pdf_engine=c.choice(lib, "pdf_engine", "library.", PDF_ENGINES, "paddleocr-vl"),
        split_level=c.choice(lib, "split_level", "library.", SPLIT_LEVELS, "h1"),
        ocr_default=c.choice(lib, "ocr_default", "library.", OCR_MODES, "auto"),
    )

    names = c.obj(top.get("instance_names", {}), "instance_names", {"vault", "studio"})
    instance_names = InstanceNames(
        vault=c.string(names, "vault", "instance_names.", required=False, default="Vault"),
        studio=c.string(names, "studio", "instance_names.", required=False, default="Studio"),
    )

    network_mode = top.get("network_mode", "appliance")
    if network_mode not in defaults.NETWORK_MODES:
        c.fail(
            f"network_mode: {network_mode!r} is not supported in v0.1 "
            f"(supported: {', '.join(defaults.NETWORK_MODES)}; 'server' is on the roadmap)"
        )
    waivers = c.str_list(top, "preflight_waivers", "")

    if c.errors:
        raise ConfigError(c.errors)
    return Config(
        server_name=server_name,
        admin_username=admin_username,
        admin_password=Secret(password),
        timezone=timezone,
        avatar_png_b64=avatar,
        lan_iface=ifaces["lan_iface"],
        wan_iface=ifaces["wan_iface"],
        lan_subnet=lan_subnet,
        wifi=wifi,
        backend=backend,
        models=models,
        vm_ram_gb=vm_ram_gb,
        features=features,
        library=library,
        instance_names=instance_names,
        network_mode=network_mode,
        preflight_waivers=waivers,
    )


def _check_models(c: _Checker, models: tuple[str, ...]) -> None:
    """D71: every name must be an entry of the manifest; an empty list is the default lineup and
    a name given twice selects its entry once (``manifest.select``)."""
    if not models:
        return
    try:
        entries = manifest.load()
    except manifest.ManifestError as exc:
        c.fail(f"models: {exc}")
        return
    for name in manifest.unknown(entries, models):
        c.fail(
            f"models: {name!r} is not an entry of the model manifest "
            f"(entries: {', '.join(manifest.names(entries))})"
        )


def _check_lan_subnet(c: _Checker, value: str) -> None:
    try:
        net = ipaddress.IPv4Network(value, strict=True)
    except ValueError:
        c.fail(f"lan_subnet: {value!r} is not an IPv4 network such as {defaults.LAN_SUBNET}")
        return
    if not net.is_private:
        c.fail(f"lan_subnet: {value} is not a private network")
    if net.prefixlen > 29:
        c.fail(f"lan_subnet: {value} is too small for the box, the host and DHCP leases")
    for name, vm_net in (("Vault", defaults.VAULT_SUBNET), ("Studio", defaults.STUDIO_SUBNET)):
        if net.overlaps(ipaddress.IPv4Network(vm_net)):
            c.fail(f"lan_subnet: {value} overlaps the {name} VM subnet {vm_net}")
