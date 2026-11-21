"""Test helpers: fixture loading, a fake command runner and a fake host filesystem."""

from __future__ import annotations

import base64
import json
import os
import struct
from collections import namedtuple
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from symbiont_install.hw import (
    FREE_ARGV,
    LSBLK_ARGV,
    LSPCI_ARGV,
    VGS_ARGV,
    Host,
    ProbeResult,
)
from symbiont_install.proc import CommandNotFound, CommandResult

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DiskUsage = namedtuple("DiskUsage", "total used free")


def ssh_key_body(key_type: str, payload: bytes = bytes(32)) -> str:
    """A structurally valid public-key body: the type as SSH string, then a zero-filled payload.

    No real key: it only has the shape the loader checks (D59).
    """
    kt = key_type.encode("ascii")
    blob = struct.pack(">I", len(kt)) + kt + struct.pack(">I", len(payload)) + payload
    return base64.b64encode(blob).decode("ascii")


# The unlock key every test config carries (D59): an ed25519 line of zeros with a comment.
TEST_UNLOCK_PUBKEY = f"ssh-ed25519 {ssh_key_body('ssh-ed25519')} test-key"


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeRunner:
    """Maps argv tuples to canned results. Unknown commands behave as if not installed."""

    def __init__(self, outputs: Mapping[tuple[str, ...], str | CommandResult | Exception]):
        self.outputs = dict(outputs)
        self.calls: list[tuple[str, ...]] = []

    def which(self, program: str) -> str | None:
        return f"/usr/bin/{program}" if any(a[0] == program for a in self.outputs) else None

    def run(self, argv, **kwargs) -> CommandResult:
        argv = tuple(argv)
        self.calls.append(argv)
        if argv not in self.outputs:
            raise CommandNotFound(argv[0])
        out = self.outputs[argv]
        if isinstance(out, Exception):
            raise out
        if isinstance(out, CommandResult):
            return out
        ok = tuple(kwargs.get("ok_codes", (0,)))
        return CommandResult(argv=argv, returncode=0, stdout=out, stderr="", ok_codes=ok)


def k9_outputs(**overrides: Any) -> dict[tuple[str, ...], Any]:
    outputs: dict[tuple[str, ...], Any] = {
        FREE_ARGV: fixture("free_b_k9.txt"),
        LSBLK_ARGV: fixture("lsblk_k9_luks.json"),
        VGS_ARGV: fixture("vgs_k9.json"),
        LSPCI_ARGV: fixture("lspci_nn_k9.txt"),
    }
    outputs.update(overrides)
    return {k: v for k, v in outputs.items() if v is not None}


def build_sysfs_net(sys_root: Path, listing: str, attrs: Mapping[str, Mapping[str, Any]]) -> None:
    """Materialise an ``ls -l /sys/class/net`` listing as a fake sysfs tree.

    Symlink targets are created as directories relative to ``sys_root/class/net``; each
    interface gets its attribute files, and physical ones get ``device`` with ``subsystem`` and
    ``driver`` links, as in real sysfs.
    """
    net = sys_root / "class" / "net"
    net.mkdir(parents=True, exist_ok=True)
    for line in listing.splitlines():
        fields = line.split()
        if line.startswith("-") and fields:  # plain file such as bonding_masters
            (net / fields[-1]).write_text("\n")
            continue
        if " -> " not in line:
            continue
        name = fields[-3]
        target = fields[-1]
        iface_dir = (net / target).resolve()
        iface_dir.mkdir(parents=True, exist_ok=True)
        os.symlink(target, net / name)
        info = attrs.get(name, {})
        for key in ("type", "address", "operstate", "carrier", "speed", "flags"):
            if info.get(key) is not None:
                (iface_dir / key).write_text(f"{info[key]}\n")
        if info.get("wireless"):
            (iface_dir / "wireless").mkdir()
        if info.get("subsystem"):
            device_dir = iface_dir.parent.parent
            os.symlink(os.path.relpath(device_dir, iface_dir), iface_dir / "device")
            bus = sys_root / "bus" / info["subsystem"]
            driver = bus / "drivers" / info["driver"]
            driver.mkdir(parents=True, exist_ok=True)
            os.symlink(os.path.relpath(bus, device_dir), device_dir / "subsystem")
            os.symlink(os.path.relpath(driver, device_dir), device_dir / "driver")


