# Expectations: T01, written by the planning thread "Strategy 1" on 2026-11-18

For the next companion thread only. The code session does not open this file (CLAUDE.md "Method"; `.claude/settings.json` denies it; the kick-off prompt says so). Everything here was written before the run, to check against, never to assert.

## State

`main` at `7df8688` (PR #1, Session 0) plus the docs pull request that adds this file (the squash merge is the base of `task/T01`). Normative documents, in order: docs/STATUS.md, docs/decision_log.md (D21 to D37, the Session 0 section, C7), docs/spec.md (§1, §5, §11), docs/TASKS.md (T01, T01b), docs/qc_checklist.md (B, C, H, I). Numbers in force: `ref_build_models` 4; `ref_build_containers_vault` 2; `ref_build_containers_studio` 6; `ref_build_vm_ram_gb` 16; `tests_at_main` 147 plus 6 shape tests; `k9_ram_gb` 96; `k9_nics` 2 (all in docs/reference.md). Standing concerns: C7 (second NIC link-local after a fresh install) is answered by T01b, not T01; C1 (calendar) open pending O1. Open inputs: O1 to O5; for T01 the SSH user and the sudo arrangement on the old box.

## First job of the next thread

1. Read this file, the handoff, docs/qc_checklist.md and docs/STATUS.md; state the next step in two lines and whether it fits spec §7.1; think the task through before Max reports the session's setup.
2. Answer the agent's questions only from the documents; approve or reject the plan per qc §B; the plan must state the items of the handoff's "State in the plan", above all the complete `--list` output marked read-only item by item (qc §B item 8).
3. Review the pull request per qc §C, with the look below. Then write T01b's checklist for Max (drive swap, install per `docs/install.md`, the measurements that fill `k9_fresh_*` rows) and the T02 handoff.

## The look: what the task exists to produce

| quantity | expected | derivation (inputs with locators) | what a deviation would mean |
|---|---|---|---|
| models listed by `ollama list` | 4: qwen3:30b-a3b, qwen3:32b, deepseek-r1:70b, nomic-embed-text | `ref_build_models` (As-Built, "The LLM models") | fewer: a model was removed since February 2026 (record, no action); more: Max added one (record it; a candidate for the optional manifest entries) |
| containers per VM | Secure VM 2 (Open WebUI, docling-serve); Insecure VM 6 (nginx, Open WebUI, SearXNG, Valkey, docling-serve, Local Deep Research) | `ref_build_containers_*` (As-Built; Integration Guide v6.0 Phase 14) | a difference means the As-Built doc and the box diverged; the box is right, the inventory records it, and spec §10's stack lists are checked against it |
| libvirt networks | 2 custom (isolated for the Secure VM, NAT for the Insecure VM); the Insecure network's XML has a forward element, the isolated one has none | As-Built "The security architecture", Layer 3 | a forward element on the isolated network would be a finding against the reference build itself (report to Max, do not touch) |
| redactions | at least 1 in each VM's `.env` (WEBUI_SECRET_KEY); at least 1 in the SearXNG settings (secret_key); at least 1 in the watchdog unit or script (token or API key); 0 in `lspci`, `free`, `lsblk`, `vgs`, `cpuinfo` | the Integration Guide v6.0 Phases 14, 15, 22 (the files that hold secrets); the hardware outputs hold none | zero redactions in an `.env` means the pattern missed the key form (check `KEY=value` against `KEY: value`); a redaction in a hardware output is a false positive worth a look |
| fixture format differences | at least one for `lsblk_k9_luks.json` (the old box has no LUKS and a 1 TB Crucial drive, so the structure differs, not only values) and for `lspci_nn_k9.txt` (device IDs and names beyond the three known ones); `free_b_k9.txt` and `vgs_k9.json` format identical | fixtures README "Uncertain points" | a parser-breaking difference (a missing key, a different column) is a T03 finding; value differences are expected by design |
| documents archive | the uploads of two Open WebUI containers plus the drop folders; size unknown | nothing in the record states it | over 30 GB stops the copy per the handoff; a near-empty uploads directory means the knowledge base lives elsewhere (ask Max) |

Expected shape of the other outputs, not asserted: `commands.log` between 40 and 80 lines; `MANIFEST.sha256` one line per written file; `docs/reference-build.md` under 300 lines; `docs/install.md` 12 to 16 screen sections.

A result that matches an estimate to more digits than the estimate deserves is a warning: it may mean the code reads the estimate's input and not the real one.

## Mechanics the next thread needs

- The old box is reached from the dev qube over the dev link at the LAN gateway address of the default subnet (D32: the qube is `.2`, the box is `.1`); the SSH user is Max's account on the old box and goes into the kick-off prompt; whether the host holds a key for the VMs is unknown (the Operations Manual shows password logins to the VMs, which the capture cannot use; "not captured: no key" is the expected outcome for the VM groups unless Max installs a key first).
- Passwordless sudo on the old box: unknown. The runbook offers Max the one-line sudoers drop-in before the session and its removal after; if he declines, root-only items come back as "not captured" and the thread decides whether a second run is worth it.
- The archive stays in the qube under `~/symbiont-archive/`; it is the only copy of the knowledge-base documents outside the old drive, so the thread tells Max to back it up before T01b pulls the drive.
- The Project mirror holds the whole repository; no narrowing yet.

## Sharpened before the run (by the T01 companion thread on 2026-11-18, before the session's plan was seen; kept outside the repository until the session had reported)

- Errata on the handoff and on the table above: (E-a) the handoff's guard forbids `virsh net-` although its item list needs `virsh net-dumpxml` and `virsh net-dhcp-leases`; (E-b) the manifest transcript of acceptance 5 would publish document file names; (E-c) "two images in the Secure VM and six in the Insecure VM" are container counts; (E-d) the VMs' secrets sit in each `docker-compose.yml` and in the watcher's `config.env`, not in an `.env` or in the unit and script; (E-e) "not captured: no key" for the VM groups was overtaken by Max's late input A1; (E-f) acceptance 9 needs a third verdict, "not comparable"; (E-g) with the VM groups captured, `commands.log` was expected at 80 to 110 lines.
- Sharpened expectations: models 4; containers 1 on the host, 2 and 6 in the VMs; images: Secure VM at least 3 tagged and without a registry digest, Insecure VM 6 or 7; 2 domains running, the isolated network without a forward element and the NAT network with one; at least one redaction in each compose file, in the SearXNG settings and in each watcher `config.env`, none in the hardware outputs; fixture comparison over the README's 13 rows: 8 format identical, both `lsblk` fixtures structurally different, both `vulkaninfo` fixtures not comparable, the attribute fixture open on its two down-port points; after Max's statement that the Secure VM is "virgin": its knowledge inventory and document folders empty or nearly empty.

## After the run (filled by the reviewing thread, copied into the closing packet)

- The look: models 4, the expected four (`docs/reference-build.md`, "Models"); containers 1, 2 and 6 and images 3, 3 and 7 ("Container images with digests", the counts line), the Insecure VM's seventh image an untagged older SearXNG image; 2 domains running and the two networks as expected ("How it was produced"; the body of PR #3, "On the box"); redactions as expected (the body's R6 table; totals client_id 2, eui64 18, jwt 1, key_value 18, mac 28, whole_file 5); fixture comparison 18 rows: 8 identical, 2 with differences, 8 not comparable ("Fixture comparison"); documents 46 files with 133822531 bytes, of them the Secure VM's uploads 41 files with 133667578 bytes ("Items", "Knowledge inventory"); `commands.log` 106 entries; the inventory 227 lines; `docs/install.md` 20 sections with 17 marked screens.
- Errata on these expectations. The planning thread's table: the places of the secrets (E-d); `vgs_k9.json` "format identical" (the old box has no volume group, the real report is an empty list); 40 to 80 log lines; 12 to 16 screen sections. The T01 thread's sharpening: `vgs` and `lsblk_plain` on the premise of LVM on the old box, which has a plain ext4 root; the Secure VM "empty or nearly empty", which holds 41 upload files; the README lists 18 fixture files, not 13 rows to compare; the attribute fixture's row reads "format identical" although both Ethernet ports were up, so its two down-port points were not observed.
