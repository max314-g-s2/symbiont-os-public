# Changelog

All notable changes to SymbiontOS are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Repository foundation: Apache-2.0 license, working rules (CLAUDE.md), security policy,
  contribution guide, third-party component list.
- Installer core: JSON-lines progress, phase state file with an install lock, subprocess runner,
  config loader, template renderer, phase base class.
- Config validation for the admin account: `admin_username` is lowercase only
  (`a-z`, `0-9`, `.`, `_`, `-`, 1 to 64 characters, starting with a letter or digit), because the
  same string is the Console login, the nginx user and the internal Open WebUI address;
  `admin_password` must be at least 12 characters.
- Phase 00 preflight with hardware detection (`hardware.json`).
- CI lint workflow: shellcheck, ruff, pytest, compose template check, gitleaks.
- Two-thread method (D21): the six method documents under `docs/` (STATUS, decision log, spec,
  reference, TASKS, qc checklist), templates, the T01 handoff and kick-off prompt, shape tests of
  the documents, a Claude Code permission file, and the schedule re-baseline to a 2026-12-13
  release (D22).
- Reference-build capture script (`scripts/capture_reference_build.py`: read-only, redacting, with manifest and fixture comparison), the redacted inventory of the reference build (`docs/reference-build.md`) and the Ubuntu Server install guide draft (`docs/install.md`).
- Closing packet of T01 (documents only): decisions D38 to D41 (the drive, Python 3.12 for the
  dev environment, one WAN uplink at a time with Wi-Fi alone as a requirement, the dev-link
  keeper), the T01b handoff and `docs/dev_link.md`; `docs/install.md` asks for a stick of
  8 GB; the reporting address in SECURITY.md.
- Closing packet of T01b (documents only): the measured rows of the fresh box in
  `docs/reference.md`, the findings of the install in `docs/install.md`, decisions D42 to D48
  (the ground of the T02 benchmark, its correctness criterion, UTC dates), the T02 handoff and
  kick-off prompts, and the fresh-box blocks of `docs/dev_link.md`.
- Quick-add of the T01b thread (documents only): O6 closed (the history is kept), D39 applied
  (the dev venv on Python 3.12), and the installer-journal block of `docs/dev_link.md` corrected.
- Engine benchmark of T02 on the K9 (`scripts/bench_engine.py`): llama.cpp v1.0.0 on CPU and
  Vulkan for the three model tiers and the two controls, SYCL not run; raw outputs with sidecars
  under `docs/benchmarks/2026-11-k9/`, the report `docs/benchmarks/2026-11-k9.md`, and the
  proposal for the backend and the manifest in the decision log.
- Review fixes of T02 (answer A14, reported only): the address rule leaves engine log times and
  `conformanceVersion` values alone; a perplexity value names the file of its final estimate; KL
  divergence of Vulkan against the CPU's log-probabilities, Vulkan with its 16-bit floats off, the
  CPU at 14 threads, the other Deep candidate as one more control, and both runs of every rerun
  bench step in the report.
- Review fixes of T02 (answer A15, reported only): disk identifiers are redacted in raw outputs
  (`disk_id`), and the Vulkan archive's `llama-bench` with no device runs as two more cells.
- The model manifest of T02 (answer A16): `installer/symbiont_install/models.json` with seven
  entries (fast, fast-vision, deep, deep-moe, embed, rerank, qwen3-32b), their minimum RAM and VRAM
  in bytes and their device per backend, and a test of its shape.
- Closing packet of T02 (documents only): decisions D49 to D61 (correctness of a backend by KL
  divergence, the backend chosen per model, the frozen manifest, the engine pin, the accepted
  rates, the 96 GB requirement with its RAM floor, cable roles by function, the unlock key in the
  config), the measured rows of the benchmark in `docs/reference.md`, and the T03 handoff with
  its kick-off prompts.
- Quick-add of T02: the test that checks the name of a fetched benchmark output gets a fixed
  clock; it had passed on the UTC dates 2026-11-10 to 2026-11-19 only. A test takes a date it
  needs as an input (D62).
- Installer phases 01 to 03 of T03 (base, network, disk unlock at boot) with their templates and
  tests, the RAM floor and VM default of D54, the defaults of D60, the config key
  `features.unlock_pubkey` (D59), the K9 fixtures from captures, and the dev driver
  `scripts/dev_install.py`; run on the K9 cabled, after a reboot unlocked over SSH, and with Wi-Fi
  as the only uplink (D40), recorded under `docs/runs/2026-11-20_T03/`.
