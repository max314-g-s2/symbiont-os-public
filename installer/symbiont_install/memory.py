"""What the box's memory holds: the sum of the T06a plan's section 4.4 (D104, D105).

For a chat entry m and a slot count n (D111, R27 of the revision after stage 1)::

    holds(m, n)  if  B_m + n * (R_m + C_m)  <=  T - V - S - H
    V = sum over the instances k of (vm_ram_gb * 2^30 + Q_k)
    S = sum over the selected small entries s of (B_s + n_s * R_s)

T is the box's memory as the preflight reads it (``free -b`` total); B, R and C are an entry's
manifest fields ``min_ram``, ``window_ram`` and ``checkpoint_ram``; Q_k and H are the measured
terms of D105 (``VM_QEMU_RAM_BYTES`` per instance, ``HOST_RAM_BYTES``). No term is the
MemAvailable of the moment, so the same box, config and selection always give the same slot
counts (D105, condition 3; acceptance 12 of the row T06a).

C is what one slot holds when its list of context checkpoints is full: the pinned server's own
count per slot (``engine.CTX_CHECKPOINTS``) times one checkpoint of that model (part 0 of stage 2).
S has no checkpoint term: the pinned server makes checkpoints for completion tasks only
(tools/server/server-context.cpp lines 4415 to 4418 at b12359). For an entry on the CPU, B holds
the file memory the instance held when the box showed its rate; nothing adds the file again.

The slot count of an entry is the count the plan names for it (K for the chat models, the counts
of Max's choice for the two small servers, D102 point 2), bounded by what the sum holds; where it
holds no whole window, the entry does not start with a smaller one (scope item 4 of the handoff).

The two formulas over the memory probe's fields (H and Q_k) are here too, so that the dev driver's
box side measures exactly what the sum uses (D105, condition 3).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

GIB = 1024**3


class SumError(Exception):
    """A term of the sum is missing, or the box holds no whole window of an entry."""


@dataclass(frozen=True)
class Need:
    """An entry's instance: ``base`` with no window, ``per_window`` for each slot's window and
    ``checkpoints`` for each slot's full list of context checkpoints (0 for a small server)."""

    name: str
    window: int  # the window it is named with, for the messages
    base: int
    per_window: int
    checkpoints: int = 0

    @property
    def per_slot(self) -> int:
        return self.per_window + self.checkpoints

    def bytes(self, slots: int) -> int:
        return self.base + slots * self.per_slot


# The fields the sum reads, by role: a chat entry's slot holds checkpoints, a small server's not.
FIELDS = {
    "chat": ("min_ram", "window_ram", "checkpoint_ram"),
    "embed": ("min_ram", "window_ram"),
    "rerank": ("min_ram", "window_ram"),
}
NOT_MEASURED = (
    "its memory at its own window was not measured; it cannot be selected in this version"
)


def null_fields(entry) -> list[str]:
    """The fields of the sum that the manifest leaves null for ``entry`` (R27 f)."""
    return [f for f in FIELDS[entry.role] if getattr(entry, f, None) is None]


def not_measured(entry) -> str:
    """The stop for a selected entry with a null field (R27 f), naming the entry and the fields."""
    return f"{entry.name}: {NOT_MEASURED} (null in the manifest: {', '.join(null_fields(entry))})"


def need_of(entry, window: int) -> Need:
    """The need of a manifest entry from ``min_ram``, ``window_ram`` and, for a chat entry,
    ``checkpoint_ram``. ``min_ram`` is the whole base, for an entry on the CPU its file part
    included (R27 b): the file's size is not added."""
    if null_fields(entry):
        raise SumError(not_measured(entry))
    base, per = entry.min_ram, entry.window_ram
    checkpoints = entry.checkpoint_ram if entry.role == "chat" else 0
    if not _count(base) or not _count(per, positive=True) or not _count(checkpoints):
        raise SumError(f"{entry.name}: a field of the sum is not a count of bytes")
    return Need(entry.name, window, base, per, checkpoints)


def _count(value, positive: bool = False) -> bool:
    ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
    return ok and (value > 0 or not positive)


def vms_term(vm_ram_gb: int, qemu: Mapping[str, int], instances: Iterable[str]) -> int:
    """V: each guest's configured memory and what its QEMU process holds beyond it."""
    total = 0
    for key in instances:
        if key not in qemu or not _count(qemu[key]):
            raise SumError(f"no QEMU term for the instance {key!r} (VM_QEMU_RAM_BYTES)")
        total += vm_ram_gb * GIB + qemu[key]
    return total


def small_term(servers: Iterable[tuple[Need, int]]) -> int:
    """S: each selected small server with its slot count; no checkpoint term (R27 a)."""
    return sum(need.base + n * need.per_window for need, n in servers)


def room(total: int, vms: int, small: int, host: int) -> int:
    """What the box holds for one chat model: T - V - S - H."""
    return total - vms - small - host


def holds(need: Need, slots: int, space: int) -> bool:
    return need.bytes(slots) <= space


def largest(need: Need, space: int) -> int:
    """The most slots whose windows the space holds (0 when not one)."""
    if need.base > space:
        return 0
    return (space - need.base) // need.per_slot


def slots(need: Need, wanted: int, space: int) -> int:
    """The slot count: ``wanted``, bounded by the sum; a stop where not one window fits."""
    if wanted < 1:
        raise SumError(f"{need.name}: the slot count to give is {wanted}, not at least 1")
    most = largest(need, space)
    if most < 1:
        raise SumError(
            f"{need.name}: one window of {need.window} tokens needs {need.bytes(1)} bytes "
            f"and the box holds {space} for it; it is not started with a smaller one"
        )
    return min(wanted, most)


def floor(vms: int, small: int, host: int, chat: Iterable[Need]) -> int:
    """The preflight's floor (MIN_RAM_BYTES): every chat model of the lineup holds one window
    with its checkpoints: V + S + H + max over the chat entries of (B + R + C) (R27 e)."""
    needs = list(chat)
    if not needs:
        raise SumError("the floor needs at least one chat entry")
    return vms + small + host + max(n.bytes(1) for n in needs)


# --- the terms over the memory probe's fields (D105, condition 3) ------------------------------


def qemu_term(vm_rss: int, guest_bytes: int) -> int:
    """Q_k: the QEMU process's VmRSS less its guest's memory as libvirt holds it."""
    return vm_rss - guest_bytes


def engine_part(process: Mapping[str, int]) -> int:
    """What an engine process holds that the box cannot give back while it runs: its anonymous
    and shared memory and its device memory (the sum of its drm-resident keys, in bytes)."""
    return (
        int(process.get("RssAnon", 0))
        + int(process.get("RssShmem", 0))
        + int(process.get("drm_resident", 0))
    )


def host_term(
    mem_total: int, mem_available: int, qemu_rss: Iterable[int], engine: Iterable[Mapping]
) -> int:
    """H: MemTotal less MemAvailable less the QEMU processes' VmRSS less the engine processes'
    anonymous, shared and device memory, read in one probe (the host as phases 00 to 08 leave
    it, D105 condition 5). Where a process's shared pages and its device pages overlap, both
    are subtracted (R12 a of the plan review); the report says whether they do."""
    return mem_total - mem_available - sum(qemu_rss) - sum(engine_part(p) for p in engine)
