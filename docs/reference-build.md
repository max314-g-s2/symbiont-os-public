# Reference build inventory (T01)

The redacted inventory of the reference build, captured read-only on 2026-11-18 from the old box (host and both VMs) with `scripts/capture_reference_build.py` at commit `3937421`. The archive itself stays outside the clone, in the dev qube; this file holds counts, digests, versions and the fixture comparison, never a secret, hostname, MAC, user name, WAN-side address, Wi-Fi network name, document title, filename or knowledge collection name.

Every line that carries a value read from the box is marked "Reference build example" (in tables, as the first cell). Such values describe the hand-built system, not SymbiontOS: they are context for T03 and later, never values to reuse.

## How it was produced

- Command (user and address as placeholders): `python3 scripts/capture_reference_build.py --host <box address of D32> --user <ssh user> --vm-user <ssh user> --out ~/symbiont-archive/reference-build-2026-11-18-run2`. A first run at 03:34 UTC with commit `a751031` is superseded: its redactor broke the JSON of the two VMs' `docker inspect` outputs on an empty value (fixed in `3937421`, nothing leaked); its directory `~/symbiont-archive/reference-build-2026-11-18/` stays for Max to remove (R8).
- Reference build example: run from 03:42:32 to 03:43:00 UTC on 2026-11-18; exit 0; 106 `commands.log` entries, every one its committed template with discovered values filled in (the script's self-check).
- Reference build example: both VMs reached through the host over the dev link; VM roles determined from the network XML: one network without a forward element (group `vm-isolated`, the Secure VM), one with forward mode NAT (group `vm-nat`, the Insecure VM).
- Reference build example: archive `MANIFEST.sha256` with 252 files (206 text and bookkeeping files, 46 document files); `sha256sum -c` reports 252 OK; sha256 of `MANIFEST.sha256` itself: `33cfd9180a4ed97c89185870a0ea61381422422f7a4e628743d49d21787d8ca7`. Every JSON output (inspect, lsblk, vgs, model tags, knowledge inventories, the JSON lines of `docker ps` and `docker images`) parses.
- Reference build example: documents measured before the copy: 133.8 MB in total (limit 30 GB).
- Reference build example: redaction checks on the archive's text groups (not on `documents/`): the qc §I scan found 37 matching lines, 12 with a `[REDACTED:` placeholder and 25 without; of the 25, 10 name a key and carry no value (comments, docstrings, log messages) and 15 are systemd unit names `systemd-ask-password-*`, which the scan's `sk-[A-Za-z0-9]{8}` matches inside "ask-password". A wider case-insensitive search (secret, password, passphrase, psk, token, api_key, hmac_key, BEGIN, Bearer, URL credentials, htpasswd hashes) found 114 lines without a placeholder, all read: none carries a value (two of them are the empty `OPENAI_API_KEY=` entries of the inspect outputs). The values that follow credential key names in the three reference documents appear in no text file of the archive.

## Capture summary

- Reference build example: host: 62 items, 66 runs; 64 captured, 2 not present (`vulkaninfo` and `ollama` not found).
- Reference build example: Secure VM (`vm-isolated`): 20 items; 19 captured, 1 not present (`/etc/docker/daemon.json` does not exist).
- Reference build example: Insecure VM (`vm-nat`): 20 items; 19 captured, 1 not present (`/etc/docker/daemon.json` does not exist).
- Reference build example: no tree item reported a missing path; no item was refused by `sudo -n`; no VM refused the key.
- Reference build example: `ollama list` inside the engine container ends with "command not found" (exit 127); the model list below comes from the item `host/ollama-tags` (the engine's `/api/tags`).

## Items

Bytes are the redacted bytes written to the archive (for document items, the bytes copied). Items run once per network or domain show the number of runs.

| marker | item | group | runs | bytes | sudo | status |
|---|---|---|---|---|---|---|
| Reference build example | `host/connect` | host | 1 | 0 | no | captured |
| Reference build example | `host/hostname` | host | 1 | 15 | no | captured |
| Reference build example | `host/virsh-list-names` | host | 1 | 23 | yes | captured |
| Reference build example | `host/virsh-net-list-names` | host | 1 | 22 | yes | captured |
| Reference build example | `host/virsh-net-dumpxml` | host | 2 | 783 | yes | captured |
| Reference build example | `host/virsh-domiflist` | host | 2 | 353 | yes | captured |
| Reference build example | `host/virsh-net-dhcp-leases` | host | 2 | 753 | yes | captured |
| Reference build example | `host/docker-ps` | host | 1 | 647 | yes | captured |
| Reference build example | `host/docker-inspect` | host | 1 | 16387 | yes | captured |
| Reference build example | `vm/connect` | vm-nat | 1 | 0 | no | captured |
| Reference build example | `vm/hostname` | vm-nat | 1 | 17 | no | captured |
| Reference build example | `vm/docker-ps` | vm-nat | 1 | 10345 | yes | captured |
| Reference build example | `vm/docker-inspect` | vm-nat | 1 | 80670 | yes | captured |
| Reference build example | `vm/connect` | vm-isolated | 1 | 0 | no | captured |
| Reference build example | `vm/hostname` | vm-isolated | 1 | 15 | no | captured |
| Reference build example | `vm/docker-ps` | vm-isolated | 1 | 4953 | yes | captured |
| Reference build example | `vm/docker-inspect` | vm-isolated | 1 | 31495 | yes | captured |
| Reference build example | `vm/du-uploads` | vm-nat | 1 | 33 | yes | captured |
| Reference build example | `vm/du-drop` | vm-nat | 1 | 24 | yes | captured |
| Reference build example | `vm/du-uploads` | vm-isolated | 1 | 36 | yes | captured |
| Reference build example | `vm/du-drop` | vm-isolated | 1 | 23 | yes | captured |
| Reference build example | `host/uname` | host | 1 | 135 | no | captured |
| Reference build example | `host/os-release` | host | 1 | 400 | no | captured |
| Reference build example | `host/ubuntu-sources` | host | 1 | 386 | no | captured |
| Reference build example | `host/dpkg-l` | host | 1 | 144127 | no | captured |
| Reference build example | `host/cpuinfo` | host | 1 | 31695 | no | captured |
| Reference build example | `host/lspci-nn` | host | 1 | 2723 | no | captured |
| Reference build example | `host/free-b` | host | 1 | 208 | no | captured |
| Reference build example | `host/lsblk` | host | 1 | 1167 | no | captured |
| Reference build example | `host/vgs` | host | 1 | 96 | yes | captured |
| Reference build example | `host/vulkaninfo` | host | 1 | 0 | no | not present: command not found |
| Reference build example | `host/sys-class-net` | host | 1 | 712 | no | captured |
| Reference build example | `host/sys-class-net-attrs` | host | 1 | 567 | no | captured |
| Reference build example | `host/proc-net-route` | host | 1 | 1280 | no | captured |
| Reference build example | `host/ip-br-link` | host | 1 | 671 | no | captured |
| Reference build example | `host/ip-br-addr` | host | 1 | 391 | no | captured |
| Reference build example | `host/ip-6-addr` | host | 1 | 172 | no | captured |
| Reference build example | `host/netplan` | host | 1 | 1109 | yes | captured |
| Reference build example | `host/networkd` | host | 1 | 135 | yes | captured |
| Reference build example | `host/dnsmasq` | host | 1 | 1768 | yes | captured |
| Reference build example | `host/unbound` | host | 1 | 3185 | yes | captured |
| Reference build example | `host/resolv-conf` | host | 1 | 21 | no | captured |
| Reference build example | `host/resolv-conf-attr` | host | 1 | 40 | no | captured |
| Reference build example | `host/nft-ruleset` | host | 1 | 9295 | yes | captured |
| Reference build example | `host/nftables-conf` | host | 1 | 3688 | yes | captured |
| Reference build example | `host/iptables-save` | host | 1 | 4874 | yes | captured |
| Reference build example | `host/sysctl-d` | host | 1 | 7055 | yes | captured |
| Reference build example | `host/cpufreq` | host | 1 | 23 | no | captured |
| Reference build example | `host/virsh-list` | host | 1 | 113 | yes | captured |
| Reference build example | `host/virsh-net-list` | host | 1 | 177 | yes | captured |
| Reference build example | `host/virsh-dumpxml` | host | 2 | 16891 | yes | captured |
| Reference build example | `host/virsh-version` | host | 1 | 126 | yes | captured |
| Reference build example | `host/systemd-units` | host | 1 | 24461 | no | captured |
| Reference build example | `host/systemd-unit-files` | host | 1 | 42752 | no | captured |
| Reference build example | `host/systemd-timers` | host | 1 | 2513 | no | captured |
| Reference build example | `host/systemd-system` | host | 1 | 3129 | yes | captured |
| Reference build example | `host/local-scripts` | host | 1 | 41564 | yes | captured |
| Reference build example | `host/opt-listing` | host | 1 | 114 | no | captured |
| Reference build example | `host/audit-logger` | host | 1 | 4139 | yes | captured |
| Reference build example | `host/airgap-config` | host | 1 | 115 | yes | captured |
| Reference build example | `host/nvme-tamper` | host | 1 | 2630 | yes | captured |
| Reference build example | `host/cron-logrotate` | host | 1 | 9496 | yes | captured |
| Reference build example | `host/udev-rules` | host | 1 | 1445 | yes | captured |
| Reference build example | `host/usbguard` | host | 1 | 7834 | yes | captured |
| Reference build example | `host/audit-rules` | host | 1 | 809 | yes | captured |
| Reference build example | `host/auditctl` | host | 1 | 311 | yes | captured |
| Reference build example | `host/apparmor-status` | host | 1 | 3290 | yes | captured |
| Reference build example | `host/apparmor-engine` | host | 1 | 3620 | yes | captured |
| Reference build example | `host/sudoers-d-names` | host | 1 | 108 | yes | captured |
| Reference build example | `host/sudoers-d` | host | 1 | 1113 | yes | captured |
| Reference build example | `host/docker-version` | host | 1 | 701 | yes | captured |
| Reference build example | `host/docker-images` | host | 1 | 1203 | yes | captured |
| Reference build example | `host/ollama-list` | host | 1 | 134 | yes | not present: command not found |
| Reference build example | `host/ollama-tags` | host | 1 | 1378 | no | captured |
| Reference build example | `vm/uname` | vm-nat | 1 | 133 | no | captured |
| Reference build example | `vm/uname` | vm-isolated | 1 | 131 | no | captured |
| Reference build example | `vm/os-release` | vm-nat | 1 | 400 | no | captured |
| Reference build example | `vm/os-release` | vm-isolated | 1 | 400 | no | captured |
| Reference build example | `vm/ip-br-addr` | vm-nat | 1 | 890 | no | captured |
| Reference build example | `vm/ip-br-addr` | vm-isolated | 1 | 387 | no | captured |
| Reference build example | `vm/netplan` | vm-nat | 1 | 161 | yes | captured |
| Reference build example | `vm/netplan` | vm-isolated | 1 | 161 | yes | captured |
| Reference build example | `vm/docker-version` | vm-nat | 1 | 701 | yes | captured |
| Reference build example | `vm/docker-version` | vm-isolated | 1 | 701 | yes | captured |
| Reference build example | `vm/docker-images` | vm-nat | 1 | 2666 | yes | captured |
| Reference build example | `vm/docker-images` | vm-isolated | 1 | 1022 | yes | captured |
| Reference build example | `vm/docker-daemon` | vm-nat | 1 | 0 | no | not present (no such file) |
| Reference build example | `vm/docker-daemon` | vm-isolated | 1 | 0 | no | not present (no such file) |
| Reference build example | `vm/compose` | vm-nat | 1 | 15040 | yes | captured |
| Reference build example | `vm/compose` | vm-isolated | 1 | 4752 | yes | captured |
| Reference build example | `vm/watchdog` | vm-nat | 1 | 9649 | yes | captured |
| Reference build example | `vm/watchdog` | vm-isolated | 1 | 9341 | yes | captured |
| Reference build example | `vm/systemd-system` | vm-nat | 1 | 493 | yes | captured |
| Reference build example | `vm/systemd-system` | vm-isolated | 1 | 493 | yes | captured |
| Reference build example | `vm/systemd-units` | vm-nat | 1 | 19824 | no | captured |
| Reference build example | `vm/systemd-units` | vm-isolated | 1 | 19824 | no | captured |
| Reference build example | `vm/knowledge-inventory` | vm-nat | 1 | 305 | yes | captured |
| Reference build example | `vm/knowledge-inventory` | vm-isolated | 1 | 464 | yes | captured |
| Reference build example | `vm/documents-uploads` | vm-nat | 1 | 154754 | yes | captured (3 files) |
| Reference build example | `vm/documents-uploads` | vm-isolated | 1 | 133667578 | yes | captured (41 files) |
| Reference build example | `vm/documents-drop` | vm-nat | 1 | 148 | yes | captured (1 files) |
| Reference build example | `vm/documents-drop` | vm-isolated | 1 | 51 | yes | captured (1 files) |

## Container images with digests

An image without a registry digest (loaded with `docker load` or built locally) is listed with its image ID in place of the digest. Images built locally carry the compose project's name, which names the reference build, so they are listed by the container role that uses them.

| marker | group | image | tag | digest, or image ID where there is none | size |
|---|---|---|---|---|---|
| Reference build example | host | `intelanalytics/ipex-llm-inference-cpp-xpu` | latest | `sha256:74c7fba6e12a083ff664ae54e1ff16a977a39caa03d272125db406eeddaee09e` | 19.9GB |
| Reference build example | host | `ghcr.io/open-webui/open-webui` | main | `sha256:2b9d2bec40ff30eb71216065f5244c2861d30b75b4e49c40e39973ee64218cde` | 4.64GB |
| Reference build example | host | `quay.io/docling-project/docling-serve` | latest | `sha256:84b6f96641c73974ab47baf9ff3a715b60b721102c45a05c065e57ee78eb7ab6` | 10.7GB |
| Reference build example | Secure VM | locally built image of the Open WebUI container | latest | image ID `sha256:9da5b0e11dd9` | 4.64GB |
| Reference build example | Secure VM | `ghcr.io/open-webui/open-webui` | main | image ID `sha256:eef064db6151` (loaded, no digest) | 4.64GB |
| Reference build example | Secure VM | `quay.io/docling-project/docling-serve` | latest | image ID `sha256:4703ac6ffff0` (loaded, no digest) | 10.7GB |
| Reference build example | Insecure VM | locally built image of the Open WebUI container | latest | image ID `sha256:83c7ac36f83c` | 4.64GB |
| Reference build example | Insecure VM | `nginx` | alpine | `sha256:1d13701a5f9f3fb01aaa88cef2344d65b6b5bf6b7d9fa4cf0dca557a8d7702ba` | 62.1MB |
| Reference build example | Insecure VM | `searxng/searxng` | latest | `sha256:8d1655e92c354814bab388f7fa0b69bfa101e29b9e3579e79500cda78315d2f2` | 257MB |
| Reference build example | Insecure VM | `searxng/searxng` | none (an older, untagged pull) | `sha256:60055af6f2f1ca14b488d9c0f47a019d1dbaf15b4f6547a7194253bf2ab94744` | 258MB |
| Reference build example | Insecure VM | `valkey/valkey` | 7-alpine | `sha256:10328d00120dc14fbc87b2ed61b7677ddbb0d011e705361b4788329a0ec69a93` | 40.2MB |
| Reference build example | Insecure VM | `quay.io/docling-project/docling-serve` | latest | `sha256:84b6f96641c73974ab47baf9ff3a715b60b721102c45a05c065e57ee78eb7ab6` | 10.7GB |
| Reference build example | Insecure VM | `localdeepresearch/local-deep-research` | latest | `sha256:f248e6dc92890a46c9a471c2ca61216cfc1f19660fbc43dd5913ea86f16e977a` | 3.52GB |

- Reference build example: counts: host 3 images, 1 container (the engine); Secure VM 3 images, 2 containers (Open WebUI, docling-serve); Insecure VM 7 images, 6 containers (nginx, Open WebUI, Local Deep Research, docling-serve, SearXNG, Valkey). All containers were running; the two Open WebUI containers and Local Deep Research reported healthy.
- Reference build example: the image IDs of the Secure VM's Open WebUI and docling-serve images equal those of the digest-pinned images on the host and in the Insecure VM (`eef064db6151`, `4703ac6ffff0`), consistent with the transfer by `docker save` and `docker load`.

## Models

From the engine's `/api/tags` (bytes as reported; GB is one rounding).

| marker | model | bytes | GB | parameters | quantisation |
|---|---|---|---|---|---|
| Reference build example | `qwen3:30b-a3b` | 18556699314 | 18.6 | 30.5B | Q4_K_M |
| Reference build example | `qwen3:32b` | 20201253829 | 20.2 | 32.8B | Q4_K_M |
| Reference build example | `deepseek-r1:70b` | 42520397873 | 42.5 | 70.6B | Q4_K_M |
| Reference build example | `nomic-embed-text:latest` | 274302450 | 0.27 | 137M | F16 |

## Knowledge inventory (counts only)

Read with the inventory code of the item `vm/knowledge-inventory` from each Open WebUI database, opened read-only. Collection names stay in the archive.

- Reference build example: Secure VM: Open WebUI 0.8.3; 1 knowledge collection with 5 documents; 15 file records, 129159762 bytes; content types: 4 `application/pdf`, 4 `image/jpeg`, 3 `image/png`, 2 `application/vnd.oasis.opendocument.text`, 1 `video/quicktime`, 1 unknown; extensions: 4 `.pdf`, 4 `.jpg`, 3 `.png`, 2 `.odt`, 1 `.mov`, 1 `.md`.
- Reference build example: Insecure VM: Open WebUI 0.8.3; 1 knowledge collection with 2 documents; 3 file records, 154754 bytes; content types: 1 `application/pdf`, 2 unknown; extensions: 1 `.pdf`, 1 `.md`, 1 `.txt`.
- Reference build example: documents copied into the archive: Secure VM 41 files from the uploads directory and 1 from the drop folder, 133667629 bytes; Insecure VM 3 files from the uploads directory and 1 from the drop folder, 154902 bytes. The uploads directory of the Secure VM holds more files than its database has file records; the session did not open the documents to find out why.

## Versions and hardware

- Reference build example: host: Ubuntu 24.04.4 LTS (Noble Numbat), kernel `6.17.0-14-generic` (`#14~24.04.1-Ubuntu SMP PREEMPT_DYNAMIC`, x86_64); 1030 packages installed (`dpkg -l`).
- Reference build example: VMs: Ubuntu 24.04.4 LTS, kernel `6.8.0-100-generic` in both.
- Reference build example: Docker 28.2.2 (client and engine) and containerd 1.7.28 on the host and in both VMs; libvirt 10.0.0, QEMU 8.2.2 on the host.
- Reference build example: Open WebUI 0.8.3 in both VMs (below the minimum of D5, which holds for SymbiontOS).
- Reference build example: CPU Intel Core Ultra 5 125H, 18 logical CPUs; GPU Intel Arc Graphics (Meteor Lake-P) `[8086:7d55]`; memory 100781654016 bytes total in `free -b` (100.8 GB).
- Reference build example: disk: one NVMe of 1000204886016 bytes (1.0 TB) with an EFI partition (vfat) and the root partition (ext4) directly on it: no LUKS, no LVM, so `vgs` reports no volume group.
- Reference build example: network: two Ethernet controllers Realtek RTL8125 2.5GbE `[10ec:8125]`, driver `r8169`, named `enp170s0` and `enp171s0`, both up at 1000 Mb/s at capture time; the bridges `virbr1` and `virbr2` up; no wireless interface present, although the host's netplan has a Wi-Fi section.
- Reference build example: the host's nftables ruleset has the tables `inet filter`, `ip nat` and `inet ollama_restrict` (plus the iptables-nft tables); `iptables-save` shows 3 DNAT and 5 MASQUERADE rules.

## Fixture comparison (Session 0 fixtures against the real outputs; reported, not applied)

`python3 scripts/capture_reference_build.py --compare-fixtures <archive>` compares the format (keys, columns, JSON structure, the parser of `hw.py` on the real output), not the values: the old box runs the reference build, not a fresh Ubuntu, so values differ by design. No fixture was changed; T03 replaces them with the fresh box's outputs.

| fixture | real output | verdict |
|---|---|---|
| `lspci_nn_k9.txt` | `host/lspci-nn.txt` | format identical |
| `sys_class_net_k9.txt` | `host/sys-class-net.txt` | format identical (not observed in the real output: plain file entry) |
| `sys_class_net_k9_attrs.json` | `host/sys-class-net-attrs.txt` | format identical |
| `free_b_k9.txt` | `host/free-b.txt` | format identical |
| `lsblk_k9_luks.json` | `host/lsblk.txt` | differences: only in the fixture: tran: null |
| `lsblk_plain.json` | `host/lsblk.txt` | not comparable: synthetic fixture (device keys same as the real lsblk) |
| `vgs_k9.json` | `host/vgs.txt` | differences: only in the real output: $.report[].vg: empty list. only in the fixture: $.report[].vg[].vg_free: digit string; $.report[].vg[].vg_name: str; $.report[].vg[].vg_size: digit string; $.report[].vg[]: object with keys vg_free,vg_name,vg_size |
| `vulkaninfo_summary_k9.txt` | `host/vulkaninfo.txt` | not comparable: tool absent on the reference build |
| `vulkaninfo_summary_llvmpipe.txt` | `host/vulkaninfo.txt` | not comparable: tool absent on the reference build |
| `os_release_ubuntu_24_04_5.txt` | `host/os-release.txt` | format identical |
| `cpuinfo_k9.txt` | `host/cpuinfo.txt` | format identical |
| `proc_net_route_k9.txt` | `host/proc-net-route.txt` | format identical |
| `ubuntu_sources.txt` | `host/ubuntu-sources.txt` | format identical |
| `os_release_fedora.txt` | none | not comparable: no capture: rejection example |
| `lspci_nn_nvidia_synthetic.txt` | none | not comparable: synthetic fixture |
| `lspci_nn_amd_synthetic.txt` | none | not comparable: synthetic fixture |
| `compose/selftest.yml.tmpl` | none | not comparable: not a capture fixture |
| `dummy_values.json` | none | not comparable: not a capture fixture |

Notes on the rows:

- Reference build example: `lsblk_k9_luks.json`: the only difference is `tran` null, which the fixture gives to partitions and to loop, crypt and LVM devices; the reference build has no loop, crypt or LVM device, and its partitions report `tran` as the disk does. That answers the README's question "whether partitions report `tran`" for this util-linux: they do. `parse_lsblk` reads the real output.
- Reference build example: `vgs_k9.json`: the reference build has no volume group, so the real report is `{"report":[{"vg":[]}]}` (exit 0); `parse_vgs` returns an empty list. The member format of the fixture could not be observed on this box.
- Reference build example: `sys_class_net_k9.txt`: the fixture's plain-file entry (`bonding_masters`) is absent on the box because the bonding module is not loaded, as the README expected.
- Reference build example: the values of the K9 fixtures differ in one point that matters beyond format: the fixtures and `docs/reference.md` row `k9_nics` assume Intel I226-V ports (`8086:125c`, driver `igc`); the box has Realtek RTL8125 (`10ec:8125`, driver `r8169`).

## Findings for T03

1. Reference build example: NIC model and driver differ from the fixtures (Realtek RTL8125, `r8169`, not Intel I226-V, `igc`). No parser breaks: `hw.wired_nics` selects by sysfs type, device link and wireless flag, not by driver. T03's fixtures from the fresh box will carry the real IDs; `docs/reference.md` row `k9_nics` is a question for the thread.
2. Reference build example: on a box without LVM, `vgs` prints an empty report with exit 0; the preflight's free-VG count must read it as zero, which `parse_vgs` allows. A fresh install per `docs/install.md` has a volume group, so this matters only for unusual layouts.
3. No format difference found in `lspci -nn`, `free -b`, `ls -l /sys/class/net`, the attribute loop, `/etc/os-release`, `/proc/cpuinfo`, `/proc/net/route` or `ubuntu.sources`; `vulkaninfo` remains unverified until phase 01 installs it on the fresh box.

## Not captured on purpose

- `/var/log` (logs can carry document names), the knowledge watcher's state file (it holds filenames), the data volume of Local Deep Research (research history), and any `gpg` call (it can create a trust database on the box).
- The documents themselves are in the archive only; they were copied, hashed into the manifest and never opened by the session.
