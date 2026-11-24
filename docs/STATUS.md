# STATUS: SymbiontOS

Updated 2026-11-23 (part 2 of the T06 companion thread's closing packet: O19 and O20 are closed, D101 to D104 are entered, T06a is ready with its handoff). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `eee905f` (PR #19, part 1 of the T06 thread's closing packet), on `6986417` (PR #18, "T06: installer phases 07 and 08"). Built and merged: phases 00 to 08. Phases 09 to 12 are placeholders.
- T06 is done and reviewed: 13 of 13 acceptance items, no fix; item 9 as D86 amends it (two ports). Its record, the look and the thread's errata are in the two closing sections of the T06 companion thread in `docs/decision_log.md` and under `docs/runs/2026-11-22_T06/thread/`.
- Phases 07 and 08 as built (`docs/architecture.md`): per VM one compose project under `/opt/symbiont/stack`; nginx is the only service with a published port and admits a request with the valid Basic pair or with a session Open WebUI confirms (D88); Open WebUI shares its network with nginx alone (D91) and reaches Docling, SearXNG (Studio) and the engine's three ports through nginx (D87); every image pinned by its amd64 manifest digest (D80), carried into the Vault, which pulls nothing; one profile per chat tier in the legacy function calling (D92); the Vault's port 3000 and the Studio's 3001 on the LAN address by socket proxies with no rule (D83). Local Deep Research is left out (D86, O17).
- The box as T06 left it (2026-11-22, 06:30 UTC): phases 00 to 08 in place, both VMs running their stacks, both instances answering through their ports; after a reboot and the unlock everything comes back by itself. The engine still runs with a context of 8192 tokens shared by four slots and a 16-bit cache, and Open WebUI's session lasts 12 hours. No thread and no session has run anything on the box since.
- Decided and not built, all for T06a: the window of every model is the model's own (D93); no limit without a source in the real world (D94); the cache at 8 bits with flash attention on (D95); the session of 24 hours (D97); bigger documents the Library's way, where bigger is what does not fit the window of the chat's model beside the conversation (D99, D101); a slot for every request at once with the whole window each, the prompt cache in RAM off, one chat model at a time, one engine for both instances in v0.1 (D102). Decided for T06c: the waits of our own procedures as reports (D96, D103).
- T06a is the next task (`docs/handoffs/handoff_2026-11-22_T06a.md`). It runs on the box in two stages with a stop between them: stage 1 measures the windows, the slots, the 8-bit cache and what the VMs use; the T06a thread and Max turn its report into values (D104); stage 2 builds with them and tries the product at the sizes of D100.
- What the box's records give for it, as arithmetic from figures at 8192 tokens and no measurement (row `t06a_memory_sums`): beside VMs of 12 GiB, 64.89 GiB are left for one chat model; `fast` needs 30.78 GiB with four slots and `deep` 53.70; for `deep-moe` two ways of counting disagree, 7.64 GiB to spare with one slot or 0.62 GiB short. The box decides.
- What the T06 thread measured in its workspace for it, on a stand-in and not on the box (rows under "Inputs of T06a" of `docs/reference.md`): with an explicit slot count the pinned server gives each slot the model's own window; a window that is not named can be lowered at the load without an error line; a named window that the memory does not hold is not refused at the load; one request of 7822 tokens was read 7.13 times as slowly through the 8-bit cache as through the 16-bit cache. On the manifest's own reranker model, the one model of the lineup the workspace holds with an output over the vocabulary, the 8-bit cache adds a mean KL divergence of 0.0124 nats at chunks of 512 tokens, where D49 allows a tier of weights 0.01, and moves one of four relevance scores from 0.815 to 0.690. Each chat model is measured on the box in T06a's stage 1 before the 8-bit cache is built on, and the figures go to Max.
- The sizes of the representative uses in each chat model's own tokens (row `d100_sizes_own_vocabularies`): the decision log 89684 to 102534; the material of a pull request's review 182009 to 215771, which exceeds the window of `deep-moe`; a closing packet's reading and writing together exceed every window of the lineup.
- Seen on the box and open: a request of the Vault reused tokens that a request of the Studio had left in the engine (C11); kept for v0.1 by Max's word (D102, point 5).
- Not verified, in those words: everything of D93 to D104 on the box; whether the Vault's Docling conversion overlapped the second cell of T06, and so the rate and the memory under a conversion; the page's renewal of a session in Max's browser; C13, C14 and C15 on the box or in a browser; the page's switch between a file's whole text and retrieval in a browser; Tether's part of the page; the reranker's rate on the box; a web search in the Studio; everything earlier sessions left unverified (the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03, a stop and start of the Studio's network with its bridge sockets).
- Open questions: O11 (before T07), O9, O10 and O17 (before T10), O14 and O18 (before T12), O15 (before T14), O16 (before T15). O19 and O20 are closed. Concerns open: C1, C3, C5, C8, C10 to C16.

