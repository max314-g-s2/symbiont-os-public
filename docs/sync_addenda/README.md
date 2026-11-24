# docs/sync_addenda

Late inputs, one addendum per input, from `docs/templates/sync_addendum.md` (the quick-add protocol: receive, write the addendum, put it into the open docs pull request or a small one of its own, record it in the closing packet).

## Index (append one line per addendum)

| Date | Item | Values filled | Pull request |
| --- | --- | --- | --- |
| 2026-11-18 | Max's inputs during T01: the answers to O1 to O5, the drive, the dev environment, the power socket | `python_dev`, `k9_drive_symbiont`, `gate_dates`, SECURITY.md | the T01 closing packet |
| 2026-11-18 | Max's inputs during T01b: the mirror finding, the UTC convention, O7, the measurements of the fresh box, the decisions D42 to D48 | the rows `k9_fresh_*`, `k9_installer_wifi`, `python_box`, `k9_drive_symbiont`; spec §11 | the T01b closing packet |
| 2026-11-18 | Max's inputs after the T01b packet: D39 applied, O6 closed, the power socket cleaned, the miss of block 9 | `python_dev`, `tests_at_main`, `fedora43_python312` | the T01b quick-add |
| 2026-11-18 | Max's input at the start of T02: the output of block 9 of docs/dev_link.md with the T01b thread's reading, checked against the installer's source | `k9_install_minutes` | the T02 closing packet |
| 2026-11-20 | Max's input after the T02 packet: the test run in the dev qube at `9891f10`, 1 failed and 302 passed, with the thread's reading | `tests_at_main` | the T02 quick-add |
| 2026-11-20 | Max's inputs during T03: the test runs in the dev qube, the Wi-Fi network's security mode, the power socket, the unlock as his terminal showed it, the check before the push, his answer on O12 | `tests_at_main`, `k9_installer_wifi`, `session_hours_t03`, `t03_dhcp_offer`, `t03_unlock_over_ssh`, `cryptroot_unlock_tries`; C9 | the T03 closing packet |
| 2026-11-20 | Max's inputs during T04: the test run in the dev qube at `b6a85c3`, the Wi-Fi file removed, the outputs of the check before each push and of the base check, the pushes, the merge, D74 by passing on the fix request | `tests_at_main`, `session_hours_t04`; D74 | the T04 closing packet |
| 2026-11-21 | Max's inputs during T05: the plan and the session's messages as relayed, the probe from the dev link, the three runs of the check before the push, the push, the merge | `tests_at_main`, `session_hours_t05`; D80 to D85 | the T05 closing packet |
| 2026-11-22 | Max's decision during T06 on the window of a model and his rule on limits, with the thread's readings and its inventory of the limits that stand without a source | none; D93, D94 | the first T06 quick-add (PR #16) |
| 2026-11-22 | Max's answers to that inventory: the precision of the weights and of the context cache, the waits of our own procedures, with the facts checked for them | none; D95, D96 | the second T06 quick-add (PR #17) |
| 2026-11-22 | Max's inputs during T06: his word on D81 to D83, the session's questions, plans and reports as relayed, his two looks, his answers on documents, the session's lifetime, the bound of D49 and the use cases, the check before the push, the push, the listing, the merge | `tests_at_main`, `session_hours_t06`, `t06_login` to `t06_after_boot`; D86 to D92, D97 to D100 | the T06 closing packet, part 1 |
| 2026-11-22 | Max's inputs after part 1 of the T06 packet: the merge of PR #19 as his terminal showed it, and his answers on where a bigger document begins and on the shared engine | `tests_at_main` (its locator), the rows under "Inputs of T06a"; D101 to D104; O19 and O20 closed | the T06 closing packet, part 2 |
