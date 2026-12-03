# What the README by state rests on, as the P1 thread read it on 2026-12-03 (UTC) at main 481df86 and on this pull request's tree.
# Every line below is printed by a script from the files of the repository; nothing is from memory.

## the tasks that the README names, with the status cell of docs/TASKS.md
T00: done (PR #1, squash-merged 7df8688; the review 9 of 9, 1 fix D25)
T01: done (PR #3, squash-merged 1391241; the review 10 of 10, no fix request)
T01b: done (by hand with the T01b companion thread on 2026-11-18; acceptance 3 of 3; `k9_install_minutes` left a stub)
T02: done (PR #7, squash-merged 4b78cc5; the review 7 of 7 in three rounds, 4 findings fixed in the first; SYCL not run; the backend per model D50 and the 
T03: done (PR #10, squash-merged 1e12e94; the review 8 of 8 in two rounds, 1 fix; Wi-Fi as the only uplink at the second attempt, D40; C6 answered)
T04: done (PR #12, squash-merged 66da33d; the review 11 of 11, 2 fixes; Gate 1 met by the record on 2026-11-20)
T05: done (PR #14, squash-merged e6c8f73; the review 10 of 10, no fix)
T06: done (PR #18, squash-merged 6986417; the review 13 of 13, no fix; acceptance item 9 as D86 amends it)
T06a: done (PR #21, squash-merged 9ed13fb; the review 13 of 14, item 6 not met as written with a slot busy, 3 fixes)
P1: ready
T06b: blocked (it runs after P1 by Max's order of 2026-11-30, D132; the five test documents are owed by Max, outside git)
T06c: blocked (it runs after T06b, whose thread writes its handoff; D103)
T07: blocked (by depends_on)
T08: blocked (by depends_on)
T09: blocked (by depends_on)
T10: blocked (by depends_on)
T11: blocked (by depends_on)
T12: blocked (by depends_on)

## the run folders that the README names: the records of commands.jsonl and how each ran
docs/runs/2026-11-20_T03/: 117 files; commands.jsonl 105 records, 15 of them name bootstrap.sh
docs/runs/2026-11-20_T04/: 95 files; commands.jsonl 95 records, 6 of them name bootstrap.sh
docs/runs/2026-11-21_T05/: 84 files; commands.jsonl 91 records, 5 of them name bootstrap.sh
docs/runs/2026-11-22_T06/: 118 files; commands.jsonl 115 records, 8 of them name bootstrap.sh
docs/runs/2026-11-24_T06a/: 343 files; commands.jsonl 414 records, 37 of them name bootstrap.sh
docs/benchmarks/2026-11-k9.md: 816 lines

## the phases of the installer: built, or a placeholder
p00_preflight.py: 361 lines; built
p01_base.py: 544 lines; built
p02_network.py: 440 lines; built
p03_encryption.py: 350 lines; built
p04_engine.py: 779 lines; built
p05_models.py: 821 lines; built
p06_kvm.py: 1085 lines; built
p07_vm_stacks.py: 909 lines; built
p08_portforward.py: 222 lines; built
p09_security.py: 25 lines; a placeholder (PlaceholderPhase)
p10_airgap.py: 23 lines; a placeholder (PlaceholderPhase)
p11_console.py: 23 lines; a placeholder (PlaceholderPhase)
p12_verify.py: 23 lines; a placeholder (PlaceholderPhase)

## the folders of the repository map
verify/: 3 files, 36 lines: symbiont_verify/__init__.py, symbiont_verify/airgap.py, symbiont_verify/system.py
console/: 5 files, 22 lines: README.md, api/symbiont_console/__init__.py, sudoers.d/README.md, systemd/README.md, ui/README.md
companion/: 1 files, 14 lines: README.md
scripts/: 6 files, 21227 lines: README.md, bench_engine.py, capture_reference_build.py, check-compose.py, dev_install.py, secret-scan.sh

## what docs/STATUS.md section 1 says of the state (its own sentences)
- Built and merged: phases 00 to 08, with T06a's changes to phases 01 and 03 to 07.
- Phases 09 to 12 are placeholders.
- The box at the last record (2026-11-29 16:08 UTC): phases 00 to 08 in place on kernel 7.0.0-44, both VMs running their stacks, the engine's three units running since 2026-11-26 06:56:53 UTC. Nothing ran on the box after that record.

## the links of the four files
README.md: 23 relative links, 0 without a file or a folder
SECURITY.md: 2 relative links, 0 without a file or a folder
CONTRIBUTING.md: 5 relative links, 0 without a file or a folder
docs/README.md: 19 relative links, 0 without a file or a folder
README.md: 93 lines; 20 table rows, each with the same number of cells: True; em-dashes: 0
the heading that the reading path quotes stands in docs/decision_log.md: True

## read at GitHub's documentation on 2026-12-03 (docs.github.com), before anything was written about pull requests, issues and reports
- "Disabling pull requests": under "Features" a repository deselects "Pull requests", or selects "Collaborators only" in the dropdown under it.
- "Disabling issues": under "Features" a repository deselects "Issues", or selects "Collaborators only" in the dropdown under it.
- "Configuring private vulnerability reporting for a repository": for public repositories; Settings, "Security and quality", Advanced Security, "Private vulnerability reporting", Enable.
- "Privately reporting a security vulnerability": the reporter opens the tab "Security and quality" of the repository and clicks "Report a vulnerability".
The rows of docs/reference.md that carry them: github_pull_requests_setting, github_issues_setting, github_private_vulnerability_reporting.
