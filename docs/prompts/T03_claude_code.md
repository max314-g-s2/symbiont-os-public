# Kick-off prompt: T03 (Claude Code, plan mode, highest effort)

Written by the T02 companion thread on 2026-11-19. Everything is pasted as it stands. Start Claude Code in `~/symbiont-os` on branch `task/T03` in plan mode. Before the session starts, Max has added the two SSH aliases and written the Wi-Fi file that the handoff names; the T03 companion thread gives him the blocks.

```
Act for one task, locally on branch task/T03, created from main at its current head (the squash
merge of the pull request "T02 quick-add: one test freed from the calendar, D62", which follows
the T02 closing packet).
Read CLAUDE.md, docs/qc_checklist.md (sections B, G, H, I), docs/STATUS.md, the T03 row of
docs/TASKS.md, then docs/handoffs/handoff_2026-11-19_T03.md in full, then docs/spec.md sections 2,
5, 7.1 (feature 4.1, phases 00 to 03), 10 and 12, docs/architecture.md (phases 00 to 03), the
gotchas G8 to G17 and G36 to G38 of docs/troubleshooting.md, docs/install.md (sections 7, 18,
19 and "Findings of T01b"), docs/dev_link.md, installer/tests/fixtures/README.md, then in
docs/decision_log.md: D4, D7, D16, D17, D24, D25, D29, D31, D32, D33, D36, D40, D41, D42, D54,
D55, D59, D60, D62, the concerns C6, C7 and C9, the open questions O10 and O11 and the closing
packet of the T02 companion thread with its quick-add.
docs/handoffs/expectations_2026-11-19_T03.md is not for you: it holds the thread's expectations,
which stay independent of this run. Do not open it.
Code to read before planning: installer/symbiont_install/ (cli.py, config.py, defaults.py,
hw.py, templates.py, state.py, proc.py, phases/base.py, phases/p00_preflight.py and the three
placeholders p01 to p03), installer/tests/helpers.py, installer/tests/test_literals.py,
installer/tests/test_preflight.py, and scripts/bench_engine.py with its tests (the pattern of
a script that drives the box over ssh from a committed list, with redaction on fetch and an
injected runner in its tests).
Reference material outside the repository, for structure only: the capture archive of T01
(docs/reference-build.md names its path and its items) and the reference build's guides under
~/symbiont-plan/. They hold values of the hand-built system and plaintext credentials: copy
nothing from them into the repository except configuration structure on lines marked
"Reference build example".

The box is reachable as: ssh symbiont-box (the router side; key login, sudo -n). Once phase 02
has run it is reached as ssh symbiont-box-lan, and its initramfs as ssh symbiont-box-unlock.
The addresses, the login, the key and its comment are in the qube's SSH configuration and
enter no committed file, raw outputs and fixtures included.
Nothing runs on the box before the plan is approved.
Two secrets never pass through you: the disk passphrase and the Wi-Fi password. Never ask for
either, never read the Wi-Fi file, never print or fetch a file that holds the password. After
the reboot you stop and Max unlocks the box from his own terminal.

Execute T03 exactly as its TASKS.md row specifies; the row is the specification, the handoff
binds it to code, files, tests and the box. Start in plan mode and present the plan before
writing code.

State in the plan everything the handoff lists under "State in the plan", above all: every
default you add to defaults.py under D60 with its value and its source; the package list of
each phase and the removals you name; the templates and how each is validated in tests and on
the box; how auto resolves the cable roles and where the result is kept; what happens to your
own connection when phase 02 applies the network configuration, the limit after which the box
counts as lost, and what is kept so that Max can restore the network at the box's keyboard;
how the initramfs gets the LAN address; the complete --list of scripts/dev_install.py, every
step marked read-only or writing, with its expected output; which raw outputs can carry the
Wi-Fi network's name; the fixture files with their capture commands and the tests each
replacement changes; the files you will touch, one line of reason each; the tests you will
add; the split point.

Rules: in defaults.py exactly MIN_RAM_BYTES and VM_RAM_GB change (D54), and additions come
only as D60 allows, each named in the plan; the config schema gains exactly
features.unlock_pubkey (D59); no new dependency pin; no new decision number (a decision you
need is a question to the thread before the plan); code changes limited to installer/ and
scripts/; no network in tests; test_literals stays green; assert nothing beyond the row's
acceptance column, everything else is reported, not asserted; on the box, every command is a
step of the committed list of scripts/dev_install.py; a simulation that would remove a
package the plan does not name stops; no file is activated that its tool's own check rejects;
no test whose verdict depends on the day, the time zone or the machine it runs on: a date or
a time that a test needs is given to the code under test, never read from the real clock (D62);
every number you write into the decision log is a single rounding of a value in a committed
file or a pasted transcript; dates in file names are UTC dates (D48); no test deleted,
skipped or marked as expected to fail; run the tests as
cd installer && ../.venv/bin/python -m pytest -q, never bare pytest.

Commits: small steps, each message says what changed and which test or transcript proves it,
with the trailer Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. The handoff's
"Commits" gives the order. Rewrite docs/STATUS.md; set T03 to review in docs/TASKS.md; write
the session's section of docs/decision_log.md with the defaults added under D60; add one
CHANGELOG line. When the last commit is ready, say so and wait: Max pushes from his terminal
with git push -u origin task/T03 and tells you. Then open one pull request with gh pr create
titled "T03: installer phases 01 to 03" whose body lists each acceptance item of the handoff
with its result, every on-box command with its mark and exit code, the packages phase 01
installed, upgraded and removed with their versions, the transcript of the reboot with the
two fingerprints, the changed tests, the touched files and the untouched list. Never push to
main. Open the pull request and stop; do not merge.

Stop if: dropbear cannot hold the LAN address in the initramfs or the unlock needs the box's
keyboard; a template needs a value that neither the config schema nor D60 covers; the box
answers on neither path after phase 02 for longer than the plan's limit; a simulation would
remove a package the plan does not name; a step would need the disk passphrase or the Wi-Fi
password to pass through you; the Wi-Fi adapter gets no address with the file Max supplied;
a step would change the box and is not in the approved list; an input you need is not in the
documents. After a loss of power the box waits for its passphrase: stop, report the step,
and go on when Max has unlocked it. Blocked means stop: write the blocker to docs/STATUS.md
section 3, set T03 to blocked with the reason, tell Max so that he pushes, open a draft pull
request, end the session.
```
