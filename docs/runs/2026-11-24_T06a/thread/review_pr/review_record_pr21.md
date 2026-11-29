# Review record: pull request #21, "T06a: the models at their own windows"

Reviewed by the T06a companion thread on 2026-11-29, per `docs/qc_checklist.md` section C, in the thread's own clone. Head `1eb72be195bcaa23c66e6d22a95c9719ed4dbc3c`, 91 commits on `06fa265895559255605213173e83f4dedbc76eab`, 405 files, 78136 lines added and 450 removed. The branch was first pushed at `ed0dba8` and reviewed there; the review's three findings were corrected by the session under R60, the branch was replaced by a guarded force push before any pull request existed, and the review was repeated on the new head. The files of the two heads differ in five files only, each as R60 names it.

## Verdict

13 of 14 acceptance items pass. Item 6 does not hold as written in one of its two cases. 3 fixes during the review (R60). The merge is Max's, with item 6 and the points under "Put to Max" before him.

## Section C, command by command (the thread's own runs)

- Tests on the head, Python 3.12.3 with the pinned tools: 1203 passed, 912 subtests. On `main`: 852 passed, 568 subtests. `test_literals`: 4 passed.
- `ruff check .` and `ruff format --check .`: clean, 210 files.
- shellcheck as the CI runs it: exit 0 over 2 files. At `ed0dba8`: exit 123 on a record named `.sh` in the run folder (finding F1, fixed).
- `scripts/check-compose.py`: ok for the three templates.
- `defaults.py`: 124 lines added and 25 removed; every value stands in the session's table of the decision log with its decision.
- Fixtures: no change. The untouched list: empty diffs for phases 00, 02 and 08 with their templates, the stack templates, `.gitleaksignore`, `.github/`, `.claude/`, `CLAUDE.md`, `docs/spec.md`, `docs/qc_checklist.md`, the handoffs, the prompts, the benchmarks and every earlier run folder. Phases 01 and 03 changed by the approved addenda 1 and 4 and are named as touched in the body.
- Tests: no test skipped or marked as expected to fail; no wall clock. Four test functions are gone by name, each replaced by the test of the new value. The body names two of the four by class and content, not by their old names (`test_wait_until_200_and_the_limit`, `test_the_default_of_the_cpu_presets_is_the_cells_verdict`).
- `docs/TASKS.md`: the T06a row from "ready" to "review", nothing else.
- The CI on the head: "shellcheck, ruff, pytest, compose" and "gitleaks (full history)", both success, for the push and for the pull request.
- The thread's own scan: the check of `docs/prompts/T06a_prepush_check.md` (third form) over the 975 objects fetched from GitHub together with the published body: RESULT: clean. The five values that stay in the chat: none. The host keys in that run were made up; Max's run in the qube read the real three and was clean.
- The ledger against its folder: 414 records, 339 outputs, 339 digests equal the committed files. The four digests of finding F3: in none of the 975 objects and not in the body.

## Findings and fixes

- F1 (fixed, R60 point 2): `docs/runs/2026-11-24_T06a/probe-i915-boot.sh` failed the CI's shellcheck step. Renamed to `.sh.txt`; bytes unchanged.
- F2 (fixed, R60 point 3): the comment of `installer/tests/test_memory.py` line 194 named a reference row that does not hold its number. The box's MemTotal read 100777140224 in stage 1 and 100777136128 from stage 2 on; phase 05 reads it at each run.
- F3 (fixed, R60 point 1; serious): records 213 to 216 of the ledger gave the sha256 of the four fetched checkpoint logs, the originals with the engine's line with the end of its key, beside committed copies that lack that one line. The line could be tried against the digest: about 1.8e9 candidates by the thread's count, 59991 a second on one core in Python with a made-up line. The history was rewritten a second time; the four records give the committed copies' digests in every commit and name the dropped line.
- Erratum of the thread: A21 Part IV a named the first rewrite and not these records; the first two forms of the check did not compare a record's digest with its file. The third form does, and stops on the old branch in 26 versions of the ledger.
- Left for the release: the replaced commits may stay reachable on GitHub by their names. GitHub's page "Removing sensitive data from a repository" says that a rewrite with a force push does not remove them everywhere and that its Support helps only where rotating the credential does not close the risk.

