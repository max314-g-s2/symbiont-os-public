# Quality-control checklists (companion threads and code sessions)

Procedure only. The state of the project is in `docs/STATUS.md`, the decisions in `docs/decision_log.md`; this file is about how to check work, not what it is. Adapted on 2026-11-18 from Max's project template kit v1.0 (D21) to this repository: the tests live under `installer/tests/` and run from `installer/`, the tools are pinned in `requirements-dev.txt`, pull requests are squash-merged (D14, D34), and the machine under test is a real box reached over SSH.

## A. Starting a companion thread
1. Read `docs/STATUS.md` and the handoff and expectations files of the task; state the next step in two lines and whether the request fits spec §7.1.
2. Confirm the Project mirror is current: search the Project's knowledge for the newest decision number named in STATUS.md; if it is absent, ask Max to sync the GitHub source, or to upload STATUS.md, TASKS.md and the tail of the decision log.
3. Numbers come from `docs/reference.md` and the decision log with their tags; a number from an earlier thread is stale until it is found there.
4. End of thread: the closing packet as a docs-only pull request (section E), with the timeline map (D35) in STATUS.md §6 and in the handoff message.

## B. Approving a Claude Code plan (plan mode, highest effort)
Approve only if all are true in the plan as written:
1. It names the files it read, in the order the prompt lists them, and the branch `task/<id>`.
2. It repeats the task's acceptance and stop conditions verbatim and ends in one pull request to `main`.
3. It states it will add, change or remove no value in `defaults.py`, no key in the config schema and no dependency pin; a structural change only with a decision-log line.
4. Every claim it will assert is in the acceptance column; everything else is "reported, not asserted".
5. Outputs a reviewer needs are committed under `installer/tests/`, `docs/` or `docs/benchmarks/`; archives of the box stay outside the clone.
6. Any test or fixture it must change is named, with the reason; fixtures are replaced only by captured real outputs named in the handoff, never edited to pass. A test that is bound to a phase being a placeholder (it runs "the first placeholder") is such a test when the task makes that phase real, and the plan names each one; a dry run of a real phase detects the machine and has no place in a test (D62, D79).
7. It stops on a value it needs that is not in the documents rather than assuming one.
8. For a task that touches the box: every on-box command is listed, marked read-only or writing, with its expected output; nothing runs on the box before the plan is approved. After the approval, a step added to the list is named to Max before it runs when it is read-only; a step, or a command added inside a phase, that changes the box waits for the thread's answer (D73).
9. Where the task judges a result by a tolerance, the plan or the handoff states the spread of the statistic the tolerance applies to (the tool's own error, a pilot or repeated runs); a tolerance within two standard errors of that statistic cannot decide and is named so (D61).
10. It states that no test's verdict depends on the day, the time zone or the machine the test runs on: a date, a time, a name of the machine or a random value that a test needs is given to the code under test (an injected clock, a fixed seed), and no assertion compares with the wall clock (D62).
11. Every limit the plan sets or keeps (a size, a count, a time, a window, a floor) names the real-world constraint it comes from, with its locator: the thing itself first (the model, the file, the protocol), then the hardware. A container of ours is sized to the need and is not a constraint. Where two real limits compete, the choice is a question to Max before the plan, with the numbers of both. A judgement on what a user will accept is never made for him. A limit whose stated source is an assumption, a round number or a value carried over without its reason is not approved (D94).
12. A wait of a procedure of ours (an installer phase, a driver, a probe) is a report and not a limit (D96): the plan names for each wait the measured duration it compares with, with its locator, and what is reported when a step runs longer. No wait is the reason a step is skipped, repeated until it passes or passed over. From T06a on for the two waits it turns into reports (the engine's start and a known answer), and from T06c on for every wait, no wait ends a step that is still working (D103).
Reject with the prompt line it contradicts; answer questions only from the documents; a value that is not in the documents is a stub, never a number. A verdict that needs changes is paste-ready revision text (R1 to Rn); answers are one paste-ready block (A1 to An).

## C. Reviewing a pull request before the merge
In the thread's own clone where the session has one (the planning threads of this project have had read access to the repository through the GitHub integration), otherwise from the diffs and outputs Max pastes:
```
git fetch origin && git switch <branch> && git pull
cd installer && ../.venv/bin/python -m pytest -q && cd ..   # count must not drop; new tests for new functions
.venv/bin/ruff check . && .venv/bin/ruff format --check .
git ls-files -z '*.sh' | xargs -0 -r .venv/bin/shellcheck
.venv/bin/python scripts/check-compose.py
git diff main --stat -- installer/symbiont_install/defaults.py   # empty, or a decision-log line names the change
git diff main --stat -- installer/tests/fixtures/                 # empty, or the handoff names the captured outputs
git diff main -- 'installer/tests/*.py' | grep -nE '^\+.*(20[0-9]{2}-[0-9]{2}|now\(|today\(|time\.time\(|monotonic\()'   # read each hit: a date or a time in a test is one the test gave, never the wall clock's (D62)
git diff main -- docs/TASKS.md            # only the task's status and any refinement with a decision line
git diff main -- docs/decision_log.md     # the session's section; numbers as single roundings of committed files
git diff main -- docs/reference.md        # rows added only as [stub] or [traced] by a code session
git diff main --stat -- <every path on the handoff's untouched list>   # empty
GH_PAGER=cat gh pr checks <n>             # lint and gitleaks green
python3 -I docs/runs/2026-11-24_T06a/thread/review_pr/ledger_digests.py.txt docs/runs/<the task's run folder>   # every digest in a record's "outputs" of the run folder's commands.jsonl equals the sha256 of the committed file of that name; a digest of a file that is not published is a fingerprint of it (D121's packet, finding F3 of PR #21)
```
Then, item by item against the handoff's acceptance list: pass or fail, each fail with the failing line. Where the task ran on the box, compare the pull request body's command transcripts with the handoff's expected outputs; a claim about the box that has no transcript is "not verified". Then one look per pull request: the number or inventory the task exists to produce, against the expectation recorded before the run. Record the count ("n of n, k fixes"). Before every push of a task branch that ran on the box, Max runs the thread's check of the branch (`docs/prompts/<id>_prepush_check.md`, the newest as the model): it searches every object new on the branch, the uncommitted files and the drafted body of the pull request, by value for what stays in the chat and by shape for keys and addresses, with the scanner's generic rule emulated; it names the base and the head by hash, and from the second push on the head already pushed (D79). Max merges with `gh pr merge <n> --squash --delete-branch`, then `git switch main && git pull`. Then every limit the pull request adds, changes or keeps in the files it touches (a default, a constant, a value in a template, a timeout) is read for its real-world source; one without it is a fail with its line (D94).

## D. One at a time
- At most one open task pull request at any time. Two open pull requests both rewrite STATUS.md and TASKS.md and conflict.
- A code session gets the kick-off prompt, the task's row and the handoff file; nothing else from the threads. It may read the reference documents under `~/symbiont-plan/` where the handoff says so; nothing from there is quoted into the repository except configuration structure on lines marked "Reference build example".
- Never run two tasks that touch the same module in parallel.
- The box is touched by one session at a time; a thread never runs commands on the box.

## E. Docs pull requests from a companion thread
- With push access: a branch `docs/<date>-<what>` from `main`, the edits, the checks of section C, a pull request; the thread does not merge.
- Without push access: a bundle as a tree overlay (paths as in the repository) with a checklist from `docs/templates/docs_pr_checklist.md` and, for edits inside existing files, a guarded patch script from `docs/patches/apply_docs_TEMPLATE.py`. Max moves the bundle into the qube with `qvm-copy`; it lands in `~/QubesIncoming/<source qube>/`.
- Verify before the commit: `git diff main --stat`, the pytest run (it includes the shape tests of the documents), ruff.
- Never introduce a status tag or a document shape the shape tests have not been told about.
- Pipes inside table cells split Markdown rows; write "a or b" or "a, b", never a pipe.
- No em-dashes in the documents (spec §11).

## F. Working with Max (standing rules for every thread)
1. Every terminal action is delivered as complete, copy-paste-ready command blocks, in order, with the expected output stated after each block; never "edit the file so that", never a prose description of steps that could be a command.
2. File edits are made by the thread, not by hand: Max uploads the current file (or the thread reads it from the repository), the thread returns the modified file or a pull request, and Max merges. Hand-edit instructions are the fallback only when the file was never shown to the thread, and then they name exact old and new text.
3. Bundles come as a tree overlay with a checklist file that carries the commands of rule 1, the verification lines and the commit, push, pull-request and merge commands.
4. Verification precedes commit: the checklist's checks run before `git add -A`, and a failing check stops the procedure with the failing line sent to the thread.
5. Pagers off in every block (`GIT_PAGER=cat`, `GH_PAGER=cat`); long blocks from a script file; a command piped into `bash` pasted alone.
6. Qubes mechanics: dom0 commands are marked as such and kept separate from AppVM commands; files reach the qube by `qvm-copy`; the template is touched only for package installs (`sudo dnf install` in the template, then shut it down and restart the AppVM).
7. Every handoff message to Max ends with the timeline map (D35): all planned tasks, projected effort, dates, gates, the next step marked.

## G. Reproducibility of outputs
- Rendered templates are deterministic: the same `config.json` and `hardware.json` render byte-identical files except for the provenance header's timestamp, which is excluded from the comparison. Tests render with dummy values and validate the result (`docker compose config`, `xmllint`, `nft -c -f` where available).
- Benchmark and capture outputs under `docs/benchmarks/` carry a sidecar per file: sha256, the exact command, the llama.cpp version or tool version, the commit, the date, the machine (`reference_box` or the dev qube), and whether a rerun reproduced the number within the stated spread.
- Archives of the box (T01's capture, the Library test documents) stay outside the clone; the repository holds their manifest hashes in the decision log, never the files.
- The Project mirror excludes nothing yet; narrow it to `docs/`, `CLAUDE.md` and `README.md` when its capacity passes 1.5 of 2.0 MB (spec §15).

## H. Working on the box
- Before phase 02 has run, a fresh box is reached at the DHCP address its WAN port gets from the router; afterwards at the LAN gateway address over the dev link (D32).
- Read-only first: every capture, benchmark or inspection command is read-only unless the task row says otherwise; `sudo -n` only, never an interactive prompt; `BatchMode=yes` on every SSH call.
- A command that changes the box is run only by a phase of `symbiont-install` (or by the task's named script), after the plan was approved, and its exact command and expected output stand in the pull request body or, where GitHub's limit on the body cannot hold them, in a committed file of the run folder that the body names by path and sha256 (D121).
- Never `set -e` with pipelines in a shell wrapper; Python subprocess calls with explicit return-code handling.
- Nothing from the box's filesystem is committed verbatim: hostnames, MACs, addresses, usernames, disk identifiers and keys are redacted or parameterised, and a probe prints no identifier beyond what it is asked for (D61); a captured real output enters `installer/tests/fixtures/` only after the review confirmed it carries no identifying value beyond the hardware description. Test data and fixtures carry addresses of the documentation ranges in every notation a file can print them in, the hexadecimal one of `/proc/net/route` included (D73). The same holds for every made-up value of an address's shape: hardware addresses come from 00:00:5e:00:53:00 to 00:00:5e:00:53:ff, and a subnet of a config or a token made to look like a log stamp comes from 192.0.2.0/24, 198.51.100.0/24 or 203.0.113.0/24; a value of `defaults.py` written out in a test is not a made-up value (D84). The check before the push cannot tell a made-up value from a real one by its shape, and stops on it.

## I. Secrets hygiene before every commit
- `git diff main --name-only` contains no file from `~/symbiont-plan/`, no `*.pem`, `*.key`, `.env`, htpasswd or `secrets` file.
- `git diff main | grep -nE 'WEBUI_SECRET_KEY|OWUI_API_KEY|secret_key|PASSWORD=|password:|psk:|PRIVATE KEY|sk-[A-Za-z0-9]{8}|eyJ[A-Za-z0-9_-]{10}'` prints nothing but documented placeholder lines.
- Fixtures with credential-shaped fields use low-entropy placeholders (`example-not-a-secret`), so gitleaks stays quiet and no allowlist is needed.
- CI's gitleaks job is the gate; a finding there stops the merge until the history is clean (a rewrite before the repository is public is acceptable only by a decision line). A finding that is proven to be no secret is ignored by an entry of `.gitleaksignore` in the form `file:rule:line`, with a comment that says what the value is and a line in the thread's packet; never by an allowlist in a scanner config, by a rewrite or by a change of a record (D74).
- The scanner's generic rule fires on one of its keywords (key, token, secret, password, auth, api, access, credential) followed by a separator and a value of ten or more characters with an entropy above 3.5: a hash beside such a word in a record's file name is enough. The thread's emulation of that rule is `docs/runs/2026-11-20_T04/thread/gl_emulate.py.txt`.