## 2. Next step (in order)

1. Max: the squash merge of this pull request. D101 to D104 are in force with it unless he says otherwise.
2. Max: the T06a companion thread, opened with `docs/prompts/T06a_companion.md`; then the branch `task/T06a` from the new `main` and the session with `docs/prompts/T06a_claude_code.md`.
3. T06a: the plan and its review; stage 1 on the box; Max's choices on its report; stage 2 with the trial; the pull request.
4. Then T06b, T06c, T07 and T08, in that order.
5. Gate 2 (2026-12-02) needs T06a, T06b, T07, T08 and one install from a wiped drive, run by Max; T06c before it if the calendar holds.

## 3. Blockers

- None. T06b waits for T06a by its dependency and for the five Library test documents, which are owed.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T06's reboot was unlocked over SSH from Max's terminal, and the engine, both VMs and both stacks came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- In T06a, from Max: his choices after stage 1's report, each put to him with the box's figures (the 8-bit cache where it costs time; the VMs against a window; which runs of the trial are made); two questions at the same moment in both instances in stage 1; his look in the browser in stage 2; one unlock.
- Max's word on decisions that are in force and his to overrule: D101 to D104 of this packet; D98 (the thread's call under his condition; his preference is the measurement); the two clauses of spec §7.1 that cite D86; the twelve entries of `.gitleaksignore`; and from earlier packets D65 (the governor), D67 (the history of PR #10 stays), the first line of D73, and D76.
- O17: whether Local Deep Research returns to v0.1 (before T10's handoff; earlier if it returns). O18: a contact address of the project for three of SearXNG's engines, or none (before T12).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git, by the day T06a is merged; his ruling on the formula model's licence, CDLA-Permissive-2.0 beside spec §8.
- O16: whether the message of `1e12e94`, which carries the two tokens of T03's finding F1, stays as it is (the thread's input: keep).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks the next task.
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube, T02's (`~/symbiont-archive/bench-2026-11-k9-fetched/`) and T03's to T06's (`~/symbiont-archive/t03-fetched/` to `~/symbiont-archive/t06-fetched/`), and Max's photographs of the usage panels: he keeps or deletes them; they never enter the repository.
- Exam and commencement dates when they are known (C1).
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 852 passed (568 subtests) on `main` at `eee905f`: CI under CPython 3.12.16 (job 137166347214); none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean, shellcheck clean, `docker compose config` green on both stack templates in CI, the scanner's job green (row `tests_at_main`). This pull request changes documents only; the suite, with the shape tests of the documents, passes at its head with the same count, and the scanner at CI's version finds no leak on the branch.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows marked done (rows `session_hours_t01` to `session_hours_t06` of `docs/reference.md`). Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`), unless the row says otherwise. A session's span holds Max's waits. Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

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
| docs PR | T06 closing packet, part 2: D101 to D104, the rows T06a and T06c, the T06a handoff, expectations and prompts | T06 thread + Max merge | this pull request; begun on 11-22, 33.5 hours of pause while the thread's chat was out of tokens | 11-22 to 11-23 | <- next (Max's merge) |
| T06a | the models at their own windows, the 8-bit cache, a slot per request, no limit of ours on a request or a document, the VMs' memory, the ledger, the trial at the sizes of D100 | Claude Code + Max (the plan passed on, two questions in stage 1, his choices on the stage report, his look in stage 2, one unlock, the check and the push, the merge) + review | 10 h of the session's and the thread's own work, [assumed] from T06's measured span with a stage report and a revision added; the box's own hours are not projected, because no rate at these depths is measured | 11-24 to 11-26 | |
| T06b | symbiont-ingest, the layout service and the models of D82, the projector files of D81, Library gates | Claude Code 5 h + batch runs + review 1 h | 6 h plus machine time | 11-27 to 11-29, two days earlier than before; it needs the five test documents by its start | |
| T06c | waits as reports (D96), the ledger completed | Claude Code 3 h + review 1 h | 4 h | 11-30 | |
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

Remaining projection after part 2: 52 hours of Claude Code (T06a to T15, 8 of them T06a's), about 12.5 hours of thread review, the box's own hours in T06a, which are not projected, and Max's hands-on work (the merges, his steps and choices inside the sessions, the wiped-drive install at G2, the first-time user test at G3, the release), in the 20 days from 2026-11-23 to the release on 2026-12-13. Of the six days that T06 gained (11-23 to 11-28), one went into the pause of this packet; the two tasks that D93 to D97 added, T06a and T06c, and T06b's earlier start use the rest. From T07 on the windows are as they were, and nothing is left of that slack. If T06a's hours on the box push it past 11-26, the rows down to T08 shift with it and Gate 2 is at risk; T06c is the row that can move behind Gate 2 (D103). Measured sessions so far ran 1.8 to 13.2 hours from their start to the pull request where 3 to 9 were projected, the box's steps and Max's waits included, so the rows below T06 are more likely too short than too long.
