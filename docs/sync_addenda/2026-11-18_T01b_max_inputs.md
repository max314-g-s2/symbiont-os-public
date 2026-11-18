# Sync addendum 2026-11-18-T01b-max-inputs

Source: Max's messages, transcripts and seven photos in the T01b companion thread on 2026-11-18 (UTC); no files, nothing through `~/QubesIncoming/`. T01b had no code session and no pull request of its own, so the inputs ride in the thread's closing packet.
Read: the finding about the Project's mirror; the dating convention; the state of the handoff's item 1 (the image on the stick, the drive without heatsink, the copy of the archive); the answer to O7; the materials at hand; the transcripts of the measurements; the answers to the thread's eleven closing points. Not in them: exam and commencement dates (not known to Max); the clock times of the install and of the Wi-Fi test; the wordings of the screens that were not photographed; the Wi-Fi network's security mode; the slot the old drive came out of, the label of the stored drive and the fixing of the power cable; a choice on O6.

## Values filled

| Path | Old (status) | New (status) | Locator | Note |
| --- | --- | --- | --- | --- |
| docs/reference.md, `k9_drive_symbiont` | Samsung 990 Pro, 1 TB ([assumed]) | the same, without heatsink, with its model string and firmware revision ([measured]) | `lsblk` and the firmware file in Max's transcript; the variant by his statement | D38 |
| docs/reference.md, the five rows `k9_fresh_*` of the T01 packet and `k9_installer_wifi` | empty ([stub]) | the measured values ([measured]) | Max's transcripts and photos | the task's own records, listed here because they arrived in the chat |
| docs/reference.md, `python_box` | 3.12 ([assumed]) | 3.12.3 ([measured]) | `python3 --version` in Max's transcript | |
| docs/reference.md, `k9_install_minutes` | empty ([stub]) | empty ([stub]) | none | Max kept no clock times; the installer's log on the box holds them |
| docs/reference.md, `ubuntu_24045_iso` | the image's size and hash ([literature]) | the same, with Max's own verification in the note | his transcript: a good signature, `sha256sum -c` OK, the copy on the stick read back | the thread could not open the listing again (status line 3 of the packet) |
| docs/spec.md §11 | no dating convention | dates and gates are UTC (D48) | Max's message | status line 2 of the packet |

## Decisions touched

New: D42 (the HWE stack before the benchmark), D43 (a scratch volume for T02), D44 (llama.cpp v1.0.0), D45 (the sources of model files), D46 (the reference build's two chat models as controls for V2), D47 (the correctness criterion), D48 (UTC dates), each confirmed by Max's "yes to all" on the thread's list. The statuses of D38 and D40 carry what T01b found. A backlog line in spec §15 (the OpenVINO backend) was confirmed with them.

## Tasks touched

T01b: done. T02: the row names the HWE stack, the controls, the criterion and what the task writes on the box, and its inputs cite spec §8; ready. T03: C7's answer and finding 1 of docs/install.md bear on its preflight check of both NICs. T12: the items of docs/install.md, "Findings of T01b". No reference output has to be regenerated.

## Open inputs

Closed: O7 (the copies of the reference build's documents stay in the dev qube; they are test files). Answered: C7. Moved: O6 to the T15 handoff, with the finding of row `github_pull_refs`; Max has not chosen. Opened: O9 (discovery from a Qubes qube). Still open: C9 (no contact cleaner at hand; Max's rule for now is not to touch the box while it runs), O8.

## Acceptance

The closing packet's pull request carries these changes; the shape tests of the documents pass; the login, the addresses, the hardware addresses and the serial number that the transcripts and photos show appear in no committed file.
