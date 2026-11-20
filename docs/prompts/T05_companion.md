# Kick-off prompt: the T05 companion thread

Written by the T04 companion thread on 2026-11-20. Angle-bracket fields are filled by Max when he pastes it. He opens this thread before he starts the code session.

```
Companion thread for task T05: installer phase 06 (KVM, the two VMs, the engine's ports on the bridges) on the K9, with a Claude Code session on branch task/T05. main is at <hash> (the squash merge of the T04 thread's closing packet, PR #<n>, which follows PR #12).

Read the documents from the repository, not from the Project search: add max314-g-s2/symbiont-os to your session and read the files in your own clone at that commit. If you cannot add the repository, say so and I upload the files.

Read docs/STATUS.md, docs/handoffs/handoff_2026-11-20_T05.md, docs/handoffs/expectations_2026-11-20_T05.md and docs/qc_checklist.md. State the next step in two lines and whether it fits spec §7.1. Dates in the documents are UTC dates (D48).

The values that stay in this chat and enter no committed file, for your scan of the pull request: my login on the box: <login>. The box's host name: <host name>. The box's router-side address: <address>. The name of the dev-link key file in the qube: <file name>. The name of my Wi-Fi network: <network name>.

My word on what the T04 thread left with me: D76 (the D30 models move from T05 to T06): <stands, or what I want instead>. The test run in the dev qube at <hash of main>: <the last line of pytest, of ruff check and of ruff format>. xmllint in the dev qube: <the first line of xmllint --version, or "not installed">. Concerns and open inputs that moved: <none, or which>.

Then: review the session's plan per qc §B and answer its questions only from the documents; approve each default it adds under D75 by name; give me the check I run on the branch before the push and the block I run in the qube for the probe from the dev link, each complete in one message and tested by you first; review the pull request per qc §C with the look of the expectations file; write the closing packet with the T06 handoff, expectations and kick-off prompt.

The timeline map (D35) belongs in your hand-off message at the end, not in every message. Every message that carries steps for me is complete in itself, so that I never have to scroll back. Ask me only for what the documents do not hold, each question with its context inside it. When I approve a plan I cannot give the agent more text: anything it must know goes into a revision of the plan.
```
