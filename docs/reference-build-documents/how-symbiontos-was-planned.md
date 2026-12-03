# How SymbiontOS Was Planned

> **Where this comes from.** Three documents of the planning of SymbiontOS, in the order in which they were written:
> a report on what could be improved on the reference build, the hand-built system that SymbiontOS re-implements as
> an installer; the plan of March 2026, which names that report among its bases and joins the improvements to a
> first plan of a product; and the Master Plan, version 0.4 of 2026-10-18, the design record from which
> docs/spec.md was written.
>
> **What this file is.** A publication-safe version of the three, made by redaction and reduction only. The
> reference build's earlier name is gone: it reads "the reference build" or `<name>`, and "[The reference build]"
> in the title block of the plan. A user name reads `<user>`, and the file name of the Master Plan's original
> reads `<file>`. A reference to a private person reads "[a first-time user]" at its first place and
> "[a private person]" at its second. Every em-dash of the originals is replaced by a comma or a colon
> (docs/spec.md section 11).
> Removed are: from the plan, the stub of a table of contents; from the Master Plan, two lists of files in its
> section 13 and its appendices A and B, where a line in brackets says what stood there. The plan was a
> word-processor file: its text stands here as Markdown, its headings are restored from the styles of that file,
> and the running header of its pages and the page numbers are not carried. The title of this file, the three part
> headings and the note under each are this file's own, and the headings of the three documents stand two levels
> lower than in the originals. In the diagram of the Master Plan's section 3 the borders of the two boxes are
> aligned, which the original's were not: spaces, border signs and the length of one arrow changed there, and no
> label. No other statement was removed and no other word was changed. The counts stand in the list at the end.
>
> **What it is not.** No part says what SymbiontOS is today. All three are plans. The source of truth of this
> repository is docs/spec.md and docs/reference.md, not the Master Plan (CLAUDE.md), and the state stands in
> docs/STATUS.md. The dates and deadlines that the three name are history: the project has no release date
> (decision D130 in docs/decision_log.md). What the three say about other projects and products, version numbers,
> prices and security advisories among it, is of their own dates and rests on the sources that they name (section
> 2b of the Master Plan: 2026-10-18); none of it was verified again for this publication. What they say about the
> reference build was not tested either (decision D134).

## Part 1 of 3: the improvement report

> The improvement report. It carries no date; the latest date that it names is 2026-02-16, and the plan of part 2
> names it among its bases.

### The reference build is excellent, but not done yet

**The reference build's 13-layer security architecture is genuinely impressive, but roughly a dozen high-impact improvements remain that require zero upstream code changes.** The biggest gaps aren't in security (which is already strong) but in RAG retrieval quality, backup/disaster recovery, and runtime monitoring, areas where relatively small configuration changes yield outsized returns. Notably, several zero-effort BIOS and Docker flags would materially strengthen the security posture, and the embedding model powering your RAG pipeline is leaving ~10 points of MTEB retrieval performance on the table.

This report evaluates 60+ potential improvements across all 11 research areas, filters out anything requiring source code patches, and ranks the survivors by impact-to-effort ratio. The system is mature enough that most improvements fall into two categories: quick configuration wins you can knock out in an afternoon, and medium-effort architectural additions worth scheduling over a few weekends.

#### The RAG pipeline has the most untapped potential

Your current embedding model, nomic-embed-text, scores roughly **53 on MTEB retrieval benchmarks**, serviceable but significantly behind modern alternatives. Two models available directly through Ollama would be near-drop-in replacements:

**bge-m3** (BAAI) scores ~63 on MTEB retrieval, supports the same 8192-token context window your chunking strategy requires, outputs 1024-dimensional embeddings, and weighs only ~1.2GB. It's the safest upgrade: same context length as nomic-embed-text, so your existing 1024-token chunks work without modification. The switch is a single setting change in Admin Panel → Settings → Documents, followed by re-indexing. Alternatively, **Qwen3-Embedding** (available in 0.6B, 4B, and 8B sizes on Ollama) topped the MTEB multilingual leaderboard at 70.58 in mid-2025 and handles scientific text well given its Qwen3 reasoning heritage. The 0.6B variant is small enough to stay loaded alongside your main model.

Beyond embeddings, **Open WebUI has built-in reranking support** that you're not using. Enable hybrid search, then set `RAG_RERANKING_MODEL=BAAI/bge-reranker-v2-m3`: this cross-encoder re-scores retrieved chunks and typically adds **5–15% retrieval precision**. The optimal configuration pattern is "over-retrieve then rerank": set `RAG_TOP_K` to 10–15 (initial retrieval), `RAG_TOP_K_RERANKER` to 5–6 (final results), and tune `HYBRID_BM25_WEIGHT` to ~0.3 for scientific content where exact terminology matching matters. Enable `ENABLE_RETRIEVAL_QUERY_GENERATION` to have the LLM generate optimized search queries before retrieval, a significant quality boost for complex research questions. All of these are environment variables or Admin Panel toggles requiring zero code changes.

For the Open WebUI extension ecosystem: **Pipelines** (the external plugin framework running as a separate Docker container at port 9099) is the most powerful tool available. It lets you write arbitrary Python extensions: custom reranking logic, equation-aware preprocessing, academic citation formatting, multi-step research workflows, without touching Open WebUI source. The community marketplace at openwebui.com hosts hundreds of tools and functions, including research automation toolkits and chain-of-thought enhancers. MCP (Model Context Protocol) support is also now built in, enabling integration with external research tools via HTTP.

#### Model upgrades that matter for physics research

Your current model lineup is solid, but the landscape shifted meaningfully since Qwen3's April 2025 release. **Three models deserve immediate attention:**

**Phi-4-Reasoning (14B)** from Microsoft is purpose-built for mathematical and scientific reasoning and rivals much larger models on complex problem-solving. At ~8GB in Q4 quantization, it should deliver roughly **7 tok/s on your iGPU**, fast enough for iterative physics calculations where deepseek-r1:70b's 1.6 tok/s feels sluggish. This fills a gap in your lineup: a dedicated fast-reasoning model between the MoE speed tier and the heavy-reasoning tier.

**DeepSeek-R1 0528 version** (May 2025) brought significant reasoning improvements over the original R1. Verify you're running this version rather than the initial release: it's available on Ollama at the same `deepseek-r1:70b` tag.

**Qwen3-Next-80B-A3B** (September 2025) is an ultra-sparse MoE with 80B total parameters but only 3B active, identical active parameter count to your current qwen3:30b-a3b but drawing from a **2.7× larger parameter pool**. If available on Ollama, this would deliver better quality at the same ~18–22 tok/s speed. Qwen3.5 was released February 16, 2026, but only cloud-hosted versions exist so far; smaller local-runnable sizes were promised and should appear soon.

For quantization strategy: with 96GB DDR5, you can afford **Q6_K or Q8_0 for 32B-class models** (at ~2.5 tok/s instead of 3.4) when quality matters more than speed. The iGPU is memory-bandwidth-bound at ~70–75 GB/s effective, so speed gains come from smaller active parameter counts, not quantization tricks.

#### Three zero-effort security wins hiding in BIOS and Docker flags

**Intel TME (Total Memory Encryption)** is confirmed supported on your Meteor Lake Core Ultra 5 125H and requires only a BIOS toggle plus a cold reboot. It encrypts all physical memory with AES-XTS-256 using a hardware-generated ephemeral key that software never sees. Performance impact is near-zero (Intel documents ≤2.2% overhead). This protects against cold boot attacks and physical DRAM snooping, directly relevant for NDA-protected research. **Enable this immediately.**

**`--security-opt no-new-privileges`** should be added to every Docker container. This single flag prevents processes inside containers from gaining privileges through setuid/setgid binaries, blocking a wide class of privilege escalation attacks. It's a CIS Benchmark recommendation, takes one line per container in your compose files, and almost never breaks server workloads like Ollama or Open WebUI.

**Disable KSM (Kernel Same-page Merging)** with `echo 0 > /sys/kernel/mm/ksm/run`. KSM is a known side-channel vector that enables cross-VM information leakage by detecting shared memory pages. With fixed 16GB allocations per VM, memory deduplication provides zero benefit but creates a measurable attack surface. Make this persistent via sysctl.

#### KVM hardening beyond the current 13 layers

Your VM isolation is strong, but several configuration-only improvements would tighten it further:

**Memory locking and page sharing prevention** via libvirt XML additions prevent sensitive VM memory from being swapped to disk (exposing NDA data in plaintext swap) and disable the KSM side-channel per-VM:
```xml
<memoryBacking>
  <locked/>
  <nosharepages/>
</memoryBacking>
```
Pair this with appropriate `memlock` limits in `/etc/security/limits.conf`. Since your VMs total 32GB and the system has 96GB, headroom is ample.

**Strip unnecessary QEMU emulated devices** from your VM XML. Each emulated device, unused USB controllers, serial ports, legacy hardware, adds attack surface. Use `<controller type='usb' model='none'/>`, remove `<memballoon>` (or set `model='none'`), eliminate serial/parallel devices, and ensure you're using the **Q35 machine type** rather than legacy i440fx. Use exclusively virtio devices (virtio-net, virtio-blk) which have far less emulation code.

**CPU pinning** separates the Secure VM and Insecure VM onto different physical cores, preventing cross-VM cache timing attacks via shared L1/L2. On your hybrid architecture (6P+8E cores), pin the Secure VM to dedicated P-cores and the Insecure VM to E-cores. Pin emulator threads separately from vCPU threads.

**vTPM** (via `swtpm`) enables measured boot chains within VMs and LUKS disk encryption sealed to TPM PCR measurements. Implementation is a package install plus a small XML addition per VM. The security gain is genuine: it detects boot process tampering, though the root of trust is a file on disk rather than hardware-grade.

Verify that libvirt's built-in seccomp sandbox is active (`seccomp_sandbox = 1` in `/etc/libvirt/qemu.conf`) and that QEMU runs as `libvirt-qemu:kvm` rather than root. Both should be defaults on Ubuntu 24.04 but are worth confirming. **Do not switch from AppArmor to SELinux**: the marginal security gain of MCS labels is minimal for a 2-VM system, and SELinux on Ubuntu is poorly supported and fragile.

#### WireGuard and monitoring fill the two biggest operational gaps

**WireGuard for the Qubes ↔ \<name\> LAN link** is the single highest-value network improvement. It encrypts all traffic with ChaCha20-Poly1305, provides mutual cryptographic authentication (no other LAN device can impersonate either endpoint), and makes ARP spoofing irrelevant for this link. Resource overhead is negligible: WireGuard runs in kernel space and has been benchmarked on ARM devices without measurable impact. Implementation is **two config files and a systemctl enable**, achievable in 30–60 minutes. This largely supersedes the need for per-service TLS, though defense-in-depth argues for both.

