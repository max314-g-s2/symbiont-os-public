# Review of PR #18 "T06: installer phases 07 and 08" (T06 companion thread, 2026-11-22; working record, values free)

Corrected for the packet on 2026-11-22, after the merge: the two small servers together hold 3.25 GiB by the committed bytes; this record first said 3.26, the sum of two rounded figures (erratum E13 of the closing packet). Nothing else is changed. Two things a reader cannot open from here: the thread's worktree is a path of its workspace, and `look/requests_K2/013.json` is a request body of the thread's replica, which is Open WebUI's own text and is kept outside the repository.

Head 34d1d46efa5e9b7d1a0740b78db02cb607050777 on base e37d7bf3d4f6166b43377515ce06489134be4980 (main). 15 commits (14 and the merge
of main), 158 files, +16226 -150; 41 files outside the run folder docs/runs/2026-11-22_T06/ (117 files, 432349 bytes).
Thread's worktree /home/claude/symbiont-os-t06 at the head; the published body fetched 2026-11-22 (51886 bytes, as the check read).

## qc §C, the mechanical part (run in the thread's clone)
- pytest: 852 passed, 568 subtests (main: 714, 425): +138 tests; collected ids: none of main's 714 missing at the head; new by file:
  test_t06_templates 38, test_stacks 23, test_p07_vm_stacks 35, test_p08_portforward 8, test_dev_install_t06 34. No skip, xfail
  or expected failure added. The package under test is the worktree's (symbiont_install.__file__ checked).
- ruff check clean; ruff format --check: 182 files already formatted; shellcheck exit 0 over 2 files.
- scripts/check-compose.py with docker present: ok for compose-studio, compose-vault and the selftest fixture.
- CI on the head: "shellcheck, ruff, pytest, compose" success (twice: push and pull request), "gitleaks (full history)" success
  (twice). PR #18 open, not a draft, mergeable, mergeable_state clean, base main e37d7bf.
- defaults.py: one added block (52 lines), 25 names, all under the D80 heading; nothing changed or removed.
- fixtures: no diff. requirements-dev.txt, models.json, engine.py, templates of engine/ libvirt/ kvm/ vm/ nftables/, phases 00 to
  06, templates.py, config.py, cli.py, bootstrap.sh, .gitleaksignore, .github/, .claude/, CLAUDE.md, docs/spec.md,
  docs/qc_checklist.md, docs/sync_addenda/, docs/handoffs/, docs/prompts/, earlier run folders, docs/benchmarks/,
  docs/troubleshooting.md, docs/dev_link.md, docs/reference-build.md: no diff.
