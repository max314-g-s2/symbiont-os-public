# STATUS: SymbiontOS

Updated 2026-11-19 (T02 code session on `task/T02`, PR #7 in review, the review's answers A14 and A15 applied, the manifest of A16 written). This file is rewritten at the end of every session, never appended to, and stays under 200 lines; history belongs to `docs/decision_log.md`. Section 6 is the timeline map (D35) and is rewritten with every update. Dates are UTC dates (D48).

## 1. Where things stand

- `main` is at `9ecd06b`, the squash merge of PR #6 (the T01b quick-add). 215 tests green there.
- T02 ran on the box from 2026-11-18 23:18 to 2026-11-19 07:01 UTC (`docs/benchmarks/2026-11-k9/commands.jsonl`) and is in review as PR #7 on `task/T02`. The plan was approved in round 4; the thread's answers A10 to A13 came during the run, each applied in its own commit before the step it governs. No split was taken.
- The thread's review of PR #7 and its answer A14 (2026-11-19, confirmed by Max): the redaction fix for engine log times and `conformanceVersion` values with `--redact-again`, the report's perplexity files, the locator of row `t02_tps_cpu_fast_threads` (`875c200`); 39 new steps, reported only (`07d0bef`), run on the box from 2026-11-19 09:00 to 13:33 UTC, each with exit 0; the report's new sections and the KL-divergence fixture (`785f9af`), their raw files and the report (`1f8e298`).
- The thread's answer A15 (2026-11-19, confirmed by Max): disk identifiers redacted in three forms, counted as `disk_id` (`785f9af`); the two commits of A14's runs and documents, not yet pushed, re-created on `07d0bef` so that no commit of the branch holds a value of them; two cells with the Vulkan archive's `llama-bench -dev none` (`7963e79`), run on the box from 14:09 to 14:17 UTC, each with exit 0.
- The thread's answer A16 (2026-11-19, decided with Max): the manifest. `installer/symbiont_install/models.json` (`schema_version` 1) holds seven entries in this order: `fast`, `fast-vision`, `deep` (Qwen3.8-27B, the proposal's row deep-alt; Gemma 4 31B is not listed in v0.1), `deep-moe`, `embed`, `rerank` and `qwen3-32b` (`use` `optional`), each with name, file, url, sha256, size, min_ram, min_vram, use, licence and device. min_ram and min_vram are the thread's values in whole GiB, written as bytes, by the rule the decision log states (`null` for embed and rerank, not measured); `device` is keyed by backend, `{"vulkan": "gpu"}` for fast and deep and `{"vulkan": "cpu"}` for the others (on the Vulkan build a model marked `cpu` is served with `--device none`, phase 05 in T04). `installer/tests/test_models_manifest.py` checks the file's shape without network. Nothing else changed: no value in `defaults.py`, no phase, no step on the box. The decision numbers follow in the thread's closing packet.
- On the box, all through the package manager after a simulation without upgrade or removal: the HWE stack, kernel `7.0.0-43-generic`; Mesa 25.2.8 with Vulkan; libgomp1 (A10); libze1, libze-intel-gpu1 and libigdgmm12 (A2). The scratch volume `symbiont-bench`, 300 GiB at `/srv/symbiont-bench` (D43), holds the engine builds, the models, the oneAPI wheels and the runs; it is not in `/etc/fstab` (`probe/fstab`); after a reboot `vol/mount` mounts it again. It also holds the four KL-divergence base files of A14e (about 2 GB each, never fetched); 186972872704 bytes used at the end. One reboot, no power cut.
- Results (`docs/benchmarks/2026-11-k9.md`, every number beside its raw file):
  - CPU and Vulkan on Fast (Qwen3.6-35B-A3B), Dense (Gemma 4 31B, Q4_0) and MoE (gpt-oss-120b), and the controls Qwen3-30B-A3B and Qwen3-32B on both.
  - Correctness (D47): CPU passes on the three models. Vulkan passes on Fast, fails on MoE (perplexity -1.511 percent from CPU's) and is incomplete on Dense (its perplexity turns to nan from chunk 5). Every model answers 10 of 10 on both backends.
  - SYCL did not run: `llama-bench --list-devices` crashes (exit -11) on noble's Level Zero loader 1.16.1, which lacks symbols the 2026.2 runtime calls (`zeInitDrivers` among them); the trace names no missing library (R13a).
  - tg128 on Fast at depth 0: CPU 12.16 tok/s at 14 threads (10.81 at the default 4), Vulkan 13.52. pp512 on Fast: CPU 55.99, Vulkan 216.64.
  - V2: both controls run below the reference build's rates on both backends.
  - A14, reported only: Mean KLD of Vulkan against the CPU's log-probabilities 0.005355 on Fast, 0.014158 on Dense, 0.026350 on MoE, 0.001370 on Qwen3.8-27B, with Same top p 96.691, 96.569, 87.034 and 98.039 percent (the tool's default batch); every Vulkan cell on Dense is finite. The CPU at 14 threads: tg128 12.06 on MoE, 2.75 on Dense. Vulkan with its 16-bit floats off: pp512 149.04 on Fast against 214.06.
  - A15, reported only: the Vulkan archive with `-dev none` at 14 threads gives tg128 12.07 on MoE and 12.16 on Fast, against 12.06 and 12.16 of the CPU archive.
  - Router: one instance serves chat, embeddings and rerank; the router enforces the key; each instance's own port on 127.0.0.1 answers without it.
- The proposal (decision log, session of 2026-11-19): the rule of spec §8 as coded has CPU as its only candidate and so proposes CPU; the manifest proposal lists Fast, Fast vision, Deep (Gemma 4 31B, Qwen3.8-27B as the other candidate), Deep MoE (gpt-oss-120b), embedding, reranker and Qwen3-32B as optional, with min_ram and min_vram by a stated rule. The proposal stays as written; the manifest is the thread's of A16.

