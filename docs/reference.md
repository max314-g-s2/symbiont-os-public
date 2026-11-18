# Reference: numbers, status, locators

Every load-bearing number and external fact of SymbiontOS, with its status tag and its locator. A value without a locator enters neither code, figure nor text. A code session never fills a value here; it may add a row marked [stub] or [traced]. Values from outside sources arrive in a docs pull request of the companion thread, after the primary source was opened. Web sources were opened by the planning thread on 2026-10-18 (the Master Plan's landscape check) unless the locator says otherwise; "Project doc" means a document in the claude.ai Project, outside git.

Tags:
- [measured]: measured by us; the locator names the record, the date and the method.
- [literature]: a primary source (paper, standard, datasheet, vendor or project documentation, issue tracker); the locator names page, table, version or issue, and for a web source the access date.
- [assumed]: a stated assumption; the note gives the reason and what would replace it.
- [traced]: computed or set by this repository from tagged inputs; the locator names the file that holds it.
- [stub]: unknown; the note names who supplies it.
- [hypothetical]: deliberately counterfactual; never asserted.

A row that is superseded is kept, with "superseded by <decision>, <date>: row <key>" in its note. Pipes never appear inside a cell.

## Reference path

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| reference_box | the machine the product is tested on | GMKtec NucBox K9 | [measured] | Project doc GandalfAI_Architecture_As_Built.md, "The hardware"; Business Case and Hardware Digest §7 (photos of 2026-08-03) | the reference build runs on it until T01b; then the fresh install |
| dev_qube | the development machine | Qubes OS R4.3 AppVM a10_SymbiontOS (Fedora 43 template, 40 GB private volume, 8 GB RAM) | [measured] | Max, 2026-11-17, in the planning thread | runs Claude Code and the Companion; D12 makes Qubes a Companion mode, not a requirement |
| dev_link | the cable between the dev qube and the box | USB-C Ethernet adapter attached as sys-usb:5-2, interface enu1, static 10.10.10.2/24, no gateway | [measured] | `ip -br addr` output pasted by Max on 2026-11-17; D32 | the box never becomes the qube's default route |
| python_box | the Python the installer runs on | 3.12 (Ubuntu 24.04 python3) | [assumed] | Session 0 CI pins 3.12 (`.github/workflows/lint.yml`); not re-opened by this thread | becomes [measured] with `python3 --version` on the fresh box in T01b |
| python_dev | the Python of `.venv` in the dev qube | 3.14.10 (the qube's `python3`; the interpreter inside `.venv` was not pasted) | [measured] | `python3 --version` pasted by Max in the T01 companion thread, 2026-11-18 | CI and the box run 3.12; D39 moves `.venv` to 3.12, and the next packet records the venv's own version |
| dev_link_keeper | what keeps the address of `dev_link` on the adapter | transient unit `symbiont-devlink` running `/rw/config/symbiont-devlink.sh` (sha256 `1e19ac6be2a239faff4c06673bdc79877d613dd31a3054245ef65a4c468d876e`); it re-applies the address every 3 seconds if it is missing | [measured] | Max's transcript of 2026-11-18 in the T01 companion thread: the address removed by hand was back after 5 seconds, with the unit's journal line; `docs/dev_link.md` | D41; the adapter loses its configuration when the box loses power (C9) |

## Hardware of the K9

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| k9_cpu | processor | Intel Core Ultra 5 125H, 14 cores, 18 threads, VT-x and VT-d | [measured] | Project doc GandalfAI_Architecture_As_Built.md, "The hardware" | `lspci -nn` and `/proc/cpuinfo` captured in T01 confirm it |
| k9_ram_gb | installed memory | 96 (2 x 48 GB Crucial DDR5-5600 CL46, CT48G56C46S5.M16C1) | [measured] | Business Case and Hardware Digest §7 (photos of 2026-08-03) | `free -b` captured in T01 |
| k9_gpu | integrated GPU | Intel Arc Xe-LPG, 112 execution units, shares system RAM | [measured] | Project doc GandalfAI_Architecture_As_Built.md, "The hardware" | render node captured in T01 |
| k9_nics | Ethernet ports | 2 x Intel i226-V 2.5 GbE, hand-labelled "www" (WAN) and "PC" (LAN) | [measured] | As-Built "The hardware"; Digest §7 | superseded by the T01 closing packet (the capture), 2026-11-18: row k9_nics_measured; the value came from a document, not from the box |
| k9_nics_measured | Ethernet ports | 2 x Realtek RTL8125 2.5GbE (PCI ID 10ec:8125), driver `r8169`, hand-labelled "www" (WAN) and "PC" (LAN) | [measured] | T01 capture of 2026-11-18 (`lspci -nn` and the interface attributes of the host; archive manifest sha256 `33cfd9180a4ed97c89185870a0ea61381422422f7a4e628743d49d21787d8ca7`); `docs/reference-build.md`, "Versions and hardware" and finding 1; the labels from the Digest §7 | the preflight must see both as physical NICs; the driver has no `ethtool -p` (row `r8169_no_identify`, O8) |
| k9_drive_old | the reference build's drive | Crucial PCIe Gen4 x4 NVMe, 1 TB, in the primary M.2 slot | [measured] | Digest §7 | pulled and stored untouched in T01b (D1) |
| k9_drive_new | the SymbiontOS drive | Samsung 970 EVO Plus, 2 TB | [measured] | Max, 2026-10-18 (D1) | superseded by D38, 2026-11-18: row k9_drive_symbiont; this drive was never bought |
| k9_drive_symbiont | the SymbiontOS drive | Samsung 990 Pro, 1 TB, PCIe 4.0, new | [assumed] | Max, 2026-11-18, in the T01 companion thread (D38) | becomes [measured] with `lsblk` on the fresh box in T01b; whether it is the heatsink variant is checked before the swap |
| k9_fresh_os | operating system and kernel after the install |  | [stub] |  | Max in T01b: `cat /etc/os-release` and `uname -r` |
| k9_fresh_disk_layout | disk layout after the guided install |  | [stub] |  | Max in T01b: `lsblk -o NAME,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL` |
| k9_fresh_vg_free | free space in the volume group after the install (D29) |  | [stub] |  | Max in T01b: `sudo vgs --units b --nosuffix -o vg_name,vg_size,vg_free` |
| k9_fresh_lan_link_local | link-local address on the second NIC of the fresh box (C7, D31) |  | [stub] |  | Max in T01b: `ip -6 addr show scope link` with the dev-link cable in, and the qube's multicast ping on the dev link |
| k9_fresh_identify | whether `ethtool -p` blinks a port of the fresh box (O8) |  | [stub] |  | Max in T01b: `sudo ethtool -p <interface> 3` |
| k9_installer_wifi | whether the Ubuntu installer brings Wi-Fi up without a terminal (D40) |  | [stub] |  | Max in T01b: the throwaway boot of the handoff's item 4 |
| k9_install_minutes | duration of the Ubuntu install |  | [stub] |  | Max in T01b: the clock at the start of the copy and at "Reboot Now" |
| k9_mem_bandwidth_gbps | theoretical memory bandwidth | 89.6 (DDR5-5600, dual channel) | [assumed] | Project doc GandalfAI_Architecture_As_Built.md, "The hardware" (a calculation, not a measurement) | the Improvement Report states 70 to 75 GB/s effective; T02 measures tg128, which is the quantity that matters |

## Measurements of the reference build (GandalfAI, February 2026)

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| ref_build_tps_moe_30b_a3b | token generation, qwen3:30b-a3b (Q4, Ollama eval rate) | 18 to 22 tok/s | [measured] | Project doc GandalfAI_Architecture_As_Built.md, "The LLM models"; Operations Manual §4.2 | IPEX-LLM SYCL path; the floor for the Fast tier in T02 (V2) |
| ref_build_tps_dense_32b | token generation, qwen3:32b (Q4) | 3.0 to 3.5 tok/s | [measured] | same | the floor for the Deep tier in T02 (V2) |
| ref_build_tps_dense_70b | token generation, deepseek-r1:70b (Q4) | 1.4 to 1.7 tok/s | [measured] | same | reasoning-only tier; not in the default lineup |
| ref_build_models | installed models | 4 (qwen3:30b-a3b, qwen3:32b, deepseek-r1:70b, nomic-embed-text) | [measured] | Project doc GandalfAI_Architecture_As_Built.md, "The LLM models" | the expected count of `ollama list` in T01 |
| ref_build_vm_ram_gb | RAM per VM | 16 each | [measured] | Project doc GandalfAI_Operations_Manual_v1_0.md §4.2 | `defaults.VM_RAM_GB` carries it over |
| ref_build_containers_vault | containers in the Secure VM | 2 (Open WebUI, docling-serve) | [measured] | As-Built, Secure VM stack | expected in T01's inventory |
| ref_build_containers_studio | containers in the Insecure VM | 6 (nginx, Open WebUI, SearXNG, Valkey, docling-serve, Local Deep Research) | [measured] | As-Built, Insecure VM stack; Integration Guide v6.0 Phase 14 | expected in T01's inventory |
| ref_build_sycl_cold_start_s | first-inference delay after a model load (SYCL kernel compilation) | 136 s | [measured] | As-Built, "Known limitations" | the reason the reference build pins `OLLAMA_KEEP_ALIVE=-1`; T02 records load and swap time for llama-server |
| ref_build_security_layers | the numbered layers | 13, numbering of Integration Guide v6.0 "What you now have" | [measured] | Project doc GandalfAI_Integration_Guide_v6.0.md | listed in `docs/spec.md` §10 |

## Landscape (opened 2026-10-18 unless noted)

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| ipex_llm_archived | Intel archived ipex-llm | 2026-01-28, with a security notice; last release 2.2.0 (April 2025) | [literature] | github.com/intel/ipex-llm README, accessed 2026-10-18 | the engine of the reference build is unmaintained (D2) |
| llama_cpp_version | current llama.cpp release | v0.6.0 (2026-10-05); semantic versioning since v0.1.0 (2026-08-17) | [literature] | github.com/ggml-org/llama.cpp/releases, accessed 2026-10-18 | T02 records the version it benchmarks; v0.6.0 notes include a Vulkan "fix Intel performance" item |
| llama_server_features | llama-server features relied on | multiple API keys and `--api-key-file`; router mode (`--models-dir`, `--models-preset`, `--models-max`, `--models-autoload`); embeddings and reranking routes; `--mmproj` | [literature] | llama.cpp tools/server/README.md, accessed 2026-10-18 | router endpoint names for load and unload verified in T02 |
| open_webui_version | current Open WebUI | v0.12.3 (2026-10-16) | [literature] | github.com/open-webui/open-webui releases and PyPI, accessed 2026-10-18 | the minimum digest (D5) |
| open_webui_license_clause | branding clause | since v0.6.6 (2025-04-19) branding may not be altered, removed or obscured; exceptions: 50 or fewer users in a rolling 30 days, written permission, enterprise licence | [literature] | docs.openwebui.com/license, accessed 2026-10-18 | D5; the exemption covers a deployment, not a shipped branding-stripping Dockerfile |
| open_webui_cves_2026 | advisories that fix the minimum version | CVE-2026-44551 (9.1, fixed 0.9.0); CVE-2026-45672 (8.8, fixed 0.8.12); CVE-2026-54010 (8.3, fixed 0.9.6) | [literature] | github.com/open-webui/open-webui/security/advisories, accessed 2026-10-18 | the Console's update check is a security feature |
| open_webui_llama_cpp_provider | native llama.cpp provider | Admin, Connections, provider type `llama.cpp`; URL must end in `/v1`; loaded-model indicator, unload, model panel | [literature] | docs.openwebui.com, connect-a-provider, starting-with-llama-cpp, accessed 2026-10-18 | used in T06 |
| ext_vulkan_vs_sycl_panther_lake | llama.cpp on an Intel Panther Lake iGPU, Qwen3.6-35B-A3B Q4_K_M | Vulkan 624.5 pp512 and 32.75 tg128; SYCL 614.9 and 30.9; CPU 101.6 and 19.4 | [literature] | grigio.org, 2026-09-16, accessed 2026-10-18 | motivates D3; faster LPDDR5X than the K9, so the K9's tg is lower (V2 measures) |
| ext_sycl_slowdown_155u | SYCL against Vulkan on a Core Ultra 7 155U at 64K context | SYCL 2.9x slower | [literature] | github.com/ggml-org/llama.cpp/issues/26010, accessed 2026-10-18 | Meteor Lake class, like the 125H |
| ext_vulkan_garbage_arrow_lake | Vulkan correctness failure on an Arrow Lake iGPU | garbage output under Ollama 0.15.5, February 2026 | [literature] | github.com/ggml-org/llama.cpp/issues/19327, accessed 2026-10-18 | C2; T02 runs a correctness check per backend |
| ubuntu_24045_stack | Ubuntu Server 24.04.5 HWE stack | kernel 7.0, Mesa 26.0 (point release 2026-09-10) | [literature] | Ubuntu release notes and Phoronix, accessed 2026-10-18 | D4 |
| ubuntu_24045_iso | the installer image of D4 | `ubuntu-24.04.5-live-server-amd64.iso`, 4080486400 bytes, sha256 `97f3d7ffb032c3eb3b23d2c8be9cc76e60c2c1f2c0146ba5ba9fe01cafae0fd8` | [literature] | releases.ubuntu.com/24.04.5/ (the listing, `SHA256SUMS` and the image's Content-Length, accessed 2026-11-18); the list's signature checked with gpg 2.4.4: good, made 2026-09-15, key fingerprint 8439 38DF 228D 22F7 B374 2BC0 D94A A3F0 EFE2 1092, the one in ubuntu.com/tutorials/how-to-verify-ubuntu | a stick of 4 GB cannot hold it; `docs/install.md` asks for 8 GB |
| subiquity_guided_lvm_sizing | what the Ubuntu installer's guided LVM layout allocates | root volume 100 GiB when the volume group has 200 GiB or more; EFI partition at most 1075 MiB; /boot at most 2048 MiB | [literature] | canonical/subiquity, branch `ubuntu/noble` (accessed 2026-11-18): `subiquity/common/filesystem/sizes.py` lines 34 to 38 and 138 to 150; `subiquity/server/controllers/filesystem.py` lines 581 to 612; the sizing function is identical at the tags 24.04.1 and 24.08.1 | D29; the expectation for `k9_fresh_vg_free` rests on it |
| r8169_no_identify | port identification on the K9's Ethernet driver | the in-tree `r8169` driver has no `set_phys_id` operation, so `ethtool -p` cannot blink a port; the driver registers the port LEDs as LED-class devices instead (`r8169_leds.c`) | [literature] | torvalds/linux, `drivers/net/ethernet/realtek/r8169_main.c`: `rtl8169_ethtool_ops` at line 2296 of tag v6.17 and line 2414 of tag v7.0, no `set_phys_id` in either file; `r8169_leds.c` present at v7.0 (accessed 2026-11-18) | spec §7.1 feature 4.3 (3) blinks the LEDs with `ethtool -p`; O8; not checked for the GA kernel 6.8; T01b measures it |
| fedora43_python312 | Python 3.12 on the dev qube's Fedora | packaged as `python3.12`: 3.12.11-3.fc43 at release, 3.12.13-3.fc43 in updates | [literature] | packages.fedoraproject.org/pkgs/python3.12/python3.12/ and its Fedora 43 pages, accessed 2026-11-18 | D39 |
| docling_versions | Docling and docling-serve | 2.140.0 (2026-10-16); docling-serve 1.37.0 (2026-10-13) | [literature] | PyPI, accessed 2026-10-18 | formula enrichment repetition-loop fixes in v2.133 and v2.134 |
| omnidocbench_scores | OmniDocBench overall scores | PaddleOCR-VL-1.6 96.33 (v1.6); MinerU2.5-Pro 95.75; GLM-OCR 95.22; DeepSeek-OCR-2 91.09; Gemini 3 Pro 90.33; dots.ocr 88.41; olmOCR-7B 81.79 | [literature] | codesota.com OmniDocBench page (updated 2026-05-21) and bestaiweb.ai (2026-05-06), accessed 2026-10-18 | secondary compilations of the benchmark; motivate D19, not the verdict (V4 is) |
| paddleocr_vl_llama_cpp | PaddleOCR-VL-1.6 recogniser through llama.cpp | 0.9B, Apache-2.0; `llama-server --mmproj`; support merged in llama.cpp PR #18825 | [literature] | huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF model card; paddleocr.ai pipeline docs, accessed 2026-10-18 | per-page speed on the K9 iGPU not verified (C3) |
| gemma4_release | Gemma 4 | 2026-04-02; E2B, E4B, 26B MoE (3.8B active), 31B dense; Apache-2.0; 256K context | [literature] | the-decoder.com and dsebastien.net, accessed 2026-10-18 | manifest candidates (spec §8) |
| qwen36_35b_a3b_release | Qwen3.6-35B-A3B | 2026-04-16; Apache-2.0; 256K context; GGUF about 21 GB at Q4 | [literature] | Hugging Face model card, accessed 2026-10-18 | the Fast tier candidate |
| tauri_russh_versions | Companion toolchain | Tauri 2.12.4 (2026-10-14); russh 0.64.1 (2026-10-05) | [literature] | crates.io and v2.tauri.app, accessed 2026-10-18 | pinned in T10; russh had several 2026 security fixes |
| qubes_webkit_black_window | WebKitGTK black window in a Qubes AppVM | qubes-issues #9595; fix `WEBKIT_DISABLE_COMPOSITING_MODE=1` | [literature] | github.com/QubesOS/qubes-issues/issues/9595, accessed 2026-10-18 | C5; the Companion sets it itself |
| rtx_pro_6000_mxfp4_bug | llama.cpp sm_120 MXFP4 build bug | issue #19662, open since 2026-02-16 | [literature] | github.com/ggml-org/llama.cpp/issues/19662, accessed 2026-10-18 | caveat for `docs/hardware.md`; NVIDIA path untested in v0.1 |
| qubes_version | current Qubes OS | 4.3.2 (2026-10-02); 4.2 end of life 2026-06-21 | [literature] | qubes-os.org/news, accessed 2026-10-18 | the dev qube runs R4.3 |
| ci_action_pins | third-party actions in CI | actions/checkout v7.0.1, actions/setup-python v7.1.0, gitleaks/gitleaks-action v3.0.0, pinned by full commit SHA | [traced] | `.github/workflows/lint.yml`; SHAs checked against the upstream tags by the planning thread on 2026-11-17 | gotcha G33 |

## Product defaults

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| lan_subnet_default | default LAN subnet (box is .1) | 10.10.10.0/24 | [traced] | `installer/symbiont_install/defaults.py` | carried over from the reference build; overridable in `config.json` |
| vault_subnet | Vault bridge (virbr1) | 192.168.100.0/24 | [traced] | `defaults.py` | isolated, no forward element |
| studio_subnet | Studio bridge (virbr2) | 192.168.200.0/24 | [traced] | `defaults.py` | NAT, removed by the toggle |
| ports | published ports | 3000 Vault, 3001 Studio, 5000 Deep Research, 8443 Console, 8081 engine chat, 8082 engine embeddings | [traced] | `defaults.py` | engine ports never reachable from LAN or WAN |
| vm_ram_gb_default | default RAM per VM | 16 | [traced] | `defaults.py` (from ref_build_vm_ram_gb) | reduced to 12 when a Deep MoE model ships (spec §8) |
| min_ram_bytes | preflight RAM floor | 30 GiB | [assumed] | `defaults.py` | provisional; set in T02 from the frozen manifest |
| min_free_disk_bytes | preflight free-disk floor | 200 GB | [assumed] | `defaults.py` | provisional; set in T02 from the frozen manifest |
| username_rule | admin username pattern | `^[a-z0-9][a-z0-9._-]{0,63}$`; password at least 12 characters | [traced] | `installer/symbiont_install/config.py` (D25) | the Companion enforces it client-side (T10) |
| internal_address_domain | Open WebUI trusted-header address domain | `vault.invalid` and `studio.invalid` | [traced] | D26; RFC 2606 reserves `.invalid` | acceptance by Open WebUI verified in T06 (C4, V7) |

## Schedule and method

| Key | Quantity | Value | Status | Locator | Note |
|---|---|---|---|---|---|
| gate_dates | the four gates and the hard stop | G1 2026-11-25; G2 2026-12-02; G3 2026-12-09; G4 2026-12-13; hard stop 2026-12-17 | [traced] | D22 (`docs/decision_log.md`), confirmed by Max on 2026-11-18 in the T01 companion thread | O1 closed; no blackout days known on that date |
| session_hours_assumed | effort per code session | 2 to 4 hours of Claude Code plus about 1 hour of companion-thread review | [assumed] | Master Plan §11 working assumption; Session 0's duration was not recorded | T01 is measured (row `session_hours_t01`); the assumption stays for the tasks that have not run |
| session_hours_t01 | duration of T01's code session | 1.8 hours from its start to the pull request marked ready (about 02:17 to 04:04 UTC on 2026-11-18), a blocked interval and a hanging push included | [measured] | start: Max's "started 41 minutes ago" in the T01 companion thread, read against the GitHub API Date header of 02:58:46 GMT; end: PR #3 marked ready at 04:04:43 UTC; commits `b3e6a32` (03:19:15 UTC) to `759ae46` (03:46:45 UTC) | 3 hours were projected; the start is uncertain by a few minutes |
| thanksgiving_2026 | US holiday inside Week 2 | Thursday 2026-11-26 | [literature] | fourth Thursday of November (5 U.S.C. 6103); 2026-11-01 is a Sunday | likely blackout day (O1) |
| tests_at_main | test count on `main` | 215 passed (pytest and unittest) | [measured] | the T01 companion thread's clone under Python 3.12.3 at `1391241`, 2026-11-18 | 153 at `6aba034`; T01 added 62 |
