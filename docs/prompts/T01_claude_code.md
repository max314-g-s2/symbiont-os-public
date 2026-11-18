# Kick-off prompt: T01 (Claude Code, plan mode, highest effort)

Written by the planning thread on 2026-11-18. Max fills `<SSH user>` before pasting; everything else is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T01` in plan mode.

```
Act for one task, locally on branch task/T01, created from main at its current head (the squash
merge of the docs pull request "docs: two-thread method, re-baseline, T01 handoff").
Read CLAUDE.md, docs/qc_checklist.md (sections B, H, I), docs/STATUS.md, the T01 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-18_T01.md in full, then in docs/decision_log.md:
D1, D8, D14, D21, D25, D31, D32, D34, D36, the Session 0 section and concern C7.
docs/handoffs/expectations_2026-11-18_T01.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/tests/test_check_compose.py (how a script under scripts/
is imported in a test), installer/tests/helpers.py (the injected runner pattern),
installer/symbiont_install/hw.py lines 40 to 60 (the exact detection command lines),
installer/tests/fixtures/README.md (the fixtures and their capture commands),
installer/tests/test_literals.py (what may not appear in scripts/).
Reference material outside git, read for paths and service names only, never quoted into the
repository: ~/symbiont-plan/GandalfAI_Architecture_As_Built.md,
~/symbiont-plan/GandalfAI_Integration_Guide_v6.0.md,
~/symbiont-plan/GandalfAI_Implementation_Guide_v4.1.md. These files contain plaintext
credentials of the reference build; none of them enters any committed file or the plan.

The old box (the reference build) is reachable at 10.10.10.1 over the dev link; SSH user: <SSH user>.
Nothing runs on the box before the plan is approved.

Execute T01 exactly as its TASKS.md row specifies; the row is the specification, the handoff binds
it to code, files, tests and the box. Start in plan mode and present the plan before writing code.

State in the plan: the complete --list output of the capture script (every item with its group,
host or VM, read-only, sudo yes or no); the redaction patterns with one synthetic example each;
the archive path and how the documents' size is measured first; how the VMs are reached and what
happens when the host holds no key for them; the section titles of docs/install.md; the fixture
comparison method; the files you will touch, one line of reason each; the tests you will add; the
split point if the box is unreachable.

Rules: no value in defaults.py added, changed or removed; no change to the config schema; no new
dependency pin; no new decision number (a decision you need is a question to the thread before the
plan); code changes limited to scripts/ and installer/tests/; no network in tests; the script
carries no address, interface name or home-path literal (test_literals scans scripts/); assert
nothing beyond the row's acceptance column, everything else is reported, not asserted; every
command on the box is read-only, from the committed list, with BatchMode=yes and sudo -n only;
the archive stays outside the clone; no credential, hostname, MAC, document title or filename in
any committed file; literal reference-build values only on lines marked "Reference build
example"; every number you write into the decision log is a single rounding of a committed file
or a pasted transcript; no test deleted, skipped or marked as expected to fail; run the tests as
cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test proves it, with the trailer
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Commit 1 the script, its tests and
fixtures. Commit 2 the capture run's inventory (docs/reference-build.md). Commit 3 docs/install.md
and the document updates. Rewrite docs/STATUS.md; set T01 to review in docs/TASKS.md; write the
session's section of docs/decision_log.md; add one CHANGELOG line; push with
git push -u origin task/T01; open one pull request with gh pr create titled
"T01: reference-build capture and install guide" whose body lists each acceptance item of the
handoff with its result, the transcripts the handoff asks for (commands.log redacted of the
hostname, sha256sum -c, the qc section I scan), the touched files and the untouched list. Never
push to main. Open the pull request and stop; do not merge.

Stop if: the box does not answer on SSH (report the exact command and output); a listed command
would write on the box; a secret survives redaction in a spot check; the documents directory
exceeds 30 GB; an input you need is not in the documents. Blocked means stop: write the blocker
to docs/STATUS.md section 3, set T01 to blocked with the reason, push and open a draft pull
request, end the session.
```
