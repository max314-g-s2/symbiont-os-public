# Fix request: T03, review of PR #10, round 1 (the T03 companion thread, 2026-11-20)

Given to Max on 2026-11-20 after the review of PR #10 at `f0e7fcd`, and pasted by him into the T03 session, which answered with the commit `f574c8b`. The text below is the request as given, with one change: the two tokens it asked to replace are written `<token 1>` and `<token 2>` here, because they are the values that finding F1 is about (qc §H; D67). The tokens it asked for in their place are documentation addresses and stand as given.

```
T03 thread, review of PR #10 at f0e7fcd, round 1. Acceptance: 8 of 8 pass in the thread's clone (451 passed, 322 subtests; ruff, shellcheck and the compose check clean; both CI runs green; the untouched list empty; all 115 outputs of the run folder equal their sha256 in commands.jsonl). Auto-fix stays off. One fix before the merge. Nothing runs on the box.

F1. installer/tests/test_dev_install.py, test_route_addresses_in_hex_are_masked (lines 585, 586, 590 and 591): the rows and the two assertNotIn lines carry <token 1> and <token 2>, which decode to the router's address of the box's network and to the resolver of its provider, as /proc/net/route prints them. qc §H: an address from the box is redacted or parameterised, in a test as in a fixture. Replace <token 1> by 010200C0 (192.0.2.1) and <token 2> by 4B6433C6 (198.51.100.75), in the two rows and in the two assertions. Both replacements are outside the ranges redact_route keeps, so the test asserts what it asserted before. No other line and no other file changes.

If any other test, fixture or document on the branch carries a value taken from the box in another notation (hex, reversed, split), name it in your reply and do not change it.

Then: the tests (451 expected) and ruff as CLAUDE.md says; one new commit with the trailer, "T03: review fix F1: documentation addresses in the hex route test"; no amend, no rebase, no force-push, the pushed commits stay as they are; no edit of the pull request body and no change to the documents (the thread records the round). Tell Max to push with "git push" and stop.
```