def build_k9_host(
    root: Path,
    *,
    outputs: Mapping[tuple[str, ...], Any] | None = None,
    os_release: str = "os_release_ubuntu_24_04_5.txt",
    euid: int = 0,
    tpm: bool = True,
    kvm: bool = True,
    root_free: int = 85 * 1000**3,
    probe: Callable[[str, float], ProbeResult] | None = None,
    nic_attrs: Mapping[str, Mapping[str, Any]] | None = None,
    nics: str = "k9",
) -> Host:
    """A fake K9 right after a fresh Ubuntu Server install, in a temporary directory.

    ``nic_attrs`` overrides attribute files per interface (e.g. ``{"enp170s0": {"flags":
    "0x1002"}}``). ``nics="synthetic"`` builds the interfaces of the Session 0 files, which hold a
    Docker bridge, a libvirt bridge and a USB Wi-Fi adapter the real box does not have.
    """
    sys_root, proc, dev, etc = root / "sys", root / "proc", root / "dev", root / "etc"
    listing = {"k9": "sys_class_net_k9", "synthetic": "sys_class_net_synthetic"}[nics]
    attrs = json.loads(fixture(f"{listing}_attrs.json"))
    attrs.pop("_comment")
    for name, values in (nic_attrs or {}).items():
        attrs.setdefault(name, {}).update(values)
    build_sysfs_net(sys_root, fixture(f"{listing}.txt"), attrs)
    (sys_root / "firmware" / "efi").mkdir(parents=True)
    (sys_root / "firmware" / "acpi" / "tables").mkdir(parents=True)
    (sys_root / "firmware" / "acpi" / "tables" / "DMAR").write_text("")
    for unit in ("dmar0", "dmar1"):
        (sys_root / "class" / "iommu" / unit).mkdir(parents=True)
    gpu_driver = sys_root / "bus" / "pci" / "drivers" / "i915"
    gpu_driver.mkdir(parents=True)
    gpu_dev = sys_root / "bus" / "pci" / "devices" / "0000:00:02.0"
    gpu_dev.mkdir(parents=True)
    os.symlink(os.path.relpath(gpu_driver, gpu_dev), gpu_dev / "driver")
    if tpm:
        (sys_root / "class" / "tpm" / "tpm0").mkdir(parents=True)
        (sys_root / "class" / "tpm" / "tpm0" / "tpm_version_major").write_text("2\n")
    (proc / "net").mkdir(parents=True)
    (proc / "cpuinfo").write_text(fixture("cpuinfo_k9.txt"))
    (proc / "net" / "route").write_text(fixture("proc_net_route_k9.txt"))
    (dev / "dri").mkdir(parents=True)
    (dev / "dri" / "renderD128").write_text("")
    if kvm:
        (dev / "kvm").write_text("")
    if tpm:
        (dev / "tpmrm0").write_text("")
    (etc / "apt" / "sources.list.d").mkdir(parents=True)
    (etc / "os-release").write_text(fixture(os_release))
    (etc / "apt" / "sources.list.d" / "ubuntu.sources").write_text(fixture("ubuntu_sources.txt"))

    def all_reachable(url: str, timeout: float) -> ProbeResult:
        return ProbeResult(url, True, status=200)

    return Host(
        runner=FakeRunner(outputs if outputs is not None else k9_outputs()),  # type: ignore[arg-type]
        sys_root=sys_root,
        proc_root=proc,
        dev_root=dev,
        etc_root=etc,
        disk_usage=lambda path: DiskUsage(107 * 1000**3, 107 * 1000**3 - root_free, root_free),
        url_probe=probe or all_reachable,
        euid=euid,
        environ={"SUDO_USER": "installer"},
        machine="x86_64",
        kernel="7.0.0-15-generic",
    )


# --- phases 01 to 03: a context against a fake runner and a scratch tree ----------------------


