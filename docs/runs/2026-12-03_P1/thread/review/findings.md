# The fresh thread's review: what became of each finding

Item 8 of `docs/handoffs/handoff_2026-11-30_P1.md`: "Its verdict and its findings are recorded as it gave them; each finding is closed or put to Max." The verdict is `fresh_review_verdict.md` in this folder, as the fresh thread gave it and as Max passed it on (27368 bytes, 194 lines, sha256 `aba98a811941bc13d20e28f5c9f4cff7f632dbd079aeac2ae588ddf178cc891e`). The prompt is `fresh_review_prompt.md` (4154 bytes, sha256 `63bdefee220d34a85c025e8540cf15a4cbae3254d1e197f9cce20c01101d12f0`). This file is the second P1 companion thread's, written on 2026-12-03 (UTC).

## The verdict, and whether it stands

"Yes: I would make this repository public as it stands, and nothing has to change first." Reviewed: `max314-g-s2/symbiont-os-public` at `c50a1281722ab7cd99e9acec49960f1fda759e35`, in a clone with the whole history.

The review was to be by a thread that had seen none of the work. The verdict's section 1 says what reached it beyond the prompt and the clone: Max's standing preferences, his short profile, and the listing of his memory files with one line each, among them this Project's folder. It opened none of them and searched no earlier chat; one of its word sweeps used four terms taken from them and three generic ones, and no finding rests on those. Max chose a plain new chat with this risk named (D158). Asked whether the verdict stands as the review by a fresh thread, he answered "It stands (Recommended)".

## What the companion thread checked in its own clone

Finding 5: line 4 of `.github/ISSUE_TEMPLATE/config.yml` names the security policy of the private repository. Finding 6: `docs/STATUS.md` at `c50a128`, lines 7 and 8 and section 2, as the finding says. Finding 11: line 864 of `docs/decision_log.md` reports the changed record, and `docs/runs/2026-11-24_T06a/thread/README.md` has no word of it. Finding 12: `docs/security-model.md` and `docs/roadmap.md` do not exist; the three rows of `docs/reference.md` cite documents that are not published; `LICENSE` is the Apache text with its placeholder line. Each holds. The other findings were not checked again: 1 to 4, 7 and 8 restate what the decision log keeps, and the counts of 9, 10 and 13 are the reviewer's.

## The findings

| finding | what it is | what became of it |
|---|---|---|
| 1 | 17 commit messages link to ten Claude sessions | kept by D144; Max, with the review before him: "All stay, never share (Recommended)"; the standing rule is C27 |
| 2 | the root commit's personal mail address, and the author's full name on every commit | kept by D137; confirmed by Max on 2026-12-03 (D160); final with the switch |
| 3 | the reference build's earlier name, one git command away in the history | kept by D135, which chose the head only; confirmed by Max on 2026-12-03 (D160); final with the switch |
| 4 | the history names a private person by relationship | kept by D146; confirmed by Max on 2026-12-03 (D160) |
| 5 | the issue chooser's security link points to the private repository | closed by this pull request: the line names the public repository's policy; `.github/` touched in this one line by Max's word, "The link only (Recommended)" (D159) |
| 6 | `docs/STATUS.md` says that nothing is public yet | closed by this pull request: the file is rewritten and reads true on the day of the switch |
| 7 | small personal details add up to a profile | each is known to the record (D138 for the two tokens of `1e12e94`); confirmed by Max on 2026-12-03 (D160); final with the switch |
| 8 | the fingerprints of the initramfs host keys | recorded since T03 and named as kept in `docs/STATUS.md`; confirmed by Max on 2026-12-03 (D160) |
| 9 | the record cites hashes that only the private repository holds; a "#N" may become a link once the public repository has issues | put to Max, not before the switch by the reviewer's word: one sentence in the README. Open for the closing packet |
| 10 | three frictions on the reader's path: a run folder without an index, a review at line 576 of a large file, words of the method that no page defines for a stranger | put to Max, not before the switch. Open for the closing packet |
| 11 | one ledger digest no longer matches its file, and the note of it is far from the ledger | put to Max, not before the switch: one line in the run folder of T06a. Open for the closing packet |
| 12, first point | `SECURITY.md` speaks of `docs/security-model.md` as if it existed | closed by this pull request: the sentence says that the file is not written yet |
| 12, second point | two issue templates point to a file and to components that do not exist | recorded as known, for T12; `.github/` stays untouched there by Max's word (D159) |
| 12, third point | three rows of `docs/reference.md` cite only documents that are not published | known and stated: the first quick-add of this thread says that the rows of the Integration Guide alone and of the Business Case keep their locators (D143, D14). The rows themselves do not say so. Put to Max with 9 to 11. Open for the closing packet |
| 12, fourth point | `LICENSE` names no copyright holder; the root commit carried another licence | put to Max; nothing is proposed. Open for the closing packet |
| 13 | no record of the check at the commit that was pushed | closed by this pull request: `../push/max_run3.out`, Max's run at `c50a128` |

## What the review says it did not cover

Its section 2 lists it. Of weight for the switch: no scanner ran in its session, and a value without a shape (an ordinary word used as a host name, a Wi-Fi name) would pass its patterns. Both are what the check before the push covers in the qube, by value, from Max's own files (C26 says what no check covers after the first P1 thread: a credential of the originals).
