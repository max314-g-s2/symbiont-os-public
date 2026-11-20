# Specification: SymbiontOS v0.1.0

Version 1.0, 2026-11-18, written by the planning thread from the SymbiontOS Master Plan v0.4 (2026-10-18, the design record in the claude.ai Project) with the amendments of D21 to D37. Sections marked [LOCK] change only in a docs pull request that carries the decision-log entry which changes them. Section numbers of the Master Plan are cited as "Plan §n" where a code session may want the longer text; the Plan is outside git and is not needed to execute a task.

## 1. Purpose

SymbiontOS turns a mini PC (or any UEFI x86_64 box with a supported GPU, two Ethernet ports and memory of the 96 GB class, D54) running Ubuntu Server 24.04 into an air-gappable AI research appliance, installed and managed from a Fedora desktop by a researcher who never opens a terminal. It is done (Gate 4) when a stranger with such a box and a Fedora machine can, without help:

1. install Ubuntu Server 24.04.5 from the official ISO following `docs/install.md` (LUKS selected, OpenSSH enabled, both NICs enabled), cable the box to the Fedora machine and to the router;
2. install the Symbiont Companion from the GitHub release (RPM or AppImage), let it find the box over the cable (D31), enter the Ubuntu login, and complete the wizard (server name, username, password, profile picture, cable roles found by function and confirmed (D55), model tiers);
3. watch the installer run unattended with live progress and finish with a verification report;
4. log into Vault and Studio with username and password, chat with a 2026 open-weights model, drop a two-column physics paper, a LaTeX source or an e-textbook into the Library and get a Markdown version with the equations as LaTeX, filed in a knowledge collection and downloadable as a file;
5. switch the box to air-gapped mode from the Symbiont Console, read the report of air-gap tests 1 to 12, and switch back;
6. read `docs/security-model.md` and know which guarantees hold and which do not.

Repository quality bar at release: CI green (shellcheck, ruff, pytest, `docker compose config`, Linux Companion build), tag v0.1.0 with signed checksums, README with the architecture diagram and screenshots, SECURITY.md, THIRD_PARTY.md, no secret anywhere in the history.

## 2. The central loops [LOCK]

Three loops, each with one code path for design, test and use:

- **Install loop**: `config.json` (wizard output, mode 600, D33) and detection (`hardware.json`) go through `bootstrap.sh` into `symbiont-install`, which runs phases 00 to 12 in order; each phase does `check()`, then `run()` if not done, then `verify()`; progress is JSON lines; the result is `state.json` and the install report. A second run reports every phase done and changes nothing.
- **Air-gap loop**: `symbiont-airgap offline` removes the Studio NAT at the libvirt level, brings the WAN down, runs air-gap tests 1 to 12 and logs the transition to the HMAC chain; `online` restores and logs; `verify` re-runs the twelve tests without changing state. The Console owns the toggle because it lives on the LAN side and stays reachable offline.
- **Library loop**: a document enters `symbiont-ingest` inside the VM that owns it; its type picks the route (PDF: PaddleOCR-VL two-stage by default, Docling classic as fallback, both selectable per job; TeX and EPUB: pandoc; DOCX, HTML, Markdown: Docling); post-processing normalises the math delimiters, splits at H1 and keeps the whole-book file; the `.md` files go into the chosen Open WebUI knowledge collection and a zip is offered for download. The quality gates of §9 (V4) are the verdict.

## 3. Use cases

The six items of §1, each an instance of a loop: 1 to 3 the install loop (with the Companion as the client), 4 the Library loop and ordinary chat, 5 the air-gap loop, 6 documentation of the guarantees that the loops provide.

## 4. Comparison with reality

- The reference build (GandalfAI, February 2026, documented in the Project) is the existing working appliance. T01 captures its configuration read-only; the security layers of phase 09 and the network layout are ports of it, parameterised. Its measured token rates (`docs/reference.md`, rows `ref_build_tps_*`) are the floor T02 compares against: the new engine must not be slower on the same model class. T02 measured it slower on both of the reference build's models, and the rates are accepted for v0.1 (D53).
- External measurements of llama.cpp Vulkan against SYCL on Intel iGPUs (`docs/reference.md`, rows `ext_*`) motivate D3; T02 measured the K9 itself (`docs/benchmarks/2026-11-k9.md`): SYCL did not run there, and the backend is chosen per model (D50).
- The Library is compared with Max's own documents (five classes, T06b) by eye, against the page image; OmniDocBench scores (`docs/reference.md`) motivate the engine choice but are not the verdict.
- Gate 3 compares the product with a first-time user following only the written documentation.