- Changed paths outside the handoff's list of touched files: stacks.py, stack_vm.py, stack_webui.py (new modules, which the
  handoff allows where the plan wants them), templates/README.md, scripts/check-compose.py (the handoff's Tests section).
- Dates in added test lines: all given by the tests (fixed timestamps); no now(), today(), time.time() or monotonic().
- TASKS.md: one line differs, one cell: T06 "ready" to "review".
- reference.md: 16 rows added, all [traced].
- Commit 1 (803eb66) against scope item 1: the seven values replaced with the counts the handoff names (2, 6, 2, 1, 2, 1, 1);
  none of the old values left under installer/ or scripts/; the comment at T05_RUN_LIMIT_S says 19800 s and that the limit ends
  the driver's polling only.
- The body's list of on-box commands against docs/runs/2026-11-22_T06/commands.jsonl: 115 of 115 entries equal in time, label,
  attempt, mark, path, exit code and command; entry 66's status carries "(RESULT: pass)" beside "done". 78 read-only, 37 writing.
- Every output file of the run folder (116) equals the sha256 its record holds; commands.jsonl is the only file no record names.
- Exit codes other than 0: run/all, run/d92, run/all-again and dry/d92 exit 1 (phase 09 not implemented), probe/oom and
  probe/oom-after-ka exit 1 (no line found), wait/unlock 255 (the initramfs's answer), two steps "asked" (Max's).

## Reference outputs, rendered from the head with the repository's own functions and compared with the approved plan (round 3)
- nginx.conf, both instances: equal to the plan's text but for the header's version, one added comment line, one comment
  shortened, and the Vault's closing comment "SearXNG: none in the Vault". Every directive equal.
- compose files, both: equal but for the header and four comment lines, the bind mounts and env files by paths relative to the
  project directory (reported by the session), JWT_EXPIRES_IN and SESSION_EXPIRES_IN filled with 12h, OPENAI_API_CONFIGS without
  blanks, and four (Vault) or six (Studio) variables in another place of the list with the same values. The compose command
  names the file by its absolute path (-p symbiont -f /opt/symbiont/stack/compose.yml), so the relative paths resolve there.
- Phase 08's four units: equal to the plan's but for the header; the service carries the engine's sandbox without
  PrivateNetwork, as the plan words it.
- The pins: all 15 sha256 values of stacks.PINS stand in the approved plan; they equal the thread's registry readings of
  2026-11-21 (Open WebUI, docling-serve-cpu, nginx, Valkey; SearXNG by its date tag).

## Acceptance, item by item (the record's file behind each)
1 pass (852 = 714 + 138; test_literals in the suite). 2 pass. 3 pass (CI's step and the thread's own run of check-compose).
4 pass: probe-login-vault.txt, probe-login-studio.txt: 401, 401, 200, role admin, sign-up off, D88's four made-up requests 401,
  users 1 before and after; the same files byte for byte after the boot. The probe goes through nginx's published address from
  the host (scripts/dev_install.py stack_login). Max's second look: max-look.txt.
5 pass: "address" true in both = the sign-in's email equals <admin_username>@<the instance's domain> (stack_login).
6 pass: probe-chat-*.txt pass, status 200 (3.2 s, 2.8 s); after the boot 2.6 s each.
7 pass: probe-document-*.txt: uploaded, converted with the sentence, 3 embedding slot lines, found, deleted; probe-vm-vault.txt.
8 pass: probe-images-vault.txt: three pins with the pinned id, no other image, events load 3, tag 3, no pull.
9 pass with D86's amendment (two ports served, 5000 refused): max-ports.txt RESULT: pass; probe-lan-ports.txt.
10 pass: probe-vm-vault.txt and probe-after-boot-vault.txt: 0 default routes (v4, v6), no outside name, five targets unreachable.
11 pass: probe-marks-before.txt and -after.txt differ in the VMs' uptimes only; probe-images-again-*.txt: no event.
12 pass: wait-stacks.txt ready after 1.7 s; the containers' creation times equal before and after the boot (both files identical).
13 pass: the body's 13 sections.

## Findings (none blocks; each for the packet)
F1. The session's decision-log section says "the 22 names below" for defaults.py; the table has 22 rows and 25 names.
F2. The session's account of C1 names two purges (01:12:29, 01:19:16); probe-look-journal.txt holds a third (01:15:45, slot 3,
    606 tokens). The failure line, the load line and "3 busy" are as it says.
F3. The measurement "cell 4 while Docling converts": convert-wait.txt shows running_at_the_first_poll false, one sample; the
    record cannot show how much of the cell the conversion overlapped (the session says so in the body and in its section;
    measurements.txt keeps the label "while Docling converted"). Erratum of the thread's plan review: the approved step order
    polled only after the cell. For D93's task: read the conversion's duration from Docling's log at its start, and measure
    the cell with a poll during it.
F4. Withdrawn before it was reported: the users file in each VM is 0640 root:101, and gid 101 is "messagebus" in the VM's own
    userland (probe-marks: "640 root:messagebus"); but its directory /opt/symbiont/stack is root 0700 (stacks.py, helper's dirs),
    so no account of the VM but root reaches the file. The group serves nginx's workers inside the container only.
F5. Limits of the pull request without a real-world source that the addendum's inventory does not name one by one: the inline
    timeouts of phases 07 and 08 (30, 60, 120 s; STACK_START_TIMEOUT_S + 120), the compose health checks (interval 10 s,
    timeout 5 s, retries 6 or 30, start period 60 s), the driver's T06 waits (T06_RUN_LIMIT_S 4 h, T06_READY_WAIT_S 900 s,
    convert wait 1800 s, request timeouts 10 to 300 s). All of the class "waits of our own procedures" (D96), approved with the
    plan before D94; an erratum to the inventory, settled by D93's task. STACK_SPACE_FACTOR 4 has a measured source (the
    thread's replica 3.41 to 3.92; the box: 3.75 for both VMs by the disks' growth over the compressed bytes).
