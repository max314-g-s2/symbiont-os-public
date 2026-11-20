"""scripts/capture_reference_build.py: the T01 capture of the reference build.

No test touches the network or starts a subprocess: the SSH runner is injected (``FakeSSH``,
after the pattern of ``helpers.FakeRunner``). Credential-shaped values are placeholders; PEM
blocks, JWTs and ``sk-`` keys are assembled at run time so no key-shaped literal is committed.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import re
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "capture_reference_build.py"
spec = importlib.util.spec_from_file_location("capture_reference_build", SCRIPT)
capture = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = capture  # dataclasses look the module up
spec.loader.exec_module(capture)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CAPTURE = FIXTURES / "capture"
PLACEHOLDER = "example-not-a-secret"
HOST = "192.0.2.1"
VM_A = "192.0.2.40"
VM_B = "192.0.2.150"
Result = capture.Result


def fixture(name: str) -> str:
    return (CAPTURE / name).read_text(encoding="utf-8")


def pem_block(kind: str, body: str) -> str:
    dashes = "-" * 5
    return f"{dashes}BEGIN {kind}{dashes}\n{body}\n{dashes}END {kind}{dashes}\n"


def fake_jwt() -> str:
    def part(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    return ".".join([part({"alg": "none"}), part({"example": PLACEHOLDER}), "c2lnbmF0dXJl"])


def fake_owui_key() -> str:
    return "sk" + "-" + "examplenotasecret0000000000"


def tar_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class FakeSSH:
    """Maps (address, remote command) or the command alone to a Result or stdout bytes.

    A probe (``ssh -v``) succeeds with the verbose stderr of the fixture; any other command not in
    the map prints ``ok``; a stream not in the map is an empty tar archive.
    """

    def __init__(self, outputs: dict | None = None) -> None:
        self.outputs = outputs or {}
        self.calls: list[tuple[str, str]] = []

    def _lookup(self, argv: list[str], default: Result) -> Result:
        address, command = argv[-2], argv[-1]
        self.calls.append((address, command))
        for key in ((address, command), command):
            if key in self.outputs:
                out = self.outputs[key]
                return out if isinstance(out, Result) else Result(0, out)
        if "-v" in argv:
            return Result(0, b"", fixture("ssh_verbose_stderr.txt").encode())
        return default

    def run(self, argv: list[str], timeout: float) -> Result:
        return self._lookup(argv, Result(0, b"ok\n"))

    def stream(self, argv, timeout, consume) -> Result:
        result = self._lookup(argv, Result(0, tar_bytes({})))
        consume(io.BytesIO(result.stdout))
        return Result(result.returncode, b"", result.stderr, result.duration)


def box(overrides: dict | None = None) -> dict:
    """Outputs of a synthetic reference build: a host and two VMs."""
    b = lambda text: text.encode()  # noqa: E731
    owui = "stack-webui"
    outputs = {
        "sudo -n virsh list --all --name": b(fixture("virsh_list_names.txt")),
        "sudo -n virsh net-list --all --name": b(fixture("virsh_net_list_names.txt")),
        "sudo -n virsh net-dumpxml isolated": b(fixture("virsh_net_isolated.xml")),
        "sudo -n virsh net-dumpxml natnet": b(fixture("virsh_net_natnet.xml")),
        "sudo -n virsh domiflist vm-a": b(fixture("virsh_domiflist_vm_a.txt")),
        "sudo -n virsh domiflist vm-b": b(fixture("virsh_domiflist_vm_b.txt")),
        "sudo -n virsh net-dhcp-leases isolated": b(fixture("virsh_leases_isolated.txt")),
        "sudo -n virsh net-dhcp-leases natnet": b(fixture("virsh_leases_natnet.txt")),
        (HOST, capture.DOCKER_PS): b('{"Names":"engine","Image":"example/engine:latest"}\n'),
        "sudo -n docker inspect engine": b(fixture("docker_inspect_host.json")),
        (VM_A, capture.DOCKER_PS): b(fixture("docker_ps.jsonl")),
        (VM_B, capture.DOCKER_PS): b(fixture("docker_ps.jsonl")),
        "sudo -n docker inspect stack-webui stack-docling": b(fixture("docker_inspect_vm.json")),
        f"sudo -n docker exec {owui} du -sb /app/backend/data/uploads": b(
            "1234\t/app/backend/data/uploads\n"
        ),
        "sudo -n du -sb /srv/knowledge-drop": b("100\t/srv/knowledge-drop\n"),
        "sudo -n nft list ruleset": b("table inet filter {\n}\n"),
        capture.tree("etc/netplan"): tar_bytes(
            {
                "etc/netplan/01-net.yaml": (
                    "network:\n  ethernets:\n    lan:\n      match:\n"
                    "        macaddress: 00:00:5e:00:53:cc\n"
                    "  wifis:\n    w:\n      access-points:\n        x:\n"
                    f'          password: "{PLACEHOLDER}"\n'
                ).encode()
            }
        ),
        capture.tree("etc/airgap"): tar_bytes({"etc/airgap/hmac.key": b"0123456789abcdef\n"}),
        "sudo -n tar --ignore-failed-read -C /srv/stack -cf - .": tar_bytes(
            {
                "./.env": b(fixture("compose.env")),
                "./docker-compose.yml": b(fixture("compose.yml")),
                "./searxng/settings.yml": b(fixture("searxng_settings.yml")),
                "./nginx/htpasswd": b(fixture("htpasswd.txt")),
            }
        ),
        f"sudo -n docker exec {owui} tar -C /app/backend/data -cf - uploads": tar_bytes(
            {"uploads/doc-1.pdf": f"password: {PLACEHOLDER} 00:00:5e:00:53:cc\n".encode()}
        ),
    }
    outputs.update(overrides or {})
    return outputs


class Run:
    """A capture run against FakeSSH into a temporary archive."""

    def __init__(self, outputs: dict | None = None, args: tuple[str, ...] = ()) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "archive"
        self.runner = FakeSSH(box() if outputs is None else outputs)
        self.printed: list[str] = []
        argv = ["--host", HOST, "--user", "someone", "--vm-user", "someone", "--out", str(self.out)]
        self.code = capture.main(
            [*argv, *args],
            runner=self.runner,
            print_fn=self.printed.append,
            free_bytes=lambda path: 10**12,
        )

    def entries(self) -> list[dict]:
        lines = (self.out / "commands.log").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if "header" not in json.loads(line)]

    def status(self, label: str, group: str) -> list[str]:
        return [e["status"] for e in self.entries() if e["label"] == label and e["group"] == group]

    def read(self, rel: str) -> str:
        return (self.out / rel).read_text(encoding="utf-8")

    def close(self) -> None:
        self.tmp.cleanup()


class RunCase(unittest.TestCase):
    def run_capture(self, outputs: dict | None = None, args: tuple[str, ...] = ()) -> Run:
        run = Run(outputs, args)
        self.addCleanup(run.close)
        return run


# --- redaction ----------------------------------------------------------------------------------


class RedactionPatternTest(unittest.TestCase):
    def redact(self, text: str, path: str = "x.txt") -> tuple[str, dict]:
        return capture.redact(text, path)

    def test_pem_private_key_positive(self) -> None:
        text, counts = self.redact(pem_block("OPENSSH PRIVATE KEY", PLACEHOLDER))
        self.assertNotIn(PLACEHOLDER, text)
        self.assertIn("[REDACTED:pem_private_key]", text)
        self.assertIn("BEGIN OPENSSH PRIVATE KEY", text)
        self.assertIn("END OPENSSH PRIVATE KEY", text)
        self.assertEqual(counts, {"pem_private_key": 1})

    def test_pem_public_key_and_certificate_untouched(self) -> None:
        for kind in ("PUBLIC KEY", "CERTIFICATE"):
            block = pem_block(kind, "AAAAexamplepublic")
            self.assertEqual(self.redact(block), (block, {}), kind)

    def test_htpasswd_positive(self) -> None:
        text, counts = self.redact(fixture("htpasswd.txt"))
        self.assertEqual(
            text.splitlines(), ["alice:[REDACTED:htpasswd]", "bob:[REDACTED:htpasswd]"]
        )
        self.assertEqual(counts, {"htpasswd": 2})

    def test_htpasswd_negative_passwd_line(self) -> None:
        line = "alice:x:1000:1000:Alice:/srv/alice:/bin/bash\n"
        self.assertEqual(self.redact(line), (line, {}))

    def test_jwt_positive(self) -> None:
        text, counts = self.redact(f"token header {fake_jwt()} end")
        self.assertEqual(text, "token header [REDACTED:jwt] end")
        self.assertEqual(counts, {"jwt": 1})

    def test_jwt_negative(self) -> None:
        for sample in ("eyJ alone", "eyJabc.def only one dot"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_owui_api_key_positive(self) -> None:
        text, counts = self.redact(f"key {fake_owui_key()} end")
        self.assertEqual(text, "key [REDACTED:owui_api_key] end")
        self.assertEqual(counts, {"owui_api_key": 1})

    def test_owui_api_key_negative(self) -> None:
        for sample in ("sk-short", "risk-assessment-of-the-whole-network"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_bearer_positive(self) -> None:
        text, counts = self.redact("Authorization: Bearer examplenotasecret0000\n")
        self.assertEqual(text, "Authorization: Bearer [REDACTED:bearer]\n")
        self.assertEqual(counts, {"bearer": 1})

    def test_bearer_negative(self) -> None:
        for sample in ('headers = {"Authorization": f"Bearer {token}"}', "a bearer of news"):
            self.assertEqual(self.redact(sample)[0], sample)

    def test_url_userinfo_positive(self) -> None:
        text, counts = self.redact(f"REDIS_URL=redis://cache:{PLACEHOLDER}@valkey:6379/0")
        self.assertEqual(text, "REDIS_URL=redis://cache:[REDACTED:url_userinfo]@valkey:6379/0")
        self.assertEqual(counts, {"url_userinfo": 1})
        self.assertEqual(
            self.redact(f"redis://:{PLACEHOLDER}@valkey")[0],
            "redis://:[REDACTED:url_userinfo]@valkey",
        )

    def test_url_userinfo_negative(self) -> None:
        for sample in ("http://searxng:8080/search", "ssh://user@host/path"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_key_value_positive(self) -> None:
        cases = {
            f"WEBUI_SECRET_KEY={PLACEHOLDER}": "WEBUI_SECRET_KEY=[REDACTED:key_value]",
            "password: correct horse battery": "password: [REDACTED:key_value]",
            f'    "LDR_LLM_OPENAI_API_KEY={PLACEHOLDER}",': (
                '    "LDR_LLM_OPENAI_API_KEY=[REDACTED:key_value]",'
            ),
            f'"password": "{PLACEHOLDER}",': '"password": "[REDACTED:key_value]",',
            f"  - OWUI_API_KEY={PLACEHOLDER}": "  - OWUI_API_KEY=[REDACTED:key_value]",
            f"SEARXNG_SECRET: {PLACEHOLDER}": "SEARXNG_SECRET: [REDACTED:key_value]",
            f"HMAC_KEY={PLACEHOLDER}": "HMAC_KEY=[REDACTED:key_value]",
            f"psk: {PLACEHOLDER}": "psk: [REDACTED:key_value]",
            f"TOKEN={PLACEHOLDER}": "TOKEN=[REDACTED:key_value]",
            f"api_key = {PLACEHOLDER}": "api_key = [REDACTED:key_value]",
            # R4a: the added suffixes
            f'CLIENT_SECRET = "{PLACEHOLDER}"': 'CLIENT_SECRET = "[REDACTED:key_value]"',
            f"db_passwd='{PLACEHOLDER}'": "db_passwd='[REDACTED:key_value]'",
            f"passphrase: {PLACEHOLDER}": "passphrase: [REDACTED:key_value]",
            # R4b: spaces around the separator, both quote styles
            f'SEARXNG_SECRET = "{PLACEHOLDER}"': 'SEARXNG_SECRET = "[REDACTED:key_value]"',
            f"OWUI_PASSWORD='{PLACEHOLDER}'": "OWUI_PASSWORD='[REDACTED:key_value]'",
            f"secret_key :  '{PLACEHOLDER}'": "secret_key :  '[REDACTED:key_value]'",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                text, counts = self.redact(raw)
                self.assertEqual(text, expected)
                self.assertEqual(counts, {"key_value": 1})

    def test_key_value_negative(self) -> None:
        kept = [
            "ENABLE_API_KEYS=false",
            "ENABLE_SIGNUP=False",
            "password:",
            'OWUI_PASSWORD=""',
            "HMAC_KEY_FILE=/etc/example/hmac.key",
            "secret_dir = /etc/example",
            "max_tokens_limit: 4096",
            "if token == expected:",
            "OWUI_API_KEY=[REDACTED:owui_api_key]",
        ]
        for sample in kept:
            with self.subTest(sample=sample):
                self.assertEqual(self.redact(sample), (sample, {}))

    def test_key_value_inside_a_json_string(self) -> None:
        # An empty value inside a JSON string stays empty, and the JSON stays valid.
        env = json.dumps({"Env": ["OPENAI_API_KEY=", f"WEBUI_SECRET_KEY={PLACEHOLDER}"]}, indent=4)
        text, counts = self.redact(env)
        self.assertEqual(
            json.loads(text), {"Env": ["OPENAI_API_KEY=", "WEBUI_SECRET_KEY=[REDACTED:key_value]"]}
        )
        self.assertEqual(counts, {"key_value": 1})
        compact = json.dumps(["A=1", f"OWUI_PASSWORD={PLACEHOLDER}", "B=2"])
        self.assertEqual(
            json.loads(self.redact(compact)[0]),
            ["A=1", "OWUI_PASSWORD=[REDACTED:key_value]", "B=2"],
        )
        inspect = self.redact(fixture("docker_inspect_vm.json"), "docker-inspect.txt")[0]
        self.assertEqual(len(json.loads(inspect)), 2)

    def test_client_id_positive(self) -> None:
        text, counts = self.redact("id ff:00:00:5e:00:53:01:00:01:2f:aa:bb:cc end")
        self.assertEqual(text, "id [REDACTED:client_id] end")
        self.assertEqual(counts, {"client_id": 1})

    def test_client_id_negative(self) -> None:
        for sample in ("fe80::1", "2001:db8::1/64"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_mac_numbered_in_documentation_range(self) -> None:
        redactor = capture.Redactor()
        first, counts = redactor.redact("a 00:00:5e:00:53:aa b 00:00:5E:00:53:BB", "one.txt")
        second, _ = redactor.redact("again 00:00:5e:00:53:aa", "two.txt")
        self.assertEqual(first, "a 00:00:5e:00:53:01 b 00:00:5e:00:53:02")
        self.assertEqual(second, "again 00:00:5e:00:53:01")
        self.assertEqual(counts, {"mac": 2})

    def test_mac_negative(self) -> None:
        for sample in ("brd ff:ff:ff:ff:ff:ff", "link 00:00:00:00:00:00", "at 12:34:56"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_mac_overflow_raises(self) -> None:
        redactor = capture.Redactor()
        many = " ".join(f"00:00:5e:00:53:{n:02x}" for n in range(256))
        with self.assertRaises(capture.RedactionError):
            redactor.redact(many, "x.txt")

    def test_eui64_positive_shares_the_mac_number(self) -> None:
        redactor = capture.Redactor()
        text, counts = redactor.redact(
            "ether 00:00:5e:00:53:aa\ninet6 fe80::200:5eff:fe00:53aa/64", "x"
        )
        self.assertEqual(text, "ether 00:00:5e:00:53:01\ninet6 fe80::200:5eff:fe00:5301/64")
        self.assertEqual(counts, {"eui64": 1, "mac": 1})

    def test_eui64_negative(self) -> None:
        for sample in ("inet6 fe80::1/64", "inet6 2001:db8::abcd:1/64"):
            self.assertEqual(self.redact(sample), (sample, {}))

    def test_whole_file_replacement_by_path(self) -> None:
        content = f"anything {PLACEHOLDER}\n"
        digest = hashlib.sha256(content.encode()).hexdigest()
        for path in (
            "/etc/airgap/hmac.key",
            "/etc/unbound/unbound_server.pem",
            "/etc/app/my-secret.conf",
            "/srv/stack/nginx/htpasswd",
            "/etc/shadow",
            "/var/log/audit/sealed/chain.log.gpg",
        ):
            with self.subTest(path=path):
                text, counts = self.redact(content, path)
                self.assertEqual(text, f"[REDACTED:whole_file] {path} sha256 {digest}\n")
                self.assertEqual(counts, {"whole_file": 1})

    def test_whole_file_negative(self) -> None:
        for path in ("/etc/default/keyboard", "/etc/monkey.conf", "/etc/shadows.txt"):
            self.assertEqual(self.redact("plain\n", path), ("plain\n", {}))

    def test_fixture_files_carry_only_placeholders_after_redaction(self) -> None:
        for name in (
            "compose.env",
            "compose.yml",
            "searxng_settings.yml",
            "docker_inspect_vm.json",
        ):
            with self.subTest(name=name):
                text, counts = self.redact(fixture(name), name)
                self.assertNotIn(PLACEHOLDER, text)
                self.assertTrue(counts)
        env, _ = self.redact(fixture("compose.env"), ".env")
        self.assertIn("ENABLE_API_KEYS=false", env)
        self.assertIn("SEARXNG_BASE_URL=http://searxng:8080/search", env)


# --- manifest -----------------------------------------------------------------------------------


def parse_manifest(text: str) -> list[tuple[str, str]]:
    """Parse sha256sum lines as GNU coreutils does, escapes included."""
    entries = []
    for line in text.splitlines():
        escaped = line.startswith("\\")
        if escaped:
            line = line[1:]
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise AssertionError(f"not a sha256sum line: {line!r}")
        path = match.group(2)
        if escaped:
            path = re.sub(r"\\(\\|n)", lambda m: "\\" if m.group(1) == "\\" else "\n", path)
        entries.append((match.group(1), path))
    return entries


class ManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_lines_verify_like_sha256sum(self) -> None:
        files = {"commands.log": b"{}\n", "host/a.txt": b"a\n", "vm-nat/b c.txt": b"b\n"}
        for rel, data in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_bytes(data)
        manifest = capture.write_manifest(self.root)
        entries = parse_manifest(manifest.read_text(encoding="utf-8"))
        self.assertEqual({path for _, path in entries}, set(files))
        for digest, path in entries:
            self.assertEqual(digest, hashlib.sha256((self.root / path).read_bytes()).hexdigest())

    def test_backslash_and_newline_are_escaped_like_gnu(self) -> None:
        line = capture.manifest_line("0" * 64, "documents/a\\b\nc.pdf")
        self.assertEqual(line, "\\" + "0" * 64 + "  documents/a\\\\b\\nc.pdf\n")
        self.assertEqual(parse_manifest(line), [("0" * 64, "documents/a\\b\nc.pdf")])

    def test_documents_last_and_manifest_excluded(self) -> None:
        for rel in ("documents/vm-nat/uploads/x.pdf", "host/z.txt", "REDACTIONS.txt"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_bytes(b"x")
        capture.write_manifest(self.root)
        manifest = capture.write_manifest(self.root)  # a second run must not list itself
        paths = [p for _, p in parse_manifest(manifest.read_text(encoding="utf-8"))]
        self.assertEqual(paths, ["REDACTIONS.txt", "host/z.txt", "documents/vm-nat/uploads/x.pdf"])


# --- read-only guard ----------------------------------------------------------------------------


class GuardTest(unittest.TestCase):
    def test_every_committed_command_is_read_only(self) -> None:
        for item in capture.ITEMS:
            with self.subTest(label=item.label):
                self.assertEqual(capture.guard(item.command), [])

    def test_each_writing_form_is_rejected(self) -> None:
        writing = [
            "cat x | tee /tmp/copy",
            "echo x > /etc/example",
            "cat x >> /tmp/example",
            "cat x 2>/dev/null",
            "rm -f /tmp/example",
            "/usr/bin/rm -f /tmp/example",
            "mv a b",
            "cp a b",
            "sudo -n docker cp c:/x /tmp/y",
            "scp x host:/tmp/",
            "chmod 600 /etc/example",
            "chown root /etc/example",
            "sudo -n systemctl start example",
            "sudo -n systemctl stop example",
            "sudo -n systemctl restart example",
            "sudo -n systemctl enable example",
            "sudo -n systemctl disable example",
            "sudo -n systemctl daemon-reload",
            "sudo -n virsh start vm-a",
            "sudo -n virsh destroy vm-a",
            "sudo -n virsh net-destroy natnet",
            "sudo -n virsh net-update natnet delete forward",
            "sudo -n virsh net-define net.xml",
            "sudo -n docker run --rm example",
            "sudo -n docker exec -it c sh",
            "sudo -n docker exec -i c sh",
            "sudo -n docker exec --tty c sh",
            "sudo -n docker compose up -d",
            "sudo -n apt install example",
            "sudo -n apt-get update",
            "sudo -n dpkg -i example.deb",
            "sudo -n nft add rule inet filter input drop",
            "sudo -n nft flush ruleset",
            "sudo -n nft -f /etc/nftables.conf",
            "sudo -n ip link set dev x up",
            "sudo -n ip addr add 192.0.2.9/24 dev x",
            "sudo virsh list --all",
            "sudo -n docker exec engine ollama pull example",
            "sudo -n docker exec engine ollama rm example",
            "sudo -n tar -xf /tmp/x.tar",
            "sudo -n tar -cf /tmp/x.tar etc",
            "sudo -n tar --remove-files -cf - etc",
            "find /tmp -name x -delete",
            "find /tmp -exec rm {} ;",
            "curl -o /tmp/x http://192.0.2.1/",
            "curl -X POST http://192.0.2.1/",
            "sudo -n iptables -A INPUT -j DROP",
            "sudo -n sed -i s/a/b/ /etc/example",
            "sudo -n sysctl -w net.ipv4.ip_forward=0",
            "sudo -n lvextend -l +100%FREE /dev/vg/root",
            "sudo -n reboot",
            'python3 -c \'open("/tmp/x", "w").write("x")\'',
            "python3 -c 'import sqlite3; sqlite3.connect(\"/tmp/x.db\")'",
        ]
        for command in writing:
            with self.subTest(command=command):
                self.assertNotEqual(capture.guard(command), [], command)

    def test_read_forms_are_accepted(self) -> None:
        reading = [
            "cat /sys/class/net/x/carrier 2>&1",
            "sudo -n virsh net-dumpxml natnet",
            "sudo -n virsh net-dhcp-leases natnet",
            "sudo -n docker exec engine ollama list",
            "cat /etc/apt/sources.list.d/ubuntu.sources",
            "sudo -n iptables-save",
            "dpkg -l",
            "sudo -n tar --ignore-failed-read -C / -cf - etc/netplan",
        ]
        for command in reading:
            with self.subTest(command=command):
                self.assertEqual(capture.guard(command), [])

    def test_every_sudo_is_non_interactive(self) -> None:
        for item in capture.ITEMS:
            for match in re.finditer(r"\bsudo\b", item.command):
                self.assertTrue(item.command[match.end() :].startswith(" -n "), item.label)

    def test_inventory_opens_the_database_read_only(self) -> None:
        item = capture.item_by_label("vm/knowledge-inventory")
        self.assertIn("mode=ro", item.command)
        code = capture.INVENTORY_CODE
        for char in ("'", "<", ">"):
            self.assertNotIn(char, code)
        self.assertNotIn("title", code)
        compile(code, "inventory", "exec")


# --- --list -------------------------------------------------------------------------------------


class ListTest(unittest.TestCase):
    def test_list_prints_every_item_once_with_its_columns(self) -> None:
        printed: list[str] = []
        runner = FakeSSH()
        code = capture.main(["--list"], runner=runner, print_fn=printed.append)
        self.assertEqual(code, 0)
        self.assertEqual(runner.calls, [])
        self.assertEqual(printed[0].split()[:6], ["label", "target", "phase", "kind", "sudo", "ro"])
        rows = printed[1:]
        self.assertEqual(len(rows), len(capture.ITEMS))
        for row, item in zip(rows, capture.ITEMS, strict=True):
            fields = row.split(None, 6)
            self.assertEqual(fields[0], item.label)
            self.assertEqual(fields[1], item.target)
            self.assertIn(fields[2], capture.PHASES)
            self.assertIn(fields[3], capture.KINDS)
            self.assertEqual(fields[4], "yes" if item.sudo else "no")
            self.assertEqual(fields[5], "read-only")
            self.assertEqual(fields[6], item.command.replace("\n", "\\n"))
        labels = [row.split()[0] for row in rows]
        self.assertEqual(len(labels), len(set(labels)))


# --- discovery ----------------------------------------------------------------------------------


class DiscoveryTest(RunCase):
    def test_vm_address_from_domiflist_and_leases(self) -> None:
        iface = capture.parse_domiflist(fixture("virsh_domiflist_vm_a.txt"))
        leases = capture.parse_leases(fixture("virsh_leases_isolated.txt"))
        self.assertEqual(iface[0]["source"], "isolated")
        self.assertEqual(leases[0]["mac"], iface[0]["mac"])
        self.assertEqual(leases[0]["address"], VM_A)
        run = self.run_capture()
        addresses = {(e["address"], e["group"]) for e in self.headers(run)}
        self.assertIn((VM_A, "vm-isolated"), addresses)
        self.assertIn((VM_B, "vm-nat"), addresses)

    def headers(self, run: Run) -> list[dict]:
        lines = (run.out / "commands.log").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if "header" in json.loads(line)]

    def test_roles_from_the_forward_element(self) -> None:
        nets = {
            "isolated": capture.parse_network_xml(fixture("virsh_net_isolated.xml")),
            "natnet": capture.parse_network_xml(fixture("virsh_net_natnet.xml")),
        }
        groups, determined = capture.assign_groups(nets, {"vm-a": "isolated", "vm-b": "natnet"})
        self.assertTrue(determined)
        self.assertEqual(groups, {"vm-a": "vm-isolated", "vm-b": "vm-nat"})

    def test_two_networks_without_forward_use_bridge_names(self) -> None:
        # R2: while the toggle holds the box offline, neither network has a forward element.
        nat_offline = fixture("virsh_net_natnet.xml")
        nat_offline = re.sub(r"<forward.*?</forward>\n", "", nat_offline, flags=re.DOTALL)
        nets = {
            "isolated": capture.parse_network_xml(fixture("virsh_net_isolated.xml")),
            "natnet": capture.parse_network_xml(nat_offline),
        }
        groups, determined = capture.assign_groups(nets, {"vm-a": "isolated", "vm-b": "natnet"})
        self.assertFalse(determined)
        self.assertEqual(groups, {"vm-a": "vm-virbr1", "vm-b": "vm-virbr2"})
        shared, _ = capture.assign_groups(nets, {"vm-a": "isolated", "vm-b": "isolated"})
        self.assertEqual(shared, {"vm-a": "vm-virbr1", "vm-b": "vm-virbr1-2"})
        run = self.run_capture(box({"sudo -n virsh net-dumpxml natnet": nat_offline.encode()}))
        self.assertEqual(run.code, 0)
        self.assertIn("role undetermined", run.read("SUMMARY.txt"))
        self.assertTrue((run.out / "vm-virbr1" / "hostname.txt").exists())
        self.assertTrue((run.out / "vm-virbr2" / "hostname.txt").exists())
        self.assertTrue((run.out / "host" / "virsh-dumpxml.vm-virbr2.txt").exists())

    def test_inspect_finds_engine_profile_webui_and_compose_dir(self) -> None:
        host = capture.parse_inspect(fixture("docker_inspect_host.json"))
        self.assertEqual(host["ENGINE"], ["engine"])
        self.assertEqual(host["APPARMOR"], ["engine-profile"])
        vm = capture.parse_inspect(fixture("docker_inspect_vm.json"))
        self.assertEqual(vm["OWUI"], ["stack-webui"])
        self.assertEqual(vm["COMPOSE_DIR"], ["/srv/stack"])
        self.assertEqual(
            capture.parse_docker_ps(fixture("docker_ps.jsonl")), ["stack-webui", "stack-docling"]
        )

    def test_rejected_discovered_value(self) -> None:
        bad = b'{"Names":"bad;name"}\n'
        run = self.run_capture(box({(HOST, capture.DOCKER_PS): bad}))
        self.assertEqual(
            run.status("host/docker-inspect", "host"), ["not captured: discovered value rejected"]
        )
        self.assertFalse(any("bad;name" in command for _, command in run.runner.calls))


# --- the run ------------------------------------------------------------------------------------


class RunTest(RunCase):
    def test_full_run_writes_the_archive_layout(self) -> None:
        run = self.run_capture()
        self.assertEqual(run.code, 0, run.printed)
        for rel in (
            "commands.log",
            "MANIFEST.sha256",
            "REDACTIONS.txt",
            "hostkey.txt",
            "SUMMARY.txt",
            "host/nft-ruleset.txt",
            "host/virsh-dumpxml.vm-isolated.txt",
            "host/virsh-domiflist.vm-nat.txt",
            "host/virsh-net-dhcp-leases.natnet.txt",
            "vm-isolated/compose/.env",
            "vm-nat/compose/searxng/settings.yml",
            "vm-isolated/knowledge-inventory.txt",
            "documents/vm-isolated/uploads/doc-1.pdf",
            "documents/vm-nat/uploads/doc-1.pdf",
        ):
            with self.subTest(rel=rel):
                self.assertTrue((run.out / rel).is_file(), rel)
        self.assertNotIn(PLACEHOLDER, run.read("vm-isolated/compose/.env"))
        self.assertIn("[REDACTED:whole_file]", run.read("vm-isolated/compose/nginx/htpasswd"))
        self.assertIn("[REDACTED:whole_file]", run.read("host/airgap-config/etc/airgap/hmac.key"))
        netplan = run.read("host/netplan/etc/netplan/01-net.yaml")
        self.assertNotIn(PLACEHOLDER, netplan)
        self.assertIn("00:00:5e:00:53:", netplan)
        self.assertEqual((run.out / "MANIFEST.sha256").stat().st_mode & 0o777, 0o600)
        self.assertEqual(run.out.stat().st_mode & 0o777, 0o700)

    def test_redactions_list_every_text_file(self) -> None:
        run = self.run_capture()
        text = run.read("REDACTIONS.txt")
        self.assertIn("vm-isolated/compose/.env\t", text)
        self.assertRegex(text, r"host/nft-ruleset\.txt\tnone")
        self.assertIn("whole_file=", text)
        self.assertNotIn("documents/", text)

    def test_sudo_password_is_recorded_as_not_captured(self) -> None:
        refused = Result(1, b"", b"sudo: a password is required\n")
        run = self.run_capture(box({"sudo -n nft list ruleset": refused}))
        self.assertEqual(run.code, 0)
        self.assertEqual(
            run.status("host/nft-ruleset", "host"), ["not captured: sudo needs a password"]
        )

    def test_vm_without_key_is_recorded_and_the_run_continues(self) -> None:
        denied = Result(255, b"", b"someone@192.0.2.40: Permission denied (publickey).\n")
        run = self.run_capture(box({(VM_A, "true"): denied}))
        self.assertEqual(run.code, 0)
        isolated = [e for e in run.entries() if e["group"] == "vm-isolated"]
        vm_items = [i for i in capture.ITEMS if i.target == "vm"]
        self.assertEqual(len(isolated), len(vm_items))
        self.assertTrue(all(e["status"] == "not captured: no key" for e in isolated))
        self.assertFalse(any(a == VM_A and c != "true" for a, c in run.runner.calls))
        self.assertEqual(run.status("vm/uname", "vm-nat"), ["captured"])

    def test_unreachable_host_stops_with_exit_1_and_the_command(self) -> None:
        timeout = Result(
            255, b"", b"ssh: connect to host 192.0.2.1 port 22: Connection timed out\n"
        )
        run = self.run_capture(box({(HOST, "true"): timeout}))
        self.assertEqual(run.code, 1)
        output = "\n".join(run.printed)
        self.assertIn("ssh -T -o BatchMode=yes", output)
        self.assertIn("Connection timed out", output)
        self.assertEqual(len(run.runner.calls), 1)
        self.assertTrue(run.status("host/connect", "host")[0].startswith("not captured"))

    def test_documents_over_the_limit_stop_before_any_copy(self) -> None:
        huge = f"{31 * 1000**3}\t/app/backend/data/uploads\n".encode()
        run = self.run_capture(
            box({"sudo -n docker exec stack-webui du -sb /app/backend/data/uploads": huge})
        )
        self.assertEqual(run.code, 3)
        phases = {e["phase"] for e in run.entries()}
        self.assertEqual(phases, {"discover", "size"})
        self.assertFalse((run.out / "documents").exists())
        self.assertTrue(any("stopping before any copy" in line for line in run.printed))

    def test_documents_are_copied_unredacted_and_hashed(self) -> None:
        run = self.run_capture()
        doc = run.out / "documents/vm-isolated/uploads/doc-1.pdf"
        self.assertEqual(doc.read_text(), f"password: {PLACEHOLDER} 00:00:5e:00:53:cc\n")
        manifest = run.read("MANIFEST.sha256").splitlines()
        self.assertTrue(manifest[-1].endswith("  documents/vm-nat/uploads/doc-1.pdf"))
        digest = hashlib.sha256(doc.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  documents/vm-isolated/uploads/doc-1.pdf", manifest)
        self.assertEqual(run.status("vm/documents-uploads", "vm-isolated"), ["captured: 1 files"])

    def test_local_disk_short_records_documents_as_not_captured(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "a"
        runner = FakeSSH(box())
        session = capture.Capture(
            out, HOST, "u", "u", runner, print_fn=lambda s: None, free_bytes=lambda p: 10
        )
        self.assertEqual(session.run(), 0)
        log = [json.loads(x) for x in (out / "commands.log").read_text().splitlines()]
        docs = [e for e in log if e.get("phase") == "documents"]
        self.assertTrue(docs)
        self.assertTrue(all(e["status"].startswith("not captured: local disk") for e in docs))

    def test_tree_member_redacted_binary_withheld_missing_not_present(self) -> None:
        stream = tar_bytes(
            {
                "etc/netplan/01-net.yaml": f"password: {PLACEHOLDER}\n".encode(),
                "etc/netplan/blob.bin": b"\x00\x01binary",
            }
        )
        stderr = b"tar: etc/netplan/missing.yaml: Warning: Cannot stat: No such file or directory\n"
        run = self.run_capture(box({capture.tree("etc/netplan"): Result(0, stream, stderr)}))
        self.assertEqual(
            run.read("host/netplan/etc/netplan/01-net.yaml"), "password: [REDACTED:key_value]\n"
        )
        self.assertFalse((run.out / "host/netplan/etc/netplan/blob.bin").exists())
        index = run.read("host/netplan.index.txt")
        self.assertIn("withheld: binary, sha256", index)
        self.assertIn("etc/netplan/missing.yaml\tnot present", index)
        self.assertEqual(
            run.status("host/netplan", "host"),
            ["captured; not present: etc/netplan/missing.yaml"],
        )

    def test_large_first_member_is_hashed_and_small_ones_written(self) -> None:
        # R3: no whole-item cap; a member over 1 MB is recorded by size and sha256.
        big = b"x" * (capture.MEMBER_LIMIT_BYTES + 500_000)
        stream = tar_bytes(
            {
                "usr/local/bin/big-tool": big,
                "usr/local/bin/toggle": b"#!/bin/sh\necho toggle\n",
                "usr/local/sbin/check": b"#!/bin/sh\necho check\n",
            }
        )
        run = self.run_capture(box({capture.tree("usr/local/bin", "usr/local/sbin"): stream}))
        index = run.read("host/local-scripts.index.txt")
        self.assertIn(f"withheld: over 1 MB, sha256 {hashlib.sha256(big).hexdigest()}", index)
        self.assertFalse((run.out / "host/local-scripts/usr/local/bin/big-tool").exists())
        self.assertEqual(
            run.read("host/local-scripts/usr/local/bin/toggle"), "#!/bin/sh\necho toggle\n"
        )
        self.assertTrue((run.out / "host/local-scripts/usr/local/sbin/check").exists())

    def test_sudo_refused_tree_is_not_a_stream_error(self) -> None:
        refused = Result(1, b"", b"sudo: a password is required\n")
        run = self.run_capture(box({capture.tree("etc/usbguard"): refused}))
        self.assertEqual(
            run.status("host/usbguard", "host"), ["not captured: sudo needs a password"]
        )

    def test_commands_log_holds_only_committed_commands(self) -> None:
        run = self.run_capture()
        checked, bad = capture.check_log(run.out / "commands.log")
        self.assertGreater(checked, len(capture.ITEMS))
        self.assertEqual(bad, [])
        for entry in run.entries():
            self.assertIn(entry["template"], capture.TEMPLATES)
            if entry["command"] is not None:
                self.assertTrue(capture.is_committed_command(entry["template"], entry["command"]))
                self.assertIsInstance(entry["exit"], int)
            if entry["exit"] not in (0, None):
                self.assertRegex(entry["status"], r"^not (captured|present)")
        self.assertTrue(any("all from the committed list" in line for line in run.printed))

    def test_command_matching_rejects_other_commands(self) -> None:
        template = "sudo -n virsh dumpxml @DOMAIN@"
        self.assertTrue(capture.command_matches_template(template, "sudo -n virsh dumpxml vm-a"))
        self.assertFalse(
            capture.command_matches_template(template, "sudo -n virsh dumpxml vm-a; rm x")
        )
        self.assertFalse(capture.is_committed_command("rm -rf /", "rm -rf /"))

    def test_hostkey_of_the_target_after_the_jump_host(self) -> None:
        self.assertEqual(
            capture.parse_hostkey(fixture("ssh_verbose_stderr.txt")),
            ("ssh-ed25519", "SHA256:exampletargetkeyexampletargetkey00000000000"),
        )
        run = self.run_capture()
        groups = [line.split("\t")[0] for line in run.read("hostkey.txt").splitlines()]
        self.assertEqual(groups, ["host", "vm-isolated", "vm-nat"])

    def test_out_inside_the_clone_is_refused(self) -> None:
        printed: list[str] = []
        runner = FakeSSH()
        argv = ["--host", HOST, "--out", str(REPO / "archive-here")]
        self.assertEqual(capture.main(argv, runner=runner, print_fn=printed.append), 2)
        self.assertEqual(runner.calls, [])
        self.assertFalse((REPO / "archive-here").exists())

    def test_out_that_is_not_empty_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "old.txt").write_text("x")
            runner = FakeSSH()
            argv = ["--host", HOST, "--out", tmp]
            self.assertEqual(capture.main(argv, runner=runner, print_fn=lambda s: None), 2)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["old.txt"])
            self.assertEqual(runner.calls, [])

    def test_only_runs_one_item_and_its_discovery(self) -> None:
        run = self.run_capture(args=("--only", "host/nft-ruleset"))
        self.assertEqual(run.code, 0)
        labels = {e["label"] for e in run.entries()}
        self.assertIn("host/nft-ruleset", labels)
        self.assertNotIn("host/uname", labels)
        self.assertFalse(any(label.startswith("vm/") for label in labels))

    def test_default_archive_path_is_outside_the_clone(self) -> None:
        import datetime as dt

        out = capture.default_out(dt.date(2026, 11, 18))
        self.assertEqual(out.name, "reference-build-2026-11-18")
        self.assertFalse(capture.inside(out, REPO))


# --- fixture comparison -------------------------------------------------------------------------


class CompareTest(unittest.TestCase):
    def test_each_comparable_fixture_matches_itself(self) -> None:
        for name, _rel, fixture_fn, real_fn, _note in capture.COMPARISONS:
            if fixture_fn is None or fixture_fn is not real_fn:
                continue
            with self.subTest(name=name):
                text = (FIXTURES / name).read_text(encoding="utf-8")
                self.assertEqual(
                    capture.compare_features(fixture_fn(text), real_fn(text)), "format identical"
                )

    def test_attribute_loop_output_matches_the_attribute_fixture(self) -> None:
        # T03: the Session 0 file under its synthetic name; the K9 capture adds flags and has no
        # down port and no wireless interface, which this comparison needs.
        data = json.loads((FIXTURES / "sys_class_net_synthetic_attrs.json").read_text())
        data.pop("_comment")
        lines = []
        for name, info in data.items():
            carrier = info["carrier"] or f"cat: /sys/class/net/{name}/carrier: Invalid argument"
            speed = info["speed"] or "cat: speed: Invalid argument"
            lines.append(
                f"{name} type={info['type']} op={info['operstate']} carrier={carrier} "
                f"speed={speed} drv={info.get('driver', 'driver')} "
                f"sub={info.get('subsystem', 'subsystem')} "
                f"wireless={'1' if info.get('wireless') else ''}"
            )
        verdict = capture.compare_features(
            capture._features_attrs_fixture(json.dumps(data)),
            capture._features_attrs_real("\n".join(lines)),
        )
        self.assertEqual(verdict, "format identical")

    def test_format_differences_are_reported(self) -> None:
        lsblk = (FIXTURES / "lsblk_k9_luks.json").read_text()
        mutated = lsblk.replace('"rm": false', '"rm": "0"').replace('"rm": true', '"rm": "1"')
        verdict = capture.compare_features(
            capture._features_lsblk(lsblk), capture._features_lsblk(mutated)
        )
        self.assertTrue(verdict.startswith("differences:"), verdict)
        self.assertIn("rm: str", verdict)
        vulkan = (FIXTURES / "vulkaninfo_summary_k9.txt").read_text()
        spaced = vulkan.replace("\t", "    ")
        verdict = capture.compare_features(
            capture._features_vulkan(vulkan), capture._features_vulkan(spaced)
        )
        self.assertIn("device key indented by spaces", verdict)

    def test_parser_failure_is_a_finding_for_t03(self) -> None:
        free = (FIXTURES / "free_b_k9.txt").read_text()
        broken = free.replace("Mem:", "Speicher:")
        verdict = capture.compare_features(
            capture._features_free(free), capture._features_free(broken)
        )
        self.assertIn("finding for T03", verdict)

    def test_every_row_has_one_of_three_verdicts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)
            (archive / "host").mkdir()
            log = []
            for name, rel, fixture_fn, _real_fn, _note in capture.COMPARISONS:
                if rel and fixture_fn and name != "vulkaninfo_summary_llvmpipe.txt":
                    if rel == "host/vulkaninfo.txt":
                        log.append(
                            {
                                "label": "host/vulkaninfo",
                                "group": "host",
                                "status": "not present: command not found",
                            }
                        )
                        continue
                    if rel == "host/sys-class-net-attrs.txt":
                        (archive / rel).write_text("lo type=772 op=unknown carrier=1\n")
                    else:
                        (archive / rel).write_text((FIXTURES / name).read_text())
                    label = "host/" + rel.split("/", 1)[1].removesuffix(".txt")
                    log.append({"label": label, "group": "host", "status": "captured"})
            (archive / "commands.log").write_text("".join(json.dumps(e) + "\n" for e in log))
            rows = capture.compare_fixtures(archive)
        self.assertEqual(len(rows), len(capture.COMPARISONS) + 2)
        verdicts = [row.split(" | ")[2] for row in rows[2:]]
        for verdict in verdicts:
            self.assertRegex(verdict, r"^(format identical|differences: |not comparable: )")
        by_name = dict(zip([c[0] for c in capture.COMPARISONS], verdicts, strict=True))
        self.assertTrue(by_name["lspci_nn_k9.txt"].startswith("format identical"))
        self.assertIn("tool absent", by_name["vulkaninfo_summary_k9.txt"])
        self.assertIn("synthetic", by_name["lsblk_plain.json"])
        self.assertIn("rejection example", by_name["os_release_fedora.txt"])
        self.assertTrue(all("|" not in v.rstrip(" |") for v in verdicts))


if __name__ == "__main__":
    unittest.main()
