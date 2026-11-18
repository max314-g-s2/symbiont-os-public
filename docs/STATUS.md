# STATUS: SymbiontOS

Updated 2026-11-18 (T01b companion thread, closing packet; T01b done, T02 next). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `8b4088c`, the squash merge of PR #4 (the T01 closing packet), plus the docs pull request of the T01b closing packet. 215 tests green at `8b4088c`. T01b had no code session and no pull request of its own.
- T01b is done, by hand, on 2026-11-18: the reference build's drive is out of the box (D1 keeps it untouched as the rollback), the Samsung 990 Pro is the only NVMe in it, and Ubuntu Server 24.04.5 is installed with LUKS under the root volume (rows `k9_fresh_*` of `docs/reference.md`). The box is reached from the dev qube as `ssh symbiont-box` with `sudo -n` (row `box_ssh_alias`). Nothing of SymbiontOS is on it.
- What T01b measured: the kernel is `6.8.0-149-generic`, the GA series, so the HWE stack is not on the box (D42); 889532186624 bytes are free in the volume group, to the byte the value derived from the installer's source; the LAN port carries its link-local address once a cable is in, because it was set to DHCP by hand in the installer (C7 answered; finding 1 in `docs/install.md`); the ports have neither `ethtool -p` nor an LED device (O8); the Ubuntu installer brings Wi-Fi up without a terminal on the reference adapter (D40 stands); the boot waits two minutes for the network while the LAN port is empty; the dev qube's firewall hides the answers to a multicast ping (O9).
- Not recorded in T01b: the duration of the install (row `k9_install_minutes` is still a stub), the wordings of the screens that were not photographed (`docs/install.md`, "Findings of T01b"), the slot of the old drive and the label of the stored one.
- Decided in the T01b thread: T02 benchmarks on the HWE stack (D42), on a scratch volume of 300 GiB (D43), with llama.cpp v1.0.0 (D44), with model files from `ggml-org` or the publisher (D45), with the reference build's two chat models as controls for V2 (D46) and with a correctness criterion of 1 percent in perplexity plus ten known-answer prompts (D47); dates and gates are UTC (D48). O7 is closed.
- Hardware: the box's DC power socket is still corroded and was not cleaned (C9). A cut leaves the box at the passphrase prompt on its own screen.

## 2. Next step (in order)

