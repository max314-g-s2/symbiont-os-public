# STATUS: SymbiontOS

Updated 2026-12-03 (the first P1 companion thread: its quick-add 10 after its interim closing packet; P1 goes on in a second thread, D148). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `b1091d9` (PR #34, the first P1 thread's interim closing packet) plus this docs pull request, its quick-add 10: the borders of one diagram of the planning document aligned at Max's request (D149). Built and merged: phases 00 to 08, with T06a's changes to phases 01 and 03 to 07. Phases 09 to 12 are placeholders.
- P1 (D130 to D135): the repository opens to the public as work in progress, as a second repository, `symbiont-os-public` (D139), which receives `main` alone by Max's push after a merge that he releases; `max314-g-s2/symbiont-os` stays private, keeps its name and stays the place of all work (D131). Nothing is public yet. The first P1 thread did items 1 to 6 of `docs/handoffs/handoff_2026-11-30_P1.md` (PRs #25 to #33): the old build's values collected in the thread and, by Max, in the qube; `main`'s whole history searched by value and by shape; six publication-safe documents under `docs/reference-build-documents/` (D133, D136, D143, D146); the earlier name replaced at the head, where no line holds it (D135); the README by state, with SECURITY.md and CONTRIBUTING.md set against two repositories (D147). It closed by Max's ruling of 2026-12-03 (D148). A second thread does items 7 to 11: the check for a push to the public repository, the review by a fresh thread, the first push, the article, the closing packet.
- What the searches of `main`'s history found (the sections "Companion thread P1" of the decision log): no credential, no hardware address and no host name of a machine of the old build in any commit; of mail addresses of persons, the root commit's author address, which stays (D137), and the contact address of SECURITY.md. Kept by decision and public with the first push: the message of `1e12e94` with the two tokens of T03's finding F1 (D138); the fingerprints of the initramfs host keys, recorded since T03; 17 commit messages with links to ten Claude Code sessions, each of which Max checked as Private (D144). The history keeps the earlier name and one reference to a private person (D135, D146).
- The public repository's settings, to be made by Max in the steps of the first push before it is public (D147): pull requests off, issues for collaborators only, GitHub's private vulnerability reporting enabled beside the mail address of SECURITY.md. Open and his: what Actions does there.
- The review of PR #21: 13 of 14 acceptance items pass, 3 fixes (R60). Item 6 does not hold as written with a slot busy: the pinned engine refused a request above the window after 1169.5 s (O21). The record: `docs/runs/2026-11-24_T06a/thread/review_pr/review_record_pr21.md`.
- The engine as T06a leaves it: every model at the context length of its own file (fast, fast-vision and deep 262144 tokens; deep-moe 131072; the embedding model 32768; the reranker 40960), 2 slots per chat model and 1 per small server (D110), the 8-bit cache, flash attention on, the fit off, 32 checkpoints per slot named (D111); the router with `--timeout 2147483` (D114); the i915 request timeout off (D108); the router's wait for its render nodes without limit (D115, D117) and the GPU guard (D116); the prompt cache in RAM off and one chat model at a time, as before (D102).
- The memory sum (phase 05, `memory.py`) stands on the box's MemTotal and on the terms as D120 sets them: `HOST_RAM_BYTES` 1898258432, `VM_QEMU_RAM_BYTES` 600952832 (Vault) and 547041280 (Studio), VMs of 4 GiB; the preflight's floor `MIN_RAM_BYTES` is 87217559264. On the reference box every chat model holds 2 slots; the smallest margin at 2 slots is deep-moe's, 10889515488 bytes by the box's own last run.
- The stacks as T06a leaves them: both VMs at 4 GiB; nginx without a size check and with its read and send timeouts at 4611686018427387 s; Docling's wait 604800 s; the session 24 hours; the whole-text number 322579 characters. Ubuntu's automatic upgrades stay on and leave the kernel, libvirt, nftables and the GPU's user space to phase 01; needrestart restarts nothing on its own (D118, D119).
- The box at the last record (2026-11-29 16:08 UTC): phases 00 to 08 in place on kernel 7.0.0-44, both VMs running their stacks, the engine's three units running since 2026-11-26 06:56:53 UTC. Nothing ran on the box after that record.
- Tried on the box: the decision log read whole by each chat model (96936 to 110684 prompt tokens, 5899 s on fast to 50760 s on deep-moe); two chats at once; the engine's refusal above a window; 60 MiB through nginx; a request silent for longer than 600 s; a document under the whole-text number read whole and one above it through retrieval. Not tried: a request that fills a window (D113).
- Max's look of stage 2: the second chat's file hung in the page after a reload while the box had finished its intake (C17); the remedy is to remove the item and attach the file again.
- Not verified, in those words: a request that fills a window; the backend `cpu` and the `cuda` stop on a box, the optional entry `qwen3-32b`, the Wi-Fi-only boot and the forwarding path of T03, a stop and start of the Studio's network with its bridge sockets; C13 to C15 in a browser; a web search in the Studio; the cause of deep-moe's uneven time per batch (C22).
- For T06b, read at the sources on 2026-11-30 and run nowhere (the rows under "Inputs of T06b" of `docs/reference.md`): the Library's recogniser with its projector, the projector of `fast-vision` (D123), the layout model and the formula model, each with its revision, size and sha256. The engine's pin knows the recogniser's architecture and both projector types; the recogniser's own window is 131072 tokens. It becomes a fourth process of the engine (D124), and the task's values are set after a measuring stage, as T06a's were (D125). The specification carries what T06a built (D122). Max's answers of 2026-11-30 on it: the formula model ships (D128), V4's samples per document and engine (D129). T06b runs after P1 (D132).
- Owed by P1 beyond its five open items: the public locators of D134, point 4 (rows of `docs/reference.md` whose locator is a Project document gain the publication-safe version). Not verified: whether a "#N" of a commit title becomes a link in the public repository.
- Open questions: O11 (before T07), O21 (before T09), O9, O10 and O17 (before T10), O14 and O18 (before T12), O15 (before T14). O16, O26 and O27 are closed (D138, D139, D137). Concerns open: C3, C5, C8, C10 to C25, with C11 kept for v0.1 by D102, point 5.

## 2. Next step (in order)

1. Max: the merge of this docs pull request (the first P1 thread's quick-add 10).
2. Max: the second P1 companion thread from `docs/prompts/P1_companion_2.md`, with the five values that stay in the chat.
3. P1, items 7 to 11, as `docs/handoffs/handoff_2026-11-30_P1.md` has them and with what `docs/handoffs/handoff_2026-12-03_P1.md` adds: the check for a push to the public repository, tested before Max runs it; the review by a fresh thread; the first push by Max with the settings of D147; the article; the closing packet with the T06b packet refreshed.
4. Then T06b: its companion thread from `docs/prompts/T06b_companion.md`; with its block, Max's five test documents into one folder of the qube under their class names; the branch `task/T06b` from `main` after P1 and the code session from `docs/prompts/T06b_claude_code.md`.
5. Then T06c, T07 and T08, in that order.

## 3. Blockers

- T06b waits for P1, by Max's order (D132), and for the five Library test documents, which are owed.
- Hardware (C9, closed): after a power cut or a reboot the box waits for its passphrase in the initramfs; T06a's two reboots were unlocked over SSH from Max's terminal, and the engine, both VMs and both stacks came back by themselves.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- For P1, second thread: the five values that stay in the chat, given again in its kick-off; his runs of the check in the qube; his word on Actions in the public repository; the public repository itself, with the settings of D147; where the article is posted and in which form.
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git and named by class alone; and his look at the gates, 160 looks at equations and 20 at paragraphs (D129). Helpful and not owed: the session's `a29_report.md`, `r57_report.md` and `r58_report.md` (C22).
- Max's word on decisions that are in force and his to overrule: D105 to D126, D128 and D129; the design of the public push and of its check in D131, and points 2 to 4 of D134; D98; the two clauses of spec §7.1 that cite D86; the 14 entries of `.gitleaksignore`; and from earlier packets D65, D67, the first line of D73, and D76.
- O21: whether the product refuses a request above a window earlier than the engine does when a slot is busy (before T09's handoff).
- O17: whether Local Deep Research returns to v0.1 (before T10's handoff). O18: a contact address of the project for three of SearXNG's engines, or none (before T12).
- Three answers the T03 thread asked Max for and did not get (`docs/install.md`, "Findings of T03", item 5); none blocks the next task.
- O14: a CUDA archive pinned unseen, or no CUDA path in v0.1 (the T12 handoff thread with Max).
- O11: whether v0.1 accepts SSH from the router's side (the T07 handoff thread with Max).
- O9 and O10: the Companion's discovery in a Qubes qube, and the TPM enrolment's passphrase (the T10 handoff thread with Max).
- The unredacted originals in the dev qube (`~/symbiont-archive/bench-2026-11-k9-fetched/`, `~/symbiont-archive/t03-fetched/` to `~/symbiont-archive/t06a-fetched/`), the session's backup refs of the two rewrites in the qube's clone (`refs/original/` and `refs/original-r60/`), and Max's photographs: he keeps or deletes them; they never enter the repository and are never pushed.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 1203 passed (912 subtests) on the head of PR #34, whose tree is that of `main` at `b1091d9`, and again on this pull request's head, by the thread's runs under CPython 3.13.18 with the pinned tools; none skipped, deleted or marked as expected to fail. `ruff check .` and `ruff format --check .` clean. CI on `b1091d9`: both jobs succeeded.

## 6. Timeline map (D35; rewritten with every update)

Measurement for the rows marked done (rows `session_hours_t01` to `session_hours_t06` of `docs/reference.md`; T06a's span from the session's first message and the run folder's first and last record). Every other effort is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`), unless the row says otherwise; T06a exceeded that assumption several times over, so each is a lower bound. A session's span holds Max's waits. Since D130 a step that is not done has no date: no gate, no hard stop and no release date carries one. The next step is marked "next" in the last column.

| step | what | who | projected effort | done on (2026) | gate |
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
| T06a | the models at their own windows, the 8-bit cache, a slot per request, no limit of ours on a request or a document, the VMs' memory, the ledger, the trial at the sizes of D100 | Claude Code + Max (the plan and the thread's 29 answers and 60 revisions passed on, two steps of his own, two unlocks, three runs of the check and two pushes, the merge) + review | done (PR #21): from the first record on the box, 2026-11-24 04:08 UTC, to the pull request on 2026-11-29 22:51 UTC and the merge at 23:15 UTC; 11-24 to 11-26 were projected | 11-23 to 11-29 | |
| docs PR | T06a closing packet, part 1: the review of PR #21, the thread's records, D105 to D121, O21 to O23, C17 to C24 | T06a thread + Max merge | done (PR #22): 11 minutes from its creation to the merge | 11-29 | |
| docs PR | T06a closing packet, part 2: D122 to D129, O24 and O25 opened and closed, O23 answered in part, the row T06b refined, the T06b handoff, expectations and prompts; spec §5, §7.1, §8, §9, §10, §13 and §15 | T06a thread + Max merge | done (PR #23) | 11-30 | |
| docs PR | T06a quick-add after the talk on the timeline: D130 to D135, O22 and O23 closed, the row P1, the P1 handoff and kick-off prompt | T06a thread + Max merge | done (PR #24) | 11-30 | |
| P1, items 1 to 6 | the old build's values, the search of `main`'s history, six publication-safe documents of the reference build, the earlier name at the head, the README by state | first P1 thread + Max (his values, the runs of blocks in the qube, the originals as files, his word on every diagram and every draft, nine merges) | done (PRs #25 to #33): from the kick-off on 2026-11-30 to the merge of PR #33 on 2026-12-03 at 02:35 UTC; it was not projected | 11-30 to 12-03 | |
| docs PR | the first P1 thread's interim closing packet: D148, the handoff and the kick-off prompt of the second thread, the thread's tools | first P1 thread + Max merge | done (PR #34) | 12-03 | |
| docs PR | the first P1 thread's quick-add 10: the borders of one diagram of the planning document aligned (D149) | first P1 thread + Max merge | this pull request | | |
| P1, items 7 to 11 | the check for a push to the public repository, the review by a fresh thread, the first push, the article, the closing packet | second P1 thread + Max (his values, his runs of the check, the public repository and the push, the article) + a fresh thread's review | not projected: the first task of its kind, with no measured span | | **next** |
| T06b | symbiont-ingest, the recogniser as a process of the engine (D124), the layout service and the models of D82, the projector files of D81, the Library gates with Max's look | Claude Code + Max (the plan's approval, his documents into their folder, his choices after stage 1, his look, one unlock, the check and the push, the merge) + review | 6 h plus machine time by the Plan's assumption, the lower bound; T06a, a task of the same shape, took 5.8 days | | |
| T06c | waits as reports (D96), the ledger completed | Claude Code 3 h + review 1 h | 4 h | | |
| T07 | phase 09 security layers | Claude Code 4 h + review 1 h | 5 h | | |
| T08 | phase 10 air-gap, verify, phase 12, Console skeleton | Claude Code 4 h + review 1 h + Max 2 h (wiped-drive install) | 7 h | | G2 |
| T09 | Symbiont Console complete | Claude Code 6 h (two sittings) + review 1 h | 7 h | | |
| T10 | Symbiont Companion | Claude Code 6 h (two sittings) + review 1 h | 7 h | | |
| T11 | Companion packaging, usability pass | Claude Code 3 h + review 1 h | 4 h | | |
| T12 | documentation first full draft, icon | Claude Code 4 h + review 1 h | 5 h | | G3 |
| T13 | hardening from Gate 3 | Claude Code 4 h + review 1 h | 5 h | | |
| T14 | generic-hardware dry run | Claude Code 2 h + review 0.5 h | 2.5 h | | |
| T15 | release v0.1.0 | Claude Code 3 h + review 1 h + Max 1 h | 5 h | | G4 |

T06a took six days where three were projected: the box's own hours were most of it (the trial's longest run alone took 50760 s, and one attempt was lost to an automatic upgrade), and the thread's rounds the rest. Every row from T06b on is the Master Plan's working assumption, a lower bound and no promise; T06b has T06a's shape, a measuring stage, values set by a revision, a build and Max's look. Max, 2026-11-30: "the timeline is now completely free, and it takes as long as it takes until the finished product" (D130). The gates G2 to G4 keep their conditions and are met when their conditions hold.
