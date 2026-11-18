# Decision log

Append-only. One entry per decision: date, decision, reason, status. A settled decision is not reopened unless new evidence is stated; where two entries differ, the newest wins. Only the companion thread assigns a D-number; a code session writes its own dated section (what it did, its numbers as single roundings of committed files) and asks for a decision before the plan. [STUB] marks facts that only a person or a later record can supply.

Kinds of entry: D (decision), O (open question, with owner and date needed), C (standing concern, with the earliest task that answers it), status lines (a reading or a state, no number), A and R (answers and plan revisions a thread gave an agent), errata (corrections of the thread's own statements), and the closing packet of every companion thread.

D1 to D20 were taken on 2026-10-18 in the SymbiontOS Master Plan (v0.4, kept in the claude.ai Project as the design record). Their numbers are cited in code and documents and keep their meaning here. The repository's documents are the source of truth from the merge of this file on.

## Decisions

### 2026-10-18 (the Master Plan, confirmed by Max)
- D1. Build strategy: fresh install on a new 2 TB Samsung 970 EVO Plus swapped into the NucBox K9; the GandalfAI drive is pulled and stored untouched as the rollback. Reason: the product is the installer; the only proof it works is a fresh install. Status: confirmed.
- D2. Inference engine: llama.cpp `llama-server`, native systemd service under a dedicated user. Reason: IPEX-LLM (the engine of the reference build) was archived by Intel on 2026-01-28 with a security notice; llama-server has an authenticated API and a router mode. Status: confirmed.
- D3. GPU backend on the Intel iGPU: Vulkan by default; SYCL only if the K9 benchmark (T02) shows it clearly faster and correct. Status: confirmed, measured in T02.
- D4. Base OS of the box: Ubuntu Server 24.04.5 LTS with HWE, installed by the user from the official ISO. No ISO generation, ever. Status: confirmed.
- D5. Chat and RAG front end: Open WebUI, branding untouched, `WEBUI_NAME` the only knob, image digest-pinned at or above 0.12.3. Reason: the post-0.6.6 license clause. Status: confirmed.
- D6. Host-side GUI: thin Tauri 2 Symbiont Companion (installer, launcher, keys) plus the server-side Symbiont Console for all management. Status: confirmed.
- D7. Installer: Python 3 standard library only, idempotent phases, JSON-lines progress, state file. Status: confirmed.
- D8. Secrets: all generated per install; nothing hardcoded; gitleaks in CI. Status: confirmed.
- D9. License: Apache-2.0 for SymbiontOS code; THIRD_PARTY.md for components. Status: confirmed.
- D10. Instance names: Vault (air-gapped) and Studio (online). Status: confirmed.
- D11. Scope of v0.1.0: as the scope table of `docs/spec.md` §7.1; the Library ingest pipeline is in; Windows and macOS Companion builds, Tailscale, API keys, WireGuard and multi-user are out. Status: confirmed.
- D12. Host PC: Fedora Workstation; Fedora inside a Qubes OS AppVM is a Companion mode, not a requirement. Status: confirmed.
- D13. Companion platform: Linux only in v0.1 (Fedora first: RPM and AppImage). Status: confirmed.
- D14. Repository workflow: the existing `symbiont-os` repository under Max's account, private until release; feature branches merged by squash; public with full history on release day after a history-wide secret scan; design documents (the Master Plan, the GandalfAI guides, class material) never enter git. Status: confirmed; see D21 and D34 for the branch and merge mechanics.
- D15. Login without email: Vault and Studio sit behind an nginx login (username and password); nginx passes Open WebUI's trusted header with an internal, never-shown address; the Console uses the same username and password. Status: confirmed; address domain amended by D26.
- D16. Disk encryption: LUKS chosen in the Ubuntu installer; default unlock is remote over SSH at every boot (dropbear in the initramfs on the LAN address, passphrase entered in the Companion); TPM auto-unlock is the optional convenience mode. Status: confirmed.
- D17. Network scope: two machines, one Ethernet cable, the box as gateway (`appliance` mode); `server` mode is roadmap. Status: confirmed.
- D18. Logo: Max's Janus engraving is the brand image; an icon-size derivative is produced in T12. Status: confirmed; where the icon may appear is restricted by D27.
- D19. PDF engine of the Library: PaddleOCR-VL-1.6 two-stage pipeline (layout model on CPU in the VM, 0.9B recogniser on the host `llama-server` with `--mmproj`); Docling classic with CodeFormula as fallback; pandoc for TeX and EPUB sources. Status: confirmed, measured in T06.
- D20. Local Deep Research ships in Studio, default on; the Library splits books at H1 and keeps the whole-book file alongside. Status: confirmed.

### 2026-11-18 (planning thread "Strategy 1": the method, the re-baseline, the Session 0 sign-offs)
- D21. Method: the two-thread method of Max's project template kit v1.0 (2026-11-17) is adopted. Six documents in `docs/` are the record (STATUS, decision_log, spec, reference, TASKS, qc_checklist); one companion thread per code session; the code session works on `task/<id>` from `main`, plan mode first, and ends by opening one pull request with `gh pr create` and stopping; the companion thread reviews the plan (qc §B) and the pull request (qc §C) in its own clone and writes the closing packet as a docs-only pull request; Max merges. The planning protocol's intake and loop check are not repeated: the Master Plan served as the intake, Session 0 (PR #1) as the loop check. Reason: a four-week build with context resets needs a record that lives in files, and a gate that is the tests, the review and the merge, not the agent's report. Status: in force from this merge.
- D22. Schedule re-baseline: the 2026-11-15 deadline passed with nothing shipped (Session 0 had not been run). New dates: G1 2026-11-25, G2 2026-12-02, G3 2026-12-09, G4 (v0.1.0 public) 2026-12-13, hard stop 2026-12-17 (the day before Max's family arrives). Same sessions and gates as the Master Plan's Section 11, shifted by 30 days, Week 4 shortened by two days as buffer. Status: proposed; Max confirms with his blackout days (O1).
- D23. Installer phases are 00 to 12 as in the Master Plan's Section 4.1 (Section 5's "11_verify" was a typo); `verify/` is standard-library Python like the installer. Status: confirmed (Session 0 followed 4.1).
- D24. Preflight severities and schema additions: `root` is required and not waivable; `luks_root`, `ram`, `disk`, `os`, `arch_uefi`, `cpu_virt`, `nics`, `internet` are required and waivable through `preflight_waivers`; `tpm` is required only when `features.luks_unlock` is `tpm`, otherwise advisory; `gpu` and `iommu` are advisory unless the config names a backend; `network_mode` (only `appliance` in v0.1) and `preflight_waivers` are part of the config schema; `--phase preflight` runs without a config as the Companion's connection test and carries its report in the final progress event. Reason: reconciles Section 4.1 ("pass or waived"), Section 8 ("warns") and D16. Status: confirmed, as implemented in PR #1.
- D25. Credentials: `admin_username` matches `^[a-z0-9][a-z0-9._-]{0,63}$` (lowercase only; the same string is the Console login, the htpasswd user and the local part of the internal address); `admin_password` has at least 12 characters; the Companion's wizard enforces both before upload. Status: confirmed, implemented in PR #1 (`dcaadd8`); wizard side in T10.
- D26. Amends D15: the internal Open WebUI address is `<username>@vault.invalid` and `<username>@studio.invalid` (RFC 2606 reserved TLD, never resolvable) instead of `.local`. T06 verifies that Open WebUI's address validation accepts it; if it does not, T06 reports and a decision picks the fallback. Status: in force pending T06.
- D27. Amends D18: the Janus icon appears in the Symbiont Console, the Symbiont Companion and the release page only, never inside Open WebUI (the license forbids altering its branding, D5). The "profile picture" of the wizard is the user's own avatar, which is user content. Status: confirmed.
- D28. Password hashing for the Console: the installer stays standard-library only; phase 11 installs the Console's own virtual environment (argon2-cffi pinned) and runs `symbiont-console hash-password`, which reads the password from the secrets directory; the installer itself never hashes. Status: confirmed.
- D29. Disk layout: Ubuntu's guided LVM leaves most of a large disk unallocated; phase 01 extends the root logical volume and filesystem into the free volume-group space; no user action. Preflight counts the free VG space (as implemented in PR #1). Status: confirmed.
- D30. Vault offline models: the Docling models and the PP-DocLayout layout model are baked into the VM base image (phase 06, `virt-customize`) or shipped as a volume tarball over the isolated bridge; nothing inside the Vault downloads at first start. Status: confirmed; built in T05 and T06.
- D31. First contact: the Companion finds a fresh box over the direct cable by IPv6 link-local discovery (ICMPv6 echo to `ff02::1` on the interface facing the box, SSH banner probe of each responder, host-key fingerprint shown, user confirms); a typed address is the fallback for a host that is on the box's router network. Precondition: a fresh Ubuntu Server brings its second NIC up with a link-local address; `docs/install.md` tells the user to enable both NICs (DHCP) in the installer's network screen; T01b measures it on the real box. Reason: in `appliance` mode the user's PC has one cable, to a box that runs no DHCP server yet, so "enter the box's address" has no address the user could know. Status: confirmed; Companion side in T10, preflight check of both NICs being up in T03.
- D32. Development link: the USB-C Ethernet adapter in the dev qube `a10_SymbiontOS` carries `10.10.10.2/24` statically with no gateway (`/rw/config/rc.local`), so the box never becomes the qube's default route; before phase 02 has run, a fresh box is reached over the router at the DHCP address of its WAN port. Status: in force (configured 2026-11-17).
- D33. Config file handling: the loader refuses a `config.json` whose mode is not 600; `bootstrap.sh` creates `/opt/symbiont` (root, 0700) and moves the uploaded config into it, so the Companion never has to set SFTP permissions. Status: confirmed; bootstrap side in T10.
- D34. Branch and merge mechanics: task branches `task/<id>` and docs branches `docs/<date>-<what>` from `main`; squash merges (D14 stands) with `gh pr merge <n> --squash --delete-branch`; branch protection on `main` (pull request and green checks required) where the GitHub plan allows it (O3), otherwise by rule. Status: confirmed.
- D35. Timeline rule (Max's standing requirement): every closing packet and every handoff message to Max carries the timeline map: all planned tasks, the projected duration of each, dates, gates, and the next step marked. `docs/STATUS.md` §6 holds the current map and is rewritten with it. Status: in force.
- D36. Commit trailers: commits by Claude Code carry `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; Max chose it on 2026-11-17; CONTRIBUTING.md states in T12 that the code is developed with Claude Code under Max's direction and review. Status: confirmed.
- D37. Development tooling: `./.venv` at the repository root (gitignored) with `requirements-dev.txt` as the single source of pins for local use and CI. Status: confirmed, implemented in PR #1.

## Open questions

| id | question | owner | needed by | status |
|---|---|---|---|---|
| O1 | Confirm the re-baselined dates of D22 and name the blackout days (Thanksgiving, exams, commencement) | Max | 2026-11-19 | open |
| O2 | The vulnerability reporting address for SECURITY.md | Max | 2026-12-12 (before the release) | open |
| O3 | Does the GitHub plan allow branch protection on the private repository (GitHub Pro or Student Developer Pack)? Try the runbook command; a 403 means no | Max | 2026-11-19 | open |
| O4 | Availability of the first-time user (Max's girlfriend) for Gate 3 on 2026-12-09 | Max | 2026-12-05 | open |
| O5 | Whether a Panda PAU0F USB Wi-Fi adapter stays in the v0.1 reference setup as WAN failover (phase 02 keeps the `.link` rule either way) | Max | 2026-11-21 (before T03) | open |

## Concerns

| id | concern | answered by | status |
|---|---|---|---|
| C1 | Four weeks with Thanksgiving inside; a slip eats the Dec 13 release | the gates G1 to G4 of D22; the drop order of spec §7.1 | open |
| C2 | Vulkan on Meteor Lake slower than SYCL for dense 30B models, or producing wrong output (llama.cpp issue #19327 class) | T02 (benchmark with correctness check per backend) | open |
| C3 | The PaddleOCR-VL recogniser through `llama-server --mmproj` is too slow or too poor on the K9 iGPU for textbooks | T06 (Library quality gates and throughput) | open |
| C4 | Open WebUI rejects the trusted-header login, the `.invalid` address or auto-creation of the first admin | T06 | open |
| C5 | The Tauri webview is black in a Qubes AppVM (qubes-issues #9595) or the RPM does not run on a stock Fedora | T10, T11 | open |
| C6 | dropbear-initramfs cannot hold the LAN address before phase 02's netplan exists, or the unlock path fails without a keyboard | T03 | open |
| C7 | A fresh Ubuntu Server leaves the second NIC down, so link-local first contact (D31) has nothing to answer | T01b (measured on the box after the install) | open |
| C8 | GitHub Actions minutes on the private repository run out before release | status line: Linux-only jobs, checked at G2 | open |

## Sessions

Sections are appended below in the order they happen: `### <date> (Claude Code session: <id> on task/<id>, PR #<n>)` and `## Companion thread <id> (<date>): closing packet`.

### 2026-11-17 (Claude Code session: Session 0 on session-0, PR #1, squash-merged as 7df8688)
- Repository foundation per the Master Plan's Section 5: CLAUDE.md (Appendix B verbatim), Apache-2.0 license, SECURITY.md, CONTRIBUTING.md, CHANGELOG.md, THIRD_PARTY.md, issue templates; installer core (`progress.py`, `state.py`, `proc.py`, `config.py`, `templates.py`, `defaults.py`, `hw.py`, phase base and registry, `cli.py`); phase 00 preflight; placeholders 01 to 12; `docs/troubleshooting.md` gotcha register (38 entries); CI `lint.yml` (shellcheck, ruff, pytest, compose check, gitleaks). 17 commits plus one fix commit (`dcaadd8`, D25). Tests: 147 passed under `unittest` and pytest.
- Reviewed by the planning thread from the pushed branch (2026-11-17): CLAUDE.md byte-identical to Appendix B; action pins verified against upstream tags; 142 then 147 tests green in a fresh venv; ruff, shellcheck and the compose render check clean; a real preflight dry run in an Ubuntu 24.04 container failed cleanly on the expected checks. No fix needed beyond D25.
- Gaps the session reported and their resolutions: license (D9 applied), phase count (D23), LUKS and TPM severities (D24), config schema additions (D24), preflight before config (D24), disk thresholds (status: provisional floors in `defaults.py`, set in T02), argon2 (D28), D18 favicon (D27), Vault offline models (D30), username rules (D25), `.local` addresses (D26), `/opt/symbiont` ownership (D33), `verify/` language (D23), the 13 security layers (spec §10 enumerates them), optional phases (roadmap README only), gitleaks maintenance status (status line below).

## Companion thread Strategy 1 (2026-11-18): closing packet (method adoption, re-baseline, T01 handoff)
- **The review's record (PR #1, `dcaadd8` on `36d84c2`, squash-merged `7df8688` on 2026-11-17; 9 items, 1 fix)**: (1) layout equals Master Plan Section 5; (2) CLAUDE.md verbatim; (3) license text canonical (sha256 prefix `cfc7749b96f63bd3`); (4) THIRD_PARTY.md claims spot-checked, Open WebUI clause accurate; (5) CI pins resolve to their tags; (6) 147 tests green in a fresh venv under both runners; (7) ruff, shellcheck, compose render clean; (8) preflight dry run clean in a container; (9) gotcha register paraphrased, reference-build values only on marked lines. Fix: D25 (`dcaadd8`).
- **The look**: not applicable; Session 0 produced no measured number. The next look is T02's tokens per second against the reference build's 3.0 to 3.5 tok/s for a dense 32B model and 18 to 22 tok/s for a 3B-active MoE (`docs/reference.md`, rows `ref_build_tps_*`).
- **Records**: answers A1 to A4 of 2026-11-17 to the agent's four questions (compose: defer with a self-test fixture; gotcha register now; venv with pins; trailer included); plan approved without revision; fix request after the pull request: D25.
- **Errata**: the planning thread's reference-file list for Session 0 said "export the .docx to Markdown first" for a file that was already Markdown (no effect); the Master Plan's Section 5 phase count was wrong (D23).
- **Decisions**: D21 to D37 above.
- **Status lines**: gitleaks upstream is reported by the Session 0 agent as "security patches only"; not verified by this thread; revisit before T15. The Project's GitHub sync currently includes the whole repository; narrow it to `docs/`, `CLAUDE.md` and `README.md` when the Project's knowledge exceeds 1.5 of 2.0 MB.
- **Late inputs folded in**: Max's project template kit v1.0 (2026-11-17), read in full; adopted by D21 with the adaptations listed in `docs/qc_checklist.md` and CLAUDE.md "Method".
- **Timeline (D35)**: `docs/STATUS.md` §6; next step: Max merges this pull request, then T01 on `task/T01`.
- **Next**: T01 on `task/T01` from the merge commit of this pull request; handoff `docs/handoffs/handoff_2026-11-18_T01.md`, expectations `docs/handoffs/expectations_2026-11-18_T01.md`, kick-off prompt `docs/prompts/T01_claude_code.md`. TASKS: T00 done (PR #1, merged `7df8688`; the review 9 of 9, 1 fix).
