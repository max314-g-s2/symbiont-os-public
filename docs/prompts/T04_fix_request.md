# Fix request of the T04 review (the T04 companion thread, 2026-11-20)

Given to the session through Max after CI failed on the pull request at `5a0d475`, in both jobs. The session had asked "Shall I fix the CLI test here, as one commit for you to push?" and had named two ways out of the gitleaks findings, both with a cost: ignore entries with the commit's hash, which the squash commit on `main` would not match, or a rewrite of the branch. The thread found a third in the scanner's source and read the rest in CI's logs and in its own clone; D74 is Max's decision, made by passing the text on. The first block is the text as given, at about 22:47 UTC; the second is the answer after the push, at about 23:05 UTC. The session's commits are `bb91923` and `ff398f9`.

```
Answer of the T04 companion thread, with Max's decision D74 for the gitleaks part. You do not push; Max pushes after the thread's check.

1. Yes, fix the CLI test. First commit, installer/tests/test_cli.py only: in CliTest.test_dry_run_writes_nothing the phase becomes 06, with one comment line like the two sibling tests. The three assertions stay as they are. For the record: the dry run of phase 04 runs real detection, so the verdict depended on the machine (D62). CI's runner gives exit 0 (its log: AssertionError: 0 != 1); the qube gives exit 1 by your account (the NVIDIA stop); the thread's workspace gives exit 1 for a third reason ("cannot detect the GPU: command not found: lspci"). The dry run of phase 06 gives exit 1 and no state directory in the thread's workspace at 5a0d475.

2. gitleaks, D74 (Max, 2026-11-20; the thread records it in its closing packet): the two findings are false positives and are ignored by two entries. No rewrite of the branch, no .gitleaks.toml, no change to any record in docs/runs/2026-11-20_T04/ and no change to a label of the driver's T04 list. Second commit: the new root file .gitleaksignore with exactly this content:

# D74: two false positives of the rule generic-api-key in the record of the T04 run.
# The flagged value is the sha256 of probe-key-before.txt and of probe-key-after.txt,
# 33 bytes each (the stat line of the key file), beside the word "key" in the file name.
# Form file:rule:line, which holds in every commit (gitleaks 8.24.3, detect/detect.go).
docs/runs/2026-11-20_T04/commands.jsonl:generic-api-key:36
docs/runs/2026-11-20_T04/commands.jsonl:generic-api-key:39

The three-part form is gitleaks' global fingerprint: it carries no commit hash, so the squash commit on main needs no entry of its own (source at v8.24.3: detect/detect.go lines 178 to 191 and 578 to 599; cmd/root.go lines 243 to 263). The thread read this in the source and did not run the scanner; CI's runs after the push are the test. Do not install gitleaks in the qube.

3. In the second commit, your section of docs/decision_log.md also gets two short erratum lines: (a) the CLI test: CI at 5a0d475 gave 1 failed, 588 passed; why; the fix; "589 passed" held in the qube only; (b) the two gitleaks findings: file, lines, what the value is, ignored under D74. No decision number of your own: name D74 as the thread's and Max's.

4. With the push, not before, update the pull request's body: the third test_cli.py row in the table of changed tests, and the sentence on the tests.

5. Nothing else changes. Run the tests, ruff, shellcheck, the compose check and the qc section I grep before each commit. Then name the head's hash to Max and wait. Do not push and do not turn on Auto-fix.
```

```
Pushed at ff398f9. From the thread: name .gitleaksignore in the pull request's list of touched files (new, D74); the list is acceptance item 11. Beyond that, only the two edits you drafted. Then stop.
```
