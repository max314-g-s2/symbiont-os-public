"""Installer phases, in the order of Plan Section 4.1.

Modules are named ``pNN_<name>`` because a module name cannot start with a digit. Each module
exposes ``PHASE``, a :class:`~symbiont_install.phases.base.Phase` subclass whose ``id`` is the
plan's ``NN_<name>``. On the command line a phase can be named by its id (``02_network``), its
number (``02`` or ``2``) or its name (``network``).
"""

from __future__ import annotations

import importlib

from symbiont_install.phases.base import Phase

PHASE_MODULES = (
    "p00_preflight",
    "p01_base",
    "p02_network",
    "p03_encryption",
    "p04_engine",
    "p05_models",
    "p06_kvm",
    "p07_vm_stacks",
    "p08_portforward",
    "p09_security",
    "p10_airgap",
    "p11_console",
    "p12_verify",
)


def all_phases() -> list[type[Phase]]:
    return [importlib.import_module(f"{__name__}.{m}").PHASE for m in PHASE_MODULES]


def resolve(selector: str) -> list[type[Phase]]:
    """Phases selected by ``--phase``: ``all``, an id, a number or a name."""
    phases = all_phases()
    if selector == "all":
        return phases
    for phase in phases:
        number = phase.id.split("_", 1)[0]
        if selector in (phase.id, phase.name, number) or (
            selector.isdigit() and int(selector) == int(number)
        ):
            return [phase]
    known = ", ".join(p.id for p in phases)
    raise KeyError(f"unknown phase {selector!r} (known: all, {known})")
