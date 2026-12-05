# Expectations: P1, written by the T06a companion thread on 2026-11-30

For the next companion thread only. No code session belongs to P1; this file exists because every handoff has one, and it keeps what the T06a thread expects apart from what the task has to do. Everything here was written before the task began, to check against, never to assert.

## State

`main` at `791768f` (PR #23, part 2 of the T06a thread's closing packet, on `4d69bbe`, PR #22) plus the docs pull request that adds this file (the thread's quick-add after Max's talk on the timeline). Normative documents, in order: docs/STATUS.md, docs/decision_log.md (D14, D36, D73, D74, D79, D121, D130 to D135; O26, O27; C25; the quick-add's section of 2026-11-30), docs/spec.md (§9 row 9, §11, §13), docs/TASKS.md (the row P1), docs/qc_checklist.md.

The private repository as read on 2026-11-30 (`docs/runs/2026-11-24_T06a/thread/public_first_pass/`): private, under Apache-2.0, 23 pull requests, no issue, no comment, no release, no tag, 89 Actions runs; `main` with 24 commits and one root; `main` and the 23 pull request heads together 297 commits; the head `ed0dba8`, replaced by a force push, served by GitHub with 61 commits only under it. None of that but `main` reaches the public repository (D131).

## First job of the next thread

1. Read this file, the handoff, docs/qc_checklist.md and docs/STATUS.md; state the next step in two lines.
2. Send Max the first message of the handoff's item 1: the five values, O26, O27, the capture archive's place, the article's place and form.
3. Before any document is written, think three things through: how the two values files are made and how the search runs in the session and in the qube without a value ever being shown; the form of the check for a push to the public repository; how the fresh thread gets the artifact and nothing else.

## The look: what the task exists to produce

| quantity | expected | derivation (inputs with locators) | what a deviation would mean |
|---|---|---|---|
| hits of the five values in what is pushed | 0 | the first pass of 2026-11-30: none in 297 commits, 3103 blobs and 1307 trees (`scan_git_2026-11-30.txt`) | a value entered after the pass, or the pass's matching between word boundaries missed a form that the check knows; a stop |
| hits of the old build's values in `main`'s history | 0, and not known | the capture of T01 was redacted by its script and reviewed (PR #3); spec §11 kept the guides' values out of the documents; no scan has searched for them by value | a stop: the history cannot change without new hashes, and the ways and their costs go to Max |
| lines with the earlier name at the head after the handoff's item 5 | 0, from 30 lines in 11 files at `791768f` when the case is ignored, 28 in its exact spelling | `reads_2026-11-30.txt` | a spelling that the script did not cover, or a file name of a Project document |
| blobs of `main`'s history with the earlier name | 95 of 2663 at `791768f`, and those of the merges since | the same transcript | none: the history keeps the name by D135 |
| refs of the public repository after the first push | one, `main`, at the released commit, with the commits of `main` up to it (24 at `791768f`, and the merges since) | D131 | a second ref means that more than `main` was pushed (C25) |
| components of the README by state | at `791768f` two of its six bullets are built and run on the box: the engine, and the two VMs with Open WebUI; phases 09 to 12 are placeholders; `verify/` 3 files, `console/` 5, `companion/` 1 | docs/STATUS.md section 1; `reads_2026-11-30.txt` | a README that says more than that; the fresh thread will name it |
| the fresh thread's verdict | not predicted | | |
| the task's span | not projected | the first task of its kind; no measured span exists | |

Expected shape of the other outputs, not asserted: five publication-safe files, each with its header and its closing list of what was removed by kind; one docs pull request for the earlier name, with every changed line listed by file and line number; the check for the public push with its control and its regression; the article's draft in the chat.

## The choices that are Max's

1. The name of the public repository (O26) and its settings: issues, discussions, the wiki, Actions.
2. The root commit's mail address (O27).
3. Whether the Master Plan enters the planning document. D14 says no, and the T06a thread read his words "the improvement plan files" as the improvement report and the improvement plan alone; the reading was put back to him in the hand-off message.
4. The name of the folder of the publication-safe documents, on the thread's proposal.
5. Where the article is posted, its form, and whether a copy enters the repository.
6. Every later release of a merge to the public repository.

## What the T06a thread worked out, and what it did not verify

- GitHub's page "Setting repository visibility" (docs.github.com, the section "Consequences of changing a repository's visibility", "Changing from private to public"), read on 2026-11-30 through a fetch that returns an answer about the page and not its text: a repository that is made public shows its Actions history and logs to everyone and publishes its changes as activity. By the same answer the page says nothing of pull requests, issues or commits that no branch reaches. It matters for the handoff's item 8, where the new repository is private until the verdict.
- Not verified: how a public repository can treat pull requests and issues that strangers open (the handoff's item 6); whether a "#N" in a commit title of the public `main` becomes a link once an issue or pull request with that number exists there. Both are leads; read them at GitHub's own documentation.
- The capture archive: by `docs/reference-build.md` it lies outside the clone in the dev qube under `~/symbiont-archive/`, 252 files of which 46 are document files. The names of those documents are Max's and are never shown.
- The Project's originals hold plaintext credentials (the Project block says so). A search of the Project once returned one in the T06a thread; nothing of it is repeated anywhere.
- Not read by the T06a thread: the form of the architecture diagram in the Project (an image or a text diagram); the everyday-use procedures, a PDF among the Project's files; the improvement plan, a word-processor file.

## Mechanics the next thread needs

- New decision numbers start at D136, open questions at O28, concerns at C26.
- The session's reach, as the T06a thread found it: GitHub's REST interface for this repository through `gh api`; not its GraphQL interface, so `gh pr view` and `gh pr checks` fail there; git over the proxy, with pull request heads as `refs/pull/<n>/head`. A fresh clone can be shallow: read `git rev-parse --is-shallow-repository` before a count over the history.
- The check before the push in its fourth form: `docs/prompts/T06a_prepush_check.md` and the makers, stand-ins and regression under `docs/runs/2026-11-24_T06a/thread/p/`. The T06a thread's private folder does not travel; those files hold what the next thread needs to build its own.
- The tests of the documents' shape (`installer/tests/test_docs_shape.py`): the headings and the length of docs/STATUS.md, whole task rows, reference rows with tag and locator, the decision numbers, no em-dash, and a handoff and an expectations file in pairs. `ruff format --check .` reads the Markdown files too.
- The Project's sync reads `docs/`, `.claude/` and README.md of `main` of `max314-g-s2/symbiont-os`, without `docs/runs/` and one folder of benchmarks (its configuration as read on 2026-11-30). It stays on the private repository (D131).
- The timeline map (D35) carries no date for a step that is not done (D130).

## After the run (filled by the P1 thread, copied into its closing packet)

- The look: the first five rows, as the first thread measured them, stand in the table "The look so far" of `expectations_2026-12-03_P1.md`, each with the file of its value. Refs of the public repository after the first push: one, `main`, at `c50a128` with 37 commits (`docs/runs/2026-12-03_P1/thread/push/rest_read.txt`): met. The fresh thread's verdict, not predicted: for publication as it stood, with 13 findings (`docs/runs/2026-12-03_P1/thread/review/`). The task's span, not projected: from the kick-off on 2026-11-30 to the closing packet of 2026-12-05, in three threads and 15 pull requests, #25 to #38 and the packet, without the article (D162).
- Errata on these expectations: the first row expected 0 hits of the five values, and the scan found 1 object, the message of `1e12e94`, kept by D138; the fourth row's count of blobs with the earlier name was taken at `791768f` and grew with the merges (errata (d) and (e) of the first thread). The expected shape "five publication-safe files" became six (D143). The order of the handoff's items 8 to 11 changed twice by Max's rulings: the review read no draft of the article (D153), and the article follows the closing packet (D162).