1. Max: merge the docs pull request of the T01b closing packet.
2. Max: D39, the dev venv on Python 3.12 (the T01b handoff, item 1, describes the step; the command blocks stand in the T01b thread's hand-off message).
3. Max: open the T02 companion thread with `docs/prompts/T02_companion.md`, create `task/T02` from `main`, and start the code session with `docs/prompts/T02_claude_code.md`.
4. T02 (`docs/handoffs/handoff_2026-11-18_T02.md`): the script, the HWE stack and the scratch volume on the box, the downloads, the runs, the report, and the proposal for the backend and the manifest. Max types the passphrase after the reboot into the HWE kernel and allows `gh attestation verify` once.
5. The T02 thread: the review, the decision on backend and manifest, the floors, the scratch volume's fate, O8, and the T03 handoff.

## 3. Blockers

- None in the repository.
- Hardware (C9): the power socket of the box. T02's runs take hours; a cut ends a run and leaves the box at the passphrase prompt. The T02 script resumes a cut run; the contact cleaner is owed before the long runs.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- D39: the venv switch to Python 3.12 (Max, before T02 starts).
- For T02: the passphrase at the box after the reboot into the HWE kernel; the permission for `gh attestation verify`; a deoxidizing contact cleaner for the power socket (C9).
- Row `k9_install_minutes`: the duration of the install, from the installer's log on the box (block 9 of `docs/dev_link.md`, run by Max or by the T02 session as its first read-only step).
- O6: the root commit's author address: keep it public, or publish v0.1.0 from a new repository at T15 (Max, before the T15 handoff).
- O8: how the wizard confirms cable roles on a driver without `ethtool -p` (the T02 thread with Max, for the T03 handoff).
- O9: how the Companion learns the responders of its discovery in a Qubes qube (the T10 handoff thread with Max).
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 215 passed (269 subtests) at `8b4088c`, measured by the T01b companion thread in its own clone under Python 3.12.3 on 2026-11-18; the same 215 under `python -m unittest discover -s tests`. `ruff check .`, `ruff format --check .`, `shellcheck` on `*.sh` and `python scripts/check-compose.py` clean at the same commit. The dev qube's venv runs Python 3.14.10 until D39 is applied; CI runs 3.12.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows of T01 and T01b: T01's session took 1.8 hours (row `session_hours_t01` of `docs/reference.md`) and T01b 1.5 hours by hand (row `session_hours_t01b`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code + review | done (PR #3): 1.8 h measured, 3 h were projected | 11-18 | |
| docs PR | T01 closing packet, T01b handoff | T01 thread + Max merge | done (PR #4) | 11-18 | |
| T01b | drive swap, the installer's Wi-Fi test, fresh Ubuntu install, measurements (C7, D29, O8), access for T02 | Max + thread, by hand | done: 1.5 h measured, 3 h were projected | 11-18 | |
| docs PR | T01b closing packet, T02 handoff | T01b thread + Max merge | 0.25 h Max | 11-18 to 11-19 | |
| D39 | the dev venv on Python 3.12 | Max | 0.25 h | 11-19, before T02 | |
| T02 | engine benchmark on the HWE stack, controls for V2, backend and manifest proposal | Claude Code 4 h + Max 0.25 h (passphrase, permission) + review 1 h | 5.25 h plus machine time: 3 to 6 h of runs by the thread's estimate, and the downloads of about 175 GB | 11-19 to 11-21 | <- next |
| T03 | phases 01 to 03, unlock over SSH, Wi-Fi as the only uplink (D40) | Claude Code 4 h + review 1 h | 5 h; the Wi-Fi run is not yet in the estimate | 11-21 to 11-23 | |
| T04 | phases 04 and 05, engine and models | Claude Code 3 h + review 1 h | 4 h | 11-23 to 11-25 | G1 11-25 |
| T05 | phase 06 KVM | Claude Code 4 h + review 1 h | 5 h | 11-27 to 11-28 | |
| T06 | phase 07 stacks and login, phase 08 | Claude Code 4 h + review 1 h | 5 h | 11-28 to 11-29 | |
| T06b | symbiont-ingest, Library gates | Claude Code 4 h + batch runs + review 1 h | 5 h plus machine time | 11-29 to 12-01 | |
| T07 | phase 09 security layers | Claude Code 4 h + review 1 h | 5 h | 12-01 | |
| T08 | phase 10 air-gap, verify, phase 12, Console skeleton | Claude Code 4 h + review 1 h + Max 2 h (wiped-drive install) | 7 h | 12-02 | G2 12-02 |
| T09 | Symbiont Console complete | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-03 to 12-04 | |
| T10 | Symbiont Companion | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-05 to 12-06 | |
| T11 | Companion packaging, usability pass | Claude Code 3 h + review 1 h | 4 h | 12-07 | |
| T12 | documentation first full draft, icon | Claude Code 4 h + review 1 h | 5 h | 12-08 | G3 12-09 (first-time user, 2 h) |
| T13 | hardening from Gate 3 | Claude Code 4 h + review 1 h | 5 h | 12-10 to 12-11 | |
| T14 | generic-hardware dry run | Claude Code 2 h + review 0.5 h | 2.5 h | 12-11 | |
| T15 | release v0.1.0 | Claude Code 3 h + review 1 h + Max 1 h | 5 h | 12-12 to 12-13 | G4 12-13 |
| buffer | slack for slips (the Plan's S16) | | | 12-14 to 12-17 | hard stop 12-17 |

Remaining projection: 59 hours of Claude Code (T02 to T15), 14.5 hours of thread review, about 6.5 hours of Max's hands-on work (this merge, D39, the passphrase and the permission in T02, the wiped-drive install at G2, the first-time user test at G3, the release, and the merges), in the 25 days from 2026-11-18 to the release on 2026-12-13. Each code session has one companion thread. T01b came in a day inside its window and 1.5 hours under its projection; no date moves.
