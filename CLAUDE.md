# CLAUDE.md: working rules for coding sessions on symbiont-os

## What this is
SymbiontOS: an appliance layer on Ubuntu Server that turns a mini PC (or any UEFI x86_64 box) into an
air-gappable AI research server: llama.cpp engine, two KVM VMs with Open WebUI (Vault = air-gapped,
Studio = online), security layers, a server-side Console, and a desktop Companion app that installs and
manages the box over SSH. Target user: a non-programmer researcher. Target buyer: an institution.

## Non-negotiables
- No terminal is ever required of the end user. Every user action goes through the Companion app or the Console.
- No email address is ever asked of the user. Logins are username and password; Open WebUI receives an internal address through the trusted header.
- No literal machine-specific values in code: interface names, IPs, hostnames, usernames, keys, model paths
  all come from `config.json` or from detection (`hw.py`). Default subnets live in one place (`defaults.py`).
- No secrets in the repo, in docs, in fixtures, or in commit history. Generate per install. gitleaks runs in CI.
- Open WebUI branding stays exactly as upstream ships it. `WEBUI_NAME` is the only branding knob used.
- The engine (`symbiont-llm`) listens with `--api-key`; the key is per install. Nothing talks to it without the key.
- Every installer phase is idempotent (`check()` before `run()`), resumable, and emits JSON-lines progress.
- Bash is allowed only for small wrappers; never `set -e` with pipelines; prefer Python subprocess calls with
  explicit return-code handling. The 38 gotchas in docs/troubleshooting.md are law until proven otherwise on hardware.
- Vault VM never gets a NAT or forward element, not even temporarily. Anything it needs arrives via
  `docker save` + scp over the isolated bridge, or via the base image.
- Library: sources (TeX, EPUB) go through pandoc, never through OCR; PDFs go through the two-stage PaddleOCR-VL
  pipeline by default with Docling classic as fallback; both engines stay selectable per job.
- Dangerous actions (shutdown, chain reset, USB allow, model delete) require an explicit confirmation flag in the API and a confirmation dialog in the UI.

## Repository map
installer/ (python package, phases, templates, models.json) · verify/ (air-gap tests 1..12 + full checks) ·
console/ (FastAPI + static UI + sudoers allowlist) · companion/ (Tauri 2) · docs/ · .github/workflows/

## How to work
- Read the phase's section in docs/architecture.md and the matching gotchas before touching a phase.
- Add or update a unit test with every change to detection, templating, or state handling.
- Render every template in tests with dummy values and validate (`netplan generate`-style checks where possible,
  `docker compose config` for compose files, `xmllint` for libvirt XML, `nft -c -f` for rulesets).
- When something must be verified on the real box, write the exact command and expected output into the
  session report instead of guessing; Max runs it or lets you run it over SSH in a later session.
- Keep commits small and messages factual. Reference the plan section or gotcha number.
- Never push to `main` directly; branches + PRs, even for a single author.

## Terminology (do not paraphrase)
SymbiontOS · symbiont-os · Symbiont Console · Symbiont Companion · Vault · Studio · Library · symbiont-llm ·
symbiont-airgap · symbiont-install · symbiont-ingest · "air-gap tests 1 to 12"

## Out of scope for v0.1 (do not start)
Suricata, Prometheus/Grafana, BorgBackup automation, Windows/macOS builds, Tailscale, API keys, WireGuard, multi-user,
`server` network mode, MinerU, LiteLLM, vLLM, bootable SSD images, any ISO generation, Ubuntu rebranding.
