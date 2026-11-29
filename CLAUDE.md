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
  explicit return-code handling. The 40 gotchas in docs/troubleshooting.md are law until proven otherwise on hardware.
- Vault VM never gets a NAT or forward element, not even temporarily. Anything it needs arrives via
  `docker save` + scp over the isolated bridge, or via the base image.
- Library: sources (TeX, EPUB) go through pandoc, never through OCR; PDFs go through the two-stage PaddleOCR-VL
  pipeline by default with Docling classic as fallback; both engines stay selectable per job.
- Dangerous actions (shutdown, chain reset, USB allow, model delete) require an explicit confirmation flag in the API and a confirmation dialog in the UI.
- No chosen limits (D94): every limit in code, in a configuration or in a plan (a size, a count, a time, a window, a floor) names the real-world constraint it comes from: the thing itself first
  (the model, the file, the protocol), then the hardware. Our own containers are sized so that the real limit can be reached. Competing real limits, and anything a user would have to accept
  (how long to wait, how much to send), are questions to Max, never a default. The window of a model is the model's own (D93).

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

## Method (two-thread, D21)
- Read `docs/STATUS.md` first, then the task's row in `docs/TASKS.md`, the handoff file the kick-off names, and the
  decisions it names in `docs/decision_log.md`. `docs/spec.md` (scope, locks) and `docs/reference.md` (numbers with
  tags and locators) are the source of truth; chat history and the Master Plan are not.
- One task per session, on branch `task/<id>` from `main`. Plan mode first; present the plan before writing code.
  End with one pull request (`gh pr create`) and stop. Never merge; never push to `main`. Max merges by squash.
- Never open a file under `docs/handoffs/` whose name starts with `expectations_`.
- No new decision number: a decision you need is a question to the thread before the plan. No value in `defaults.py`,
  no config key and no dependency pin added, changed or removed without a decision-log line. Never fill a value in
  `docs/reference.md`; a session may add a row tagged [stub] or [traced] with a note.
- Assert only what the task's acceptance column names; everything else is reported, not asserted. Every number
  written into `docs/decision_log.md` is a single rounding of a value in a committed file or a pasted transcript.
- Blocked means stop: write the blocker to `docs/STATUS.md` §3, set the task to blocked with the reason, push, open a
  draft pull request, end the session.
- A wait that runs out is reported, not handled (D96): stop at that step and tell Max what was waited for, for how
  long and what was seen instead; the companion thread diagnoses it. Never raise the value, repeat the step until it
  passes, skip it, go around it or go on.
- End of every session: rewrite `docs/STATUS.md` (sections 1 to 6; it is rewritten, never appended, under 200 lines),
  write the session's section of `docs/decision_log.md`, set the task's status in `docs/TASKS.md`, add a CHANGELOG line.
- Tests: `cd installer && ../.venv/bin/python -m pytest -q`, never bare `pytest`; `ruff check .` and
  `ruff format --check .` from the root; tools pinned in `requirements-dev.txt`. No test is deleted, skipped or marked
  as expected to fail; fixtures are replaced only by captured real outputs named in the handoff.
- On the box: read-only unless the task row says otherwise; `sudo -n` and `BatchMode=yes`; nothing runs on the box
  before the plan is approved; every on-box command and its expected output stand in the pull request body, or, where the body cannot hold them, in a
  committed file of the run folder that the body names by path and sha256 (D121).
- Documents: no em-dashes; no pipe inside a table cell; terminology as above, never paraphrased.
- Commits carry `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (D36).