**Suricata IDS in passive mode** is feasible on your hardware. For single-user LAN traffic on 2.5GbE, 2–3 Suricata worker threads pinned to E-cores would provide real-time threat detection with roughly 5–15% CPU overhead (well within your thermal and compute budget when AI inference isn't saturating the system). Use the ET Open ruleset, aggressively disable irrelevant rules (web application rules, etc.), and run in IDS mode (not inline IPS) to avoid latency impact on AI workloads. This transforms your existing tcpdump captures from purely forensic evidence into active detection.

**Prometheus + node_exporter + Grafana** provides the monitoring layer the system currently lacks. node_exporter is a single static binary using ~20MB RAM; Prometheus needs ~200–500MB for a single-node setup; Grafana adds ~100MB. All run entirely self-contained with zero external dependencies, perfect for restricted environments. Useful metrics include per-core CPU utilization (P-core vs E-core allocation), memory pressure, NVMe SMART correlation with your existing tamper detection, and network statistics across all three interfaces. Pair with Prometheus Alertmanager sending webhooks to a local script that can surface alerts on the Qubes client.

#### Backup strategy: BorgBackup with tiered scheduling

The absence of a backup strategy is the system's most conspicuous gap. **BorgBackup** is the optimal tool for this use case: it provides content-defined chunking deduplication (critical for large qcow2 files where small changes occur), built-in AES-256 encryption, zstd compression, and efficient pruning. Real-world KVM users report Borg achieving **1.02TB original → 34GB deduplicated** across VM snapshots.

- **Daily** (5–10 minutes): RAG databases, knowledge base source documents, audit logs, configuration files
- **Weekly** (30–60 minutes, requires brief VM shutdown): VM disk images via `borg create --compression lz4`
- **On-change only**: Ollama model files (huge but static: back up once, then only on model updates)

Initialize an encrypted Borg repo on an external LUKS-encrypted USB/NVMe drive. Maintain **two drives in rotation**, one always stored offsite. The manual connect-mount-backup-unmount-disconnect workflow is intentional for air-gap security. Write a `RECOVERY.md` stored inside the repo documenting the full rebuild process. Estimated disaster recovery time with good backups: **3–5 hours** from bare metal to operational.

For VM snapshots: use internal snapshots (stored inside qcow2) for pre-upgrade safety nets. Keep max 2–3 per VM. These are not backups: they live on the same drive, but they enable quick rollback from failed updates.

#### Additional hardening worth the effort

**AIDE (Advanced Intrusion Detection Environment)** provides file integrity monitoring via cryptographic hashing of system binaries, configs, and libraries. It runs via cron with no daemon, uses minimal resources, and detects unauthorized changes to anything in `/etc`, `/usr/bin`, `/boot`, or your custom config directories. Store the baseline database in the Qubes vault. This is a CIS Benchmark requirement and directly complements your existing auditd rules.

**Expanded auditd rules** should cover time changes (detect clock manipulation for log tampering), identity/authentication file modifications (`/etc/passwd`, `/etc/shadow`), network configuration changes, AppArmor policy modifications, kernel module loading (rootkit detection), firewall config changes, and audit config changes. Conclude with `-e 2` to make the audit configuration immutable until reboot. This transforms auditd from USB-only monitoring to comprehensive system integrity auditing.

**Docker image digest pinning** (`image: ghcr.io/open-webui/open-webui@sha256:abc123...`) ensures you get exactly the image you audited, preventing supply chain attacks. Simple to implement but requires manual digest updates when upgrading.

**Drop Docker capabilities** with `--cap-drop ALL --cap-add <only-needed>` per container. For nginx, typically only `NET_BIND_SERVICE`, `CHOWN`, `SETUID`, `SETGID` are needed. For Ollama, start with `--cap-drop ALL` and add back as needed. This meaningfully reduces kernel attack surface from inside containers.

**LUKS full-disk encryption** for the host NVMe, combined with TME (for runtime memory encryption) and TPM-sealed keys (via `systemd-cryptenroll`), creates a complete at-rest encryption story. With AES-NI on your Core Ultra 5 125H, LUKS overhead is near-zero for typical workloads. Use `aes-xts-plain64` with `--perf-no_read_workqueue --perf-no_write_workqueue` for best NVMe performance.

#### iGPU performance is already near-optimal

Your benchmark numbers (1.4–1.7 tok/s for 70B, 3.4 for 32B, 18–22 for MoE) match published benchmarks for identical Core Ultra 5 125H hardware almost exactly, confirming the setup is well-optimized. The iGPU provides roughly **30% speedup over CPU-only inference** and is memory-bandwidth-bound at ~70–75 GB/s effective. No configuration tweak will change this fundamental constraint.

Two small optimizations remain: ensure `SYCL_CACHE_PERSISTENT=1` is set (caches compiled SYCL kernels to disk, reducing subsequent model load times) and **mount the SYCL cache directory as a Docker volume** (`-v /path/to/sycl_cache:/root/.cache/libsycl_cache`) so it persists across container restarts. The initial 136-second JIT compilation is unavoidable, but cached kernels make architecture-identical model swaps faster.

Note that the IPEX-LLM GitHub repository moved from `intel-analytics` to `ipex-llm/ipex-llm` in January 2026. The Docker images still use the `intelanalytics/` prefix but monitor for namespace changes. An **Ollama Portable Zip** option (v2.2.0+) offers a simpler alternative to Docker for the IPEX-LLM backend: no conda/pip needed, potentially easier to update.

#### Qubes client: Split-GPG and managed bookmarks

**Split-GPG** is the highest-value Qubes improvement and directly fits your existing architecture. Your GPG-encrypted audit logs that "only Qubes vault can decrypt" are already implementing half the pattern: Split-GPG formalizes it so the private key never leaves the vault qube. When \<name\>-secure needs to decrypt, it delegates via Qubes RPC with a dom0 confirmation prompt. Even if the qube is compromised, the attacker cannot exfiltrate the key. Implementation is ~1–2 hours, well-documented in official Qubes docs.

**Firefox `policies.json`** in the template replaces fragile bookmark pre-configuration with Mozilla's enterprise policy mechanism: managed bookmarks persist across disposable restarts without custom scripting. For 2–3 internal URLs, this is simpler and more robust than split-browser.

A **dom0 bash provisioning script** documenting exact qube creation commands (`qvm-create`, `qvm-prefs`, `qvm-firewall`) serves as both automation and documentation. For only 2 qubes, this is more practical than Salt states, which multiple community members report as unreliable in Qubes OS.

#### Conclusion

The reference build is not "as good as it can be", but it's close enough that the remaining improvements are refinements rather than architectural overhauls. The highest-impact changes cluster into three categories: **RAG quality** (embedding model swap + reranking = dramatic retrieval improvement from configuration changes alone), **operational resilience** (BorgBackup fills the most dangerous gap in the current system), and **low-hanging security fruit** (TME, no-new-privileges, KSM disable, memory locking, collectively taking maybe 30 minutes to implement).

The improvements that would *not* justify their effort include switching to SELinux (poor Ubuntu support, marginal gain for 2 VMs), rootless Docker (incompatible with `--network host` + GPU passthrough), gVisor/Kata containers (incompatible with Intel iGPU and nested KVM), and full Wazuh deployment (AIDE + expanded auditd achieves 80% of the value at 10% of the complexity). Skip these entirely.

A realistic implementation timeline: the Tier 1 items (TME, Docker flags, embedding model swap, WireGuard, expanded auditd, AIDE) can be completed in **a single focused weekend**. Tier 2 items (BorgBackup, Suricata, Prometheus stack, KVM XML hardening, reranking, Qubes Split-GPG) spread across **2–3 additional weekends**. After that, the system genuinely approaches "as good as it can be" for a single-person-maintained research workstation, with meaningful ongoing maintenance limited to periodic backup verification, AIDE database updates, and Suricata rule tuning totaling roughly 1–2 hours per week.

## Part 2 of 3: the improvement plan (March 2026)

> The improvement plan, dated March 2026 in its title block. Of the March 2026 productization plan, the Master Plan
> says in its section 2 that it was never started.

**[The reference build]**

Comprehensive Improvement &

Productization Plan

*From Research Workstation to Product*

March 2026

Based on: Architecture As-Built, Improvement Report, RAG Preprocessing Research,

and collaborative planning sessions

### Executive Summary

This document consolidates every viable improvement, optimization, and product-transformation initiative for the \<name\> system into a single actionable plan. It draws from the *\<name\> Architecture As-Built* document (describing the current operational system), the *Improvement Report* (60+ evaluated improvements across 11 domains), the *RAG Preprocessing Research* report (LaTeX-preserving PDF extraction pipeline), and extensive collaborative analysis of PowerInfer integration feasibility, bootable SSD distribution, first-boot setup wizards, companion desktop applications, and API access architectures.

The plan is organized into six parts. **Part 1** covers system improvements that enhance the existing \<name\> deployment: security hardening, RAG quality upgrades, model additions, monitoring, and backup. **Part 2** addresses performance optimizations that deliver meaningful speedups on the Intel iGPU hardware without custom kernel work. **Part 3** details the RAG preprocessing pipeline for physics documents with LaTeX equation preservation. **Part 4** specifies the tiered API access architecture for programmatic integration. **Part 5** covers the full productization transformation: bootable SSD distribution, hardware detection, first-boot setup GUI, branding removal, and the companion desktop application. **Part 6** lists explicitly excluded initiatives with reasoning, preventing future re-evaluation of dead ends.

The implementation is estimated at **8–12 focused weekends** for the system improvements and performance optimizations, plus **3–6 months of software development** for the productization components (setup wizard, companion app, hardware abstraction layer).

### Part 1: System Improvements

These improvements enhance the existing \<name\> deployment without changing the fundamental architecture. They are organized into two tiers by effort-to-impact ratio.

#### Tier 1: Quick Wins (One Focused Weekend)

##### 1.1 Intel TME (Total Memory Encryption)

Intel Total Memory Encryption is confirmed supported on the Core Ultra 5 125H and requires only a BIOS toggle plus a cold reboot. TME encrypts all physical memory with AES-XTS-256 using a hardware-generated ephemeral key that software never sees. Intel documents performance overhead at 2.2% or less. This protects against cold boot attacks and physical DRAM snooping, which is directly relevant for NDA-protected research. **Action:** Enter BIOS, enable TME under Security or Advanced settings, cold reboot, verify via dmesg \| grep -i tme.

##### 1.2 Docker Security Flags

Two Docker configuration changes should be applied to every container in both VMs. First, add --security-opt no-new-privileges to prevent processes inside containers from gaining privileges through setuid/setgid binaries. This is a CIS Benchmark recommendation and almost never breaks server workloads like Ollama or Open WebUI. Second, add --cap-drop ALL --cap-add \<only-needed\> per container. For nginx, typically only NET_BIND_SERVICE, CHOWN, SETUID, and SETGID are needed. For Ollama, start with cap-drop ALL and add back as needed. **Action:** Update all docker-compose.yml files in both VMs, then run docker compose down && docker compose up -d (never use docker compose restart due to stale file descriptor issues).

##### 1.3 Disable KSM (Kernel Same-page Merging)

KSM is a known side-channel vector that enables cross-VM information leakage by detecting shared memory pages. With fixed 16 GB allocations per VM, memory deduplication provides zero benefit but creates a measurable attack surface. **Action:** Run echo 0 \> /sys/kernel/mm/ksm/run and make persistent via /etc/sysctl.d/99-\<name\>.conf with vm.ksm.run=0.

##### 1.4 Docker Image Digest Pinning

Replace mutable image tags with SHA256 digests in all compose files (e.g., ghcr.io/open-webui/open-webui@sha256:abc123...). This ensures the exact image audited is what runs, preventing supply chain attacks via tag rewriting. **Action:** Run docker inspect --format='{{index .RepoDigests 0}}' \<image\> for each running container and update compose files. Requires manual digest updates when upgrading.

##### 1.5 RAG Embedding Model Upgrade

The current embedding model, nomic-embed-text, scores roughly 53 on MTEB retrieval benchmarks. A near-drop-in replacement, **bge-m3** (BAAI), scores approximately 63 on MTEB retrieval, supports the same 8192-token context window, outputs 1024-dimensional embeddings, and weighs only around 1.2 GB. It works with the existing 1024-token chunk configuration without modification. **Action:** Change the embedding model in Open WebUI Admin Panel, then re-index all knowledge base documents. Alternative: Qwen3-Embedding (0.6B variant) scored 70.58 on MTEB multilingual and is small enough to stay loaded alongside the main model.

##### 1.6 RAG Reranking and Hybrid Search

Open WebUI has built-in reranking support that is currently unused. The optimal configuration pattern is over-retrieve then rerank. **Action:** Enable hybrid search in the Admin Panel. Set the reranking model to BAAI/bge-reranker-v2-m3. Configure RAG_TOP_K to 10–15 for initial retrieval, RAG_TOP_K_RERANKER to 5–6 for final results, and HYBRID_BM25_WEIGHT to approximately 0.3 for scientific content where exact terminology matching matters. Enable ENABLE_RETRIEVAL_QUERY_GENERATION to have the LLM generate optimized search queries before retrieval. All of these are environment variables or Admin Panel toggles requiring zero code changes.

##### 1.7 Expanded auditd Rules

The current auditd configuration covers USB monitoring only. Expand to cover time changes (detect clock manipulation for log tampering), identity and authentication file modifications (/etc/passwd, /etc/shadow), network configuration changes, AppArmor policy modifications, kernel module loading (rootkit detection), firewall config changes, and audit config changes. Conclude the ruleset with -e 2 to make the audit configuration immutable until reboot. This transforms auditd from USB-only monitoring to comprehensive system integrity auditing. **Action:** Create /etc/audit/rules.d/99-\<name\>-hardening.rules with the expanded ruleset and restart auditd.

##### 1.8 SYCL Cache Persistence

Ensure SYCL_CACHE_PERSISTENT=1 is set in the Ollama IPEX-LLM container environment and mount the SYCL cache directory as a Docker volume (-v /opt/sycl_cache:/root/.cache/libsycl_cache). This caches compiled SYCL kernels to disk, meaning the initial 136-second JIT compilation only happens once per model architecture. **Action:** Add the environment variable and volume mount to the Ollama docker-compose.yml on the host.

#### Tier 2: Medium Effort (2–3 Additional Weekends)

##### 2.1 AIDE (File Integrity Monitoring)

AIDE provides file integrity monitoring via cryptographic hashing of system binaries, configs, and libraries. It runs via cron with no daemon, uses minimal resources, and detects unauthorized changes to anything in /etc, /usr/bin, /boot, or custom config directories. The baseline database should be stored in the Qubes vault. **Action:** Install AIDE, configure watched directories, generate initial database, set up a daily cron job, and transfer the baseline to the Qubes vault for tamper-evident storage.

##### 2.2 BorgBackup with Tiered Scheduling

The absence of a backup strategy is the system’s most conspicuous operational gap. BorgBackup provides content-defined chunking deduplication (critical for large qcow2 files where small changes occur), built-in AES-256 encryption, zstd compression, and efficient pruning. The schedule should be: daily backups (5–10 minutes) covering RAG databases, knowledge base source documents, audit logs, and configuration files; weekly backups (30–60 minutes, requiring brief VM shutdown) covering VM disk images via borg create with lz4 compression; and on-change-only backups for Ollama model files (huge but static, back up once then only on model updates). **Action:** Initialize an encrypted Borg repo on an external LUKS-encrypted USB or NVMe drive. Maintain two drives in rotation with one always stored offsite. Write a RECOVERY.md stored inside the repo documenting the full rebuild process. Estimated disaster recovery time with good backups: 3–5 hours from bare metal to operational.

##### 2.3 KVM Hardening

Several configuration-only improvements tighten VM isolation beyond the current 13 security layers.

**Memory locking and page sharing prevention:** Add memoryBacking XML elements with locked and nosharepages to both VM definitions. This prevents sensitive VM memory from being swapped to disk (exposing NDA data in plaintext swap) and disables the KSM side-channel per-VM. Pair with appropriate memlock limits in /etc/security/limits.conf. Since the VMs total 32 GB and the system has 96 GB, headroom is ample.

**Device stripping:** Remove unnecessary QEMU emulated devices from VM XML definitions. Each emulated device (unused USB controllers, serial ports, legacy hardware) adds attack surface. Use controller type usb model none, remove memballoon (or set model none), eliminate serial/parallel devices, and ensure the Q35 machine type is used rather than legacy i440fx. Use exclusively virtio devices (virtio-net, virtio-blk).

**CPU pinning:** Separate the Secure VM and Insecure VM onto different physical cores, preventing cross-VM cache timing attacks via shared L1/L2. On the hybrid architecture (6P+8E cores), pin the Secure VM to dedicated P-cores and the Insecure VM to E-cores. Pin emulator threads separately from vCPU threads.

**vTPM:** Install swtpm and add a vTPM device to each VM XML definition. This enables measured boot chains within VMs and LUKS disk encryption sealed to TPM PCR measurements. The security gain is genuine (it detects boot process tampering), though the root of trust is a file on disk rather than hardware-grade.

**Seccomp and QEMU user verification:** Confirm that libvirt’s built-in seccomp sandbox is active (seccomp_sandbox = 1 in /etc/libvirt/qemu.conf) and that QEMU runs as libvirt-qemu:kvm rather than root. Both should be defaults on Ubuntu 24.04 but are worth verifying.

##### 2.4 WireGuard for the LAN Link

WireGuard for the Qubes-to-\<name\> LAN link is the single highest-value network improvement. It encrypts all traffic with ChaCha20-Poly1305, provides mutual cryptographic authentication (no other LAN device can impersonate either endpoint), and makes ARP spoofing irrelevant for this link. Resource overhead is negligible since WireGuard runs in kernel space. **Action:** Create two config files (one on each machine), enable the WireGuard interface via systemctl. Achievable in 30–60 minutes. This largely supersedes the need for per-service TLS, though defense-in-depth argues for both.

##### 2.5 Suricata IDS in Passive Mode

For single-user LAN traffic on 2.5 GbE, 2–3 Suricata worker threads pinned to E-cores would provide real-time threat detection with roughly 5–15% CPU overhead (well within thermal and compute budget when AI inference is not saturating the system). Use the ET Open ruleset, aggressively disable irrelevant rules (web application rules, etc.), and run in IDS mode (not inline IPS) to avoid latency impact on AI workloads. This transforms the existing tcpdump captures from purely forensic evidence into active detection. **Action:** Install Suricata, configure with ET Open rules, pin workers to E-cores, set up log rotation and alerting.

##### 2.6 Prometheus, node_exporter, and Grafana

The monitoring layer the system currently lacks. node_exporter is a single static binary using approximately 20 MB RAM; Prometheus needs roughly 200–500 MB for a single-node setup; Grafana adds about 100 MB. All run entirely self-contained with zero external dependencies. Useful metrics include per-core CPU utilization (P-core vs E-core allocation), memory pressure, NVMe SMART correlation with the existing tamper detection, and network statistics across all three interfaces. **Action:** Deploy as Docker containers in the insecure VM, configure Prometheus scraping of node_exporter on the host, create Grafana dashboards for system health.

##### 2.7 LUKS Full-Disk Encryption

LUKS encryption for the host NVMe, combined with TME (for runtime memory encryption) and TPM-sealed keys (via systemd-cryptenroll), creates a complete at-rest encryption story. With AES-NI on the Core Ultra 5 125H, LUKS overhead is near-zero for typical workloads. Use aes-xts-plain64 with perf-no_read_workqueue and perf-no_write_workqueue flags for best NVMe performance. **Action:** This requires a full reinstall or migration. Best implemented when building the productized SSD image from scratch.

##### 2.8 Qubes Client Improvements

**Split-GPG** formalizes the existing pattern where GPG-encrypted audit logs can only be decrypted by the Qubes vault qube. With Split-GPG, the private key never leaves the vault, and decryption requests are delegated via Qubes RPC with a dom0 confirmation prompt. Even if a qube is compromised, the attacker cannot exfiltrate the key. Implementation takes approximately 1–2 hours and is well-documented in official Qubes docs.

**Firefox policies.json** in the DVM template replaces fragile bookmark pre-configuration with Mozilla’s enterprise policy mechanism. Managed bookmarks persist across disposable restarts without custom scripting. A **dom0 bash provisioning script** documenting exact qube creation commands (qvm-create, qvm-prefs, qvm-firewall) serves as both automation and documentation.

##### 2.9 Model Lineup Updates

**Phi-4-Reasoning (14B)** from Microsoft is purpose-built for mathematical and scientific reasoning and rivals much larger models on complex problem-solving. At roughly 8 GB in Q4 quantization, it should deliver approximately 7 tok/s on the iGPU, filling a gap between the MoE speed tier and the heavy-reasoning tier.

**DeepSeek-R1 0528 version** brought significant reasoning improvements over the original R1. Verify the system is running this version rather than the initial release.

**Qwen3-Next-80B-A3B** is an ultra-sparse MoE with 80B total parameters but only 3B active, drawing from a 2.7x larger parameter pool than Qwen3-30B-A3B while delivering the same speed. Pull this model if it becomes available on Ollama.

### Part 2: Performance Optimizations

The Intel Core Ultra 5 125H iGPU shares DDR5-5600 system RAM with the CPU at approximately 89.6 GB/s peak bandwidth. This shared memory architecture means LLM inference is fundamentally memory-bandwidth-bound. The following optimizations deliver real speedups within this constraint, without requiring custom kernel work.

#### Speculative Decoding

Speculative decoding uses a small, fast "draft" model to generate candidate tokens that the larger "target" model verifies in a single forward pass. A 1B draft model paired with an 8B target yields 1.3–1.8x speedup with **zero quality loss** (the output is mathematically identical to running the target model alone, because any incorrect draft tokens are rejected). Both models fit easily in 96 GB. In llama.cpp, this is enabled via the --model-draft flag. **Action:** Pull a small draft model (e.g., Qwen3-0.6B), configure Ollama or llama.cpp to use speculative decoding. This is the closest thing to free speed available today.

#### Quantization Strategy

On this hardware, Q4_K_M provides approximately 2.55x speedup over FP16 with minimal quality loss, because smaller quantized weights mean fewer bytes moving through the shared DDR5 bus per token. Q8_0 is roughly 35% slower than Q4_K_M; FP16 is approximately 60% slower. With 96 GB of RAM, the system is not memory-capacity-constrained but is bandwidth-constrained, making Q4_K_M the sweet spot for most workloads. For quality-critical tasks, Q6_K or Q8_0 on 32B-class models is affordable at roughly 2.5 tok/s instead of 3.4 tok/s. **Action:** Ensure all primary models are pulled at Q4_K_M quantization. Keep Q8_0 variants available for quality-sensitive research sessions.

#### KV-Cache Quantization

The KV cache scales linearly with context length and can exceed model weight memory at 32K+ context. Using Q8 KV cache (--cache-type-k q8_0 --cache-type-v q8_0) halves this memory with negligible quality impact, freeing bandwidth and capacity for longer contexts. **Action:** Set these flags in the Ollama IPEX-LLM container’s launch command for models used with long contexts.

#### Flash Attention Caution

The SYCL Flash Attention implementation (added March 2026) has been reported to produce corrupted output on Xe2/Arrow Lake architecture Intel iGPUs. Until this is resolved upstream, **do not enable the -fa flag** on the Meteor Lake iGPU. Monitor the llama.cpp issue tracker for a fix.

### Part 3: RAG Preprocessing Pipeline

This pipeline addresses the core limitation that Docling (and all current extraction engines in default configuration) cannot extract LaTeX equations from rendered PDFs. The solution bypasses Open WebUI’s built-in PDF extraction entirely by uploading clean markdown files with preserved LaTeX notation, which Qwen3 handles natively.

#### Pipeline Architecture

The pipeline operates in two tracks based on source type, converging on clean markdown uploads to Open WebUI.

**Track 1: Source-available papers (highest fidelity):** When .tex source files are available (approximately 89% of arXiv papers), convert directly using pandoc with the +tex_math_dollars flag, which preserves inline \$...\$ and display \$\$...\$\$ delimiters. For arXiv papers with HTML versions, arxiv2md parses the ar5iv HTML directly into markdown with LaTeX preserved, bypassing TeX compilation entirely.

**Track 2: PDF-only documents:** For arXiv-style papers, Nougat (Meta’s neural OCR, trained on 1.75 million arXiv papers) provides the best equation fidelity at roughly 4.2 GB GPU memory. For general or mixed PDFs, MinerU (using UniMERNet for formula recognition, SOTA at CVPR 2025) or Marker (4–10x faster than Nougat, 3–5 GB VRAM) provide strong alternatives.

#### Cleaning and Normalization

A Python cleaning script normalizes LaTeX delimiters (converting \\...\\ to \$...\$ and \\...\\ to \$\$...\$\$), strips page numbers and headers/footers, preserves section hierarchy, and prepends metadata (title, authors, arXiv ID). Custom LaTeX command preambles (\newcommand definitions) are extracted as separate context chunks to aid the LLM’s interpretation.

#### Upload Configuration

Upload the cleaned .md files to Open WebUI’s Knowledge Base via drag-and-drop or the API. Configure chunking in Admin Panel with TokenTextSplitter (Tiktoken) at chunk size 768–1024 tokens and 100–150 token overlap for math-heavy content. Enable MarkdownHeaderTextSplitter to respect section boundaries and keep equations grouped with their surrounding context. Customize the RAG system template to inform the model that equations are in LaTeX format.

#### Hardware Requirements

All extraction tools run on any consumer GPU with 6+ GB VRAM. For the companion app running on the client PC (see Part 5), Docling is the recommended default since it processes at 3.1 seconds per page on CPU alone without requiring GPU acceleration, making it viable even in Qubes OS AppVMs that lack GPU access.

### Part 4: API Access Architecture

This enables users to integrate the reference build into their own projects, programs, and applications. The architecture is tiered from simplest to most robust.

#### Tier 1: LAN Access via Open WebUI API Keys

Ollama itself has zero built-in authentication. It remains bound to 127.0.0.1, and all API traffic routes through Open WebUI on ports 3000 (secure) and 3001 (insecure). Open WebUI provides built-in API key management with sk-prefixed JWT bearer tokens, per-user key generation, endpoint restriction whitelists (via ENABLE_API_KEYS_ENDPOINT_RESTRICTIONS), and configurable expiration. Users generate keys in the admin panel and use them with the standard OpenAI Python SDK pointed at the server’s address. **Action:** Enable API keys in Open WebUI’s Admin Panel. Users can immediately use the OpenAI Python library with base_url set to the server address.

#### Tier 2: Remote Access via Tailscale VPN

Tailscale creates an encrypted WireGuard mesh VPN where only authenticated devices can reach port 3000 or 3001. No ports are exposed to the public internet. The tailscale serve command provides HTTPS with auto-provisioned certificates. This is the recommended default for remote access because it provides zero-trust networking with minimal configuration and no firewall changes. **Action:** Install Tailscale on the \<name\> host and on client devices. This is optional and only relevant for users who need remote access.

#### Tier 3: Multi-User with Rate Limits via LiteLLM

For multi-user deployments requiring access controls, deploy LiteLLM as an API gateway between clients and Ollama. LiteLLM provides virtual API keys with per-user rate limits (requests per minute and tokens per minute), cost tracking, model access controls, and SSO/OAuth2 integration. It presents a unified OpenAI-compatible endpoint while routing to Ollama underneath. Configuration is straightforward YAML mapping model names to Ollama endpoints. **Action:** Deploy LiteLLM as a Docker container in the insecure VM, configure the YAML routing table, and generate per-user API keys.

#### Critical Nginx Configuration for LLM Streaming

Four Nginx settings are essential when proxying Ollama and getting any wrong causes silent failures: proxy_buffering off (default on, which accumulates tokens instead of streaming), proxy_http_version 1.1 (default 1.0 breaks chunked transfer), proxy_read_timeout 300s (default 60s kills long generations), and proxy_set_header Host localhost (Ollama silently rejects non-localhost Host headers with 403). These should be verified in the existing nginx configuration within the insecure VM.

### Part 5: Productization

This part transforms the reference build from a personal research workstation into a distributable product that non-technical researchers can purchase, plug in, and use without command-line interaction.

#### 5.1 Distribution Model: Bootable SSD

The product ships as a pre-installed NVMe SSD containing a complete \<name\> system. The customer plugs the SSD into any compatible PC, boots from it, and the system self-configures. This was chosen over a Docker Compose bundle (requires the user to install Ubuntu Server first) and an installer ISO (requires installation expertise) based on market research indicating the customer base wants a plug-and-play solution.

##### Technical Architecture

The SSD runs Ubuntu Server 24.04 LTS with a hybrid deployment model. The base OS handles hardware detection and driver management natively. Application services (Open WebUI, SearXNG, Docling, Local Deep Research, Redis, nginx) run as Docker containers managed by Docker Compose, providing portability and clean updates. KVM virtual machines remain on bare metal because GPU passthrough requires IOMMU at the hardware level and cannot practically run inside Docker containers. Ollama runs via the IPEX-LLM Docker container on the host with --network host, exactly as in the current architecture.

##### Hardware Compatibility

Linux’s modular kernel dynamically detects hardware and loads appropriate drivers at boot, unlike Windows where registry bindings are hardware-specific. Ubuntu Server 24.04 ships comprehensive kernel modules covering Intel, AMD, Broadcom, and Realtek NICs, NVMe and SATA controllers, and Intel and AMD open-source GPU drivers. The primary variable is NVIDIA GPU drivers (proprietary), which a first-boot script handles via ubuntu-drivers autoinstall. Network interface naming varies by PCI slot, handled by wildcard netplan configuration. The system targets UEFI-only boot (GPT + EFI System Partition), which covers virtually all PCs manufactured since 2012. Pre-blacklisting the nouveau driver in /etc/modprobe.d/ during image build eliminates one reboot cycle for NVIDIA systems.

##### GPU Detection at First Boot

A two-phase systemd approach detects GPU hardware. Phase one runs a gpu-detect.service (oneshot, conditional on a sentinel file) that uses lspci -nn to identify NVIDIA (vendor 10de) or Intel (vendor 8086) GPUs. For NVIDIA, it installs drivers from pre-cached .deb packages on the SSD (for offline first-boot capability), then reboots. Phase two verifies the driver with nvidia-smi, queries VRAM, and writes a configuration file (/var/lib/gpu-detect/gpu-config.env) that downstream services read. A backend-selection script starts the appropriate Ollama variant: standard Ollama with CUDA for NVIDIA GPUs, IPEX-LLM Ollama fork with SYCL for Intel GPUs, or CPU-only fallback. Open WebUI always connects to localhost:11434 regardless of which variant is running.

##### Legal Considerations

Ubuntu’s trademark policy permits unmodified redistribution but requires Canonical’s permission for modified distributions that use Ubuntu branding. The recommended path is to remove Ubuntu branding entirely and ship as "\<name\> OS (based on Ubuntu technology)" or obtain a commercial trademark license. GPL compliance requires making source code available for all GPL-licensed packages. Companies like System76 and Tuxedo demonstrate this business model works legally.

#### 5.2 First-Boot Setup GUI

The first-boot experience follows Unraid’s proven pattern: DHCP auto-negotiation, mDNS hostname announcement, then a web-based setup wizard. No monitor is required. The user plugs in the SSD, powers on, and navigates to http://\<name\>.local from any device on the same network.

##### mDNS Discovery

Avahi/mDNS makes the system discoverable at \<hostname\>.local across macOS (native Bonjour), Windows 10+ (native mDNS), Linux (with avahi client), and iOS/Android. A custom Avahi service file announces the setup wizard specifically. This solves the primary UX problem of headless servers: finding the IP address.

##### Setup Wizard Implementation

The wizard uses a FastAPI (Python) backend with a Svelte or React frontend, running as a systemd service triggered by a sentinel file check (/opt/\<name\>/.setup-complete). FastAPI is chosen because it is lightweight, async, shares Python with Open WebUI’s ecosystem, and needs no authentication during first boot since the wizard itself creates the authentication. The wizard disables itself after completion and redirects to Open WebUI.

The wizard walks the user through seven steps:

- **System discovery:** Detect and display hardware (GPU type, RAM amount, storage capacity).

- **Admin account creation:** Username, email, and password for the primary Open WebUI admin account.

- **Network configuration:** Keep DHCP or set a static IP. Specify which physical ports serve as WAN, LAN, and USB WiFi.

- **Server naming and branding:** Choose a name for the AI server (replacing "\<name\>" branding) and upload a profile picture/logo.

- **Model selection:** Browse available models sized for the detected hardware, with Ollama API integration for pulling.

- **GPU driver verification:** Confirm detected GPU, installed driver, and inference backend (CUDA, SYCL, or CPU).

- **Additional user accounts:** Create accounts for other users of the system with appropriate role assignments.

A critical implementation detail: Open WebUI supports fully headless admin account creation via the environment variables WEBUI_ADMIN_EMAIL and WEBUI_ADMIN_PASSWORD. When both are set and no users exist, the admin account is auto-created and signup is disabled. This means the setup wizard can programmatically configure Open WebUI without requiring manual web UI interaction.

##### Branding Removal

All personal branding, email addresses, and account credentials from the development system must be stripped from the SSD image. Open WebUI’s name, logo, and default admin account are all configurable via environment variables (WEBUI_NAME, etc.) and the Admin Panel API. The setup wizard populates these based on user input during first boot. No hardcoded personal data should exist on the shipped SSD.

#### 5.3 Companion Desktop Application

A GUI application running on the customer’s host PC (the machine that connects to the \<name\> server) provides all management functions that currently require SSH terminal access. This is essential because the target customer base does not have coding experience and wants a plug-and-play solution.

##### Framework: Tauri

Tauri is chosen over Electron, Flutter, and PyQt for three reasons. First, bundle size: Tauri produces 3–10 MB binaries versus Electron’s 100–150 MB, which is critical for Qubes OS where disk is managed per-qube. Second, memory usage: 30–50 MB idle versus Electron’s 150–300 MB. Third, security model: the Rust backend with explicit command exposure provides a much smaller attack surface than Electron’s full Node.js access. The Rust backend uses russh (a mature async SSH library powering VS Code’s remote SSH) for all server communication.

##### Core Features

**Online/offline toggle:** A GUI equivalent of the current sudo llm-toggle offline/online command. The app executes the toggle script via SSH and displays the 12-test verification report results in the UI with clear pass/fail indicators.

**Model management:** Browse available models (from the Ollama library), pull/delete models, view loaded models, and monitor GPU memory usage. Uses the Ollama API at /api/tags, /api/pull, /api/delete endpoints via the SSH tunnel.

**RAG document preprocessing:** Integrated document processing that runs locally on the client PC. Docling is the recommended default engine since it achieves 3.1 seconds per page on CPU without requiring GPU acceleration, making it practical on any laptop including Qubes OS AppVMs. MinerU is offered as an optional upgrade for users with GPU-equipped machines. Preprocessed documents sync to the server via SFTP over the existing SSH tunnel, targeting Open WebUI’s knowledge base API.

**System updates:** One-click update process for Ollama, Open WebUI, and other Docker containers. For the secure VM (air-gapped), the app orchestrates the docker save/docker load USB transfer workflow with a guided wizard. For the insecure VM, standard docker compose pull and up -d.

**System monitoring:** Real-time display of CPU usage, memory pressure, GPU utilization, and inference speed. If Prometheus/Grafana are deployed (Tier 2 improvement), the app can embed Grafana dashboards via iframe. Otherwise, it queries system stats via SSH commands.

##### Qubes OS Compatibility

The companion app runs in a dedicated AppVM (e.g., \<name\>-mgr) with Tauri’s WebKitGTK frontend rendering through Qubes’ GUI protocol. Outbound SSH connections work through the standard sys-firewall chain. The key constraint is no GPU acceleration in standard AppVMs (Qubes uses Xen without GPU virtualization), so document preprocessing must run CPU-only, which is another argument for Docling as the default engine. For enhanced security, a dedicated sys-firewall qube can restrict outbound traffic exclusively to the \<name\> server’s IP address.

##### Integration of First-Boot Setup

The initial setup wizard described in Section 5.2 can also be accessed through the companion app. When the app detects an unconfigured \<name\> server (by checking for the setup-complete sentinel file via SSH or by receiving the setup wizard’s HTTP response), it presents the setup flow natively within the app rather than requiring the user to open a browser. This provides a seamless out-of-box experience: install the companion app, plug in the SSD, power on the server, and the app walks through setup automatically.

### Part 6: Explicitly Excluded Initiatives

The following initiatives were evaluated and rejected. They are documented here to prevent future re-evaluation of dead ends.

#### 6.1 PowerInfer Integration

PowerInfer exploits activation sparsity to accelerate inference by splitting hot neurons (frequently activated) onto the GPU and cold neurons onto the CPU. However, it is **NVIDIA CUDA-only** with no SYCL or Intel GPU backend, making it incompatible with the Intel iGPU. Furthermore, it only accelerates **ReLU-based models** (achieving 8–11x speedups), while all models the reference build runs (Qwen3, DeepSeek-R1, Llama 3) use SwiGLU activations with only approximately 50% sparsity, yielding a meager 1.47x speedup. The supported model list is limited to research models from 2023 (ReluLLaMA, ReluFalcon, TurboSparse variants). No integration with Ollama exists and the Ollama feature request was closed without implementation.

#### 6.2 Custom Neuron Splitting on Shared Memory

A proposal to replicate PowerInfer’s approach by profiling neuron activations and writing a splitting file for Ollama was evaluated in depth. Three independently fatal obstacles were identified. First, the Intel iGPU shares the same DDR5 RAM as the CPU: there is no bandwidth differential to exploit (PowerInfer depends on a roughly 15x gap between GPU VRAM and system RAM). Second, neither Ollama nor llama.cpp supports neuron-level offloading; llama.cpp operates at whole-layer granularity (via -ngl) or at best tensor granularity (via --override-tensor). Implementing neuron-level splitting would require modifying the buffer allocation system, all matmul kernel families, the graph scheduler, and quantization block alignment. Third, SwiGLU activations in modern LLMs produce near-zero exact-zero sparsity, making neuron prediction unreliable. The profiling step (running test prompts to measure activation frequencies) is valid science, but the downstream engineering to actually skip computations requires custom sparse kernels that would need to be written from scratch for SYCL, representing many person-months of GPU kernel programming work for diminishing returns on shared-memory hardware.

#### 6.3 Other Rejected Approaches

**SELinux:** Poor Ubuntu support, marginal security gain over AppArmor for a 2-VM system, and fragile maintenance burden. AppArmor remains the correct choice for this platform.

**Rootless Docker:** Incompatible with --network host (required for Ollama to appear on all VM subnets) and GPU passthrough (required for iGPU acceleration). Not viable without fundamental architecture changes.

**gVisor/Kata Containers:** Incompatible with Intel iGPU passthrough (gVisor’s sandboxed kernel does not expose GPU devices) and nested KVM (Kata runs micro-VMs that cannot nest inside the existing KVM VMs). These provide value for multi-tenant cloud environments, not single-user research workstations.

**Full Wazuh deployment:** AIDE plus expanded auditd rules achieve roughly 80% of Wazuh’s value at 10% of the complexity. Wazuh’s agent-server architecture, Elasticsearch dependency, and ongoing rule management are excessive for a single-node system.

**Docker-only distribution (no bare-metal OS):** The entire \<name\> stack cannot practically run inside Docker containers because KVM virtual machines require IOMMU at the hardware level for GPU passthrough, and nesting this inside containers adds fragility without benefit. The hybrid approach (bare-metal Ubuntu with Docker for application services and KVM for VMs) is the correct architecture.

**Flash Attention on Intel iGPU:** The SYCL Flash Attention implementation has been reported to produce corrupted output on Xe2/Arrow Lake architectures as of March 2026. Avoid enabling until the upstream fix lands.

### Implementation Timeline

The following timeline assumes focused weekend work for system improvements and dedicated development time for productization.

#### Phase A: System Improvements (Weekends 1–4)

|             |                                                                                                                                                                               |                     |
|-------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------|
| **Weekend** | **Tasks**                                                                                                                                                                     | **Estimated Hours** |
| 1           | TME enable, Docker security flags (no-new-privileges, cap-drop), KSM disable, Docker digest pinning, SYCL cache persistence, expanded auditd rules                            | 6–8                 |
| 2           | Embedding model swap to bge-m3, reranking configuration, hybrid search tuning, re-index knowledge base, model lineup updates (Phi-4-Reasoning, DeepSeek-R1 0528 verification) | 4–6                 |
| 3           | BorgBackup setup with tiered scheduling, AIDE installation and baseline, WireGuard LAN link, Qubes Split-GPG and Firefox policies.json                                        | 8–10                |
| 4           | KVM hardening (memory locking, device stripping, CPU pinning, vTPM, seccomp verification), Suricata IDS, Prometheus/Grafana stack                                             | 8–12                |

#### Phase B: Performance & RAG (Weekends 5–6)

|             |                                                                                                                                                          |                     |
|-------------|----------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------|
| **Weekend** | **Tasks**                                                                                                                                                | **Estimated Hours** |
| 5           | Speculative decoding configuration, quantization strategy audit (ensure Q4_K_M across models), KV-cache quantization for long-context models             | 3–4                 |
| 6           | RAG preprocessing pipeline: install tools on Qubes PC, create cleaning scripts, process initial document collection, upload and verify retrieval quality | 6–8                 |

#### Phase C: Productization (3–6 Months Development)

|           |                       |                                                                                                                                                                                      |
|-----------|-----------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Month** | **Focus Area**        | **Key Deliverables**                                                                                                                                                                 |
| 1–2       | Foundation            | GPU detection scripts, bootable SSD image build process, branding removal, cloud-init first-boot configuration, LUKS full-disk encryption in image, Avahi/mDNS setup                 |
| 2–3       | Setup wizard          | FastAPI backend with hardware detection, network configuration, admin account creation, model selection, Open WebUI headless provisioning, branding customization                    |
| 3–5       | Companion app         | Tauri project scaffold, SSH connection management (russh), online/offline toggle, model management UI, system monitoring dashboard, document preprocessing with Docling integration  |
| 5–6       | Integration & testing | First-boot-to-operational end-to-end testing on multiple hardware configurations, API access documentation, Qubes OS compatibility verification, packaging and distribution pipeline |

#### Ongoing Maintenance

After full deployment, ongoing maintenance is estimated at 1–2 hours per week: periodic backup verification, AIDE database updates after legitimate system changes, Suricata rule tuning, monitoring dashboard review, and quarterly security patch application.

## Part 3 of 3: the Master Plan (version 0.4, 2026-10-18)

> The Master Plan, version 0.4 of 2026-10-18. docs/spec.md was written from it (docs/spec.md, its first paragraph).
> Its section 3 holds its diagram of the planned system.

### SymbiontOS Master Plan

Plan version 0.4 (2026-10-18). Changelog: v0.1 kickoff; v0.2 after Max confirmed D1 to D12 and amended the scope; v0.3 resolves the last open decisions (remote unlock, Deep Research, H1 splitting, repository), and moves the PDF engine to a specialist vision model after the OCR landscape check; v0.4 drops the organization (plain private repository) and adds the development-environment section. This file is replaced in place from now on. Deadline: 2026-11-15 (public GitHub release v0.1.0 of `symbiont-os`).
Author: Max (Maximilian Alberth) with Claude (strategy thread: Fable 5.1; coding sessions: Claude Code, Opus 5.5).
D1 to D18 are CONFIRMED by Max (2026-10-18); D19 and D20 were added in the same session. Confirmed decisions are terminology locks for all coding sessions.

---

#### 0. Decisions at a glance

| # | Decision | Choice | Why (one line) | Status |
|---|----------|--------|----------------|--------|
| D1 | Build strategy | Fresh install on a new 2 TB Samsung 970 EVO Plus swapped into the K9; the \<name\> drive is pulled and stored untouched as the rollback | The product is the installer; the only proof it works is a fresh install | CONFIRMED |
| D2 | Inference engine | llama.cpp `llama-server` (native systemd service, dedicated user) | IPEX-LLM (today's engine base) was archived by Intel on 2026-01-28 with a security notice; llama-server has an authenticated API, router mode, one upstream binary per backend | CONFIRMED |
| D3 | GPU backend on Intel iGPU | Vulkan by default; SYCL only if the K9 benchmark shows it clearly faster and correct | Vulkan needs only Mesa, which 24.04.5 ships current | CONFIRMED, measured in S2 |
| D4 | Base OS of the box | Ubuntu Server 24.04.5 LTS with HWE (kernel 7.0, Mesa 26.0), installed by the user from the official ISO | No ISO generation, ever: "get your ISO from the specialists, then install our system" | CONFIRMED |
| D5 | Chat/RAG front end | Open WebUI, branding untouched, `WEBUI_NAME` only, digest-pinned at or above 0.12.3 | License clause; dense 2026 advisory stream makes pinning and update checks a security feature | CONFIRMED |
| D6 | Host-side GUI | Thin Tauri 2 Companion (installer, launcher, keys) plus the server-side Symbiont Console for all management | One management UI from any browser; Companion stays small | CONFIRMED |
| D7 | Installer implementation | Python 3 stdlib orchestrator, idempotent phases, JSON-lines progress, state file | Zero target dependencies, explicit error handling | CONFIRMED |
| D8 | Secrets | All per install; nothing hardcoded; gitleaks in CI | Old guides contain plaintext passwords | CONFIRMED |
| D9 | License | Apache-2.0 for SymbiontOS code; THIRD_PARTY.md for components | Permissive with patent grant | CONFIRMED |
| D10 | Instance names | Vault (air-gapped) and Studio (online) | Short, self-explaining | CONFIRMED |
| D11 | Scope | v0.1.0 is defined feature by feature in Section 4; the Library ingest pipeline (two-column papers, equations, LaTeX sources, textbooks to Markdown) is IN v0.1; Windows/macOS Companion builds, Tailscale, API keys, WireGuard and multi-user are OUT | Max's own primary use is the textbook library; cross-platform builds and remote access buy nothing before Nov 15 | CONFIRMED, amended |
| D12 | Host PC | Requirement is "Fedora Workstation"; running that Fedora inside a Qubes OS AppVM is a Companion mode (auto-detected, with a manual toggle), not a requirement | Qubes is Max's situation, not the product's | CONFIRMED, amended |
| D13 | Companion platform | Linux only in v0.1 (Fedora first: RPM and AppImage); Windows and macOS builds move to the roadmap | Build minutes and Tauri cross-build time go into features instead | NEW, from Max |
| D14 | Repository workflow | Keep the existing `symbiont-os` repository under Max's account, switch it to private now (the placeholder commit stays as the first line of history), develop on feature branches merged by squash, flip to public with full history on release day after a history-wide secret scan; design documents never enter git | Repository names are unique within an owner, so nobody can take `<max>/symbiont-os` whether it is public or private; no organization wanted | CONFIRMED |
| D15 | Login without email | Vault and Studio sit behind an nginx login that takes username and password; nginx passes a trusted header to Open WebUI, which auto-creates the user with an internal, never-shown address of the form `username@vault.local`; the Console uses the same username and password | No email address anywhere in the user's experience of an offline device | NEW, recommended |
| D16 | Disk encryption | LUKS chosen in the Ubuntu installer; default unlock is remote over SSH at every boot (dropbear in the initramfs on the LAN address, passphrase entered in the Companion's unlock dialog); TPM auto-unlock is the optional convenience mode | Max chose the stronger model: the key never rests on the box | CONFIRMED |
| D17 | Network scope | Two machines, one Ethernet cable, box as gateway (`appliance` mode); `server` mode (single NIC on an existing LAN) is roadmap only | Max's definition of done for Nov 15 | NEW, from Max |
| D18 | Logo | Max's own Janus engraving (two profiles, intertwined spines, arch with the Hannibal motto, MMXXVI) is the brand image; an icon-size derivative is produced in S12 for favicon, avatar and app icon | Original asset; the wizard mark is retired | CONFIRMED |
| D19 | PDF engine | Primary: the PaddleOCR-VL-1.6 two-stage pipeline (CPU layout model in the VM, 0.9B recogniser served by our `llama-server` on the iGPU with `--mmproj`); fallback: Docling's classic pipeline with CodeFormula; pandoc for TeX and EPUB; the S6 gate on Max's own documents decides | Sub-1.5B specialist VLMs lead OmniDocBench v1.6 (96.33) ahead of frontier models; two-stage beats single-model page transcription; sources never go through OCR | CONFIRMED, measured in S6 |
| D20 | Deep Research and splitting | Local Deep Research ships in Studio, default on; Library splits books at H1 and keeps the whole-book file alongside | Max's choice | CONFIRMED |

---

#### 1. Definition of done for 2026-11-15

A stranger with a mini PC like the NucBox K9 (UEFI x86_64, supported GPU, two Ethernet ports) and a Fedora laptop or PC can:

1. Install Ubuntu Server 24.04.5 from the official ISO following `docs/install.md` (screenshots for every screen; LUKS selected; OpenSSH enabled), cable the box to the Fedora machine and to the router.
2. Install `symbiont-companion` from the GitHub release (RPM or AppImage), click "Add server", enter the box's address and the Ubuntu login, and complete the wizard (server name, username, password, profile picture, cable roles confirmed by blinking the port LEDs, model tiers).
3. Watch the installer run unattended with live progress and finish with a verification report.
4. Log into Vault and Studio with username and password, chat with a 2026 open-weights model, drop a two-column physics paper, a LaTeX source or an e-textbook into the Library and get a Markdown version with the equations as LaTeX, filed in a knowledge collection and downloadable as a file.
5. Switch the box to air-gapped mode from the Console and read the 12-test report; switch back.
6. Read `docs/security-model.md` and know which guarantees hold and which do not.

Repository quality bar: CI green (shellcheck, ruff, pytest, `docker compose config`, Linux Companion build), tagged v0.1.0 with signed checksums, README with the architecture diagram and screenshots, SECURITY.md, THIRD_PARTY.md, no secrets anywhere in history.

Not part of done (roadmap, Section 4): Windows/macOS Companion, Tailscale, API keys on Studio, WireGuard LAN link, multi-user, `server` network mode, backup automation, Suricata, Prometheus/Grafana, AIDE, vTPM, update-apply, MinerU engine, anything that generates an ISO.

---

#### 2. What exists and what carries over

The reference build as built (February 2026, documented in Architecture As-Built, Implementation Guide v4.1, Integration Guide v6.0) is a working two-VM appliance: Ubuntu Server host with Ollama (IPEX-LLM Docker image) on the Intel iGPU, a KVM Secure VM (Open WebUI + Docling, isolated bridge) and a KVM Insecure VM (nginx + Open WebUI + SearXNG + Valkey + Docling + Local Deep Research, NAT bridge), dnsmasq + Unbound, nftables, AppArmor, tcpdump, HMAC-chained audit log with GPG sealing, USBGuard, NVMe tamper detection, and the `llm-toggle` air-gap script with a 12-test verification suite. Everything was built by hand over SSH; nothing is scripted end to end; the March 2026 productization plan (22 Claude Code sessions) was never started.

Carries over unchanged in design: the two-VM isolation model, the network layout (LAN 10.10.10.0/24 with the box as router/DHCP/DNS, WAN with failover), the security layers 2 to 13, the knowledge-drop watchdog, the Open WebUI configuration knowledge (RAG settings, bypass toggles, persistent-config semantics), and the 38 catalogued gotchas (Addenda v1.3) which become test cases and code comments.

Changes: engine (D2/D3), engine confinement (systemd sandboxing + nftables uid rules instead of Docker + AppArmor-for-container), everything parameterised (no `enp170s0`, no `<user>`, no fixed VM IPs), per-install secrets, Open WebUI branding compliance, VM provisioning from a prepared base image with Docker preinstalled (removes the "temporary NAT to install Docker in the secure VM" dance), static DHCP reservations for VM IPs, a console service, and a companion app.

##### 2b. What changed in the landscape since February 2026 (verified 2026-10-18)

- Ubuntu 26.04 LTS shipped (April 2026): kernel 7.0, libvirt 12.0, QEMU 10.2.1, docker.io 29, systemd 259. libvirt 12 supports the nftables firewall backend, which removes the "libvirt rewrites iptables chains on start" class of gotchas. [release notes, updated 2026-10-13]
- Open WebUI's license (since v0.6.6, April 19, 2025) forbids altering, removing or obscuring its branding in any deployment or distribution; the only exceptions are deployments with 50 or fewer users in a rolling 30-day window, written permission, or an enterprise license. [docs.openwebui.com/license]
- Open WebUI has a native llama.cpp provider (Admin, Connections, provider `llama.cpp`) with loaded-model indicator, eject/unload and a model management panel; URL must end in `/v1`. [docs.openwebui.com, connect-a-provider/starting-with-llama-cpp]
- llama-server now has: multiple API keys and `--api-key-file`; a router mode (`--models-dir`, `--models-preset`, `--models-max`, `--models-autoload`); embeddings and reranking routes; speculative decoding (`--spec-draft-model`); KV cache types; direct Hugging Face downloads (`-hf`); OpenAI-compatible chat, responses and embeddings routes and an Anthropic Messages-compatible route; published Docker images for CPU, CUDA 12/13, ROCm, Intel SYCL, OpenVINO and Vulkan. [tools/server/README.md, docs/docker.md]
- On Intel iGPUs, Vulkan is now the measured recommendation: Panther Lake, Sep 16 2026, Qwen3.6-35B-A3B Q4_K_M: Vulkan 624.5 pp512 / 32.75 tg128 vs SYCL 614.9 / 30.9 vs CPU 101.6 / 19.4; author: "no setup, no oneAPI". On a Meteor Lake-class Core Ultra 7 155U, SYCL was 2.9x slower than Vulkan at 64K context in llama.cpp issue #26010. [grigio.org; github.com/ggml-org/llama.cpp/issues/26010]
- Ollama is at 0.40.x with cloud models (`gemma4:cloud`) and account sign-in in the app and CLI; the February \<name\> deployment ran Ollama 0.9.x inside Intel's IPEX-LLM image. [ollama docs/cloud.mdx mirror, v0.40.6]
- Models: Gemma 4 (April 2, 2026; E2B, E4B, 26B MoE with 3.8B active, 31B dense; Apache-2.0; 256K context; llama.cpp at launch) and Qwen3.6-35B-A3B (April 16, 2026; Apache-2.0; 256K; GGUF about 21 GB at Q4). [the-decoder.com; dsebastien.net; Hugging Face model card]
- Docling has formula enrichment (`do_formula_enrichment`, CodeFormula model, LaTeX output, off by default); Open WebUI forwards `DOCLING_PARAMS` JSON to docling-serve as entered. Whether this retires the client-side preprocessing pipeline is an S6 test. [docling enrichments page; docs.openwebui.com docling page]
- Tauri 2 documents the Linux blank-window/VM rendering issues and their environment-variable workarounds. [v2.tauri.app/develop/debug/linux-graphics]

Second pass (landscape reader, same day):
- Intel archived `intel/ipex-llm` on 2026-01-28 (no further development or support; the README flags known security issues and mmap leakage in multi-tenant use); last release 2.2.0 (April 2025); the `intelanalytics/ipex-llm-inference-cpp-xpu:latest` image was last pushed about a year ago; llama.cpp maintainers describe the IPEX build as end of life. The engine the reference build runs today is unmaintained. [github.com/intel/ipex-llm; hub.docker.com; llama.cpp issue #19276; Phoronix 2026-06-13]
- llama.cpp moved to semantic versioning on 2026-08-17 (v0.1.0); v0.6.0 is current (2026-10-05) and its notes include a Vulkan "fix Intel performance" item and router-mode improvements. [github.com/ggml-org/llama.cpp/releases]
- Vulkan correctness on Intel iGPUs was not always clean: an Arrow Lake iGPU produced garbage output under Ollama 0.15.5's Vulkan path in February 2026 (issue #19327). The S2 benchmark therefore includes a correctness check (fixed-seed known-answer prompts and a perplexity run) per backend, not only speed. [github.com/ggml-org/llama.cpp/issues/19327]
- Ollama 0.40.x now runs models through llama.cpp/llama-server itself, enables Vulkan by default, still has no local API authentication (CVE-2025-63389, no fix version), and needs `OLLAMA_NO_CLOUD=1` to stay offline. It remains a possible second path; it is not the primary one. [docs.ollama.com/gpu, /faq, /api/authentication; NVD]
- Open WebUI is at v0.12.3 (2026-10-16) and had a dense 2026 advisory stream: CVE-2026-44551 (9.1, LDAP empty-password bypass, fixed 0.9.0), CVE-2026-45672 (8.8, code execution bypassing `ENABLE_CODE_EXECUTION=false`, fixed 0.8.12), CVE-2026-54010 (8.3, file access via shared chats, fixed 0.9.6), a July 2026 batch of High advisories. Consequence for SymbiontOS: pin to a digest at or above 0.12.3, treat the Console's update check as a security feature, and keep both instances LAN-only or behind Tailscale. The ≤50-user exemption covers a single deployment; it does not cover shipping a branding-stripping Dockerfile, so D5 stands. [github.com/open-webui/open-webui/security/advisories; PyPI]
- Docling 2.140.0 (2026-10-16) and docling-serve 1.37.0 (2026-10-13); formula enrichment received repetition-loop fixes in v2.133/2.134 (October 2026). MinerU 4.0 (2026-09-16) runs its VLM through llama.cpp Vulkan by default under a non-Apache license; Marker 2.0.0 (2026-07-20) has Apache code with restricted weights. The S6 test of in-box formula enrichment is worth running before any client-side pipeline is built. [PyPI; github.com/docling-project; github.com/opendatalab/MinerU; github.com/datalab-to/marker]
- Tauri 2.12.4 (2026-10-14) is current; Tauri 3 is alpha; Linux still renders through WebKitGTK. Qubes issue #9595 documents WebKitGTK apps showing a black window in AppVMs under llvmpipe, fixed by `WEBKIT_DISABLE_COMPOSITING_MODE=1`; the Companion must set this itself on Linux before creating its webview. `russh` 0.64.1 (2026-10-05) had several 2026 security fixes; pin and track it. [crates.io; v2.tauri.app; github.com/QubesOS/qubes-issues/issues/9595; github.com/Eugeny/russh/releases]
- LiteLLM resumed releases with v1.83.0 on a rebuilt CI/CD (PyPI Trusted Publisher, cosign-signed images) and the compromised 1.82.7/1.82.8 are gone from PyPI, but a later 9.9-rated privilege-escalation chain (CVE-2026-47101/47102/40217) and a CISA-KEV command-injection bug (CVE-2026-42271) were fixed only in v1.83.14; no public Mandiant report was found. LiteLLM stays out of v0.1 and v0.2. [docs.litellm.ai security posts; CSA research notes 2026-06-17 and 2026-08-12]
- Tailscale Pricing v4 (2026-04-08): Personal plan free for up to 6 users with unlimited devices, non-commercial only; Tailnet Lock is available on Personal; 2026 bulletins include Tailscale SSH root escalations fixed in 1.98.9. Headscale 0.29.x and NetBird (Community Edition free without user limit since July 2026) are the self-hosted alternatives. [tailscale.com/blog/pricing-v4; tailscale.com/security-bulletins; github releases]
- Ubuntu 24.04.5 (2026-09-10) ships HWE kernel 7.0 and Mesa 26.0; Intel's compute runtime 26.31 (2026-08-21) lists Meteor Lake as production but documents installation only for 26.04, while the kobuk-team PPA remains Intel's documented client path for both releases. [Phoronix; github.com/intel/compute-runtime; dgpu-docs.intel.com]
- Qubes OS 4.3.2 (2026-10-02) is current; 4.2 reached end of life on 2026-06-21. [qubes-os.org/news]
- RTX Pro 6000 Blackwell: 96 GB GDDR7 ECC, 1792 GB/s, 600 W, compute capability 12.0; Linux stack in practice is driver 590 open kernel modules (Ubuntu noble ships `nvidia-dkms-590-open`) with CUDA 13.1; vLLM and SGLang are the documented serving choices on this card; llama.cpp has an open sm_120 build bug for MXFP4 models (issue #19662, since 2026-02-16), which affects gpt-oss on that card until fixed. Street price moved from about $8,565 at launch to $16,000 on NVIDIA's own marketplace (2026-08-12) and $16,300 to $18,600 on the secondary market in October 2026. [nvidia.com; ubuntuupdates.org; github.com/local-inference-lab/rtx6kpro; llm-tracker.info; gpupoet.com]

Third pass (OCR landscape, same day):
- OmniDocBench 2026 is led by sub-1.5B specialist document VLMs: PaddleOCR-VL-1.6 (0.9B, Apache-2.0) 96.33 on v1.6; MinerU2.5-Pro (1.2B) 95.75; GLM-OCR (0.9B) 95.22; against Gemini 3 Pro 90.33 and Qwen3-VL-235B 89.15 (v1.5). Single-model whole-page systems trail: DeepSeek-OCR-2 91.09, dots.ocr 88.41, olmOCR-7B 81.79. PaddleOCR-VL runs its recogniser through llama.cpp (`llama-server --mmproj`, support in PR #18825) and documents a two-stage design with a separate layout model that also sets reading order and merges cross-column blocks. [codesota.com OmniDocBench page updated 2026-05-21; bestaiweb.ai 2026-05-06; huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF; paddleocr.ai pipeline docs]
- Docling's VLM pipeline is end-to-end (whole page to DocTags or Markdown) with presets for Granite-Docling, SmolDocling, Qwen2.5-VL, Gemma 3, Pixtral, Nanonets OCR2 and any OpenAI-compatible endpoint; its classic pipeline stays the deterministic fallback. [docling vision models page]

Not yet verified (checked in S2 and S6, none of them blocks the plan): per-page speed of the 0.9B recogniser on the Meteor Lake iGPU through llama-server; the PaddlePaddle CPU dependency footprint inside the VM container; llama-server router endpoint names for load/unload (Open WebUI calls `POST /models/unload`); whether upstream SYCL flash attention is now correct on Meteor Lake (the known corruption report was against the IPEX build); any measured 2026 numbers for the Core Ultra 5 125H specifically (nearest data points are the 155U, 255H and 258V).

---

#### 3. Architecture (v0.1)

```
Fedora host (Workstation or Qubes AppVM)          SymbiontOS box (Ubuntu Server 24.04.5, LUKS + TPM)
+-----------------------------+     LAN cable     +----------------------------------------------------+
| symbiont-companion (Tauri)  |<----------------->| LAN iface  10.10.10.1  dnsmasq DHCP/DNS -> Unbound |
|  - install wizard over SSH  |                   | WAN iface  DHCP (metric 100), USB WiFi (600)       |
|  - opens Symbiont Console   |                   |                                                    |
|  - holds sealing private key|                   | symbiont-llm (llama-server, Vulkan/CUDA/CPU)       |
+-----------------------------+                   |   :8081 chat  :8082 embeddings  (bound 0.0.0.0;    |
                                                  |   nftables input: lo, virbr1, virbr2 only; never   |
                                                  |   LAN or WAN; api-key required; systemd sandbox;   |
                                                  |   egress rules keyed on the service uid)           |
Browser -> https://10.10.10.1:8443  Console       | symbiont-console (FastAPI + static UI)             |
Browser -> http://10.10.10.1:3000   Vault         |   sudo allowlist -> symbiont-airgap, models, logs  |
Browser -> http://10.10.10.1:3001   Studio        |                                                    |
Browser -> http://10.10.10.1:5000   Deep Research | KVM Vault VM (virbr1 isolated, 192.168.100.0/24)   |
                                                  |   nginx login + Open WebUI + Docling + ingest      |
                                                  | KVM Studio VM (virbr2 NAT, 192.168.200.0/24)       |
                                                  |   nginx login + Open WebUI + SearXNG + Valkey +    |
                                                  |   Docling + ingest + optional Deep Research        |
                                                  | Layers: nftables, AppArmor, Unbound logging,       |
                                                  |   tcpdump, HMAC audit chain, sealing, USBGuard,    |
                                                  |   NVMe tamper, air-gap toggle + 12 tests           |
                                                  +----------------------------------------------------+
```

Engine access from the VMs: Vault VM reaches `192.168.100.1:8081` and Studio VM reaches `192.168.200.1:8081` (through nginx inside the Studio VM, as today for Ollama), both with the per-install engine API key injected into Open WebUI's OpenAI-compatible connection. Ollama's `/api/*` disappears; Open WebUI uses `OPENAI_API_BASE_URLS` and `RAG_EMBEDDING_ENGINE=openai` against the embeddings instance.

Why the engine runs natively and not in Docker: IPEX-LLM forced the Docker-on-host pattern. A single static `llama-server` binary under systemd gets stronger and simpler confinement (`DynamicUser`-style dedicated user, `ProtectSystem=strict`, `DeviceAllow=/dev/dri/renderD128`, `IPAddressAllow` for the two bridge gateways and loopback, `--api-key`), and nftables can match the engine's socket owner (`meta skuid symbiont-llm`) instead of guessing by source port.

Engine process layout: `llama-server` in router mode (`--models-dir`, `--models-preset`, `--models-max`, `--api-key-file`) serves the chat models through `/v1`; Open WebUI connects with provider type `llama.cpp`, which gives it the loaded-model indicator, eject/unload and the model management panel without any custom code. A second small instance serves embeddings (`--embedding`) and a third can serve reranking (`--rerank`) so that RAG embedding and reranking run on the host GPU instead of inside the VMs on CPU. Whether a single router instance can also host the embedding and reranker presets is checked in S2; the three-instance layout is the fallback.

Network mode: v0.1 implements `appliance` only (D17): the box sits between the Fedora host and the router with two NICs and acts as DHCP/DNS/NAT gateway for the host. The config schema already carries `network_mode` so that `server` (a single-NIC host on an existing LAN, with "offline" meaning an egress block beyond the local subnet and tests 6 and 7 replaced accordingly) can be added in v0.2 for the Ryzen box without touching the other phases.

RTX Pro 6000 path (built in, not tested on NVIDIA hardware before v0.1): `detect-gpu` writes `backend: cuda`; the engine phase downloads the CUDA 13 build of llama.cpp (or builds it) and installs the 590-series open kernel module via `ubuntu-drivers`; everything else is identical. Known caveat to carry into HARDWARE.md: llama.cpp's sm_120 build has an open MXFP4 bug (issue #19662), so gpt-oss on that card may need a non-MXFP4 quant until it is fixed. vLLM or SGLang (the documented serving stacks on that card) are a v0.3 option for multi-user API serving, not a v0.1 target.

---

#### 4. Scope, feature by feature

##### 4.1 Installer phases (v0.1)

| Phase | What it does | Verify step |
|-------|--------------|-------------|
| 00 preflight | OS = Ubuntu 24.04.x, sudo, RAM, disk, VT-x/VT-d, GPU and NIC detection, LUKS present on root, TPM present, internet reachable; writes `hardware.json` | all checks pass or are explicitly waived |
| 01 base | packages, HWE stack, snapd purge, sysctl, governor, groups, `symbiont-*` users | `dpkg -l` and sysctl readback |
| 02 network | netplan from detected LAN/WAN, networkd carrier override, dnsmasq (`bind-interfaces`, `.lan`), Unbound with logging, resolv lock, nftables base, WiFi `.link` rename rule if a USB adapter is present | DHCP lease to the Fedora host, DNS resolves, nftables loaded |
| 03 encryption | install `dropbear-initramfs`, give the initramfs the LAN address statically, install the Companion's unlock public key, pin the dropbear host key in the install report; optional TPM2 enrolment (`systemd-cryptenroll`) as convenience mode | reboot, Companion unlock dialog, box comes up without keyboard |
| 04 engine | llama.cpp release binary for the backend, `symbiont-llm` user, systemd units (router chat instance, embeddings instance, optional reranker), `--api-key-file`, systemd sandbox, nftables uid rules | `/v1/models` answers with the key, refuses without |
| 05 models | manifest download with sha256, resumable, per tier; preset INI | each default model loads and answers a known-answer prompt |
| 06 kvm | libvirt networks with static reservations, default network removed, base image via `virt-customize` (Docker, python3, pandoc), hardened domain XML (Q35, virtio only, no USB controller, no memballoon, locked memory, nosharepages), both VMs up, host SSH key injected | `virsh list`, SSH by key to both VMs |
| 07 vm-stacks | Vault: nginx (login + trusted header) + Open WebUI + Docling + PaddleOCR layout service + symbiont-ingest; Studio: the same plus SearXNG + Valkey + Local Deep Research (default on); images shipped to Vault offline; first admin created through the trusted header; RAG settings, bypass toggles, RAG templates (normal and strict), model profiles per tier, avatar | both UIs log in with the wizard username |
| 08 portforward | host DNAT/MASQUERADE service after libvirtd (or libvirt nftables backend if on a libvirt that has it) | ports 3000/3001/5000 reachable from the Fedora host |
| 09 security | nftables engine restriction, tcpdump services, HMAC logger, sealing (client public key), USBGuard (policy from currently connected devices, then block), auditd rules, NVMe tamper baseline, KSM off, Docker `no-new-privileges` and `cap_drop`, digest pins | each layer's self-test |
| 10 airgap | `symbiont-airgap` with tests 1 to 12, HMAC logging of transitions | offline 12/12, online restores internet |
| 11 console | Console service, self-signed cert, sudo allowlist, admin credentials | login works, `/status` answers |
| 12 verify | full verification suite, JSON report, install report for the Companion | report delivered |

##### 4.2 Console functions (v0.1), the exact list

1. Login: username and password (argon2 hash), session cookie, rate limited; change password in Settings.
2. Dashboard: hostname, uptime, CPU load, RAM, disk, GPU/engine state and loaded model, VM states, container health, Vault/Studio reachability, a large ONLINE / AIR-GAPPED badge.
3. Air-gap: Go offline, Go online, Verify now; the 12-test report with per-test pass/fail and timestamp; history of transitions read from the audit chain.
4. Models: installed list (name, tier, size, quant, loaded or not), pull from the manifest or from a Hugging Face GGUF URL with progress, delete with confirmation, set the default model per tier, "test prompt" button.
5. Library: upload PDF, TeX (single file or zip with figures), EPUB, DOCX, Markdown; choose Vault or Studio; queue with per-document status and log (pages, formulas recognised, OCR used, duration); options per job (OCR auto/force/off, formula enrichment on/off, chapter splitting on/off); download the result as a zip (Markdown plus images); add to or remove from a knowledge collection; re-run with different options; a Markdown preview with rendered LaTeX.
6. Knowledge: per instance, list collections and their documents, create a collection (everything else stays in Open WebUI's own UI).
7. Security: HMAC chain verify and last entries; USB events and "allow this device" with confirmation; NVMe tamper status and re-baseline with confirmation; sealed snapshots list and download; packet-capture status (interfaces, disk use, retention); last DNS-tunnelling report.
8. System: reboot and shutdown with confirmation; update check (pinned digests and the llama.cpp release against latest, shown as a table; applying updates is roadmap); support bundle download (logs, redacted config, reports).
9. Settings: change password, regenerate engine API key (restarts the stacks), rename server, change avatar, timezone, view the install report, export config without secrets.

##### 4.3 Companion functions (v0.1), the exact list

1. Server list; Add server (address, SSH user, password or key); remembered connections.
2. Connection test: Ubuntu version, sudo, disk, RAM, GPU, NICs, LUKS and TPM presence; offers to configure passwordless sudo for the install.
3. Wizard: server name; username and password; profile picture; cable roles (the app blinks each port's LED with `ethtool -p` and asks "which port is blinking?"); model tiers with size and download-time estimates; sealing key yes/no; optional Local Deep Research yes/no.
4. Install run: upload release tarball and config, phase progress, live log, pause, resume after disconnect, retry a phase, final report.
5. After install: Open Console, Open Vault, Open Studio (system browser by default, embedded webview optional); Repair (re-run selected phases); Reinstall.
5b. Unlock at boot: when the box answers on port 22 with the pinned initramfs host key, the Companion shows an unlock dialog and sends the passphrase to `cryptroot-unlock` over SSH; the passphrase is never stored unless the user opts in to the local keyring.
6. Keys: generate the sealing keypair locally, show and upload the public key, decrypt downloaded sealed snapshots.
7. Host mode: Fedora Workstation (default) or Fedora in a Qubes AppVM (auto-detected; sets the WebKitGTK environment, shows the `qvm-firewall` snippet to restrict the AppVM to the box's address, links the Qubes notes).
8. Packaging: RPM and AppImage via GitHub Actions; about page with version and docs links.

##### 4.4 Documentation (v0.1)

README (what, who, architecture diagram, screenshots, quick start), docs/install.md (Ubuntu screens, LUKS, cabling), docs/host-fedora.md and docs/host-qubes.md, docs/architecture.md, docs/security-model.md (guarantees and non-guarantees), docs/library.md (what the pipeline does with each input type and its limits), docs/operations.md, docs/troubleshooting.md (from the 38 gotchas, user-facing), docs/hardware.md (tested: K9; untested but coded: NVIDIA, AMD, CPU), docs/roadmap.md, SECURITY.md, CONTRIBUTING.md, THIRD_PARTY.md, CHANGELOG.md.

##### 4.5 Roadmap, specific

v0.2 (December 2026 to January 2027): Console update-apply (image digest bumps, llama.cpp update, OS patches, with rollback); BorgBackup scheduling with an external-drive wizard; multi-user (admin creates users, roles, per-collection access); MinerU 4.0 as an optional Library engine (its VLM runs on llama.cpp Vulkan, which the K9's iGPU can serve); arXiv source fetcher for Studio (enter an arXiv ID, get the `.tex` converted losslessly); styled single sign-on page for Vault and Studio replacing the browser login dialog; Windows and macOS Companion builds; Tailscale phase with ACL template (Tier 2); API keys on Studio with nginx endpoint blocking and rate limits (Tier 1); WireGuard LAN link; `server` network mode and CUDA backend validated on the Ryzen/RTX Pro 6000 box; vTPM in the VMs; AIDE; uninstall; support-bundle redaction review.

v0.3 and later: vLLM or SGLang backend for multi-user serving on NVIDIA; Prometheus/node_exporter/Grafana with Console embedding; Suricata IDS; LiteLLM only after a clean-release audit; signed update channel; compliance export (audit chain and verification reports as a dated PDF); pre-installed SSD distribution (needs the individualisation pipeline); hardware compatibility programme.

##### 4.6 Explicitly not

PowerInfer, custom neuron splitting, SELinux, rootless Docker, gVisor/Kata, Wazuh, Docker-only distribution, Ubuntu rebranding, any ISO or image generation, any cloud dependency of any kind.

---

#### 4b. Library ingest pipeline (v0.1)

Purpose: turn Max's e-textbooks, two-column journal articles and LaTeX sources into a machine-readable Markdown library on the box, with equations preserved as LaTeX, and feed it into the RAG knowledge base. It runs inside the VM that owns the documents (Vault documents never leave the Vault), as a small Python daemon `symbiont-ingest` that replaces today's knowledge-watcher.

Routes by input type (Docling 2.140 reads PDF, DOCX, PPTX, HTML, Markdown, AsciiDoc, LaTeX, EPUB and images natively):
- PDF (journal articles, scanned or born-digital textbooks), primary engine (D19): the PaddleOCR-VL-1.6 pipeline. Its layout model (PP-DocLayout family, CPU, inside the VM) finds text, formula, table and figure regions and the reading order (its `merge_layout_blocks` handles two-column and staggered layouts); each crop is recognised by the 0.9B PaddleOCR-VL recogniser served by our `llama-server` on the host iGPU (`--mmproj`, `--temp 0`, the `llama-cpp-server` backend of `paddleocr[doc-parser]`); results merge in reading order into Markdown with LaTeX formulas and tables; `restructure_pages()` joins tables across pages. OmniDocBench v1.6: 96.33 (PaddleOCR-VL-1.6), Apache-2.0.
- PDF, fallback engine: docling-serve with `pipeline: standard`, layout model, `do_table_structure: true` (accurate mode), `do_formula_enrichment: true` (CodeFormula, LaTeX), OCR `auto`/`force`/`off`, figures exported to PNG, headers and footers dropped. Deterministic and CPU-only; used when the VLM path fails the S6 gate on a document class, or on request per job.
- Not used for PDFs: single-model whole-page transcription (DeepSeek-OCR-2 at 91.09, dots.ocr at 88.41, olmOCR-7B at 81.79 on the same benchmark); it trails the two-stage specialists and is where hallucinated text comes from.
- LaTeX source (`.tex`, or a zip with `.tex`, figures and `.bib`): pandoc first (`-f latex -t gfm+tex_math_dollars --wrap=none`, `latex_macros` so `\newcommand` definitions are applied, `--citeproc` when a `.bib` is present, figures converted to PNG); Docling's LaTeX reader as the fallback when pandoc fails on a package it does not know.
- EPUB (most e-textbooks): pandoc `-f epub -t gfm+tex_math_dollars --extract-media` (MathML becomes LaTeX); Docling as fallback.
- DOCX, HTML, Markdown: Docling.

Post-processing (the cleaning rules from the RAG research): normalise delimiters to `$...$` and `$$...$$`, keep heading hierarchy, split books into chapter files at the chosen heading level (configurable; default H1), write YAML front matter (title, authors, source filename and sha256, page count, engine and options, date), and keep a `library.json` manifest per collection.

Outputs: `/srv/library/<collection>/<document>/<document>.md`, `images/`, chapter files when split, a zip for download; the `.md` files (not the PDFs) are uploaded to the chosen Open WebUI knowledge collection through its API, so RAG indexes clean LaTeX.

Quality gates (S6), run for both PDF engines on the same pages: one Physical Review two-column paper, one scanned textbook chapter, one born-digital textbook chapter, one arXiv `.tex` with custom macros (pandoc path), one EPUB (pandoc path). Pass criteria: reading order correct across columns; every display equation present as LaTeX and 20 sampled equations checked by eye; inline math rate reported honestly in `docs/library.md`; tables intact; figures referenced; no invented text on the scanned chapter (spot-check 10 paragraphs against the page image). The engine that passes on more document classes becomes the default per class; both stay selectable per job. If both fail on display equations for a class, that class ships with a documented limitation and MinerU 4.0 (MinerU2.5-Pro recogniser, 95.75, non-Apache license) is the first v0.2 item.

Throughput on the K9 (estimate, to be measured in S6): the VLM path spends its time in the recogniser on the iGPU, one short generation per region, so a dense page is tens of regions; Docling's classic path is CPU-bound at roughly 3 seconds per page before enrichment. Either way a 600-page textbook is an overnight batch job with progress in the Console; the recogniser (about 1 GB with its projector) stays loaded in the router next to the chat model. Jobs are queued and resumable.

---

#### 5. Repository layout

```
symbiont-os/
  README.md  LICENSE (Apache-2.0)  SECURITY.md  CONTRIBUTING.md  CHANGELOG.md  THIRD_PARTY.md
  CLAUDE.md                      # working rules for coding sessions (Appendix B)
  bootstrap.sh                   # entry point run on the box: verifies python3, unpacks, runs installer
  installer/
    symbiont_install/            # python package: cli.py, state.py, progress.py, hw.py, templates.py
      phases/                    # 00_preflight ... 11_verify, optional/ tailscale, api_access, wireguard
      templates/                 # netplan, dnsmasq, unbound, nftables, systemd units, compose, cloud-init, domain xml, nginx, searxng
      models.json                # model manifest: name, file, url, sha256, size, min_ram, min_vram, use
    tests/                       # unit tests for hw detection parsing, template rendering, idempotency
  verify/                        # the 12 air-gap tests + full-system verification, JSON output
  console/
    api/                         # FastAPI app, auth, routes, sudo allowlist runner
    ui/                          # React or Svelte static build
    systemd/ sudoers.d/
  companion/                     # Tauri 2 app (src-tauri Rust: ssh.rs, install.rs, keys.rs; src: React/TS)
  docs/
  scripts/                       # dev helpers: release.sh, gen-diagram, secret scan
  .github/workflows/             # lint.yml, test.yml, build-companion.yml, release.yml
```

---

#### 6. Installer design

Invocation on the box: `sudo python3 -m symbiont_install --config /opt/symbiont/config.json [--phase NAME|all] [--resume] [--dry-run]`. The companion app uploads a release tarball and the config over SFTP and runs this via SSH with passwordless sudo configured during the connection test (`/etc/sudoers.d/symbiont-install`, narrowed after install to the console allowlist).

Config schema (`config.json`, secrets never on the command line): `server_name`, `admin_username`, `admin_password`, `avatar_png_b64`, `timezone`, `lan_iface`/`wan_iface` (`auto` or names), `lan_subnet` (default `10.10.10.0/24`), `wifi` (optional SSID/psk, written to netplan with mode 600), `backend` (`auto|vulkan|sycl|cuda|cpu`), `models` (list of manifest ids), `vm_ram_gb` (default 16 each), `features` (`sealing_pubkey`, `deep_research` default true, `luks_unlock: ssh|tpm` default ssh), `library` (`pdf_engine: paddleocr-vl|docling`, `split_level: h1`, `ocr_default: auto`), `instance_names` (defaults Vault/Studio).

Rules every phase follows: (1) `check()` returns done/not-done before `run()`; (2) every file written goes through the template renderer with an inline provenance header; (3) progress is emitted as JSON lines `{"phase":"network","step":"dnsmasq","status":"running","pct":42,"msg":"..."}`; (4) a phase failure leaves a `state.json` entry with the failing step and the last 50 log lines; (5) no `set -e` bash: subprocesses are called from Python with explicit return-code handling; (6) all paths and names come from config or detection, never literals.

Hardware detection (`hw.py`): CPU flags (vmx/svm), RAM, disks, NICs (`/sys/class/net`, excluding virtual), GPUs by PCI vendor (8086/10de/1002), `/dev/dri/renderD*`, Vulkan device query (`vulkaninfo --summary` when present), NVIDIA driver state. Output `hardware.json`, used by the wizard and the model recommender.

Secrets: generated with `secrets.token_urlsafe` / Fernet; VM logins are SSH-key only (host key injected via cloud-init), passwords random and stored only in `/etc/symbiont/secrets/` (root, 600) for console use; the engine API key is injected into both Open WebUI stacks and the console; the console admin password is the wizard's admin password (one credential for the user), stored as argon2 hash.

VM base image: once per install, the Ubuntu Noble cloud image is customised with `virt-customize` (Docker, docker-compose-v2, python3-venv, watchdog deps) while attached to the NAT network, then cloned for both VMs. The Vault VM never gets a NAT attachment; its Docker images arrive via `docker save` on the host and `scp` over the isolated bridge (as today).

---

#### 7. Console and companion design

Console: FastAPI under `symbiont-console` user, bound to the LAN address only, HTTPS with a self-signed certificate generated at install (fingerprint shown in the companion app and in the install report), session cookies, argon2 password, rate-limited login. Privileged actions run through `sudo -n /usr/local/lib/symbiont/<verb>` where the verbs are fixed scripts listed in `/etc/sudoers.d/symbiont-console` (airgap offline/online/verify, model pull/delete, logs read, power). The UI is a static single-page app served by the same process. The console must remain reachable while air-gapped (it lives on the LAN side), which is the reason it, and not the companion app alone, owns the toggle.

Companion app: Rust side uses `russh` (SSH) and SFTP for upload; the install orchestrator streams stdout, parses JSON lines, persists the last phase for resume, and handles disconnects by reconnecting and re-running `--resume`. The management screen embeds the console in a webview and passes a one-time login token obtained over SSH (`symbiont-console issue-token`), so the user never types the password twice. Keys: the app generates the sealing keypair (GPG cv25519 via the `gpg` binary when available, otherwise `age`, decision in S10), uploads only the public key, and decrypts downloaded sealed snapshots locally.

Login without email (D15): both VM nginx instances front Open WebUI with a username and password login (nginx `auth_basic` against an htpasswd file written at install from the wizard credentials in v0.1; a styled single sign-on page via `auth_request` in v0.2). After authentication nginx sets Open WebUI's trusted header (`WEBUI_AUTH_TRUSTED_EMAIL_HEADER`) to an internal address `username@vault.local` or `username@studio.local` that the user never sees; Open WebUI auto-creates the account on first visit (first account becomes admin) and shows no login form of its own. Open WebUI's port is never published outside the Docker network, so the header cannot be forged from outside nginx; `symbiont-ingest` and the knowledge uploader talk to Open WebUI on the internal Docker network with the same trusted header. `ENABLE_SIGNUP=false` after the first account. The Console uses the same username and password; one credential pair for the whole product.

Linux rendering: the Companion sets `WEBKIT_DISABLE_COMPOSITING_MODE=1` itself at startup when it detects a software renderer (llvmpipe) or a VM, which is the documented fix for black WebKitGTK windows in Qubes AppVMs (qubes-issues #9595); `WEBKIT_DISABLE_DMABUF_RENDERER=1` is the second lever on NVIDIA hosts. Because the console is a normal web app, the Companion's default after installation is to open the console in the system browser (`xdg-open`, with the one-time token in the URL); the embedded webview is an option, not the only path, so a webview failure can never lock the user out of management. Qubes note for Max's own setup: run the AppImage in a non-disposable AppVM (`symbiont-dev`).

---

#### 8. Security model changes (to be written up in docs/security-model.md)

Guarantees kept: KVM isolation of Vault and Studio; Vault has no route to the internet by construction; air-gap toggle removes NAT at the libvirt level and verifies with 12 tests; audit chain tamper-evident; sealed logs unreadable on the box.

Guarantees added: engine API authenticated; engine process sandboxed by systemd and owner-matched nftables rules; all secrets per install; LUKS at rest (chosen in the Ubuntu installer; documented as required, verified by preflight which warns if the root filesystem is not on a LUKS device); console actions limited to an allowlist; no plaintext credentials anywhere in the repo or docs.

Non-guarantees stated plainly: anyone who can log into Studio can extract knowledge-base content through normal queries (RAG-Thief class), so the Vault, not Studio, holds NDA material; the sealing root of trust is the user's Fedora machine; NVMe tamper detection is evidence, not prevention; TPM auto-unlock protects the drive when removed, not the powered box; the LAN cable carries unencrypted traffic between two machines on the user's desk (WireGuard is roadmap); client-side isolation (Qubes or otherwise) is the user's responsibility.

---

#### 9. Hardware and backend matrix

| GPU | Backend (v0.1) | Install path | Status |
|-----|----------------|--------------|--------|
| Intel Arc iGPU (Meteor Lake, Lunar Lake, Arrow Lake) | Vulkan (Mesa) | `mesa-vulkan-drivers`, llama.cpp Vulkan build | tested on K9 (S2 benchmark) |
| Intel Arc dGPU (A/B series) | Vulkan | same | untested, documented |
| NVIDIA (incl. RTX Pro 6000 Blackwell) | CUDA | `ubuntu-drivers` open kernel module, llama.cpp CUDA build | untested in v0.1, code path present |
| AMD | Vulkan (ROCm later) | Mesa | untested, documented |
| none | CPU | llama.cpp CPU build | tested in the generic-VM dry run |

The engine phase prefers official llama.cpp release binaries matching the backend and verifies their checksums; a `--build-from-source` fallback compiles with the needed toolchain (documented duration).

---

#### 10. Model lineup (October 2026)

Principle for the iGPU box: token generation is bound by about 90 GB/s of shared DDR5, so quality per active parameter is what counts. Mixture-of-experts models with 3 to 6 billion active parameters are the sweet spot; dense 30B-class models stay usable at about 3 tokens per second; dense 70B models are a reasoning-only tier at under 2 tokens per second and are no longer in the default lineup.

Default manifest for a 96 GB box (permissive licenses only, Apache-2.0 or MIT, verified per entry when the manifest is frozen; sizes are Q4 GGUF, approximate):

| Tier | Model | Params (total/active) | Size | Expected on K9 | Role |
|------|-------|-----------------------|------|----------------|------|
| Fast | Qwen3.6-35B-A3B (Apr 16, 2026) | 35B / 3B | 21 to 22 GB | about 20 tok/s (estimate from bandwidth scaling; the Panther Lake reference with faster LPDDR5X is 32.8 on Vulkan) | daily driver, agents, deep research |
| Fast, vision | Gemma 4 26B MoE (Apr 2, 2026) | 26B / 3.8B | about 16 GB | about 15 to 20 tok/s (estimate) | multimodal documents, second opinion |
| Deep | Qwen3.8-27B dense (Aug 2026, hybrid Gated DeltaNet, vision, Apache-2.0) or Gemma 4 31B dense (Apr 2, 2026) | 27B or 31B dense | 16 to 18 GB | about 3 tok/s (estimate, same class as Qwen3 32B today) | highest quality per prompt, 256K context; S2 checks llama.cpp support for the Qwen3.8 hybrid architecture |
| Deep MoE | gpt-oss-120b (117B / 5.1B, MXFP4 about 61 GB, Apache-2.0) or Qwen3.5-122B-A10B (122B / 10B, Feb 2026, Apache-2.0, about 65 GB at Q4) | | 60 to 65 GB | 6 to 15 tok/s (estimate) | benchmarked in S2; only one ships as default; needs VM RAM reduced to 12 GB each |
| Embedding | Qwen3-Embedding-0.6B (Apache-2.0; EmbeddingGemma 2 740M of 2026-10-06 and bge-m3 as alternatives) | 0.6B | 0.6 GB | served by llama-server `--embedding` | RAG |
| Reranker | Qwen3-Reranker-0.6B (or bge-reranker-v2-m3 fallback) | 0.6B | 0.6 GB | served by llama-server `--rerank` or in-VM | RAG over-retrieve then rerank |

Do not fit a 96 GB box at Q4 and are therefore not candidates: GLM-5.3-Flash (320B/18B, about 160 GB), DeepSeek V4-Flash (284B/13B, about 142 GB), Qwen3.8-Flash-Next (180B checkpoint, non-Apache community license). Rules: the manifest pins exact Hugging Face files with sha256; the recommender picks tiers by detected RAM/VRAM (a 32 GB box gets Fast only; the RTX Pro 6000 box gets dense 70B-class additions); every default model must load and answer in the S2 benchmark before it is listed; speculative decoding and KV-cache quantization (`-ctk q8_0 -ctv q8_0`) are preset per model in `models-preset.ini` and measured, not assumed. DeepSeek-R1 70B and Qwen3 32B remain available as optional entries for continuity with the reference build.

What to verify in S2 before the manifest is frozen: the current quality ranking of open-weights models at these sizes (Artificial Analysis or equivalent, dated), Qwen3.6 and Gemma 4 GGUF support in the llama.cpp release used (the `--jinja` requirement and the MTP draft variants), and whether Docling's formula enrichment (`DOCLING_PARAMS` with `do_formula_enrichment`) yields usable LaTeX from a Physical Review PDF, which would retire most of the client-side preprocessing pipeline.

---

#### 11. Schedule (4 weeks)

Working assumptions: Max makes the time; each coding session is 2 to 4 hours in Claude Code (Opus 5.5) from the `a10_<name>` qube with SSH to the box; this thread handles decisions, reviews and unblocking. Gates are hard.

Week 1 (Oct 18 to 26): foundations, engine decision, drive swap
- S0 Repo (private), CLAUDE.md, CI lint, THIRD_PARTY, license, issue templates. (Oct 18/19)
- S1 Old box on: read-only capture of configs, compose files, model list, knowledge-base document inventory, and the knowledge-base source documents themselves, archived to the Fedora side. Then the drive swap: old NVMe out and bagged, 970 EVO Plus in, Ubuntu Server 24.04.5 installed by Max from `docs/install.md` draft (LUKS, OpenSSH). (Oct 19/20)
- S2 Engine benchmark on the fresh box using the published llama.cpp Vulkan and Intel Docker images: Vulkan vs SYCL on Qwen3.6-35B-A3B, one dense 27B to 32B, one large MoE; pp512/tg128, tg at depth 4096, flash attention on and off, first-load and swap time, correctness check per backend (fixed-seed known answers and a perplexity run). Freeze backend and manifest. (Oct 20 to 22)
- S3 Installer core: cli, state, progress, hw detection, template renderer, phases 00 to 03 with unit tests; remote unlock tested with a reboot and the Companion-less `ssh -p 22 ... cryptroot-unlock` path. (Oct 22 to 24)
- S4 Phases 04 and 05 (engine, models); engine health and authentication tests. (Oct 24 to 26)
- Gate 1: phases 00 to 05 run clean from `bootstrap.sh` on the fresh box; a model answers through the authenticated engine; the box reboots and is unlocked over SSH without a keyboard.

Week 2 (Oct 27 to Nov 2): VMs, stacks, library, security
- S5 Phase 06 KVM (base image, networks with reservations, hardened XML, SSH by key).
- S6 Phase 07 VM stacks with the nginx login and trusted header, RAG settings, strict-mode template, model profiles, the PaddleOCR-VL recogniser preset in the engine router, `symbiont-ingest` with both PDF engines, and the Library quality gates on the five test documents; phase 08 port forwarding.
- S7 Phase 09 security layers (ported and parameterised).
- S8 Phase 10 air-gap toggle and `verify/`, phase 12 report; Console API skeleton (`/status`, `/airgap`, `/library`).
- Gate 2: one full install from a wiped drive in one run; toggle 12/12; Vault and Studio log in with username; a two-column PDF comes out as Markdown with LaTeX.

Week 3 (Nov 3 to 9): console, companion, docs
- S9 Console complete (dashboard, air-gap, models, library, knowledge, security, system, settings).
- S10 Companion: scaffold, SSH connect and test, wizard with LED port identification, upload/run/progress/resume, console handoff, keys, Qubes mode.
- S11 Companion RPM and AppImage via Actions; run in Max's Fedora AppVM; wizard usability pass by Max.
- S12 Docs first full draft; troubleshooting from the gotchas; security-model; library.md with measured results; screenshots; icon derivative of the Janus engraving for favicon, avatar and app icon.
- Gate 3: second clean install driven entirely from the Companion on a wiped drive; [a first-time user] follows docs/install.md and the wizard without help, every stumble becomes an issue.

Week 4 (Nov 10 to 15): hardening and release
- S13 Fix list from Gate 3; idempotency (`--phase all` twice); failure injection (SSH drop mid-install, resume); ingest of one full textbook end to end.
- S14 Generic-hardware dry run with the CPU backend in a VM where nested KVM is available, otherwise skipped and documented.
- S15 Release: CHANGELOG, history-wide secret scan, repo flipped public, tag v0.1.0, signed checksums, release notes, README polish, demo GIF.
- S16 Buffer (two sessions of slack).
- Gate 4: v0.1.0 public on 2026-11-15 or earlier.

---

#### 12. Risks and mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Vulkan on Meteor Lake slower than SYCL for dense 32B | speed regression vs today | S2 measures; SYCL stays as a selectable backend with the Intel PPA path; the manifest favours MoE models on iGPUs anyway |
| Open WebUI OpenAI-compatible path breaks a feature the Ollama path had (model listing, embeddings, title generation) | RAG or UI regressions | S6 test matrix per feature; llama-server router/multi-model mode evaluated in S2; fallback: dedicated embeddings instance (already in design) |
| Tauri build/toolchain time sink | companion late | thin app by design; console carries the features; Linux build first, others via Actions |
| Reinstall cycles eat Max's time | schedule slip | each phase idempotent and individually re-runnable; keep the old NVMe as a working box; three full reinstalls planned, not more |
| Secrets or personal data leak into the repo | reputational | repo built from scratch, gitleaks in CI, review before first push; old docs stay in the Project, not in git |
| 26.04 unknowns if chosen | debugging in week 1 | default 24.04; 26.04 only if S2 proves the stack; LTS either way |
| Open WebUI advisory stream (several High and Critical fixes in 2026) | a LAN-exposed instance runs a vulnerable build | digest-pinned at or above 0.12.3; Console update check reports the pinned digest against the latest release; Vault and Studio are reachable only on the LAN cable and only through the nginx login |
| Model licensing/availability changes | manifest rot | manifest pinned to specific HF files with sha256; a `models.json` update is a one-line PR |
| Time runs short in week 4 | scope | cut order: Markdown preview in the Library tab -> Knowledge tab -> support bundle -> Deep Research container -> Qubes mode polish; never cut: installer, toggle, Library ingest with its quality gates, Console login/dashboard/air-gap/models/library, Companion install path, docs |

---

#### 13. Project hygiene and documentation plan

[Two lists of files of the planning Project, those to delete or archive and those to keep, stood here. They are removed in this version.]

Repository workflow (D14): switch the existing `symbiont-os` repository to private and develop there on feature branches merged by squash so the history reads as a sequence of finished features; the placeholder README is replaced in Session 0's first commit. Pin the repository on Max's profile at release.

Development environment (Qubes OS 4.3): a persistent AppVM `a10_SymbiontOS`, cloned from the disposable template behind `a10_<name>` (`qvm-prefs a10_<name> template` names it; `qvm-clone <that> a10_SymbiontOS`; `qvm-prefs a10_SymbiontOS template_for_dispvms False`; `qvm-volume resize a10_SymbiontOS:private 40GiB`). The USB-C Ethernet adapter to the box is assigned to this qube in Global Config so it attaches at every start; internet comes through sys-firewall for Claude Code. In the Fedora TemplateVM, once: the Tauri build dependencies (`webkit2gtk4.1-devel`, `gtk3-devel`, `libappindicator-gtk3-devel`, `librsvg2-devel`, `openssl-devel`, `rpm-build`) and Node; Rust via rustup in the AppVM's home. Layout inside the qube: `~/symbiont-os` (the clone), `~/symbiont-plan/<file>` (this plan, outside git), `~/.ssh` with the box key. Nothing project-related lives in a disposable or in a template's home. This qube doubles as the product's Fedora host, so the Companion is tested where it will run; Gate 3's first-time user gets a fresh Fedora AppVM from the same template. Design documents (this plan, the \<name\> guides, the class materials) never enter git; they stay in the claude.ai Project and in Max's archive. On release day: `gitleaks detect` over the whole history, README replaced, visibility flipped to public, tag v0.1.0. GitHub Actions minutes on a private repo are limited on the free plan; Linux-only builds keep this comfortably inside the limit. Co-author trailers added by Claude Code are Max's call; the convention is honest and increasingly common, and it can be switched off in Claude Code's settings if he prefers single authorship in the public history.

Better: open a new Project "SymbiontOS" containing only this plan, the business-case digest, the as-built architecture, the Addenda v1.3 gotchas, the Integration and Implementation guides as reference, and a link to the repo. Coding sessions read `CLAUDE.md` and `docs/` in the repo, not the Project.

---

#### 14. Open decisions for Max

Resolved on 2026-10-18: hours (whatever it takes), first-time user ([a private person]), logo (the Janus engraving), host OS (Fedora, Qubes as a mode), Companion platform (Linux only), remote access (roadmap), ISO generation (never), drive (970 EVO Plus swapped in).

Resolved in the same session: remote SSH unlock as default (D16), Deep Research default on (D20), H1 splitting with the whole-book file (D20), organization plus private repository (D14).

Nothing is open. Max's next actions: switch `symbiont-os` to private; create the `a10_SymbiontOS` AppVM (Section 13) and clone the repository into `~/symbiont-os`; put this plan at `~/symbiont-plan/<file>`; keep the box off until S1.

---

[Appendix A, the kickoff prompt of Session 0 for Claude Code, and Appendix B, the draft of the repository's CLAUDE.md, stood here. They are removed in this version. The current CLAUDE.md is in the repository.]

#### Appendix C: Terminology locks (confirmed 2026-10-18)

SymbiontOS (product), `symbiont-os` (repo), Symbiont Console (server web app), Symbiont Companion (desktop app), Vault (air-gapped instance and VM), Studio (online instance and VM), Library (the ingest pipeline and its Markdown output), `symbiont-llm` (engine service and user), `symbiont-airgap` (toggle), `symbiont-install` (installer), `symbiont-ingest` (library daemon), the twelve air-gap tests keep their numbering 1 to 12 from `llm-toggle` v5.5. Slogan candidate from Max: "We bring the symbiont into your OS."

---

## What was redacted and reduced in this file

Part 1, the improvement report:

- the earlier name of the reference build, as "the reference build": 3
- the earlier name, as `<name>`: 2
- em-dashes replaced by a comma: 17
- em-dashes replaced by a colon: 12
- reductions: none

Part 2, the improvement plan:

- the earlier name, in the title block, as "[The reference build]": 1
- the earlier name, as "the reference build": 3
- the earlier name, as `<name>`: 18
- em-dashes replaced by a colon: 2
- headings restored from the styles of the word-processor file: 60
- reductions: the stub of a table of contents that the word-processor file carried: 1
- not carried: the running header of the pages, which repeats the title, and the page numbers

Part 3, the Master Plan:

- the earlier name, as "the reference build": 3
- the earlier name, as `<name>`: 3
- the earlier name, inside the name of a qube, as `<name>`: 3
- user names, as `<user>`: 1
- the file name of the Master Plan's original, as `<file>`: 2
- a reference to a private person, as "[a first-time user]": 1
- the same reference at its second place, as "[a private person]": 1
- reductions: two lists of files of the planning Project in section 13: 1
- reductions: the appendices A and B: 1
- the diagram of section 3, its borders aligned by spaces, border signs and the length of one arrow, no label changed: 22 lines

In all three parts:

- credentials, mail addresses, host names of a machine, hardware addresses, WAN addresses, key fingerprints: none