## 5. Inputs

- `config.json` (written by the Companion's wizard, uploaded over SFTP, moved by `bootstrap.sh` into `/opt/symbiont/` with mode 600, D33). Keys: `server_name`, `admin_username` (D25), `admin_password` (D25), `avatar_png_b64`, `timezone`, `lan_iface` and `wan_iface` (`auto` or names), `lan_subnet` (default `10.10.10.0/24`), `wifi` (optional SSID and psk, written to netplan with mode 600), `backend` (`auto`, `vulkan`, `cuda`, `cpu`; `sycl` is not accepted in v0.1, D50, and the loader changes in T04), `models` (list of manifest ids), `vm_ram_gb` (default 12 each, D54, in `defaults.py` from T03 on), `features` (`sealing_pubkey`, `unlock_pubkey` (D59, from T03 on), `deep_research` default true, `luks_unlock` `ssh` or `tpm`, default `ssh`), `library` (`pdf_engine` `paddleocr-vl` or `docling`, `split_level` `h1`, `ocr_default` `auto`), `instance_names` (defaults Vault and Studio), `network_mode` (`appliance` only in v0.1, D24), `preflight_waivers` (D24). The loader rejects unknown and duplicate keys and a file whose mode is not 600; secrets never travel on the command line.
- `hardware.json` from phase 00: CPU flags, RAM, disks, free volume-group space, NICs (physical only, link state, link-local addresses), GPUs by PCI vendor, `/dev/dri/renderD*`, Vulkan devices, NVIDIA driver state, LUKS on root, TPM, internet reachability.
- `installer/symbiont_install/models.json`: the model manifest (name, file, url, sha256, size, min_ram, min_vram, use, licence, device; sizes in bytes; `device` per backend, `gpu` or `cpu`), frozen in T02 (D51).
- `defaults.py`: product defaults (subnets, ports, paths, floors). Nothing machine-specific is in code.
- Load-bearing numbers and external facts: `docs/reference.md`, with status tags and locators.

## 6. Outputs

- On the box: `/opt/symbiont/config.json` (600), `/var/lib/symbiont/state.json` and `hardware.json`, `/etc/symbiont/secrets/` (root, 600), the install report (JSON, with the Console certificate fingerprint and the dropbear host key), the verification report of phase 12, the air-gap test reports, the HMAC audit chain and its sealed snapshots, the Library output under `/srv/library/<collection>/<document>/` (`<document>.md`, `images/`, chapter files, `library.json`).
- On the host: the Companion (RPM, AppImage), its remembered connections, the sealing private key, decrypted snapshots.
- In the repository: tests, rendered-template checks, `docs/benchmarks/` raw outputs with sidecars, the documentation of §4.4.

## 7. Scope [LOCK]

### 7.1 Version 0.1.0 (release 2026-12-13, D22)

| row | module | the question it answers | acceptance test | task | achievable |
|---|---|---|---|---|---|
| 1 | installer phases 00 to 05 | does a fresh box become an authenticated engine with models, encrypted and unlockable over SSH? | `bootstrap.sh` runs phases 00 to 05 clean in one run; `/v1/models` with and without key; reboot and unlock without keyboard | T03, T04 | yes, Gate 1 |
| 2 | engine benchmark | which backend and which models ship? | correctness per backend; pp512 and tg128 recorded with sidecars | T02 | yes |
| 3 | phases 06 to 08 | do Vault and Studio run with login by username, and does Vault have no route out? | both UIs log in; the Vault network XML has no forward element; ports reachable from the host | T05, T06 | yes |
| 4 | Library | does a two-column paper, a `.tex` and an EPUB come out as Markdown with LaTeX? | the quality gates of §9 V4 on the five documents | T06b | yes, with the per-class limitation path |
| 5 | phases 09 to 12 | do the thirteen layers and the toggle work and verify? | each layer's self-test; offline 12 of 12; online restores; phase 12 report | T07, T08 | yes, Gate 2 |
| 6 | Symbiont Console | can every management action be done from a browser? | the §4.2 function list reachable; dangerous actions confirmed | T09 | yes |
| 7 | Symbiont Companion | can a stranger install and manage the box without a terminal? | discovery, wizard, install run, unlock dialog; a Companion-driven install completes | T10, T11 | yes, Gate 3 |
| 8 | documentation | can the stranger do it from the written word alone? | the §4.4 files exist; the first-time user finishes | T12 | yes |
| 9 | release | is the repository public, scanned, tagged and signed? | gitleaks clean over the history; tag with signed checksums; artefacts on the release page | T15 | yes, Gate 4 |

Feature lists that define the rows (Plan §4):

**4.1 Installer phases (D23)**: 00 preflight (D24; writes `hardware.json`; runs without config for the Companion's connection test), 01 base (packages, HWE stack, snapd purge, sysctl, governor, groups, `symbiont-*` users, root LV extension D29), 02 network (netplan from the confirmed LAN and WAN interfaces; the WAN is the Ethernet port or, where there is no cabled uplink, the USB Wi-Fi adapter, never both (D40); networkd carrier override, dnsmasq with `bind-interfaces` and `.lan`, Unbound with logging, resolv lock, nftables base, Wi-Fi `.link` rename rule if a USB adapter is present), 03 encryption (dropbear-initramfs with the LAN address static in the initramfs, the Companion's unlock public key installed (the config key `features.unlock_pubkey`, D59), the dropbear host key pinned in the install report; optional TPM2 enrolment with `systemd-cryptenroll`, D16), 04 engine (llama.cpp release binary for the backend by pinned sha256 (D52), each model on the GPU or the CPU as the manifest says (D50), `symbiont-llm` user, units for the router chat instance, the embeddings instance and the optional reranker, `--api-key-file`, systemd sandbox, nftables uid rules), 05 models (manifest download with sha256, resumable, per tier; preset INI), 06 kvm (libvirt networks with static reservations, default network removed, base image via `virt-customize` with Docker, python3, pandoc and the D30 models, hardened domain XML, both VMs up, host SSH key injected), 07 vm-stacks (Vault: nginx login and trusted header, Open WebUI, Docling, PaddleOCR layout service, `symbiont-ingest`; Studio: the same plus SearXNG, Valkey, Local Deep Research default on; images shipped to the Vault offline; first admin through the trusted header; RAG settings, bypass toggles, RAG templates normal and strict, model profiles per tier, avatar), 08 portforward (host DNAT and MASQUERADE service after libvirtd, or the libvirt nftables backend where available), 09 security (nftables engine restriction, tcpdump services, HMAC logger, sealing with the client public key, USBGuard policy from connected devices then block, auditd rules, NVMe tamper baseline, KSM off, Docker `no-new-privileges` and `cap_drop`, digest pins), 10 airgap (`symbiont-airgap` with air-gap tests 1 to 12, HMAC logging of transitions), 11 console (Console service in its own venv with argon2 D28, self-signed certificate, sudo allowlist, admin credentials), 12 verify (full verification suite, JSON report, install report for the Companion).

**4.2 Symbiont Console functions**: (1) login with username and password (argon2 hash, session cookie, rate limited; change password in Settings); (2) dashboard: hostname, uptime, CPU load, RAM, disk, GPU and engine state with loaded model, VM states, container health, Vault and Studio reachability, a large ONLINE or AIR-GAPPED badge; (3) air-gap: Go offline, Go online, Verify now; the report of tests 1 to 12 with per-test pass or fail and timestamp; transition history read from the audit chain; (4) models: installed list (name, tier, size, quant, loaded), pull from the manifest or from a Hugging Face GGUF URL with progress, delete with confirmation, default model per tier, a test-prompt button; (5) Library: upload PDF, TeX (file or zip), EPUB, DOCX, Markdown; choose Vault or Studio; queue with per-document status and log; options per job (OCR auto, force or off; formula enrichment; chapter splitting); download the zip; add to or remove from a knowledge collection; re-run with other options; Markdown preview with rendered LaTeX; (6) knowledge: per instance, list collections and documents, create a collection; (7) security: HMAC chain verify and last entries; USB events and "allow this device" with confirmation; NVMe tamper status and re-baseline with confirmation; sealed snapshots list and download; packet-capture status; last DNS-tunnelling report; (8) system: reboot and shutdown with confirmation; update check (pinned digests and the llama.cpp release against latest, as a table; applying updates is roadmap); support bundle download (logs, redacted config, reports); (9) settings: change password, regenerate the engine API key (restarts the stacks), rename server, change avatar, timezone, view the install report, export config without secrets.

**4.3 Symbiont Companion functions**: (1) server list; Add server (discovery per D31, or address; SSH user, password or key); remembered connections; (2) connection test (`--phase preflight` without config: Ubuntu version, sudo, disk, RAM, GPU, NICs, LUKS and TPM presence; offers to configure passwordless sudo for the install); (3) wizard: server name; username and password (D25 enforced client-side); profile picture; cable roles (the app shows which port carries the internet and which one faces this computer, found by function, and asks for a confirmation; D55); model tiers with size and download-time estimates; sealing key yes or no; Local Deep Research yes or no; (4) install run: upload the release tarball and the config, `bootstrap.sh` moves them (D33), phase progress, live log, pause, resume after disconnect, retry a phase, final report; (5) after install: Open Console (system browser by default with the one-time token, embedded webview optional), Open Vault, Open Studio; Repair (re-run selected phases); Reinstall; (5b) unlock at boot: when the box answers on port 22 with the pinned initramfs host key, an unlock dialog sends the passphrase to `cryptroot-unlock`; the passphrase is stored only if the user opts into the local keyring; (6) keys: generate the sealing keypair locally, show and upload the public key, decrypt sealed snapshots; (7) host mode: Fedora Workstation (default) or Fedora in a Qubes AppVM (auto-detected; sets the WebKitGTK environment, shows the `qvm-firewall` snippet, links the Qubes notes); (8) packaging: RPM and AppImage through GitHub Actions; about page.

**4.4 Documentation**: README (what, who, architecture diagram, screenshots, quick start), `docs/install.md`, `docs/host-fedora.md`, `docs/host-qubes.md`, `docs/architecture.md`, `docs/security-model.md`, `docs/library.md`, `docs/operations.md`, `docs/troubleshooting.md` (user part from the 38 gotchas), `docs/hardware.md` (tested: K9; coded but untested: NVIDIA, AMD, CPU), `docs/roadmap.md`, SECURITY.md, CONTRIBUTING.md, THIRD_PARTY.md, CHANGELOG.md.

### 7.2 Version 0.2 backlog (after the release; Plan §4.5)

Console update-apply with rollback; BorgBackup scheduling with an external-drive wizard; multi-user; MinerU 4.0 as an optional Library engine; arXiv source fetcher for Studio; styled single sign-on page for Vault and Studio; Windows and macOS Companion builds; Tailscale phase with ACL template; API keys on Studio with nginx endpoint blocking and rate limits; WireGuard LAN link; `server` network mode and the CUDA backend validated on an NVIDIA box; vTPM in the VMs; AIDE; uninstall; support-bundle redaction review. v0.3 and later: vLLM or SGLang backend for multi-user serving on NVIDIA; Prometheus and Grafana; Suricata; LiteLLM only after a clean-release audit; signed update channel; compliance export; pre-installed SSD distribution; hardware compatibility programme.

### 7.3 Out of scope

Everything in CLAUDE.md "Out of scope for v0.1", and (Plan §4.6): PowerInfer, custom neuron splitting, SELinux, rootless Docker, gVisor or Kata, Wazuh, Docker-only distribution, Ubuntu rebranding, any ISO or image generation, any cloud dependency of any kind.

## 8. Figures of merit and constraints

- **Backend choice (T02; D49 and D50)**: a box gets one engine build by its GPU (§10). A backend is correct on a model if its mean KL divergence against the CPU backend's log-probabilities is at most 0.01 nats per token and ten fixed-seed known-answer prompts return the expected content (D49). On a GPU build a model runs on the GPU only if the backend is correct on it and generates no slower there than the CPU with one thread per physical core; every other model runs on the CPU inside the same binary (D50). The manifest carries the result per entry and backend (`device`). SYCL is not in v0.1 (D3: Mesa only, no oneAPI). Numbers are reported with the exact command and llama.cpp version (`docs/benchmarks/2026-11-k9.md`).
- **PDF engine per document class (T06b)**: the engine that passes the §9 V4 gates on more document classes becomes the default per class; both stay selectable per job; a class on which both fail display equations ships with a documented limitation (`docs/library.md`) and MinerU 4.0 becomes the first v0.2 item.
- **Model tiers**: v0.1 requires a box of the 96 GB class (D54) and offers one lineup: Fast, Fast vision, Deep and one Deep MoE, with the embedding and reranker models; the VMs get 12 GiB each. Boxes with less memory and the dense 70B-class additions of an NVIDIA box are backlog (§15). Every default model loaded and answered in T02 before it was listed. Permissive licences only (Apache-2.0 or MIT), read per entry when the manifest was frozen.
- **Floors**: RAM at least 89 GiB (D54: two VMs of 12 GiB, 61 GiB for the Deep MoE model loaded alone, 2 GiB for embedding and reranker and 2 GiB for the host, the last two [assumed]); `defaults.py` carries it from T03 on. Free disk at least 200 GB, still provisional: the models of the lineup are 119.23 GB, and the VM disks, the images and the Library are measured in T05 and T06. Both stand in `docs/reference.md`.
- **Model lineup (D51, measured in T02; tok/s is tg128 at depth 0 on the K9)**: Fast: Qwen3.6-35B-A3B at Q4_K_M (20.5 GB; 13.52 on the GPU). Fast vision: Gemma 4 26B A4B at Q4_0 (14.6 GB; its text path checked, the projector not yet fetched). Deep: Qwen3.8-27B at Q4_K_M (19.4 GB; 2.58 on the GPU). Deep MoE: gpt-oss-120b in MXFP4 (63.4 GB; 12.06 on the CPU). Embedding: Qwen3-Embedding-0.6B. Reranker: Qwen3-Reranker-0.6B. Optional, for continuity with the reference build: Qwen3 32B at Q4_K_M (19.8 GB; 2.42 on the CPU). Not listed: Gemma 4 31B (D51), Qwen3.5-122B-A10B (not fetched), DeepSeek-R1 70B (not checked in T02). Flash attention, speculative decoding and KV-cache quantisation are preset per model in T04 and measured, not assumed.

## 9. Validation anchors

Each anchor: what is compared, the tolerance, and whether it is a consistency check or a validation against reality. The two kinds are never merged into one verdict.

| anchor | what is compared | tolerance | kind | task |
|---|---|---|---|---|
| V1 | `hardware.json` of the real preflight on the K9 against the fixtures of Session 0 | format identical; values as measured | consistency | T01 (report), T03 (fixtures replaced) |
| V2 | tg128 of the new engine on the Fast and Deep tiers against the reference build's `ref_build_tps_*` | not slower than the reference build on the same model class; otherwise a decision | reality | T02 |
| V3 | the twelve air-gap tests offline and a packet capture on the WAN interface during the offline window | 12 of 12 pass; zero packets leave | reality | T08 |
| V4 | Library output against the page image on five document classes | reading order correct across columns; every display equation present as LaTeX and 20 sampled equations correct by eye; inline math rate reported; tables intact; figures referenced; no invented text in 10 sampled paragraphs of the scanned chapter | reality | T06b |
| V5 | a second `--phase all` run after a complete install | every phase reports done; no file changed (diff of the provenance headers) | consistency | T08 (Gate 2), T13 |
| V6 | a first-time user with the documentation alone | the install completes; every stumble recorded | reality | T12 (Gate 3) |
| V7 | the trusted-header login with the `.invalid` address | Open WebUI creates the account and shows no login form of its own | consistency | T06 (C4) |

V2 was measured in T02 and fails on both tiers; the decision the anchor asks for is D53.

## 10. Architecture and layout

```
Fedora host (Workstation or Qubes AppVM)      SymbiontOS box (Ubuntu Server 24.04.5, LUKS)
+-----------------------------+   LAN cable   +------------------------------------------------+
| Symbiont Companion (Tauri)  |<------------->| LAN iface  <lan .1>  dnsmasq DHCP/DNS -> Unbound|
|  - discovery, wizard, SSH   |               | WAN iface  DHCP; or USB Wi-Fi alone (D40)        |
|  - unlock dialog, keys      |               | symbiont-llm (llama-server, Vulkan/CUDA/CPU)     |
+-----------------------------+               |   :8081 chat  :8082 embeddings; input only from  |
Browser -> https://<lan .1>:8443  Console      |   lo, virbr1, virbr2; api-key; systemd sandbox   |
Browser -> http://<lan .1>:3000   Vault        | Symbiont Console (FastAPI + static UI)           |
Browser -> http://<lan .1>:3001   Studio       | KVM Vault VM  (virbr1 isolated, 192.168.100.0/24)|
Browser -> http://<lan .1>:5000   Deep Research|   nginx login + Open WebUI + Docling + ingest   |
                                               | KVM Studio VM (virbr2 NAT, 192.168.200.0/24)     |
                                               |   + SearXNG + Valkey + Local Deep Research       |
                                               | Layers: nftables, AppArmor, Unbound logging,     |
                                               |   tcpdump, HMAC chain, sealing, USBGuard, NVMe   |
                                               |   tamper, air-gap toggle + tests 1 to 12         |
                                               +------------------------------------------------+
```

- Engine access from the VMs: the Vault reaches the engine at the virbr1 gateway address, the Studio at the virbr2 gateway address (through nginx inside the Studio VM), both with the per-install engine API key in Open WebUI's connection (provider type `llama.cpp`, URL ending in `/v1`); embeddings through `RAG_EMBEDDING_ENGINE=openai` against the embeddings instance. The engine runs natively under systemd (dedicated user, `ProtectSystem=strict`, `DeviceAllow` for the render node, `IPAddressAllow` for loopback and the two bridge gateways) and nftables matches its socket owner (`meta skuid symbiont-llm`).
- Engine process layout: `llama-server` in router mode (`--models-dir`, `--models-preset`, `--models-max`, `--api-key-file`) serves the chat models; a second instance serves embeddings (`--embedding`); a third may serve reranking (`--rerank`). T02 found that one router instance hosts all three presets; each model instance it starts listens on a loopback port of its own and answers there without the key (O12).
- Login without email (D15, D26): both VMs' nginx instances front Open WebUI with `auth_basic` against an htpasswd file written at install from the wizard credentials (v0.1); after authentication nginx sets `WEBUI_AUTH_TRUSTED_EMAIL_HEADER` to `<username>@vault.invalid` or `<username>@studio.invalid`; Open WebUI auto-creates the account on first visit (the first account is admin) and shows no login form; its port is never published outside the Docker network; `symbiont-ingest` uses the same header on the internal network; `ENABLE_SIGNUP=false` after the first account. One credential pair for the whole product (Console included).
- Network mode: `appliance` only (D17): the box sits between the host and the router, two NICs, DHCP, DNS and NAT gateway for the host. The schema carries `network_mode` so `server` can be added in v0.2 without touching the other phases.
- First contact (D31): ICMPv6 echo to `ff02::1` on the interface facing the box, SSH banner probe of each responder, host-key fingerprint shown, user confirms; typed address as the fallback. Before phase 02 the fresh box is reached by DHCP from the router on its WAN port, so the dev setup of D32 works too.
- Disk encryption (D16): LUKS chosen in the Ubuntu installer, verified by preflight; unlock over SSH at every boot through dropbear in the initramfs on the LAN address; TPM auto-unlock optional (`luks_unlock: tpm`).
- Companion internals: Rust side with `russh` and SFTP; the install orchestrator streams stdout, parses JSON lines, persists the last phase for resume, reconnects and re-runs `--resume` after a disconnect; the Console handoff uses a one-time token obtained over SSH (`symbiont-console issue-token`); keys: GPG cv25519 through the `gpg` binary when available, otherwise `age` (decision in T10); Linux rendering: `WEBKIT_DISABLE_COMPOSITING_MODE=1` set by the app when it detects llvmpipe or a VM, `WEBKIT_DISABLE_DMABUF_RENDERER=1` as the second lever; the system browser is the default target so a webview failure never locks the user out.
- Repository layout: as the README's table (Session 0 built Plan §5 as written; `installer/symbiont_install/phases/` holds p00 to p12).
- Hardware and backend matrix (Plan §9): Intel Arc iGPU (Meteor Lake, Lunar Lake, Arrow Lake): Vulkan (Mesa), tested on the K9 in T02, each model on the GPU or the CPU as the manifest says (D50); Intel Arc dGPU: Vulkan, untested, documented; NVIDIA (including RTX Pro 6000 Blackwell): CUDA through the `ubuntu-drivers` open kernel module and the llama.cpp CUDA build, code path present, untested in v0.1 (caveat: llama.cpp sm_120 MXFP4 bug, issue #19662); AMD: Vulkan, untested, documented; none: CPU, tested in the T14 dry run. The engine phase installs the official llama.cpp release binaries by pinned sha256 (D52); `--build-from-source` is the fallback.
- Security model (Plan §8, to be written as `docs/security-model.md` in T12). Guarantees kept from the reference build: KVM isolation of Vault and Studio; the Vault has no route to the internet by construction; the toggle removes NAT at the libvirt level and verifies with twelve tests; the audit chain is tamper-evident; sealed logs are unreadable on the box. Guarantees added: engine API authenticated; engine process sandboxed and owner-matched in nftables; all secrets per install; LUKS at rest; Console actions limited to an allowlist; no plaintext credential anywhere in the repository or the documentation. Non-guarantees stated plainly: anyone who can log into Studio can extract knowledge-base content through normal queries, so the Vault holds NDA material; the sealing root of trust is the user's Fedora machine; NVMe tamper detection is evidence, not prevention; TPM auto-unlock protects the drive when removed, not the powered box; the LAN cable carries unencrypted traffic between the two machines; client-side isolation is the user's responsibility. The thirteen layers, numbered as in the reference build (GandalfAI Integration Guide v6.0, "What you now have"): 1 physical Wi-Fi removal (in SymbiontOS a documented recommendation, not an installer action), 2 KVM hardware isolation, 3 libvirt network isolation (the Vault network has no forward element; host nftables logs and drops forwarding from the isolated bridge), 4 Docker dual-network isolation inside Studio (Open WebUI on an internal-only Docker network; nginx and SearXNG bridge outward), 5 nftables host firewall including the engine restriction (owner-matched in SymbiontOS), 6 AppArmor profiles (the engine's confinement moves to the systemd sandbox; AppArmor stays for the containers), 7 DNS monitoring (Unbound with query logging and tunnelling detection), 8 continuous packet capture (tcpdump with hourly rotation), 9 Open WebUI lockdown (persistent config seeded from the environment, features off), 10 offline toggle with verification (libvirt XML manipulation and air-gap tests 1 to 12), 11 tamper-evident audit logging (HMAC chains and GPG public-key sealing with the private key on the client), 12 USB forensic monitoring (USBGuard, udev, auditd), 13 NVMe tamper detection (SMART baseline comparison). SymbiontOS adds LUKS at rest and the authenticated engine API; they are listed in `docs/security-model.md` as additions, not renumbered into the thirteen.

## 11. Conventions [LOCK]

- Terminology locks (Master Plan Appendix C, also in CLAUDE.md): SymbiontOS (product), `symbiont-os` (repository), Symbiont Console (server web app), Symbiont Companion (desktop app), Vault (air-gapped instance and VM), Studio (online instance and VM), Library (the ingest pipeline and its Markdown output), `symbiont-llm` (engine service and user), `symbiont-airgap` (toggle), `symbiont-install` (installer), `symbiont-ingest` (Library daemon), "air-gap tests 1 to 12" (numbering as in the reference build's `llm-toggle` v5.5, with the engine replacing Ollama in test 8). Never paraphrased.
- Phases are numbered 00 to 12 with the names of §7.1 item 4.1 (D23).
- `admin_username` matches `^[a-z0-9][a-z0-9._-]{0,63}$`; `admin_password` has at least 12 characters (D25). Internal addresses are `<username>@vault.invalid` and `<username>@studio.invalid` (D26).
- Open WebUI's branding is never altered (D5); `WEBUI_NAME` is the only knob; the Janus icon appears only in the Console, the Companion and the release page (D27).
- Default subnets, ports and paths live in `defaults.py` only; no machine-specific literal in code (`test_literals`). Documentation may show reference-build values only on lines marked "Reference build example".
- Exit codes of `symbiont-install`: 0 success, 1 phase failed, 2 usage or config error, 3 another run holds the lock.
- Documents in `docs/` use no em-dashes; ranges are written "a to b"; tables never contain a pipe inside a cell.
- Dates in the documents, in file names and in the gates are UTC dates; a gate is met if its condition holds before the end of its UTC day (D48).
- Commits by Claude Code carry the `Co-Authored-By` trailer of D36; pull requests are squash-merged by Max (D14, D34).

## 12. Acceptance tests (additions)

- No test touches the network; subprocesses in tests go through the fake runner.
- `test_literals`: no interface name, address, hostname or home path outside `defaults.py` in the code that ships to the box.
- `test_docs_shape`: the five documents keep the shape the threads rely on (STATUS headings and length, the task table, the reference table, the decision numbers and ledgers).
- Every compose template renders and passes `docker compose config` (`scripts/check-compose.py`); every libvirt XML template passes `xmllint`; every nftables template passes `nft -c -f` where `nft` is available; every netplan template is checked for structure.
- Idempotency: a phase's `check()` after its `run()` returns done; the second `--phase all` changes no file.

## 13. Milestones (D22, confirmed by Max on 2026-11-18)

G1 2026-11-25 (phases 00 to 05 clean from `bootstrap.sh`; a model answers through the authenticated engine; reboot and unlock over SSH without a keyboard), G2 2026-12-02 (one full install from a wiped drive in one run; toggle 12 of 12; Vault and Studio log in with username; a two-column PDF comes out as Markdown with LaTeX), G3 2026-12-09 (second clean install driven entirely from the Companion; the first-time user follows `docs/install.md` and the wizard without help), G4 2026-12-13 (v0.1.0 public), hard stop 2026-12-17. The timeline map is `docs/STATUS.md` §6.

## 14. Risks

C1 to C10 of `docs/decision_log.md`, each with the task that answers it. The Plan's mitigations stand, with one change: SYCL is not offered in v0.1 (D50); a dedicated embeddings instance is already in the design; the Console carries the features so the Companion stays thin; each phase is individually re-runnable and the old drive stays a working box; the repository is built from scratch with gitleaks in CI; Open WebUI is digest-pinned with the Console's update check as a security feature; the manifest pins exact files with sha256.

## 15. Backlog (append here, never into §7.1)

- Narrow the Project's GitHub sync to `docs/`, `CLAUDE.md` and `README.md` once the Project's knowledge exceeds 1.5 of 2.0 MB (status line of 2026-11-18).
- Qubes `.lan` resolution from disposable qubes is not possible; IP-based URLs stay primary (reference build limitation, carried over).
- The OpenVINO backend of llama.cpp for Intel hardware: a Linux release archive exists at v1.0.0 (row `llama_cpp_version_t02` of `docs/reference.md`), outside the backend list of §5; a candidate for v0.2: T02's numbers stand and leave the reference build's rates unmatched (D53; status line 7 of the T01b packet).
- The SYCL backend: the oneAPI 2026.2 runtime does not start on the Level Zero loader of Ubuntu 24.04 (1.16.1) and needs a newer one from a package source outside the Ubuntu archive (D50; `docs/benchmarks/2026-11-k9.md`, the SYCL leg).
- A benchmark of a dense 70B model (the class of the reference build's deepseek-r1:70b, 42.5 GB at Q4_K_M): not in v0.1 (D53). The T02 thread's expectation, recorded before any run: tg128 1.11 to 1.16 tok/s on the CPU at 14 threads and 0.93 to 1.18 on Vulkan, from the weights the dense models of T02 read per second (row `t02_weights_read_gbps`); the reference build gave 1.4 to 1.7 (row `ref_build_tps_dense_70b`). A manifest entry needs a source per D45 and a licence read from the card; neither is verified.
- Boxes under the 96 GB class (D54): tiers by detected memory, VMs under 12 GiB, a smaller Fast model; with the measured Fast model and two VMs of 16 GiB the sum is 58 GiB.
- Blinking the port LEDs to confirm the cable roles (D55): the HWE kernel registers LED devices for the reference box's ports (row `k9_hwe_leds`); the GA kernel that a fresh install runs does not.
- Gemma 4 31B as a Deep alternative (D51): 0.013933 against the bound of 0.01 on Vulkan, 2.75 tok/s on the CPU at 14 threads, and C10.
- The lineup for an NVIDIA box with dense 70B-class additions (the Plan's §10), on the CUDA path that v0.1 leaves untested.
- CI runs the tests a second time with the clock moved, which would have shown the test of erratum (t) of the T02 thread before its merge, and once a day on `main`, which shows such a failure on its first day without a push (D62). A change of `.github/workflows/lint.yml`, and of `requirements-dev.txt` if the tool is a pinned one; today the workflow runs on pushes and pull requests only.
