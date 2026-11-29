"""Phase 07_vm_stacks: the Vault's and the Studio's stacks (Plan 4.1; the T06 plan, section 6).

Vault: nginx (the login and the trusted header), Open WebUI, Docling. Studio: the same and
SearXNG with Valkey. The PaddleOCR layout service and ``symbiont-ingest`` are T06b's (D82); Local
Deep Research is left out of T06 (the thread's answer before the plan: it requires accounts of its
own). In this order, ``check()`` first:

1. ``inputs``: the config; phase 06's verified record and SSH by key into both VMs; the engine's
   key (it joins the redactor at once); the selection's embedding and reranker entries; per VM
   Docker's image store (the containerd store; the classic one stops) and the free bytes of ``/``.
2. ``secrets``: on the host, per install: each instance's session secret, SearXNG's secret and
   nginx's users line, the hash made by ``openssl passwd -6 -stdin`` with the password on standard
   input; a kept line is checked with its own salt, which joins the redactor before the command.
3. ``space``: the images' bytes against each VM's and the host's free space (STACK_SPACE_FACTOR).
4. ``pull``: in the Studio only, by the amd64 manifest digest, never by tag (D80).
5. ``carry``: per Vault image ``docker save`` in the Studio, ``scp`` to the host, ``scp`` over the
   isolated bridge, ``docker load`` in the Vault judged by its exit and its output, the wholeness
   test (``docker create`` without starting), the local tag in the image's own repository, each
   archive checked by sha256 at every stop and removed after its leg. The Vault never pulls.
6. ``files``: per VM the stack's files, by a helper that reads them on standard input
   (``stack_vm``).
7. ``up``: after a change ``down`` and ``up -d --pull never --wait``, never ``restart`` (G1).
8. ``admin``: the first request, inside Open WebUI's container with the trusted header
   (``stack_webui``): the only user becomes admin (D15, D26); a refusal stops (C4).
9. ``settings``: every setting read back and written where it differs, through the API (G22).

Verify: through nginx from the host 401 without credentials and with wrong ones, the sign-in with
them names the admin with its ``.invalid`` address; sign-up off; Open WebUI's port unanswered on the
VM's address; every container running from its pinned image; only nginx publishes a port; Open
WebUI's network holds nginx and Open WebUI only (D91).

Gotchas: G1, G2, G21, G22, G23, G24, G29, G31, G32 (docs/troubleshooting.md).
"""

from __future__ import annotations

import json
import re
import secrets
import shlex
from typing import Any

from symbiont_install import (
    defaults,
    download,
    engine,
    files,
    kvm,
    manifest,
    stack_vm,
    stack_webui,
    stacks,
    vmimage,
)
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.proc import CommandError, CommandResult
from symbiont_install.state import atomic_write_text

FORMAT_ID = "{{.Id}}"
SALT_CHARS = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
NO_SUCH_CONTAINER = "No such container"
ERROR_LINE = re.compile(r"^\s*Error", re.MULTILINE)
LOADED_ID = re.compile(r"Loaded image ID:\s*(sha256:[0-9a-f]{64})")
SERVICES = {
    "vault": ("nginx", "open-webui", "docling"),
    "studio": ("nginx", "open-webui", "docling", "searxng", "valkey"),
}
HEALTHCHECKED = ("nginx", "open-webui", "docling", "valkey")


def read_token(text: str | None) -> str | None:
    """The one token line of a secret file (comment lines skipped)."""
    if text is None:
        return None
    lines = [line.strip() for line in text.splitlines()]
    tokens = [line for line in lines if line and not line.startswith("#")]
    if len(tokens) == 1 and stacks.TOKEN_RE.fullmatch(tokens[0]):
        return tokens[0]
    return None


def parse_inspect(text: str) -> list[dict[str, Any]]:
    """The project's containers from ``docker inspect``: service, state, image, ports, networks."""
    try:
        data = json.loads(text) if text.strip() else []
    except ValueError:
        return []
    out = []
    for c in data if isinstance(data, list) else []:
        labels = (c.get("Config") or {}).get("Labels") or {}
        state = c.get("State") or {}
        health = (state.get("Health") or {}).get("Status")
        ports = (c.get("HostConfig") or {}).get("PortBindings") or {}
        bound = [
            f"{b.get('HostIp')}:{b.get('HostPort')}"
            for bindings in ports.values()
            for b in bindings or []
        ]
        out.append(
            {
                "service": labels.get("com.docker.compose.service"),
                "status": state.get("Status"),
                "health": health,
                "exit_code": state.get("ExitCode"),
                "error": bool(state.get("Error")),
                "image": c.get("Image"),
                "created": c.get("Created"),
                "published": sorted(bound),
                "networks": sorted((c.get("NetworkSettings") or {}).get("Networks") or {}),
            }
        )
    return out


