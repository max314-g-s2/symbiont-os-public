# STATUS: SymbiontOS

Updated 2026-11-20 (the T03 code session: phases 01 to 03 built and run on the K9; its pull request "T03: installer phases 01 to 03" is in review). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `e2581b0`, the squash merge of PR #9 (the T02 thread's quick-add, D62). The branch `task/T03` carries T03 in the commits its pull request lists; with it 451 tests pass (322 subtests), the 303 of `main` plus 148.
- T03 built (`docs/architecture.md`, phases 00 to 03):
  - Phase 01: dpkg repair, `apt-get update`, the upgrade with new packages, the HWE stack, the Vulkan packages and `wpasupplicant`, the purge of snapd and `ubuntu-server-minimal` with a pin, sysctl, the governor, the account `symbiont-llm` in render and video, the root volume grown into its volume group (D29). Every package step is simulated first and stops on a removal the plan does not name.
  - Phase 02: the cable roles by function (D55), every file checked by its own tool first, the nftables base ruleset, the Wi-Fi adapter's stable name `symwifi0`, netplan with optional stanzas, the LAN's carrier drop-in, dnsmasq held back at boot until the LAN has its address, Unbound on 127.0.0.1:5353, systemd-resolved masked, `resolv.conf` immutable.
  - Phase 03: dropbear in the initramfs on the LAN address with the key of `features.unlock_pubkey` (D59), restricted to `cryptroot-unlock`; a boot script that removes the initramfs's netplan file for the LAN; the host-key fingerprints kept for the install report; the TPM path rendered and stopped at its enrolment (O10).
  - `defaults.py`: the two values of D54 and the defaults of D60, each with value and source in the decision log's T03 section and in `docs/reference.md`. The config gains `features.unlock_pubkey` only.
  - `scripts/dev_install.py`: the dev driver over SSH with its committed list of 86 steps.
  - The fixtures of the K9 are captures of the box as T02 left it (`installer/tests/fixtures/README.md`).
- What ran on the box on 2026-11-20 from 03:59:55 to 06:31:00 UTC (`docs/runs/2026-11-20_T03/commands.jsonl`, 105 record lines):
  - Cabled: phases 00 to 03 done; the second run gave 00 done, 01 to 03 "already in place, nothing to do", 04 "not implemented yet".
  - The reboot: 25 s after the reboot command the initramfs answered on the LAN address with `ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q`, the fingerprint phase 03 reported; Max unlocked from his own terminal (C6 answered on the K9). After the boot the default route is on the WAN and the second run repeats.
  - Wi-Fi as the only uplink (D40): the first attempt stopped at the adapter's rename; after the fix (`udevadm control --reload` before the trigger) phase 02 gave the box its default route on `symwifi0` and name resolution, and phases 00 to 03 report done. Back on the cable, phase 02 gave the route back to the wired port and removed the link file.
- The box as T03 leaves it, for T04:
  - Ubuntu Server 24.04.5 booted on `7.0.0-43-generic`; the GA kernels `6.8.0-149` and `6.8.0-151` installed beside it.
  - Packages: snapd and `ubuntu-server-minimal` purged; dnsmasq, Unbound, nftables, wpasupplicant and dropbear-initramfs installed; 11 systemd packages kept back by Ubuntu's phasing.
  - The root volume at 996906369024 bytes, the volume group with no free extent; the governor `performance` (T02 measured under `powersave`; the T03 thread carries the rates under this governor into the T04 handoff, A3).
  - LAN `enp170s0` at 10.10.10.1/24 with the pool 10.10.10.50 to 10.10.10.150; WAN `enp171s0` by DHCP; the roles in `/var/lib/symbiont/network.json`, the initramfs host keys in `unlock.json`; the installer's netplan file in `/var/lib/symbiont/network-backup/`.
  - The dev tree at `/opt/symbiont/tree` (the commit of the phase 02 fix) and the dev `config.json` (no wifi key) under `/opt/symbiont`, root only (D33).
  - Reached as `ssh symbiont-box` (the router side, O11) and `ssh symbiont-box-lan`; the initramfs as `symbiont-box-unlock`.