F6. The 378-token request per chat is Open WebUI's title request: P24 recorded it at 384 tokens with max_tokens 1000 in the
    thread's replica (look/requests_K2/013.json, 1544 characters, before the chat request of 514 characters: 3.00 against the
    box's 378/124 = 3.05); its outputs on the box (377, 805, 542) stay under 1000. Not proven on the box: the journal holds no body.
F7. The session's body and decision-log section are otherwise equal to the record in every figure the thread compared
    (R18's ten tasks, the measurements file, the marks, the images' events, the logins, the settings' verdicts).
F8. Checked and equal across run/all, run/d92 and run/all-again: the installer's KVM, network and engine state outputs (same
    sha256 each); the ruleset before and after the run; the Vault VM's probe verdict "reaches beyond its bridge: no" twice.
F9. Trailers: all 15 commits carry Co-Authored-By: Claude Opus 5.5 (D36). check-compose.py exits 2 with a message where docker
    is missing and --render-only is not given. THIRD_PARTY.md: three rows tagged [stub] (RapidOCR, EasyOCR, cl100k_base) for
    spec §15's licence line (T12 or T15).

## The look (expected against measured; files under docs/runs/2026-11-22_T06/)
Held: the login through nginx with the admin and its .invalid address in both instances (the look's 0.9, S4's 0.97); what the
browser shows (Max's second look, max-look.txt; the first look's failure in the Studio lay outside every row, P23, P24, D92);
the Vault's images by their pinned ids with no pull; Docling in the Vault with nothing fetched; with D90 the chunk passes as
shipped and phase 04 is in place with the engine's start times unchanged; the three ports as D86 amends them; the Vault's
isolation with its stack; the tests (+138; the look's 90 to 200); the lineup beside the stacks idle (cell 4 tg128 11.16, the
look's 11.0 to 11.5; deep-moe's answer in 73.436 s, 65 to 90; MemAvailable 12.18 GiB with it loaded, within 1 GiB of 12.13);
the VMs' memory with idle stacks (2.39 and 2.51 GiB used; P10's 1.8 to 2.6); the disks (+14.57 GB Vault, +15.06 GB Studio:
P9's 14.4 to 18.5 and 14.9 to 19; the host -29.63 GB, P9's 29 to 38); the pulls (45 and 34 MB/s; 20 to 110); the carry
(121.4 s; 2 to 10 minutes); the second invocation (20.9 s); the small servers after the chunk (1.63 GiB each; S7's 1.5 to 2.3);
R18's reading (P33: same slot, similarity 1.000, 4 tokens anew, the earlier task released at 213 tokens, no other 124-token
task between, helper tasks beside the chats); P26 (124 tokens per chat request, the first attempt answered in both);
the shapes (13 template files, 106 steps, 15 commits).
Missed: a stack's first start 32.5 and 32.7 s (the look 1 to 5 minutes, P1 40 to 180 s: faster than both); phase 07 as a
whole 305.6 s (the look 8 to 30 minutes); the look's row for the Vault's disk (8 to 14 GB; 14.57, as S3 announced); the
look's row for the small servers together (2.0 to 2.5 GiB; 3.25, as S7 announced); Open WebUI's container idle 0.96 and
1.06 GiB (P10 and P21 0.61 to 0.76); nginx's container 12.4 and 11.3 MiB (P10 "under 10 MiB"); the tests against the plan's
own estimate (P14's 150 to 250); P25's count of busy tasks (three, not two; P28).
Not measured by the record: the rate and the memory while Docling converts (F3; the look expected 15 to 40 percent lower, the
cell shows 11.13 against 11.16, and the overlap is unknown); P18 (the stacks' return after the boot: the driver resumed
minutes after it and found them ready at its first poll, 1.7 s); P7's rerank rate; P15's web search result in the Studio.

## Count
13 of 13 acceptance items pass (item 9 as D86 amends it), 0 fixes asked. Findings F1 to F3, F5 and F6 go into the closing
packet as errata and as inputs of D93's task; F4 is withdrawn.
