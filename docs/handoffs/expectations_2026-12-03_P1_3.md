# Expectations: P1, third thread (items 10 and 11), written by the second P1 companion thread on 2026-12-03

For the next companion thread only. The expectations of 2026-11-30 and of 2026-12-03 stand; this file adds what the second thread measured against them, and what it expects of the rest. Everything here was written before the third thread began, to check against, never to assert.

## After the second thread's run

| quantity | expected | measured | verdict |
|---|---|---|---|
| the check's result on the head that is released | `RESULT: clean`, every allowance named | clean at `c50a128` with no base and at `16ddc00` with `c50a128` as base, by Max's runs in the qube (`push/max_run3.out`, `push2/max_run4.out`) | met |
| hits by value in the qube | those of Max's run of 2026-12-02 | the first run of the new check stopped on one more kind, a name under `documents/`, which no earlier form had searched; one name, the reference build's own guide (D155) | a deviation, read and ruled before any push |
| refs of the public repository after the first push | one, `main`, at the released commit | one, at `c50a128`, by REST and by a clone; 37 commits | met |
| the public repository's settings | pull requests off; issues for collaborators only; private vulnerability reporting enabled | those three, and comments on commits off, no Wiki, no Projects, Actions disabled; two of them stand on Max's word | met, with one setting that D147 had not named (D156) |
| the fresh thread's verdict | not predicted | "Yes: I would make this repository public as it stands, and nothing has to change first"; 13 findings | |
| the span of items 7 to 9 | not projected | one UTC day, 2026-12-03, with three pull requests before this packet | |

## Expected of the third thread

| quantity | expected | derivation (inputs with locators) | what a deviation would mean |
|---|---|---|---|
| the check on the merge of this packet, with `16ddc00` as its base | `RESULT: clean`; 1 commit new | the second thread's run of the check over this packet's branch on a stand-in (the section of this packet in docs/decision_log.md) | a stop; nothing is pushed; the output goes to the thread |
| refs of the public repository after that push | one, `main`, at the merged head; 39 commits | D131 | a second ref means that more than `main` was pushed (C25) |
| a read without credentials | the public repository's page answers 200 and the private one's 404 | `switch/max_switch_terminal.txt` | a private page that answers is a private repository that is not private |
| the article's review by a fresh thread | not predicted | | |
| the span of items 10 and 11 | not projected | | |

## The choices that are Max's

1. His word on the open findings 9 to 12 of the review, and on the copy of a check file among the Project's docs.
2. The article: post or article, its length, what it names, whether a copy enters the repository, and whether it passes a fresh thread before it is posted (the last sentence of D153).
3. GitHub's secret scanning in the public repository, which reads "disabled".
4. Every later release of a merge to the public repository.