- Open for later tasks: O10, O11, O12 and C10 as in the T02 thread's packet. Reported by T03 for the thread, not decided: the list in the decision log's T03 section.

## 2. Next step (in order)

1. Max: review the branch, then `git push -u origin task/T03`; the code session opens the pull request and stops.
2. The T03 thread: the review of the pull request, the findings of the session's section in `docs/decision_log.md`, O12 with Max, and the T04 handoff (with the rates under the `performance` governor, A3).
3. Max: the squash merge, then `git switch main && git pull` and the test run in the dev qube; 451 passed is the line to expect.

## 3. Blockers

- None.
- Hardware (C9): after a power cut the box waits for its passphrase in the initramfs; since T03 the unlock works over SSH on the LAN from Max's terminal, without the box's keyboard.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- The T03 thread's review of the pull request and its answers to the findings of the session's section.
- O12: how phase 04 keeps the engine's instances behind the key (the T03 thread with Max, for the T04 handoff).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`) and T03's (`~/symbiont-archive/t03-fetched/`): Max keeps or deletes them; they hold the login, the host name, MAC and IP addresses and the box's disk identifiers and never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 451 passed (322 subtests) at the head of `task/T03`, in the dev qube under Python 3.12.16 (row `python_dev`) on 2026-11-20; 303 at `main` (row `tests_at_main`) plus 148 new. `ruff check .` and `ruff format --check .` clean. No test was deleted, skipped or marked as expected to fail. CI on the pull request is read by Max before the merge.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows of T01, T01b and T02 (rows `session_hours_t01`, `session_hours_t01b` and `session_hours_t02` of `docs/reference.md`) and the times of T03's steps on the box, read from its command record. Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code + review | done (PR #3): 1.8 h measured, 3 h were projected | 11-18 | |
| docs PR | T01 closing packet, T01b handoff | T01 thread + Max merge | done (PR #4) | 11-18 | |
| T01b | drive swap, the installer's Wi-Fi test, fresh Ubuntu install, measurements, access for T02 | Max + thread, by hand | done: 1.5 h measured, 3 h were projected | 11-18 | |
| docs PR | T01b closing packet, T02 handoff | T01b thread + Max merge | done (PR #5) | 11-18 | |
| D39 | the dev venv on Python 3.12 | Max | done | 11-18 | |
| docs PR | T01b quick-add: O6, D39, block 9 | T01b thread + Max merge | done (PR #6) | 11-18 | |
| T02 | engine benchmark on the HWE stack, controls for V2, backend and manifest | Claude Code + Max (passphrase, permission, pushes) + review | done (PR #7): 10.1 h from the session's start to the pull request and 25.7 h to the merge, 11.2 h of them steps on the box | 11-18 to 11-19 | |
| docs PR | T02 closing packet, D49 to D61, T03 handoff | T02 thread + Max merge | done (PR #8) | 11-19 to 11-20 | |
| PR | T02 quick-add: one test freed from the calendar, D62 | T02 thread + Max merge | done (PR #9) | 11-20 | |
| T03 | phases 01 to 03, unlock over SSH, Wi-Fi as the only uplink (D40) | Claude Code + Max (aliases, Wi-Fi file, one discover, one unlock, the cable twice, the push) + review 1.5 h | in review: the steps on the box ran from 03:59:55 to 06:31:00 UTC on 11-20 (2.5 h, the waits for Max included); the session's hours are the thread's to record; 9 h were projected | 11-20 to 11-23 | <- next |
| T04 | phases 04 and 05, engine and models | Claude Code 3 h + review 1 h; the models download in about 0.7 h | 4.7 h | 11-23 to 11-25 | G1 11-25 |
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

Remaining projection after T03: 51 hours of Claude Code (T04 to T15), 12.5 hours of thread review plus T03's review, about 6.5 hours of Max's hands-on work (the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 23 days from 2026-11-20 to the release on 2026-12-13. Each code session has one companion thread. T03's steps on the box ended on its window's first day, so T04 can start once the pull request is merged; no gate moves.