- Closing packet of T03 (documents only): decisions D63 to D73 (no boot waits for an uplink, the
  run folder, the governor, the unlock key's types, the engine in a network namespace of its own
  behind `systemd-socket-proxyd`, the engine's layout and presets, the default lineup), the
  measured rows of T03 in `docs/reference.md`, the thread's own measurements under
  `docs/runs/2026-11-20_T03/thread/`, the unlock blocks of `docs/dev_link.md`, and the T04
  handoff with its kick-off prompts.
- Installer phases 04 and 05 of T04 (engine, models): the pinned llama.cpp release archive by
  sha256, the router, the embeddings server and the reranker each in a network namespace of its
  own behind `systemd-socket-proxyd` (D68), the per-install key as a systemd credential, the
  sandbox, the six default models by sha256 with resumable downloads, the preset INI of D69, the
  known-answer checks, the defaults of D70, and the dev driver's T04 list; run on the K9, the
  eight `llama-bench` cells under the shipped governor and one reboot unlocked over SSH, recorded
  under `docs/runs/2026-11-20_T04/`; the loader refuses `backend: sycl` (D50).
- Closing packet of T04 (documents only): decisions D74 to D79 (proven false positives of the
  scanner by global ignore entries, the defaults T05 may add, the D30 models with T06, the
  pinned Ubuntu cloud image of the VMs, the refined row T05, three lines of the checklist),
  the measured rows of T04 and the inputs of T05 in `docs/reference.md`, the thread's own
  readings under `docs/runs/2026-11-20_T04/thread/`, and the T05 handoff with its kick-off
  prompts.
- Installer phase 06 of T05 (KVM): the host's KVM and libvirt packages without recommends, the
  Vault's isolated network without a forward element (guarded before and after it is defined)
  and the Studio's NAT network with one static reservation each, the bridges' part of the
  ruleset with the guard for the engine's ports, the base image from the pinned cloud image of
  D77, two hardened domains with SSH by key and known host keys, the engine's ports on the
  bridges' gateway addresses (D68), the defaults of D75, xmllint in CI, and the dev driver's
  T05 list; run on the K9 with one reboot unlocked over SSH, recorded under
  `docs/runs/2026-11-21_T05/`.
- Closing packet of T05 (documents only): decisions D80 to D85 (the defaults and image pins
  T06 may add, the projector files with T06b, the refined rows T06 and T06b, phase 08 by
  socket proxies with no DNAT and no MASQUERADE, made-up test values from the documentation
  ranges, a batch option for the two small servers), the measured rows of T05 and the
  inputs of T06 in `docs/reference.md`, the thread's own readings under
  `docs/runs/2026-11-21_T05/thread/`, and the T06 handoff with its kick-off prompts.
- Installer phases 07 and 08 of T06: both stacks as one compose project per VM (nginx in
  front with Basic credentials or a session Open WebUI confirms and the trusted header with
  the `.invalid` address, Open WebUI 0.13.4 on a network with nginx alone, Docling, and in the
  Studio SearXNG and Valkey), every image pinned by its digest, pulled in the Studio and
  carried into the Vault over the host and the isolated bridge, the first admin, the settings
  through the API with the two retrieval templates and one profile per chat tier in the legacy
  function calling (D92), and the Vault's and the Studio's ports on the LAN address by socket
  proxies with no rule (D83); the defaults and pins of D80 and the dev driver's T06 list; run
  on the K9 with Max's two looks and one reboot unlocked over SSH, recorded under
  `docs/runs/2026-11-22_T06/`.
- Quick-adds of the T06 thread (documents only, PRs #16 and #17): decisions D93 to D96 (the
  window of every model is the model's own, no limit without a source in the real world, the
  weights at four bits with the context cache at 8 and flash attention on, a wait reports and
  ends nothing), their addenda under `docs/sync_addenda/`, two items of the checklist and two
  lines of CLAUDE.md. Decided and recorded here; built by the task that follows T06.
- Closing packet of T06, part 1 (documents only): decisions D86 to D92 (Local Deep Research
  left out of T06, the engine's path through nginx in both instances, the login by the pair or
  by a session Open WebUI confirms, Tether's route refused in the Vault, no batch option for
  the two small servers, Open WebUI alone with nginx on its network, the legacy function
  calling) and D97 to D100 (the session of 24 hours, the bound of D49 kept for v0.1, bigger
  documents by the Library's way, this project's own work as the representative use), the
  open questions O17 to O20 and the concerns C13 to C16, the measured rows of T06 in
  `docs/reference.md`, the review of the pull request and the look, the thread's own readings
  under `docs/runs/2026-11-22_T06/thread/`, and the answers, revisions and blocks as they
  were given under `docs/prompts/`.
- Closing packet of T06, part 2 (documents only): decisions D101 (a bigger document is one
  that does not fit the window of the chat's model beside the conversation), D102 (a slot for
  every request at once with the model's own window each; the prompt cache in RAM off, one chat
  model at a time and one engine for both instances stay in v0.1), D103 (the work of D93 to D97
  as two tasks) and D104 (how the values of the first are set); the open questions O19 and O20
  closed; the rows T06a and T06c in `docs/TASKS.md`; the handoff, the expectations and the two
  kick-off prompts of T06a; the sizes of a pull request's review and of a closing packet in each
  chat model's own tokens, and the thread's workspace runs of the pinned server's windows, slots
  and 8-bit cache, as rows of `docs/reference.md` with their records.
- T06a, the models at their own windows: every model runs at the context length of its own file,
  read from its GGUF header (`gguf.py`), two slots per chat model and one per small server with the
  8-bit context cache, flash attention on and the fit off; phase 05's memory sum (`memory.py`) sets
  the slots from the box's memory and measured terms and stops where a window does not fit; the
  waits for a start and a known answer are reports (`waits.py`); phase 06 changes a VM's memory by
  shutdown, define and start (4 GiB per VM, measured); nginx without a size check and with its
  timeouts at nginx's own range, Docling's wait at its own limit, the session at 24 hours, the
  whole-text number from the smallest own window; the router's timeout at the HTTP library's
  range (D114), the i915 request timeout off (D108), the router's wait for its render nodes
  without limit (D115, D117), the GPU guard (D116); needrestart restarts nothing on its own and
  Ubuntu's automatic upgrades leave the kernel, libvirt, nftables and the GPU's user space to
  phase 01 (D118, D119); the memory terms at the largest readings with swap counted (D120); the
  ledger `docs/limits.md`, G39 and G40; measured and tried on the K9 in two stages with Max's two
  steps and two reboots, recorded under `docs/runs/2026-11-24_T06a/`.