class VmStacksPhase(Phase):
    id = "07_vm_stacks"
    name = "vm-stacks"
    title = "Vault and Studio stacks"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.instances: dict[str, stacks.Instance] = {}
        self.entries: list[manifest.Entry] = []
        self.whole_text: int | None = None
        self.engine_key: str | None = None
        self.secrets: stacks.Secrets | None = None
        self.stores: dict[str, str] = {}
        self.free: dict[str, int] = {}
        self.record: dict[str, Any] = {
            "secrets": {},
            "stores": {},
            "pulled": [],
            "carried": [],
            "tested": [],
            "files": {},
            "started": [],
            "admin": {},
            "settings": {},
            "verify": {},
            "seconds": {},
        }

    # --- inputs ---------------------------------------------------------------------------

    @property
    def config(self):
        if self.ctx.config is None:
            raise PhaseError("inputs", "phase 07 needs config.json")
        return self.ctx.config

    def path(self, absolute: str):
        return self.ctx.host.path(absolute)

    def vm(
        self,
        instance: stacks.Instance,
        command: str,
        *,
        timeout: float = defaults.VM_COMMAND_TIMEOUT_S,
        input_text: str | None = None,
        ok_codes=(0,),
    ) -> CommandResult | None:
        """One command inside a VM over SSH by key (phase 06's options); None without an answer."""
        argv = kvm.ssh_argv(
            instance.vm,
            command,
            key=str(self.path(vmimage.login_key())),
            known_hosts=str(vmimage.known_hosts(self.ctx.state_dir)),
        )
        try:
            return self.ctx.runner.run(
                argv, timeout=timeout, ok_codes=ok_codes, input_text=input_text
            )
        except CommandError:
            return None

    def vm_ok(self, instance, command: str, step: str, what: str, **kw) -> CommandResult:
        result = self.vm(instance, command, **kw)
        if result is None:
            raise PhaseError(step, f"the {instance.product} VM gave no answer to {what}")
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(
                step,
                f"{what} in the {instance.product} VM exited {result.returncode}: "
                + " / ".join(last),
            )
        return result

    def inputs(self, step: str) -> None:
        cfg = self.config
        if vmimage.read_record(self.ctx.state_dir).get("verified") is not True:
            raise PhaseError(step, "phase 06 has not passed its verify: run phase 06 first")
        key = engine.read_key(files.read(self.ctx.host, engine.key_path()))
        if key is None:
            raise PhaseError(step, "the engine's key file holds no key: run phase 04 first")
        self.ctx.emitter.add_secret(key)
        self.engine_key = key
        entries = manifest.select(manifest.load(), cfg.models)
        roles = {e.role for e in entries}
        missing = [r for r in ("embed", "rerank") if r not in roles]
        if missing:
            raise PhaseError(
                step,
                "retrieval needs the embedding and the reranker entries of the manifest; the "
                f"selection lacks: {', '.join(missing)}",
            )
        self.entries = entries
        try:
            self.whole_text = self.whole_text_number(step)
        except PhaseError as exc:
            if not self.ctx.dry_run:
                raise
            # a dry run before phase 05 has read the windows: reported, no VM is touched anyway
            self.ctx.emitter.emit(self.id, step, "running", msg=f"dry run: {exc}")
            self.whole_text = None
        password = cfg.admin_password.reveal()
        if "\n" in password or "\r" in password:
            raise PhaseError(step, "the admin password holds a line break (openssl -stdin)")
        self.instances = stacks.from_config(cfg)

    def whole_text_number(self, step: str) -> int:
        """D101 (the T06a plan's 4.8): the smallest floor(window * characters / tokens) over the
        selected chat entries, each window as phase 05 read it from the model's file."""
        try:
            data = json.loads((self.ctx.state_dir / defaults.MODEL_FILES_FILE).read_text())
        except (OSError, ValueError):
            data = {}
        records = data.get("files") if isinstance(data, dict) else None
        records = records if isinstance(records, dict) else {}
        windows = {
            e.name: records[e.file]["context_length"]
            for e in self.entries
            if isinstance(records.get(e.file), dict) and "context_length" in records[e.file]
        }
        try:
            return stacks.whole_text_number(
                self.entries, windows, defaults.WHOLE_TEXT_CHARS_PER_TOKEN
            )
        except stacks.StackError as exc:
            raise PhaseError(step, f"the whole-text number (D101): {exc}") from exc

    def facts(self, step: str) -> None:
        """Per VM: Docker's image store and the free bytes of /."""
        for key, inst in self.instances.items():
            info = self.vm_ok(
                inst, "sudo -n docker info --format '{{json .}}'", step, "docker info"
            )
            try:
                store = stacks.image_store(json.loads(info.stdout))
            except ValueError as exc:
                raise PhaseError(step, f"docker info in the {inst.product} VM: {exc}") from exc
            if store != stacks.STORE_CONTAINERD:
                raise PhaseError(
                    step,
                    f"the {inst.product} VM's Docker keeps images in the classic store; the "
                    "comparison with the pins and the Vault's names assume the containerd store "
                    "(a question to the thread)",
                )
            self.stores[key] = store
            df = self.vm_ok(inst, "df -B1 --output=avail /", step, "df")
            numbers = [int(w) for w in df.stdout.split() if w.isdigit()]
            self.free[key] = numbers[-1] if numbers else 0
        self.record["stores"] = dict(self.stores)

    # --- the secrets ------------------------------------------------------------------------

    def secret_path(self, name: str) -> str:
        return f"{defaults.SECRETS_DIR}/{defaults.STACK_SECRET_FILES[name]}"

    def crypt(self, salt: str) -> str:
        """SHA-512 crypt of the password with ``salt`` by ``openssl passwd -6`` (no new package);
        the salt joins the redactor before the command runs (R12 b), the hash right after."""
        self.ctx.emitter.add_secret(salt)
        try:
            result = self.ctx.runner.run(
                ["openssl", "passwd", "-6", "-salt", salt, "-stdin"],
                timeout=30,
                input_text=self.config.admin_password.reveal() + "\n",
            )
        except CommandError as exc:
            raise PhaseError("secrets", f"openssl passwd: {exc}") from exc
        value = result.stdout.strip()
        if not result.ok or not value.startswith(f"$6${salt}$"):
            raise PhaseError("secrets", f"openssl passwd exited {result.returncode}")
        self.ctx.emitter.add_secret(value)
        self.ctx.emitter.add_secret(value.rsplit("$", 1)[-1])
        # The runner logged the output before the hash was known to the redactor.
        self.ctx.log_tail.clear()
        return value

    def users_line(self, make: bool) -> str | None:
        user = self.config.admin_username
        line = (files.read(self.ctx.host, self.secret_path("htpasswd")) or "").strip()
        salt = stacks.users_salt(line)
        if salt and line.split(":", 1)[0] == user:
            self.ctx.emitter.add_secret(salt)
            self.ctx.emitter.add_secret(line.split(":", 1)[1])
            if self.crypt(salt) == line.split(":", 1)[1]:
                self.record["secrets"]["htpasswd"] = "kept"
                return line
        if not make:
            return None
        salt = "".join(secrets.choice(SALT_CHARS) for _ in range(16))
        line = f"{user}:{self.crypt(salt)}"
        files.install(self.ctx.host, self.secret_path("htpasswd"), line + "\n", 0o600)
        self.record["secrets"]["htpasswd"] = "made"
        return line

    def token_file(self, name: str, make: bool) -> str | None:
        path = self.secret_path(name)
        token = read_token(files.read(self.ctx.host, path))
        if token is not None:
            self.record["secrets"][name] = "kept"
        elif make:
            token = secrets.token_urlsafe(32)
            files.install(self.ctx.host, path, token + "\n", 0o600)
            self.record["secrets"][name] = "made"
        if token is not None:
            self.ctx.emitter.add_secret(token)
        return token

    def load_secrets(self, make: bool) -> bool:
        if make:
            directory = self.path(defaults.SECRETS_DIR)
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            directory.chmod(0o700)
        tokens = {n: self.token_file(n, make) for n in ("vault", "studio", "search")}
        line = self.users_line(make)
        if line is None or any(v is None for v in tokens.values()):
            return False
        self.secrets = stacks.Secrets(
            engine_key=self.engine_key,
            sessions={"vault": tokens["vault"], "studio": tokens["studio"]},
            search=tokens["search"],
            users_line=line,
        )
        return True

    # --- images ---------------------------------------------------------------------------

    def image_id(self, inst: stacks.Instance, ref: str) -> str | None:
        r = self.vm(
            inst,
            f"sudo -n docker image inspect --format {shlex.quote(FORMAT_ID)} {shlex.quote(ref)}",
            ok_codes=(0, 1),
        )
        return r.stdout.strip() if r is not None and r.returncode == 0 else None

    def has(self, key: str, pin: stacks.Pin) -> bool:
        """Present by ``<repository>@<digest>`` with the pinned id (in the Vault this needs the
        local tag, R2)."""
        inst = self.instances[key]
        return self.image_id(inst, pin.ref) == pin.image_id(self.stores[key])

    def containers(self, inst: stacks.Instance) -> list[dict[str, Any]]:
        script = (
            f"ids=$({stacks.compose_command('ps', '-a', '-q')}); "
            '[ -z "$ids" ] || sudo -n docker inspect $ids'
        )
        r = self.vm(inst, f"sh -c {shlex.quote(script)}", ok_codes=(0, 1))
        return parse_inspect(r.stdout) if r is not None and r.returncode == 0 else []

    def running_from_pins(self, key: str, found: list[dict[str, Any]] | None = None) -> bool:
        inst = self.instances[key]
        found = self.containers(inst) if found is None else found
        by_service = {c["service"]: c for c in found}
        for service in SERVICES[key]:
            c = by_service.get(service)
            pin = stacks.PINS[service]
            if c is None or c["status"] != "running":
                return False
            if service in HEALTHCHECKED and c["health"] != "healthy":
                return False
            if c["image"] != pin.image_id(self.stores[key]):
                return False
        return True

    def _space(self, step: str) -> None:
        studio_missing = [p for p in self.instances["studio"].pins if not self.has("studio", p)]
        need = stacks.studio_space_needed(studio_missing) if studio_missing else 0
        if self.free.get("studio", 0) < need:
            free = self.free.get("studio")
            raise PhaseError(step, f"the Studio VM has {free} bytes free, the images need {need}")
        vault_missing = [p for p in self.instances["vault"].pins if not self.has("vault", p)]
        need = sum(stacks.vault_space_needed(p, p.compressed) for p in vault_missing)
        if self.free.get("vault", 0) < need:
            free = self.free.get("vault")
            raise PhaseError(step, f"the Vault VM has {free} bytes free, the images need {need}")
        if vault_missing:
            largest = defaults.STACK_SPACE_FACTOR * max(p.compressed for p in vault_missing)
            free = self.ctx.host.disk_usage(str(self.path(defaults.STATE_DIR))).free
            if free < largest:
                raise PhaseError(
                    step, f"the host has {free} bytes free, an archive needs {largest}"
                )

    def _pull(self, step: str) -> None:
        studio = self.instances["studio"]
        for pin in studio.pins:
            if self.has("studio", pin):
                continue
            start = self.ctx.host.monotonic()
            self.vm_ok(
                studio,
                f"sudo -n docker pull {shlex.quote(pin.ref)}",
                step,
                f"the pull of {pin.name}",
                timeout=defaults.STACK_PULL_TIMEOUT_S,
            )
            got = self.image_id(studio, pin.ref)
            if got != pin.image_id(self.stores["studio"]):
                raise PhaseError(step, f"{pin.name}: the pulled image's id is not the pinned one")
            self.record["pulled"].append(pin.name)
            self.record["seconds"][f"pull {pin.name}"] = round(self.ctx.host.monotonic() - start, 1)

    # --- the way into the Vault (the plan's 6.3) ------------------------------------------

    def _sha256(self, inst: stacks.Instance, path: str, step: str) -> str:
        r = self.vm_ok(inst, f"sha256sum {shlex.quote(path)}", step, "sha256sum")
        return r.stdout.split()[0] if r.stdout.split() else ""

    def _scp(self, inst: stacks.Instance, source: str, target: str, step: str) -> None:
        options = stacks.ssh_options(
            inst.vm,
            str(self.path(vmimage.login_key())),
            str(vmimage.known_hosts(self.ctx.state_dir)),
        )
        argv = stacks.scp_argv(options, source, target)
        try:
            result = self.ctx.runner.run(argv, timeout=defaults.STACK_COPY_TIMEOUT_S)
        except CommandError as exc:
            raise PhaseError(step, f"scp: {exc}") from exc
        if not result.ok:
            raise PhaseError(step, f"scp exited {result.returncode}")

    def _clean_archives(self, step: str) -> None:
        """Leftovers of a cut run: every archive in the three places, removed before a copy."""
        pattern = f"{defaults.VM_IMAGE_TMP}/*.tar"
        for key in ("studio", "vault"):
            inst = self.instances[key]
            self.vm_ok(
                inst,
                f"sh -c {shlex.quote(f'install -d -m 0700 {defaults.VM_IMAGE_TMP}')}",
                step,
                "the archive directory",
            )
            self.vm_ok(inst, f"sudo -n sh -c {shlex.quote('rm -f ' + pattern)}", step, "rm")
        host_dir = self.path(defaults.STACK_IMAGE_DIR)
        host_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        host_dir.chmod(0o700)
        for leftover in host_dir.glob("*.tar"):
            leftover.unlink()

    def _test_whole(self, pin: stacks.Pin, step: str) -> bool:
        """R3, R14: a container created from the image, nothing started, then removed; a leftover
        container of that name goes first."""
        vault = self.instances["vault"]
        name = stacks.check_container(pin)
        leftover = self.vm(vault, f"sudo -n docker rm -f {shlex.quote(name)}", ok_codes=(0, 1))
        if leftover is None or (
            leftover.returncode == 1 and NO_SUCH_CONTAINER not in leftover.stderr + leftover.stdout
        ):
            raise PhaseError(step, f"the removal of a leftover {name} failed")
        image = pin.image_id(self.stores["vault"])
        created = self.vm(
            vault,
            "sudo -n docker create --pull never --network none --name "
            f"{shlex.quote(name)} {shlex.quote(image)}",
            ok_codes=(0, 1, 125),
            timeout=defaults.STACK_LOAD_TIMEOUT_S,
        )
        whole = created is not None and created.returncode == 0
        self.vm(vault, f"sudo -n docker rm -f {shlex.quote(name)}", ok_codes=(0, 1))
        self.record["tested"].append({"image": pin.name, "whole": whole})
        return whole

    def _remove_image(self, pin: stacks.Pin, step: str) -> None:
        vault = self.instances["vault"]
        image = pin.image_id(self.stores["vault"])
        r = self.vm(vault, f"sudo -n docker image rm -f {shlex.quote(image)}", ok_codes=(0, 1))
        if r is None or (r.returncode != 0 and "No such image" not in r.stderr + r.stdout):
            last = (r.stderr.strip() if r else "no answer").splitlines()[-1:]
            raise PhaseError(step, f"{pin.name}: docker image rm was refused: {' '.join(last)}")

    def _load(self, pin: stacks.Pin, archive: str, step: str) -> bool:
        vault = self.instances["vault"]
        r = self.vm(
            vault,
            f"sudo -n docker load -i {shlex.quote(archive)}",
            ok_codes=(0, 1),
            timeout=defaults.STACK_LOAD_TIMEOUT_S,
        )
        if r is None or r.returncode != 0:
            return False
        output = r.stdout + "\n" + r.stderr
        if ERROR_LINE.search(output):
            return False
        loaded = LOADED_ID.findall(output)
        return not loaded or pin.image_id(self.stores["vault"]) in loaded

    def _carry_one(self, pin: stacks.Pin, step: str) -> None:
        studio, vault = self.instances["studio"], self.instances["vault"]
        start = self.ctx.host.monotonic()
        name = stacks.archive_name(pin)
        vm_archive = f"{defaults.VM_IMAGE_TMP}/{name}"
        host_archive = f"{defaults.STACK_IMAGE_DIR}/{name}"
        self.vm_ok(
            studio,
            f"sudo -n docker save -o {shlex.quote(vm_archive)} {shlex.quote(pin.ref)}",
            step,
            f"docker save of {pin.name}",
            timeout=defaults.STACK_LOAD_TIMEOUT_S,
        )
        user = defaults.VM_USER
        self.vm_ok(studio, f"sudo -n chown {user}:{user} {shlex.quote(vm_archive)}", step, "chown")
        digest = self._sha256(studio, vm_archive, step)
        local = self.path(host_archive)
        self._scp(studio, stacks.remote(studio.vm, vm_archive), str(local), step)
        local.chmod(0o600)
        if download.sha256_file(local) != digest:
            local.unlink()
            raise PhaseError(step, f"{pin.name}: the archive on the host differs from the Studio's")
        self.vm_ok(studio, f"rm -f {shlex.quote(vm_archive)}", step, "rm")
        self._scp(vault, str(local), stacks.remote(vault.vm, vm_archive), step)
        self.vm_ok(vault, f"chmod 0600 {shlex.quote(vm_archive)}", step, "chmod")
        if self._sha256(vault, vm_archive, step) != digest:
            self.vm(vault, f"rm -f {shlex.quote(vm_archive)}")
            local.unlink()
            raise PhaseError(step, f"{pin.name}: the archive in the Vault differs from the host's")
        local.unlink()
        for attempt in (1, 2):
            if self._load(pin, vm_archive, step) and self._test_whole(pin, step):
                break
            self._remove_image(pin, step)
            if attempt == 2:
                self.vm(vault, f"rm -f {shlex.quote(vm_archive)}")
                raise PhaseError(step, f"{pin.name}: the image did not load whole twice")
        self.vm_ok(vault, f"rm -f {shlex.quote(vm_archive)}", step, "rm")
        self.record["carried"].append(pin.name)
        self.record["seconds"][f"carry {pin.name}"] = round(self.ctx.host.monotonic() - start, 1)

    def _carry(self, step: str) -> None:
        vault = self.instances["vault"]
        found = {c["service"]: c for c in self.containers(vault)}
        todo = []
        for pin in vault.pins:
            c = found.get(pin.name)
            runs = c is not None and c["status"] == "running"
            if runs and c["image"] == pin.image_id(self.stores["vault"]) and self.has("vault", pin):
                continue  # a running container proves the image whole
            todo.append(pin)
        if not todo:
            return
        self._clean_archives(step)
        for pin in todo:
            image = pin.image_id(self.stores["vault"])
            present = self.image_id(vault, image) == image
            if present and not self._test_whole(pin, step):
                self._remove_image(pin, step)
                present = False
            if not present:
                self._carry_one(pin, step)
            self.vm_ok(
                vault,
                f"sudo -n docker tag {shlex.quote(image)} {shlex.quote(pin.local_tag)}",
                step,
                f"the tag of {pin.name}",
            )
            if not self.has("vault", pin):
                raise PhaseError(step, f"{pin.name}: the Vault does not resolve {pin.ref}")

    # --- files and the start -----------------------------------------------------------------

    def bundles(self, key: str) -> list[dict[str, Any]]:
        model = stacks.default_model(self.entries)
        files_ = stacks.stack_files(self.instances[key], self.secrets, model, self.whole_text)
        return [f.bundle() for f in files_]

    def helper(self, key: str, mode: str, step: str) -> dict[str, str]:
        dirs = [
            {"path": "/opt/symbiont", "mode": 0o700, "uid": 0, "gid": 0},
            {"path": defaults.STACK_DIR, "mode": 0o700, "uid": 0, "gid": 0},
        ]
        data = {"mode": mode, "dirs": dirs, "files": self.bundles(key)}
        r = self.vm(
            self.instances[key],
            stacks.vm_helper_command(),
            input_text=stacks.script_input(stack_vm, data),
            ok_codes=(0, 1),
        )
        if r is None:
            raise PhaseError(step, f"the {self.instances[key].product} VM gave no answer")
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError) as exc:
            raise PhaseError(step, "the file helper answered no JSON") from exc

    def _files(self, step: str) -> None:
        for key in self.instances:
            result = self.helper(key, "write", step)
            errors = {p: s for p, s in result.items() if s.startswith("error")}
            if errors:
                raise PhaseError(step, f"files in the {key} VM: {errors}")
            self.record["files"][key] = sorted(p for p, s in result.items() if s == "written")

    def _up(self, step: str) -> None:
        for key, inst in self.instances.items():
            changed = bool(self.record["files"].get(key))
            found = self.containers(inst)
            if not changed and self.running_from_pins(key, found):
                continue
            if found and changed:
                self.vm_ok(
                    inst,
                    stacks.compose_command("down"),
                    step,
                    "docker compose down",
                    timeout=defaults.STACK_START_TIMEOUT_S,
                )
            start = self.ctx.host.monotonic()
            self.vm_ok(
                inst,
                stacks.compose_command(
                    "up",
                    "-d",
                    "--pull",
                    "never",
                    "--wait",
                    "--wait-timeout",
                    str(defaults.STACK_START_TIMEOUT_S),
                ),
                step,
                "docker compose up",
                timeout=defaults.STACK_START_TIMEOUT_S + 120,
            )
            self.record["started"].append(key)
            self.record["seconds"][f"up {key}"] = round(self.ctx.host.monotonic() - start, 1)

    # --- the first admin and the settings ---------------------------------------------------

    def webui(self, key: str, action: str, step: str, **extra) -> dict[str, Any]:
        inst = self.instances[key]
        data = {
            "action": action,
            "webui": f"http://127.0.0.1:{stacks.WEBUI_PORT}",
            "email_header": defaults.TRUSTED_EMAIL_HEADER,
            "name_header": defaults.TRUSTED_NAME_HEADER,
            "username": self.config.admin_username,
            "email": inst.address_of(self.config.admin_username),
            **extra,
        }
        r = self.vm(
            inst,
            stacks.webui_command(),
            input_text=stacks.script_input(stack_webui, data),
            ok_codes=(0, 1),
            timeout=defaults.STACK_API_TIMEOUT_S,
        )
        if r is None:
            raise PhaseError(
                step, f"Open WebUI's container in the {inst.product} VM gave no answer"
            )
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError) as exc:
            raise PhaseError(step, "the script in Open WebUI's container answered no JSON") from exc

    def _admin(self, step: str) -> None:
        for key, inst in self.instances.items():
            answer = self.webui(key, "admin", step).get("signin") or {}
            self.record["admin"][key] = {
                k: answer.get(k) for k in ("status", "role", "admin", "address")
            }
            if not (answer.get("admin") and answer.get("address")):
                raise PhaseError(
                    step,
                    f"Open WebUI in the {inst.product} VM did not make the admin with the "
                    f"address {inst.address_of(self.config.admin_username)}: status "
                    f"{answer.get('status')}, role {answer.get('role')}, {answer.get('detail')} "
                    "(C4)",
                )

    def settings_data(self, key: str) -> dict[str, Any]:
        return stacks.settings_payload(
            self.instances[key],
            username=self.config.admin_username,
            engine_key=self.engine_key,
            entries=self.entries,
            avatar_png_b64=self.config.avatar_png_b64,
            whole_text=self.whole_text,
        )

    def _settings(self, step: str) -> None:
        for key, inst in self.instances.items():
            answer = self.webui(key, "settings", step, **self.settings_data(key))
            verdicts = answer.get("settings") or {}
            false = sorted(
                f"{group}: {name}"
                for group, values in verdicts.items()
                for name, ok in values.items()
                if not ok
            )
            self.record["settings"][key] = {
                "template": answer.get("template"),
                "written": answer.get("written"),
                "errors": answer.get("errors"),
                "not_as_wanted": false,
                "verdicts": verdicts,
            }
            if not answer.get("ok"):
                raise PhaseError(
                    step,
                    f"the {inst.product}'s settings: {answer.get('template')}; not as wanted: "
                    + (", ".join(false) or "none")
                    + f"; errors {answer.get('errors')}",
                )
            if key == "vault":
                self.record["settings"][key]["g31"] = g31(verdicts)

    # --- the phase ------------------------------------------------------------------------

    def record_path(self):
        return self.ctx.state_dir / defaults.STACK_FILE

    def read_record(self) -> dict[str, Any]:
        try:
            data = json.loads(self.record_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def write_record(self, verified: bool) -> None:
        data = {"schema_version": 1, "verified": verified, **self.record}
        atomic_write_text(self.record_path(), json.dumps(data, indent=2, sort_keys=True) + "\n")

    def check(self) -> bool:
        if self.ctx.dry_run:
            return False  # a dry run touches no VM, not even to read
        try:
            self.inputs("check")
            self.facts("check")
        except PhaseError:
            return False
        if self.read_record().get("verified") is not True:
            return False
        if not self.load_secrets(make=False):
            return False
        for key in self.instances:
            try:
                states = self.helper(key, "compare", "check")
            except PhaseError:
                return False
            if any(s != "same" for s in states.values()):
                return False
            if not all(self.has(key, p) for p in self.instances[key].pins):
                return False
            if not self.running_from_pins(key):
                return False
            try:
                answer = self.webui(key, "read", "check", **self.settings_data(key))
            except PhaseError:
                return False
            signin = answer.get("signin") or {}
            if not (signin.get("admin") and signin.get("address") and answer.get("ok")):
                return False
        return True

    def run(self) -> None:
        with self.step("inputs", pct=2, msg="the config, phase 06's VMs, the engine's key"):
            self.inputs("inputs")
            if self.ctx.dry_run:
                self.ctx.emitter.emit(self.id, "inputs", "done", msg="dry run: no VM touched")
                return
            self.facts("inputs")
        self.write_record(verified=False)
        with self.step("secrets", pct=8, msg="the session secrets and nginx's users line"):
            if not self.load_secrets(make=True):
                raise PhaseError("secrets", "a secret file could not be made")
        with self.step("space", pct=12, msg="the images against the free space"):
            self._space("space")
        with self.step("pull", pct=15, msg="the pinned images in the Studio, by digest"):
            self._pull("pull")
        with self.step("carry", pct=40, msg="the Vault's images over the isolated bridge"):
            self._carry("carry")
        with self.step("files", pct=65, msg="each stack's files"):
            self._files("files")
        with self.step("up", pct=70, msg="docker compose up, never restart (G1)"):
            self._up("up")
        with self.step("admin", pct=85, msg="the first admin through the trusted header"):
            self._admin("admin")
        with self.step("settings", pct=90, msg="the settings through Open WebUI's API (G22)"):
            self._settings("settings")

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        host, user = self.ctx.host, self.config.admin_username
        password = self.config.admin_password.reveal()
        for key, inst in self.instances.items():
            v: dict[str, Any] = {}
            v["no_credentials"] = stacks.http(host.urlopen, "GET", stacks.published_url(inst))[0]
            wrong = secrets.token_urlsafe(18)
            v["wrong_credentials"] = stacks.http(
                host.urlopen, "GET", stacks.published_url(inst), basic=(user, wrong)
            )[0]
            status, _h, body = stacks.http(
                host.urlopen,
                "POST",
                stacks.published_url(inst, "/api/v1/auths/signin"),
                body={"email": "", "password": ""},
                basic=(user, password),
            )
            answer = _json(body)
            v["signin"] = status
            v["admin"] = answer.get("role") == "admin"
            v["address"] = answer.get("email") == inst.address_of(user)
            _s, _h, cfg_body = stacks.http(
                host.urlopen,
                "GET",
                stacks.published_url(inst, "/api/config"),
                basic=(user, password),
            )
            v["signup_off"] = (_json(cfg_body).get("features") or {}).get("enable_signup") is False
            tether, _h, _b = stacks.http(
                host.urlopen,
                "GET",
                stacks.published_url(inst, stacks.TETHER_ROUTE),
                basic=(user, password),
            )
            if key == "vault":
                v["tether_refused"] = tether == 403  # D89: the Vault's verdict for G31
            else:
                v["tether_code"] = tether  # reported: the Studio passes the route
            v["webui_port_unanswered"] = not host.connect(inst.vm.address, stacks.WEBUI_PORT, 5.0)
            found = self.containers(inst)
            v["running_from_pins"] = self.running_from_pins(key, found)
            published = {c["service"]: c["published"] for c in found if c["published"]}
            v["only_nginx_publishes"] = published == {"nginx": [f"{inst.vm.address}:{inst.port}"]}
            webui_nets = [c["networks"] for c in found if c["service"] == "open-webui"]
            net = f"{defaults.STACK_PROJECT}_webui"
            members = sorted(c["service"] for c in found if net in c["networks"])
            v["webui_network_alone"] = webui_nets == [[net]] and members == ["nginx", "open-webui"]
            self.record["verify"][key] = v
            ok = (
                v["no_credentials"] == 401
                and v["wrong_credentials"] == 401
                and v["signin"] == 200
                and all(v[k] for k in v if isinstance(v[k], bool))
            )
            if not ok:
                bad = {
                    k: x for k, x in v.items() if x not in (True, 200, 401) and k != "tether_code"
                }
                raise PhaseError("verify", f"the {inst.product} stack: {bad}")
        self.write_record(verified=True)

    def final_data(self) -> dict[str, Any]:
        return {
            "stores": self.record["stores"],
            "secrets": self.record["secrets"],  # made or kept; never a value
            "pulled": self.record["pulled"],
            "carried": self.record["carried"],
            "tested": self.record["tested"],
            "files": self.record["files"],
            "started": self.record["started"],
            "admin": self.record["admin"],
            "settings": self.record["settings"],
            "verify": self.record["verify"],
            "seconds": self.record["seconds"],
            "whole_text": self.whole_text,
            "deep_research": "requested, not shipped by T06"
            if self.ctx.config is not None and self.ctx.config.features.deep_research
            else "off",
        }


# G31 for the Vault: each item and the verdicts of the settings script that show it; direct
# connections have no setting at the pin and are shown by the Tether route's refusal (D89).
G31 = {
    "API keys off": ("admin: ENABLE_API_KEYS", "permissions: features.api_keys"),
    "web search off": ("retrieval: web.ENABLE_WEB_SEARCH", "permissions: features.web_search"),
    "memories off": ("admin: ENABLE_MEMORIES", "permissions: features.memories"),
    "community sharing off": ("admin: ENABLE_COMMUNITY_SHARING",),
    "channels off": ("admin: ENABLE_CHANNELS",),
    "webhooks off": ("admin: ENABLE_USER_WEBHOOKS",),
    "no version check": ("readings: version check off",),
}


def g31(verdicts: dict[str, dict[str, bool]]) -> dict[str, bool | str]:
    def ok(name: str) -> bool:
        group, item = name.split(": ", 1)
        return bool((verdicts.get(group) or {}).get(item))

    out: dict[str, bool | str] = {k: all(ok(n) for n in names) for k, names in G31.items()}
    out["direct connections"] = "no such setting at the pin; Tether's route refused by nginx"
    return out


def _json(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


PHASE = VmStacksPhase
