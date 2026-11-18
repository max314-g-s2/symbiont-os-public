# SymbiontOS

SymbiontOS turns a mini PC (or any UEFI x86_64 box) running Ubuntu Server into an
air-gappable AI research appliance:

- a local llama.cpp engine (`symbiont-llm`) with an authenticated API;
- two KVM virtual machines running Open WebUI: **Vault** (air-gapped) and **Studio** (online);
- the **Library**, which turns papers, LaTeX sources and textbooks into Markdown with LaTeX
  equations and files them into a knowledge collection;
- layered security (firewalling, KVM isolation, audit chain, USB and NVMe tamper evidence, an
  air-gap toggle verified by air-gap tests 1 to 12);
- the **Symbiont Console**, a server-side web app for all management;
- the **Symbiont Companion**, a Fedora desktop app that installs and manages the box over SSH.

The target user is a researcher who never has to open a terminal.

## Status

Pre-release. Nothing here is usable yet; the first public release (v0.1.0) is in progress.
Where the work stands, what comes next and the timeline: [`docs/STATUS.md`](docs/STATUS.md).
How the project is built (one task per Claude Code session, reviewed by a companion thread,
merged by the maintainer): [`CLAUDE.md`](CLAUDE.md) and [`docs/qc_checklist.md`](docs/qc_checklist.md).

## Repository map

| Path | Contents |
|------|----------|
| `bootstrap.sh` | entry point run on the box; checks Python and starts the installer |
| `installer/` | `symbiont-install`: Python (stdlib only) package with idempotent phases, templates and the model manifest |
| `verify/` | air-gap tests 1 to 12 and the full-system verification |
| `console/` | Symbiont Console (API, static UI, systemd units, sudo allowlist) |
| `companion/` | Symbiont Companion (Tauri 2) |
| `docs/` | architecture, security model, troubleshooting and user documentation |
| `scripts/` | developer helpers |

## License

SymbiontOS code is licensed under the [Apache License 2.0](LICENSE). Third-party components and
their licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
