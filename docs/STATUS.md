# STATUS: SymbiontOS

Updated 2026-11-18 (T01 companion thread, closing packet; T01 done, T01b next). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update.

## 1. Where things stand

- `main` is at `1391241`, the squash merge of PR #3 (T01), plus the docs pull request of the T01 closing packet. 215 tests green at `1391241`.
- T01 is done: the read-only capture script with its 62 tests, `docs/reference-build.md` (the redacted inventory and the fixture comparison), the `docs/install.md` draft, and the capture archive in the dev qube, outside the clone (252 files; Max checked its manifest again before the merge).
- What the capture showed beyond the expected counts: the K9's Ethernet ports are Realtek RTL8125 with the `r8169` driver (row `k9_nics_measured`), a driver without `ethtool -p` (O8); the reference build has a plain ext4 root without LVM or LUKS; the Secure VM held 41 upload files (O7).
- Decided in the T01 thread: the drive is a Samsung 990 Pro 1 TB (D38); the dev venv moves to Python 3.12 (D39, not yet applied); the WAN uplink is Ethernet or Wi-Fi, never both, and Wi-Fi alone is a release requirement (D40); the dev link has a keeper (D41, `docs/dev_link.md`). O1 to O5 are closed and the gates of D22 stand.
- Hardware: the reference build still runs on the old drive; the 990 Pro is not installed (T01b). The box's DC power socket is corroded and can cut power when the cable is turned (C9).

## 2. Next step (in order)

1. Max: merge the docs pull request of the T01 closing packet, then open the T01b companion thread with `docs/prompts/T01b_companion.md`.
2. T01b (Max with that thread; `docs/handoffs/handoff_2026-11-18_T01b.md`): the archive backup, the ISO on the stick, the old box shut down, the drive swap, the installer's Wi-Fi test, the install per `docs/install.md`, the measurements, access for T02.
3. The T01b thread: its docs pull request with the measured rows of `docs/reference.md`, the stumbles of `docs/install.md`, and the T02 handoff, expectations and kick-off prompt.
4. T02: the engine benchmark on the fresh box, after the HWE stack is on it (status line 1 of the T01 closing packet).

## 3. Blockers

- None in the repository.
- Hardware (C9): the power socket of the box. From T01b on a cut leaves the box at the passphrase prompt on its own screen; handoff item 3 of T01b cleans the contact.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- O6: the root commit's author address: keep it public or rewrite the history (Max, before T02 starts).
- O7: what happens to the archive's copies of the reference build's documents in the dev qube (Max, in T01b).
- O8: how the wizard confirms cable roles on a driver without `ethtool -p` (the T03 handoff thread with Max).
- D39: the venv switch to Python 3.12 (Max, between tasks, before T02).
- For T01b: the USB Wi-Fi adapter, the Wi-Fi network's name and password at the box, a deoxidizing contact cleaner; exam and commencement dates when they are known.
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file.
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 215 passed at `1391241`, measured by the T01 companion thread in its own clone under Python 3.12.3 on 2026-11-18; the same 215 under `python -m unittest discover -s tests`. `ruff check .`, `ruff format --check .`, `shellcheck` on `*.sh` and `python scripts/check-compose.py` clean at the same commit. The dev qube's venv runs Python 3.14.10 until D39 is applied; CI runs 3.12.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except T01's row: its session took 1.8 hours (row `session_hours_t01` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). Dates shift as a block when a session slips; the gates are hard (D22, confirmed by Max on 2026-11-18). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code + review | done (PR #3): 1.8 h measured, 3 h were projected | 11-18 | |
| docs PR | T01 closing packet, T01b handoff | T01 thread + Max merge | 0.25 h Max | 11-18 | |
| T01b | drive swap, the installer's Wi-Fi test, fresh Ubuntu install, measurements (C7, D29, O8), access for T02 | Max 2.5 h + thread 0.5 h | 3 h | 11-18 to 11-19 | <- next |
| T02 | engine benchmark, backend and manifest proposal | Claude Code 4 h + box time (downloads, runs) + review 1 h | 5 h plus machine time | 11-19 to 11-21 | |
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

Remaining projection: 59 hours of Claude Code (T02 to T15), 15 hours of thread time, about 8.5 hours of Max's hands-on work (merges, the drive swap and install, the wiped-drive install at G2, the first-time user test at G3, the release), in the 25 days from 2026-11-18 to the release on 2026-12-13. Each code session has one companion thread; T01b has one without a code session, and that thread writes the T02 handoff.