## Acceptance, item by item

| item | verdict | record |
|---|---|---|
| 1 | pass | 1203 tests, 852 at `main` plus 351; `test_literals` green |
| 2 | pass | ruff clean |
| 3 | pass | `probe-load-lines-s2.txt`: six entries with the named window and slots, `kv_unified` false; `measure-known-answers-s2.a2.json` and `.a3.json`: four chat models answered |
| 4 | pass | `probe-argv-s2.txt`: the preset, the router's child and both small servers as named |
| 5 | pass | `trial-two.json`: both status 200, 2 tasks busy at once, none waited for a slot |
| 6 | not met as written in the busy case | `trial-refuse-idle.json`: status 400 after 57.093 s, of which 55.83 s were the model's load. `trial-refuse-busy.json`: status 400 after 1169.549 s, 1155.5 s after the request took its slot; the busy request ended with its answer. The second half of the item holds in both |
| 7 | pass | `trial-body-vault.json`, `trial-body-studio.json`: status 200 for 60 MiB; `trial-silence-*.a2.json`: first byte after 1577.029 s and 1562.223 s, status 200 |
| 8 | pass | `probe-settings-vault-s2.txt`, `probe-settings-studio-s2.txt`: `JWT_EXPIRES_IN` read back as set. The expiry itself was not tried |
| 9 | pass | `trial-doc-under.json`: 49840 prompt tokens against the whole text's 49326; `trial-doc-above.json`: 10886 against 106453 |
| 10 | pass | `run-06-s2.kvm.txt`: both domains from 12 to 4 GiB; `probe-front-doors-s2.txt`: 401, 401, 200 in each instance |
| 11 | pass | `docs/limits.md`, 47 rows, read in full |
| 12 | pass | `run-all-again-s2`, `-a22`, `-a26`, `-r58`: every phase "already in place"; the marks before and after equal but for the domains' uptime |
| 13 | pass | `probe-after-boot-*`: the units, the logins and both chats; known answers under kernel 7.0.0-44 |
| 14 | pass | the body's sections; every on-box command in `onbox-commands.md`, named in the body with 231883 bytes and its sha256 (D121) |

Items 3 to 13 were read in the committed records by sampling; each figure sampled equals the session's section of the decision log.

## Every limit read for its source (D94)

`docs/limits.md` and the change of `defaults.py` were read in full. Every value that T06a sets names its source: the model's file, the pinned component's own arithmetic, or a measurement of the run folder.

Kept in touched files without a source in the real world, each named so in the ledger with the task that settles it: `VM_DISK_GB` 40 and `VM_VCPUS` 4 (T06b); `MIN_FREE_DISK_BYTES` 200 GB (T06b); retrieval's 10 pieces of 1024 tokens with an overlap of 100 (T06b); the Studio's 3 search results (T06b); the session's lifetime of 24 hours (Max's policy, D97).

Added by this pull request without a source and not in the ledger, six clocks of the installer's own subprocess calls that end a step when they run out:

| file and line | call | seconds |
|---|---|---|
| `installer/symbiont_install/engine.py` 1267 | `systemctl show` | 30 |
| `installer/symbiont_install/engine.py` 1277 | `journalctl` of a unit since its start | 120 |
| `installer/symbiont_install/phases/p01_base.py` 148 | `dpkg-query` | 60 |
| `installer/symbiont_install/phases/p04_engine.py` 195 | `systemctl show` | 30 |
| `installer/symbiont_install/phases/p04_engine.py` 731 | `systemctl show` | 30 |
| `installer/symbiont_install/phases/p05_models.py` 239 | `virsh dominfo` | 30 |

By the last sentence of section C each is a fail with its line. The handoff sends that class to T06c ("the waits of phases 01 to 08"). None ran out in a record. Kept from T03 and moved inside phase 03: `lsinitramfs` 300 s (line 119) and `update-initramfs` 1800 s (line 132). Erratum of the thread: its note of 21:59 UTC counted these two as added, seven in all.

