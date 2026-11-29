# STATUS: SymbiontOS

Updated 2026-11-29 (the T06a session: built, measured and tried on the box; the pull request "T06a: the models at their own windows" waits for Max's check of the branch and his push). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `06fa265` (PR #20, part 2 of the T06 thread's closing packet). Built and merged: phases 00 to 08. Phases 09 to 12 are placeholders.
- T06a is built on `task/T06a` and goes to review: its session section in `docs/decision_log.md` holds the plan, the values set, what each phase did, the acceptance on the box, the trial and what is reported for the thread. The decisions the T06a thread took during the run (D108 to D120) come with its packet and are cited by number only. Nothing of the branch is pushed before Max's check.
- The engine as T06a leaves it: every model at the context length of its own file (fast, fast-vision and deep 262144 tokens; deep-moe 131072; the embedding model 32768; the reranker 40960), 2 slots per chat model and 1 per small server, the 8-bit cache, flash attention on, the fit off, 32 checkpoints per slot named; the router with `--timeout 2147483` (D114); the i915 request timeout off (D108); the router's wait for its render nodes without limit (D115, D117) and the GPU guard (D116); the prompt cache in RAM off and one chat model at a time, as before (D102).
- The memory sum (phase 05, `memory.py`) stands on the box's MemTotal and on the terms of D104 as D120 sets them: `HOST_RAM_BYTES` 1898258432, `VM_QEMU_RAM_BYTES` 600952832 (Vault) and 547041280 (Studio), VMs of 4 GiB, the manifest's bases, windows and checkpoints; the preflight's floor `MIN_RAM_BYTES` is 87217559264. On the reference box every chat model holds 2 slots; the smallest margin at 2 slots is deep-moe's, 10889519584 bytes.
- The stacks as T06a leaves them: both VMs at 4 GiB; nginx without a size check and with its read and send timeouts at 4611686018427387 s, nginx's own range; Docling's wait 604800 s; the session 24 hours; the whole-text number 322579 characters, from deep-moe's window. Ubuntu's automatic upgrades stay on and leave the kernel, libvirt, nftables and the GPU's user space to phase 01; needrestart restarts nothing on its own (D118, D119).
- The box at the last record (2026-11-29 16:08 UTC, `probe/marks-after-r58`): phases 00 to 08 in place on kernel 7.0.0-44, both VMs running their stacks, the engine's three units running since 2026-11-26 06:56:53 UTC. `run/all-r58` upgraded libsqlite3-0 (R59), and the further run changed nothing.
- Tried on the box (the trial, `docs/runs/2026-11-24_T06a/trial-*.json`): the decision log read whole by each chat model in the Vault (96936 to 110684 prompt tokens, 5899 s on fast to 50760 s on deep-moe); two chats at once; the engine's refusal above a window, idle and beside a busy request; 60 MiB through nginx; a request silent for longer than 600 s through nginx in each instance; a document under the whole-text number read whole and one above it through retrieval.
- Max's two steps: in stage 1 two questions at once, both answered; in stage 2 his look in the Vault, where the first chat answered both questions and the second, the decision log attached as a file, did not go out at once and answered one question of two (`max-step-2.txt`). The cause is the thread's to state.
- Reported for the thread and not decided (the session section's last items): the two defects of the driver's readings (A27 point 5), the probe's expected value that leaves out the checkpoints (R58 point 5), CLAUDE.md's "38 gotchas" where the register holds 40, and the sentences of `docs/spec.md` that T06a makes wrong (§8's floors and lineup, §10's engine layout, §15).
- Not verified, in those words: the cause of the file's question that was held in Max's look; the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03, a stop and start of the Studio's network with its bridge sockets; C13 to C15 in a browser; a web search in the Studio.
- Open questions: O11 (before T07), O9, O10 and O17 (before T10), O14 and O18 (before T12), O15 (before T14), O16 (before T15). Concerns open: C1, C3, C5, C8, C10 to C16, with C11 kept for v0.1 by D102, point 5.

## 2. Next step (in order)

1. Max: the check of the branch `task/T06a` at the head the session gives him, with the drafted pull request body at `~/symbiont-archive/t06a-pr-body.md`; then `git push -u origin task/T06a` from his terminal.
2. The session: `gh pr create` with that body, titled "T06a: the models at their own windows"; then it stops. It never merges.
3. The T06a thread: the review of the pull request and its closing packet with D108 to D120; Max's squash merge.
4. Then T06b, T06c, T07 and T08, in that order.
5. Gate 2 (2026-12-02) needs T06a, T06b, T07, T08 and one install from a wiped drive, run by Max; see section 6.

## 3. Blockers

- None for T06a's pull request. T06b waits for T06a by its dependency and for the five Library test documents, which are owed.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T06a's two reboots were unlocked over SSH from Max's terminal, and the engine, both VMs and both stacks came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- For T06a's pull request, from Max: his check of the branch and the push; his word on what the thread puts to him in its review.
- Max's word on decisions that are in force and his to overrule: D108 to D120 when the thread enters them; D98; the two clauses of spec §7.1 that cite D86; the twelve entries of `.gitleaksignore`; and from earlier packets D65, D67, the first line of D73, and D76.
- O17: whether Local Deep Research returns to v0.1 (before T10's handoff; earlier if it returns). O18: a contact address of the project for three of SearXNG's engines, or none (before T12).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git, by the day T06a is merged; his ruling on the formula model's licence, CDLA-Permissive-2.0 beside spec §8.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks the next task.
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`) and T03's to T06a's (`~/symbiont-archive/t03-fetched/` to `~/symbiont-archive/t06a-fetched/`), and Max's photographs of the usage panels: he keeps or deletes them; they never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 1203 passed (912 subtests) at the head of `task/T06a`, locally under the dev venv's CPython 3.12; 852 (568) at `main` (row `tests_at_main`); none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean. Shellcheck is not installed in the dev qube; the branch changes no shell file. CI runs on the pull request.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done or in review (rows `session_hours_t01` to `session_hours_t06` of `docs/reference.md`; T06a's span from the session's first message and the run folder's first and last record). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`), unless the row says otherwise. A session's span holds Max's waits. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| T03 | phases 01 to 03, unlock over SSH, Wi-Fi as the only uplink (D40) | Claude Code + Max (aliases, Wi-Fi file, one discover, one unlock, the cable twice, the push) + review | done (PR #10): 5.0 h from the session's start to the pull request and 5.5 h to the merge; 9 h were projected | 11-20 | |
| docs PR | T03 closing packet, D63 to D73, T04 handoff | T03 thread + Max merge | done (PR #11) | 11-20 | |
| T04 | phases 04 and 05: the engine in its own namespace (D68), the models, the lineup's rates under the shipped governor | Claude Code + Max (one unlock, the check and two pushes, the merge) + review | done (PR #12): 13.2 h from the session's start to the pull request and 13.8 h to the merge, 10.1 h of them two waits for Max; 7 h were projected | 11-20 | G1 11-25: met by the record on 11-20 |
| docs PR | T04 closing packet, D74 to D79, T05 handoff | T04 thread + Max merge | done (PR #13) | 11-20 to 11-21 | |
| T05 | phase 06 KVM: the two networks and VMs, the bridges' part of the ruleset, the engine's ports on the bridges (D78) | Claude Code + Max (the plan's approval, one answer, one block in the qube, one unlock, three runs of the check and the push, the merge) + review | done (PR #14): 9.5 h from the session's start to the pull request and 13.6 h to the merge, 5.3 h of them the thread's check before the push and Max's runs of it; 5 h were projected | 11-21 | |
| docs PR | T05 closing packet, D80 to D85, T06 handoff | T05 thread + Max merge | done (PR #15) | 11-21 | |
| docs PR | T06 quick-adds: D93 (the window is the model's own), D94 (no chosen limits), D95 (precision), D96 (a wait reports) | T06 thread + Max merge | done (PRs #16 and #17) | 11-22 | |
| T06 | phase 07 stacks and login, phase 08 by socket proxies (D82, D83), D92 | Claude Code + Max (four answers and the plan in three rounds passed on, two looks in the browser, one unlock, one run of the check and the push, the merge) + review | done (PR #18): 10.2 h from the session's start to the pull request and 10.8 h to the merge, 5.9 h of them between the first and the last record on the box; 5 h were projected | 11-21 to 11-22 | |
| docs PR | T06 closing packet, part 1: D86 to D92, D97 to D100, the review and the look, the thread's records | T06 thread + Max merge | done (PR #19): 63 minutes from its creation to the merge | 11-22 | |
| docs PR | T06 closing packet, part 2: D101 to D104, the rows T06a and T06c, the T06a handoff, expectations and prompts | T06 thread + Max merge | done (PR #20); begun on 11-22, 33.5 hours of pause while the thread's chat was out of tokens | 11-22 to 11-24 | |
| T06a | the models at their own windows, the 8-bit cache, a slot per request, no limit of ours on a request or a document, the VMs' memory, the ledger, the trial at the sizes of D100 | Claude Code + Max (the plan and the thread's answers passed on, two steps of his own, two unlocks, the check and the push, the merge) + review | in review: from the session's first message at 2026-11-24 01:33 UTC; on the box from 2026-11-24 04:08:00 to 2026-11-29 16:08:09 UTC (`commands.jsonl`); 10 h were projected and the box's hours were not | 11-24 to 11-29 | <- next (Max's check and push, the thread's review, the merge) |
| T06b | symbiont-ingest, the layout service and the models of D82, the projector files of D81, Library gates | Claude Code 5 h + batch runs + review 1 h | 6 h plus machine time | 11-30 to 12-02, three days later than before; it needs the five test documents by its start | |
| T06c | waits as reports (D96), the ledger completed | Claude Code 3 h + review 1 h | 4 h | 12-03 | |
| T07 | phase 09 security layers | Claude Code 4 h + review 1 h | 5 h | 12-04 | |
| T08 | phase 10 air-gap, verify, phase 12, Console skeleton | Claude Code 4 h + review 1 h + Max 2 h (wiped-drive install) | 7 h | 12-05 | G2 12-02: at risk |
| T09 | Symbiont Console complete | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-06 to 12-07 | |
| T10 | Symbiont Companion | Claude Code 6 h (two sittings) + review 1 h | 7 h | 12-08 to 12-09 | |
| T11 | Companion packaging, usability pass | Claude Code 3 h + review 1 h | 4 h | 12-10 | |
| T12 | documentation first full draft, icon | Claude Code 4 h + review 1 h | 5 h | 12-11 | G3 12-09: at risk |
| T13 | hardening from Gate 3 | Claude Code 4 h + review 1 h | 5 h | 12-13 to 12-14 | |
| T14 | generic-hardware dry run | Claude Code 2 h + review 0.5 h | 2.5 h | 12-14 | |
| T15 | release v0.1.0 | Claude Code 3 h + review 1 h + Max 1 h | 5 h | 12-15 to 12-16 | G4 12-13: at risk |
| buffer | slack for slips (the Plan's S16) | | | 12-17 | hard stop 12-17 |

T06a ran from 2026-11-24 to 2026-11-29 where 11-24 to 11-26 were projected: the box's own hours, which were not projected, were most of it (the trial's longest run alone, `trial/log-deep-moe` attempt 2, took 50760 s). The rows from T06b on shift by three days as a block, and with them T08 lands after Gate 2, T12 after Gate 3 and T15 after Gate 4; the buffer of the Plan's S16 shrinks to its last day, 12-17, the hard stop. Which rows move, shrink or go behind a gate (T06c is the row that D103 lets move behind Gate 2) is the thread's and Max's to decide; this map only shows the block shifted.