class CallRecorder:
    """Base of the fake boxes of the phase tests: argv in, CommandResult out, every call kept."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.inputs: list[str | None] = []

    def which(self, program: str) -> str | None:
        return f"/usr/bin/{program}"

    def result(self, argv, code: int = 0, out: str = "", err: str = "", ok=(0,)) -> CommandResult:
        return CommandResult(argv=tuple(argv), returncode=code, stdout=out, stderr=err, ok_codes=ok)

    def run(self, argv, **kwargs) -> CommandResult:
        argv = tuple(str(a) for a in argv)
        self.calls.append(argv)
        self.inputs.append(kwargs.get("input_text"))
        ok = tuple(kwargs.get("ok_codes", (0,)))
        out = self.handle(argv, kwargs)
        if isinstance(out, CommandResult):
            return CommandResult(out.argv, out.returncode, out.stdout, out.stderr, ok)
        return self.result(argv, 0, out or "", "", ok)

    def handle(self, argv: tuple[str, ...], kwargs) -> str | CommandResult:
        raise NotImplementedError(argv)

    def ran(self, *prefix: str) -> list[tuple[str, ...]]:
        return [c for c in self.calls if c[: len(prefix)] == prefix]


class FakeClock:
    """monotonic() and sleep() for a host: sleeping moves the clock, nothing waits (D62)."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def phase_host(
    root: Path, runner, clock: FakeClock | None = None, *, urlopen=None, connect=None
) -> Host:
    """A Host whose every root is under ``root`` and whose runner is ``runner``.

    ``urlopen`` and ``connect`` default to fakes that refuse everything: no test reaches the
    network (spec §12).
    """
    clock = clock or FakeClock()
    for sub in ("sys", "proc", "dev", "etc", "run"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return Host(
        runner=runner,
        sys_root=root / "sys",
        proc_root=root / "proc",
        dev_root=root / "dev",
        etc_root=root / "etc",
        disk_usage=lambda path: DiskUsage(107 * 1000**3, 7 * 1000**3, 100 * 1000**3),
        url_probe=lambda url, timeout: ProbeResult(url, True, status=200),
        euid=0,
        environ={"SUDO_USER": "installer"},
        machine="x86_64",
        kernel="7.0.0-43-generic",
        fs_root=root,
        sleep=clock.sleep,
        monotonic=clock.monotonic,
        urlopen=urlopen or FakeWeb(),
        connect=connect or (lambda host, port, timeout: False),
    )


def phase_context(
    root: Path,
    runner,
    *,
    config=None,
    dry_run: bool = False,
    clock=None,
    urlopen=None,
    connect=None,
):
    """(Context, output stream) for running a phase against ``runner`` in ``root``.

    One redactor serves the emitter and the log tail, as in the CLI.
    """
    import io

    from symbiont_install.phases.base import Context
    from symbiont_install.progress import Emitter, LogTail, Redactor
    from symbiont_install.state import StateStore

    out = io.StringIO()
    redactor = Redactor()
    tail = LogTail(redactor=redactor)
    state_dir = root / "var" / "lib" / "symbiont"
    state = StateStore(state_dir)
    if not dry_run:
        state.ensure_dir()
    ctx = Context(
        emitter=Emitter(stream=out, log_tail=tail, redactor=redactor),
        runner=runner,
        host=phase_host(root, runner, clock, urlopen=urlopen, connect=connect),
        log_tail=tail,
        state_dir=state_dir,
        state=None if dry_run else state,
        config=config,
        dry_run=dry_run,
    )
    return ctx, out


def events(out) -> list[dict[str, Any]]:
    return [json.loads(line) for line in out.getvalue().splitlines()]


def parse_yaml_subset(text: str) -> Any:
    """The YAML the netplan templates use: block mappings and sequences indented with spaces;
    scalars double-quoted (JSON syntax, valid YAML), true and false, integers or plain words;
    flow sequences of such scalars (T05).
    Duplicate keys and bad indentation are errors. Comments and blank lines are skipped."""
    rows = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ValueError("tab in indentation")
        rows.append((len(raw) - len(raw.lstrip(" ")), raw.strip()))

    def scalar(s: str) -> Any:
        if s.startswith('"'):
            return json.loads(s)
        if s in ("true", "false"):
            return s == "true"
        if s.isdigit():
            return int(s)
        if s.startswith("[") and s.endswith("]"):
            # T05: a flow sequence of scalars, as the VMs' seed writes "[]" and "[ed25519]".
            inner = s[1:-1].strip()
            return [scalar(x.strip()) for x in inner.split(",")] if inner else []
        if s.startswith(("{", "[", "'")):
            raise ValueError(f"not in the subset: {s}")
        return s

    def split_key(s: str) -> tuple[Any, str]:
        if s.startswith('"'):
            key, end = json.JSONDecoder().raw_decode(s)
            rest = s[end:]
        else:
            key, sep, rest = s.partition(":")
            rest = sep + rest
        if not rest.startswith(":"):
            raise ValueError(f"no colon after the key: {s}")
        return key, rest[1:].strip()

    def block(i: int, indent: int) -> tuple[Any, int]:
        if rows[i][1].startswith("- "):
            seq = []
            while i < len(rows) and rows[i][0] == indent and rows[i][1].startswith("- "):
                seq.append(scalar(rows[i][1][2:].strip()))
                i += 1
            return seq, i
        mapping: dict[Any, Any] = {}
        while i < len(rows) and rows[i][0] == indent:
            key, value = split_key(rows[i][1])
            if key in mapping:
                raise ValueError(f"duplicate key {key!r}")
            i += 1
            if value:
                mapping[key] = scalar(value)
            elif i < len(rows) and rows[i][0] > indent:
                mapping[key], i = block(i, rows[i][0])
            else:
                mapping[key] = None
        return mapping, i

    value, end = block(0, rows[0][0])
    if end != len(rows):
        raise ValueError(f"bad indentation at {rows[end][1]!r}")
    return value


# --- phases 04 and 05: a web inside the test process (no socket, no network) ------------------


class FakeResponse:
    """What urllib's urlopen returns: status, headers, read(n); optionally a cut after ``cut``
    bytes (``error`` is raised then, a stall or a reset)."""

    def __init__(self, status: int, body: bytes = b"", headers=None, cut=None, error=None):
        self.status = status
        self.headers = dict(headers or {})
        self._body = body
        self._pos = 0
        self._cut = cut
        self._error = error or TimeoutError("timed out")

    def read(self, n: int = -1) -> bytes:
        if self._cut is not None and self._pos >= self._cut:
            raise self._error
        end = len(self._body) if n is None or n < 0 else self._pos + n
        if self._cut is not None:
            end = min(end, self._cut)
        block = self._body[self._pos : end]
        self._pos += len(block)
        return block

    def getcode(self) -> int:
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


class FakeWeb:
    """``urlopen`` for tests. ``routes`` maps a URL (or ``*``) to a function of the request that
    returns a FakeResponse or raises; a status of 400 or more becomes urllib's HTTPError."""

    def __init__(self, routes=None) -> None:
        self.routes = dict(routes or {})
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request, timeout=None):
        import io
        import urllib.error

        url = request.full_url if hasattr(request, "full_url") else str(request)
        headers = dict(request.header_items()) if hasattr(request, "header_items") else {}
        entry = {
            "url": url,
            "method": request.get_method() if hasattr(request, "get_method") else "GET",
            "headers": headers,
            "data": getattr(request, "data", None),
            "timeout": timeout,
        }
        self.requests.append(entry)
        handler = self.routes.get(url) or self.routes.get("*")
        if handler is None:
            raise urllib.error.URLError("connection refused (fake)")
        response = handler(entry)
        if response.status >= 400:
            raise urllib.error.HTTPError(
                url, response.status, "fake", response.headers, io.BytesIO(response._body)
            )
        return response


# --- phase 06: xmllint on the rendered libvirt XML (T05 acceptance 3) --------------------------


def xmllint(text: str) -> tuple[int, str]:
    """``xmllint --noout -`` on ``text``: (exit code, messages). A missing tool is a failure and
    never a skip (the T05 handoff): CI installs libxml2-utils, Fedora ships it in libxml2."""
    import shutil
    import subprocess

    tool = shutil.which("xmllint")
    if tool is None:
        raise AssertionError(
            "xmllint is not installed: libxml2-utils on Ubuntu (CI's step), libxml2 on Fedora"
        )
    proc = subprocess.run(  # noqa: S603 - the tool's own path, the text on stdin
        [tool, "--noout", "-"], input=text.encode(), capture_output=True, timeout=60, check=False
    )
    return proc.returncode, proc.stderr.decode("utf-8", "replace")