## The look: the expectations file against the run

| quantity | expected before the run | measured | reading |
|---|---|---|---|
| the window each model comes up with | the file's own | 262144, 262144, 262144, 131072, 32768, 40960 | as expected |
| one further slot at 8 bits, MiB | fast 2720, deep 8704, deep-moe 2448, fast-vision 2840, each within 3 percent | 2813, 8914, 2470, 2894 | deep, deep-moe and fast-vision within 3 percent; fast 3.4 percent above |
| fast and deep with four slots | both load | both loaded, in 9.9 s and 28.2 s | as expected |
| deep-moe with one slot beside 12 GiB VMs | loads and answers; its rate falls | loaded and answered; writing 11.71 tok/s with one slot, 1.70 with four | no fall with one or two slots; a fall at its bound |
| requests in flight at once | 4 | 4 | as expected |
| the 8-bit cache on the GPU | fast and deep load and answer | they do | as expected; not predicted: the i915 driver's request timeout, met at depth with both caches (D108, G39) |
| mean KL divergence at 512 tokens | 0.001 to 0.02 for each chat model | fast 0.004831, deep 0.000557, fast-vision 0.096168, deep-moe 0.039773 | one of four inside; deep below; the two CPU models above, most of it from flash attention on against off at 16 bits (0.074537 and 0.027099) |
| the embedding at 8 bits | cosine 0.9993 to 0.9998 | 0.999663 | as expected |
| the reranker at 8 bits | one score from about 0.815 to about 0.69 | other documents on the box, scores near 0 | not comparable |
| the tool's largest chunk | 45000 to 72000 on the GPU models; under 20000 for deep-moe | 47104 and 52736; 11776 | as expected |
| reading the decision log on deep-moe at 8 bits | 1.5 to 6 hours | 50760 s, 14.1 hours, for 96936 tokens with the answer | 2.35 times the range's upper end |
| the 8-bit cache's time on the GPU | slower or equal | largest chunk 6442 s against 5052 s (fast), 7546 s against 3586 s (deep) | as expected in sign |
| what a VM uses | 3 to 5 GiB at the peak of stage 1 | 3709300736 bytes, 3.45 GiB | as expected |
| a window that does not fit in a bounded unit | ended by the bound | the kernel's memory-group OOM killer after 1.1 s | as expected in outcome |
| fast's load with four slots | 15 to 40 s | 9.9 s | faster |
| the request that fills a window | ends with an answer | not tried (D113); the largest were 110684 of 262144 tokens and 96936 of 131072 | not verified |
| the whole-text number | 393000 to 413000 characters | 322579 | below; another base, named before the run (R11) |
| the trial's sizes | 98804, 98804, 102534, 89684 tokens on `eee905f`'s file | 106544, 106688, 110684, 96936 on `06fa265`'s larger file; 91 tokens above measure/counts for fast | as expected once the file is the base's |
| the refusal above a window | at once | at once when idle; after 1169.5 s when a slot is busy | acceptance 6 |
| tests at the head | 852 plus 70 to 150 | 852 plus 351 | more, by the four addenda |
| the session's span | two to four days | 2026-11-24 04:08 UTC to 2026-11-29 22:51 UTC | longer |
| shape | 3 new modules or fewer; 9 to 14 commits | 3 new modules; 91 commits | commits far above |

## Put to Max

1. Acceptance 6: the refusal with a slot busy came after 1169.5 s. It is the pinned engine's behaviour and no setting of the build.
2. The six added subprocess clocks: fails by section C's last sentence, T06c's by the handoff.
3. The replaced commits on GitHub, for the release.
4. From the run, as recorded earlier: two slots read their prompts one after the other; the title's request reads the whole text and yields no title; old kernels gather in /boot; the gates' dates.

## Not done

The code's diff was not read line by line: 17042 lines outside the run folder, 7789 of them the driver and 3988 its test. Read: `defaults.py`'s change, `docs/limits.md`, phase 04's kept listing of the initramfs images (ce9937a), the changed existing tests, and every added subprocess timeout. The session's plan, four addenda and 60 revisions were reviewed as they came.