## 2. Next step (in order)

1. Max: push `task/T02` (the commit of A16 at the head); the session then updates the body of PR #7 with its section on A16. Max and the T02 thread: review the commit of A16 (`installer/symbiont_install/models.json`, `installer/tests/test_models_manifest.py`, the documents).
2. The T02 thread: the closing packet with the decision numbers of A16 and the backend; the floors of spec §8 from the frozen manifest (`MIN_RAM_BYTES` in `defaults.py` is still marked provisional); the manifest's field list in spec §5 (Inputs) and the model table of `THIRD_PARTY.md`, which A16 does not touch; whether SYCL stays in v0.1; the scratch volume's fate (D43), the base files of A14e on it included; O8 (the HWE kernel registers LED devices for both Ethernet ports, `probe/leds-hwe`); record row `k9_install_minutes` (A8) and correct row `ubuntu_24045_stack` (Mesa 25.2.8, F5); decide the status of the [traced] rows `t02_tps_*`.
3. Max: merge PR #7; the thread writes the T03 handoff.

## 3. Blockers

- None in the repository. T02 is not blocked; SYCL is a finding for the thread, not a blocker.
- Hardware (C9): no power cut during T02's runs; the session's journal shows one boot, the planned reboot into the HWE kernel.

## 4. Inputs owed

Facts and files that only a person can supply, each with its open question in `docs/decision_log.md` where it has one.

- Row `k9_install_minutes`: Max ran block 9 of `docs/dev_link.md` on 2026-11-18 after the merge of PR #6; the thread records the row (A8).
- The thread's decisions of section 2, item 2.
- O8: how the wizard confirms cable roles; the HWE kernel's LED devices are a new input (the T02 thread with Max, for the T03 handoff).
- O9: how the Companion learns the responders of its discovery in a Qubes qube (the T10 handoff thread with Max).
- Exam and commencement dates when they are known (C1).
- For T06b: the five Library test documents (one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros, one EPUB), supplied outside git.
- For T10: a fresh second Fedora AppVM for the Qubes-mode test.
- For T12: the Janus engraving file; what T01b left unrecorded (`docs/install.md`, "Findings of T01b").
- For T15: the signing key for the release checksums.

## 5. Green tests

`cd installer && ../.venv/bin/python -m pytest -q`: 303 passed (276 subtests) at the head of `task/T02`, measured by the T02 session in the dev qube under Python 3.12.16 on 2026-11-19: the 215 of `main` plus 87 in `installer/tests/test_bench_engine.py` and 1 in `installer/tests/test_models_manifest.py`. `ruff check .` and `ruff format --check .` clean (104 files). gitleaks is not installed in the dev qube; CI's job is the gate. CI runs 3.12.

## 6. Timeline map (D35; rewritten with every update)

Projection, not measurement, except the rows of T01 and T01b: T01's session took 1.8 hours (row `session_hours_t01` of `docs/reference.md`) and T01b 1.5 hours by hand (row `session_hours_t01b`). T02's hours are the thread's to record; its runs on the box took from 2026-11-18 23:18 to 2026-11-19 07:01 UTC, A14's from 09:00 to 13:33 UTC and A15's from 14:09 to 14:17 UTC. Every other duration is the Master Plan's working assumption (2 to 4 hours of Claude Code per session) plus about one hour of companion-thread review, tagged [assumed] (row `session_hours_assumed`). Dates are UTC dates and shift as a block when a session slips; the gates are hard (D22) and close at the end of their UTC day (D48). The next step is marked with "<- next".

| step | what | who | projected effort | window (2026) | gate |
|---|---|---|---|---|---|
| T00 | Session 0, repository foundation | Claude Code + review | done | 11-17 | |
| docs PR | method documents, T01 handoff | planning thread + Max merge | done | 11-18 | |
| T01 | reference-build capture, `docs/install.md` draft | Claude Code + review | done (PR #3): 1.8 h measured, 3 h were projected | 11-18 | |
| docs PR | T01 closing packet, T01b handoff | T01 thread + Max merge | done (PR #4) | 11-18 | |
| T01b | drive swap, the installer's Wi-Fi test, fresh Ubuntu install, measurements (C7, D29, O8), access for T02 | Max + thread, by hand | done: 1.5 h measured, 3 h were projected | 11-18 | |
| docs PR | T01b closing packet, T02 handoff | T01b thread + Max merge | done (PR #5) | 11-18 | |
| D39 | the dev venv on Python 3.12 | Max | done | 11-18 | |
| docs PR | T01b quick-add: O6, D39, block 9 | T01b thread + Max merge | done (PR #6) | 11-18 | |
| T02 | engine benchmark on the HWE stack, controls for V2, backend and manifest proposal | Claude Code + Max (passphrase, permission, push) + review 1 h | code session done, PR #7 in review, A14 and A15 applied, the manifest of A16 written; the box's runs 2026-11-18 23:18 to 2026-11-19 07:01 UTC, 2026-11-19 09:00 to 13:33 UTC (A14) and 14:09 to 14:17 UTC (A15) | 11-19 to 11-21 | <- next (review) |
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

Remaining projection: 55 hours of Claude Code (T03 to T15), 14.5 hours of thread review (T02's included), about 6 hours of Max's hands-on work (the merges, the wiped-drive install at G2, the first-time user test at G3, the release), in the 24 days from 2026-11-19 to the release on 2026-12-13. Each code session has one companion thread. T02's code session ended inside its window; no date moves.
