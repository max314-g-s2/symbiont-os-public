"""Phase 05_models: the models of the selection, the preset, the two servers (Plan 4.1; T04).

In this order:

1. ``select``: the manifest's entries of the selection (D71) and the place of each on the box's
   backend (D50), from ``engine.json`` of phase 04; the physical cores (one thread per core for
   the models on the CPU, D50).
2. ``space``: the free bytes of the models' filesystem against the missing bytes; too little
   stops before a byte is fetched.
3. ``download-<name>`` per incomplete entry: resumable, by size and sha256 (``download.py``); a
   difference at the end removes the file and stops naming the entry. The phase downloads as root
   in the host's namespace; the engine never reaches the network (D68).
4. ``preset``: the preset INI (D69): ``[*]`` with the context and the cache, one section per
   selected chat entry.
5. ``servers``: the router restarted when the preset changed; the embedding and reranker
   servers with their sockets enabled and started when their entries are selected.

A file counts as complete without being hashed at every run when it has the manifest's size and
``model-files.json`` holds a record for it with the manifest's sha256 and the file's present size,
inode and mtime; the record is written only after the hash matched and the file was moved into
place. The same file records the selection and the preset a verify last passed with; ``check()``
needs it, so a phase whose verify failed runs again.

Verify: each chat entry answers T02's prompt 1 through the router's proxied port with the key,
in turn and ending with ``fast`` (the router holds one model at a time; G4: the default model
stays loaded); the embedding server returns one finite vector; the reranker gives the relevant
document the highest score; the servers refuse a request without the key; the namespace check
(D68) with the instance of ``fast`` up.

Gotchas: G4, G5 (a swap is a long operation: the known-answer limit covers it), G28.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from symbiont_install import defaults, download, engine, files, hw, manifest
from symbiont_install.phases.base import Phase, PhaseError
from symbiont_install.state import atomic_write_text

PRESET_MODE = 0o644


def chat_order(entries: list[manifest.Entry]) -> list[manifest.Entry]:
    """The chat entries in manifest order, the ``fast`` tier last (it stays loaded, G4)."""
    chat = [e for e in entries if e.role == "chat"]
    return [e for e in chat if e.use != "fast"] + [e for e in chat if e.use == "fast"]


class ModelsPhase(Phase):
    id = "05_models"
    name = "models"
    title = "Models"

    def __init__(self, ctx) -> None:
        super().__init__(ctx)
        self.backend: str | None = None
        self.selected: list[manifest.Entry] = []
        self.threads: int | None = None
        self.threads_counted: str | None = None
        self.key: str | None = None
        self.entries_data: dict[str, dict[str, Any]] = {}
        self.fetched_bytes = 0
        self.free_bytes: int | None = None
        self.missing_bytes = 0
        self.preset_changed = False
        self.answers: list[dict[str, Any]] = []
        self.embedding: dict[str, Any] | None = None
        self.rerank: dict[str, Any] | None = None
        self.router_models: Any = None
        self.namespace: dict[str, Any] | None = None

    # --- inputs ---------------------------------------------------------------------------

    def inputs(self, step: str) -> None:
        if self.ctx.config is None:
            raise PhaseError(step, "phase 05 needs config.json")
        state = engine.read_state(self.ctx.state_dir)
        if not state or "backend" not in state:
            raise PhaseError(step, f"no {defaults.ENGINE_FILE}: phase 04 has not run")
        self.backend = state["backend"]
        try:
            self.selected = manifest.select(manifest.load(), self.ctx.config.models)
        except manifest.ManifestError as exc:
            raise PhaseError(step, str(exc)) from exc
        try:
            cpu = hw.detect_cpu(self.ctx.host)
        except hw.ParseError as exc:
            raise PhaseError(step, str(exc)) from exc
        self.threads, self.threads_counted = cpu["physical_cores"], cpu["physical_cores_counted"]
        key = engine.read_key(files.read(self.ctx.host, engine.key_path()))
        if key is None:
            raise PhaseError(step, "the engine's key file holds no key: run phase 04")
        self.key = key
        self.ctx.emitter.add_secret(key)

    def target(self, entry: manifest.Entry) -> Path:
        return self.ctx.host.path(engine.model_path(entry))

    def _state(self) -> dict[str, Any]:
        try:
            data = json.loads((self.ctx.state_dir / defaults.MODEL_FILES_FILE).read_text())
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, data: dict[str, Any]) -> None:
        data["schema_version"] = 1
        atomic_write_text(
            self.ctx.state_dir / defaults.MODEL_FILES_FILE,
            json.dumps(data, indent=2, sort_keys=True) + "\n",
        )

    def records(self) -> dict[str, Any]:
        files_ = self._state().get("files", {})
        return files_ if isinstance(files_, dict) else {}

    def write_record(self, entry: manifest.Entry) -> None:
        data = self._state()
        st = self.target(entry).stat()
        data.setdefault("files", {})[entry.file] = {
            "sha256": entry.sha256,
            "size": st.st_size,
            "inode": st.st_ino,
            "mtime_ns": st.st_mtime_ns,
        }
        self._save(data)

    def verified_marker(self) -> dict[str, Any]:
        """What a passed verify is recorded against: the selection and the preset's text."""
        text = self.preset_text()
        return {
            "selected": [e.name for e in self.selected],
            "preset_sha256": hashlib.sha256(text.encode()).hexdigest(),
        }

    def set_verified(self, marker: dict[str, Any] | None) -> None:
        data = self._state()
        data["verified"] = marker
        self._save(data)

    def complete(self, entry: manifest.Entry, records: dict[str, Any]) -> bool:
        try:
            st = self.target(entry).stat()
        except FileNotFoundError:
            return False
        record = records.get(entry.file) or {}
        return (
            st.st_size == entry.size
            and record.get("sha256") == entry.sha256
            and record.get("size") == st.st_size
            and record.get("inode") == st.st_ino
            and record.get("mtime_ns") == st.st_mtime_ns
        )

    def preset_text(self) -> str:
        return engine.preset_for(
            self.selected, self.backend, self.threads, defaults.ENGINE_CPU_FLASH_ATTN
        )

    def server_roles(self) -> dict[str, bool]:
        """embed and rerank: selected or not (a role without a manifest entry is left out)."""
        chosen = {e.role for e in self.selected}
        present = {e.role for e in manifest.load()}
        return {r: r in chosen for r in ("embed", "rerank") if r in present}

    def unit_state(self, verb: str, unit: str) -> str:
        result = self.ctx.runner.run(["systemctl", verb, unit], timeout=30, ok_codes=(0, 1, 3, 4))
        return result.stdout.strip()

    def _run(self, argv, step, *, ok_codes=(0,), timeout=120.0):
        result = self.ctx.runner.run(argv, timeout=timeout, ok_codes=ok_codes)
        if not result.ok:
            last = (result.stderr.strip() or result.stdout.strip()).splitlines()[-3:]
            raise PhaseError(step, f"{argv[0]} exited {result.returncode}: {' / '.join(last)}")
        return result

    def place(self, entry: manifest.Entry) -> str:
        return manifest.place(entry, self.backend)

    def describe(self) -> None:
        records = self.records()
        for entry in self.selected:
            self.entries_data.setdefault(
                entry.name,
                {
                    "file": entry.file,
                    "size": entry.size,
                    "role": entry.role,
                    "place": self.place(entry),
                    "complete_by": "record" if self.complete(entry, records) else None,
                    "fetched_bytes": 0,
                },
            )

    # --- the phase ------------------------------------------------------------------------

    def check(self) -> bool:
        try:
            self.inputs("check")
        except PhaseError:
            return False
        records = self.records()
        if not all(self.complete(e, records) for e in self.selected):
            return False
        if not files.same(self.ctx.host, engine.preset_path(), self.preset_text(), PRESET_MODE):
            return False
        # A phase whose verify failed is run again, however complete its files are.
        if self._state().get("verified") != self.verified_marker():
            return False
        if self.unit_state("is-active", engine.ROLES["chat"].unit) != "active":
            return False
        for role, wanted in self.server_roles().items():
            r = engine.ROLES[role]
            for unit in (r.unit, r.socket):
                enabled = self.unit_state("is-enabled", unit) == "enabled"
                active = self.unit_state("is-active", unit) == "active"
                if wanted != enabled or wanted != active:
                    return False
        self.describe()
        return True

    def run(self) -> None:
        with self.step("select", pct=5, msg="the models of the selection (D71) and their places"):
            self.inputs("select")
            self.describe()
            if not self.ctx.dry_run:
                self.set_verified(None)
        records = self.records()
        missing = [e for e in self.selected if not self.complete(e, records)]
        with self.step("space", pct=10, msg="the free space against the missing bytes"):
            self._space(missing)
        if self.ctx.dry_run:
            self.ctx.emitter.emit(
                self.id,
                "space",
                "done",
                msg=f"dry run: {len(missing)} files, {self.missing_bytes} bytes would be fetched",
            )
            return
        done_before = 0
        for entry in missing:
            with self.step(f"download-{entry.name}", pct=self._pct(done_before), msg=entry.file):
                self._download(entry, done_before)
            done_before += entry.size
        with self.step("preset", pct=80, msg="the preset (D69)"):
            self.preset_changed = files.install(
                self.ctx.host, engine.preset_path(), self.preset_text(), PRESET_MODE
            )
        with self.step("servers", pct=85, msg="the router with the preset; the two servers"):
            self._servers()

    def _pct(self, done: int) -> int:
        total = max(self.missing_bytes, 1)
        return max(10, min(78, 10 + round(68 * done / total)))

    def _space(self, missing: list[manifest.Entry]) -> None:
        host = self.ctx.host
        need = 0
        for entry in missing:
            target = self.target(entry)
            if target.is_file() and target.stat().st_size == entry.size:
                continue  # hashed, not fetched
            partial = download.partial_path(target)
            have = partial.stat().st_size if partial.is_file() else 0
            need += max(entry.size - have, 0)
        models_dir = host.path(defaults.MODELS_DIR)
        models_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        self.free_bytes = host.disk_usage(str(models_dir)).free
        self.missing_bytes = need
        if need > self.free_bytes:
            raise PhaseError(
                "space",
                f"{need} bytes are missing and {self.free_bytes} are free on the models' "
                "filesystem; nothing was fetched",
            )

    def _download(self, entry: manifest.Entry, done_before: int) -> None:
        host = self.ctx.host
        step = f"download-{entry.name}"
        target = self.target(entry)
        info = self.entries_data[entry.name]
        if target.is_file() and target.stat().st_size == entry.size:
            if download.sha256_file(target) == entry.sha256:
                self.write_record(entry)
                info["complete_by"] = "hash"
                return
            target.unlink()

        def progress(done: int, total: int, extra: dict[str, Any]) -> None:
            data = {"entry": entry.name, "file": entry.file, "bytes": done, "total": total, **extra}
            self.ctx.emitter.emit(
                self.id,
                step,
                "running",
                pct=self._pct(done_before + done),
                msg=f"{done} of {total} bytes",
                data=data,
            )

        try:
            result = download.fetch(
                entry.url,
                target,
                entry.size,
                entry.sha256,
                urlopen=host.urlopen,
                sleep=host.sleep,
                monotonic=host.monotonic,
                read_timeout=defaults.DOWNLOAD_READ_TIMEOUT_S,
                retries=defaults.DOWNLOAD_RETRIES,
                retry_wait=defaults.DOWNLOAD_RETRY_WAIT_S,
                progress=progress,
            )
        except download.DownloadError as exc:
            raise PhaseError(step, f"{entry.name}: {exc}") from exc
        os.chmod(target, 0o644)
        self.write_record(entry)
        self.fetched_bytes += result.fetched_bytes
        info.update(
            complete_by="download",
            fetched_bytes=result.fetched_bytes,
            resumed_from=result.resumed_from,
            restarted=result.restarted,
        )

    def _servers(self) -> None:
        chat = engine.ROLES["chat"]
        if self.preset_changed or self.unit_state("is-active", chat.unit) != "active":
            self._run(
                ["systemctl", "restart", chat.unit],
                "servers",
                timeout=defaults.ENGINE_START_TIMEOUT_S + 120,
            )
        for role, wanted in self.server_roles().items():
            r = engine.ROLES[role]
            if wanted:
                self._run(
                    ["systemctl", "enable", "--now", r.unit, r.socket],
                    "servers",
                    timeout=defaults.ENGINE_START_TIMEOUT_S + 120,
                )
            else:
                self._run(
                    ["systemctl", "disable", "--now", r.socket, r.unit],
                    "servers",
                    ok_codes=(0, 1, 5),
                )

    # --- verify ---------------------------------------------------------------------------

    def verify(self) -> None:
        if self.ctx.dry_run:
            return
        for entry in chat_order(self.selected):
            self._known_answer(entry)
        roles = self.server_roles()
        if roles.get("embed"):
            self._embedding()
        if roles.get("rerank"):
            self._rerank()
        host = self.ctx.host
        status, body = engine.request(
            host.urlopen, "GET", engine.url("chat", "/models"), key=self.key
        )
        self.router_models = {"status": status, "models": self._models(body)}
        active = ["chat"] + [r for r, wanted in roles.items() if wanted]
        self.namespace = engine.probe(host, self.ctx.runner, active, self.ctx.config.lan_subnet)
        if not self.namespace["ok"]:
            raise PhaseError(
                "verify",
                "an engine port answers from the host's namespace other than through the proxy, "
                f"or a namespace is shared: {self.namespace['accepted']}",
            )
        self.set_verified(self.verified_marker())

    @staticmethod
    def _models(body: bytes) -> list[dict[str, Any]]:
        try:
            items = json.loads(body.decode()).get("data", [])
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            return []
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            status = item.get("status")
            row = {
                "id": item.get("id"),
                "status": status.get("value") if isinstance(status, dict) else status,
            }
            if "memory" in item:  # absent at the pin without --models-memory-margin (R8)
                row["memory"] = item["memory"]
            out.append(row)
        return out

    def _known_answer(self, entry: manifest.Entry) -> None:
        host, runner = self.ctx.host, self.ctx.runner
        start = host.monotonic()
        status, body = engine.request(
            host.urlopen,
            "POST",
            engine.url("chat", "/v1/chat/completions"),
            engine.chat_body(entry.name),
            key=self.key,
            timeout=defaults.KNOWN_ANSWER_TIMEOUT_S,
        )
        elapsed = host.monotonic() - start
        content = engine.chat_content(body) if status == 200 else None
        ok, why = engine.judge(content) if status == 200 else (False, f"status {status}")
        answer: dict[str, Any] = {
            "entry": entry.name,
            "place": self.place(entry),
            "status": status,
            "content": (content or "")[: engine.ANSWER_MAX_CHARS],
            "pass": ok,
            "why": why,
            "elapsed_s": round(elapsed, 3),
            "limit_s": defaults.KNOWN_ANSWER_TIMEOUT_S,
        }
        pid = engine.instance_pid(host, runner, entry.name)
        if pid is not None:
            answer["instance"] = {
                **engine.process_memory(host, pid),
                "drm": engine.drm_keys(host, pid),
            }
        self.answers.append(answer)
        self.ctx.emitter.emit(
            self.id,
            "known-answer",
            "done" if ok else "failed",
            msg=f"{entry.name} ({answer['place']}): {why}",
            data=answer,
        )
        if not ok:
            # C10: a GPU model whose reply is wrong is a finding; it is not asked again.
            raise PhaseError(
                "known-answer", f"{entry.name} did not answer: {why}; reply {answer['content']!r}"
            )

    def _key_codes(self, role: str, step: str) -> dict[str, Any]:
        codes = engine.key_codes(self.ctx.host.urlopen, role, self.key)
        if codes != engine.KEY_CODES_OK:
            raise PhaseError(step, f"{role}: /v1/models answered {codes}, expected 401, 401, 200")
        return codes

    def _embedding(self) -> None:
        codes = self._key_codes("embed", "embedding")
        status, body = engine.request(
            self.ctx.host.urlopen,
            "POST",
            engine.url("embed", "/v1/embeddings"),
            {"input": engine.EMBED_INPUT},
            key=self.key,
        )
        ok, why, dims = engine.judge_embedding(status, body)
        self.embedding = {
            "status": status,
            "pass": ok,
            "why": why,
            "dims": dims,
            "key_codes": codes,
        }
        self.ctx.emitter.emit(
            self.id, "embedding", "done" if ok else "failed", msg=why, data=self.embedding
        )
        if not ok:
            raise PhaseError("embedding", f"the embedding server: {why}")

    def _rerank(self) -> None:
        codes = self._key_codes("rerank", "rerank")
        status, body = engine.request(
            self.ctx.host.urlopen,
            "POST",
            engine.url("rerank", "/v1/rerank"),
            engine.rerank_body(),
            key=self.key,
        )
        ok, why, scores = engine.judge_rerank(status, body)
        self.rerank = {
            "status": status,
            "pass": ok,
            "why": why,
            "scores": scores,
            "key_codes": codes,
        }
        self.ctx.emitter.emit(
            self.id, "rerank", "done" if ok else "failed", msg=why, data=self.rerank
        )
        if not ok:
            raise PhaseError("rerank", f"the reranker: {why}")

    def final_data(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "selected": [e.name for e in self.selected],
            "entries": self.entries_data,
            "fetched_bytes": self.fetched_bytes,
            "missing_bytes": self.missing_bytes,
            "free_bytes": self.free_bytes,
            "threads": self.threads,
            "threads_counted": self.threads_counted,
            "cpu_flash_attn": defaults.ENGINE_CPU_FLASH_ATTN,
            "preset_changed": self.preset_changed,
            "known_answers": self.answers,
            "embedding": self.embedding,
            "rerank": self.rerank,
            "router_models": self.router_models,
            "namespace": self.namespace,
        }


PHASE = ModelsPhase
