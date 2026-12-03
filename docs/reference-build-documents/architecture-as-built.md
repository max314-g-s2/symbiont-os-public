# [The reference build] System Architecture: As Built

> **Where this comes from.** The as-built description of the reference build, the hand-built system that SymbiontOS
> re-implements as an installer. The original carries the date February 2026.
>
> **What this file is.** A publication-safe version of that description, made by redaction only. The reference
> build's earlier name is gone: in running text it reads "the reference build", in the title "[The reference build]",
> and inside a name or a path `<name>`. Every em-dash of the original is replaced by a comma or a colon
> (docs/spec.md section 11). No statement was removed and no word of a statement was changed. The counts stand in
> the list at the end.
>
> **What it is not.** The reference build is trusted and not tested. Every number and every claim below is the
> reference build's own statement. What this repository has measured stands in docs/reference.md with its locator;
> what was captured from the reference build on 2026-11-18 stands in docs/reference-build.md, and one of its findings
> differs from this description (the two Ethernet ports).

**A comprehensive description of the \<name\> self-hosted AI research workstation as implemented and operational in February 2026.**

**Hardware:** GMKtec NucBox K9 (Intel Core Ultra 5 125H, 96 GB DDR5-5600, 1 TB SSD)
**Client:** Qubes OS 4.2 PC with single Ethernet connection
**Based on:** Implementation Guide v4.1 (fully implemented) and Integration Guide v6.0 (fully implemented)

---

## What the reference build is

The reference build is a self-hosted, privacy-first AI research workstation composed of two physical machines: a GMKtec NucBox K9 mini PC that serves as an LLM inference server, knowledge base, research agent, and internet gateway, and a Qubes OS 4.2 daily-driver PC that is used for all work and accesses the LLM through a browser. The two machines are connected by a single Ethernet cable that carries both LLM traffic and internet traffic simultaneously. The system is designed so that its operator can work on NDA-protected confidential material with mathematically provable assurance that no data leaves physical control, and then seamlessly switch to internet-connected research mode when confidentiality is not required, with hardware-enforced isolation guaranteeing that data from confidential sessions can never leak into online sessions.

The system provides two separate Open WebUI instances branded as "\<name\>" and "\<name\> Secure," each running inside its own KVM virtual machine with its own database, vector store, and Docker stack. The secure instance is completely air-gapped at the hypervisor level. The insecure instance has full internet access through a SearXNG meta-search engine, a Local Deep Research autonomous agent, and Docling AI-driven document extraction, but Open WebUI itself has no direct internet route even in the insecure VM. Thirteen overlapping security layers provide defense-in-depth from the physical hardware through the kernel to the application level.

---

## The hardware

The GMKtec NucBox K9 has an Intel Core Ultra 5 125H processor (14 cores, 18 threads, turbo to 4.5 GHz) with Intel VT-x and VT-d hardware virtualization support, VT-x enables KVM virtual machines with near-native performance, and VT-d enables IOMMU for future PCI passthrough if needed. It has an Intel Arc Xe-LPG integrated GPU with 112 execution units that shares system RAM, meaning the iGPU can access the full 96 GB of DDR5-5600 dual-channel memory. That 96 GB is the single most important spec in the system: LLM token generation is memory-bandwidth-bound, and DDR5-5600 in dual-channel provides approximately 89.6 GB/s theoretical bandwidth, which sets the hard ceiling on tokens per second. The 1 TB SSD stores the OS, model files, knowledge bases, and VM disk images. There are dual Intel i226-V 2.5 Gigabit Ethernet ports (one faces the Qubes PC, the other faces the internet), USB ports for the Panda Wireless adapter, and Thunderbolt 4 for a future eGPU upgrade. The internal Intel AX201 WiFi card has been physically removed for security.

The Panda Wireless PAU0F is a USB WiFi 6E adapter based on the MediaTek MT7921AU chipset, supported natively by the Linux kernel since version 5.18 via the mt7921u driver. It is plug-and-play on Ubuntu 24.04. A udev rule (`/etc/udev/rules.d/70-wifi-rename.rules`) renames the adapter's long MAC-based interface name to `wlan0` by matching the `mt7921u` driver, because netplan's networkd backend does not support `match:` for WiFi interfaces. The adapter serves as the backup internet connection when Ethernet internet is unavailable.

The Qubes OS 4.2 PC has had its internal WiFi card intentionally removed. It has a single Ethernet port connected to the mini PC. This machine is used for everything, research, coding, writing, browsing, and accesses the reference build through a browser.

---

## The operating system on the mini PC

The mini PC runs Ubuntu Server 24.04 LTS with the Hardware Enablement (HWE) kernel, which provides kernel 6.11+ with excellent Intel Meteor Lake support including iGPU firmware. Ubuntu Server was chosen over a desktop installation because the KDE desktop wastes approximately 1 GB of RAM on a headless machine, and over alternatives like Fedora or Arch because Intel validates its GPU drivers on Ubuntu first, Docker support is seamless, and the 5-year LTS cycle (security patches through April 2029, extendable to 2034 with free Ubuntu Pro) means no disruptive OS upgrades.

Key host-level configurations include: IPv4 forwarding enabled via `/etc/sysctl.d/99-<name>.conf` (so the mini PC routes internet traffic for the Qubes PC), CPU governor set to performance mode via cpufrequtils, Intel GPU firmware and compute packages installed from Intel's kobuk-team PPA (including intel-opencl-icd, libze-intel-gpu1, libze1, and intel-level-zero-gpu for SYCL/oneAPI support), the user added to the render, video, docker, libvirt, and kvm groups, KVM/QEMU/libvirt installed for virtual machine management, Docker installed for the application containers that run inside each VM and for the Ollama IPEX-LLM container on the host, and snapd disabled and purged to prevent any silent Canonical communication.

---

## The network architecture

The mini PC has three network interfaces. `enp170s0` (one of the two 2.5 GbE ports, the Meteor Lake chipset assigns PCI bus addresses differently from earlier Intel platforms, resulting in these higher-numbered names) is the LAN interface with a static IP of `10.10.10.1/24` and no default gateway, it faces the Qubes PC exclusively. A systemd-networkd override file (`/etc/systemd/network/10-enp170s0.network`) sets `ConfigureWithoutCarrier=yes`, which forces the IP address assignment even when no cable is attached, without this, Ubuntu refuses to configure an interface that shows NO-CARRIER. `enp171s0` (the other 2.5 GbE port) is the primary WAN interface, configured via DHCP with a route metric of 100 (lower is preferred). `wlan0` (the Panda USB adapter, renamed via udev) is the secondary WAN interface, also configured via DHCP with a route metric of 600.

Automatic failover between Ethernet and WiFi internet requires zero scripting. The Linux kernel routing table always prefers the route with the lowest metric. When the Ethernet WAN cable is plugged in, its DHCP lease creates a default route at metric 100 and all internet traffic flows through it. When unplugged, that route disappears and traffic automatically falls back to WiFi at metric 600. Plug Ethernet back in and it takes over again. This is all handled natively by systemd-networkd through the netplan configuration at `/etc/netplan/01-<name>.yaml`.

The mini PC runs dnsmasq on the LAN interface, serving as both DHCP server and DNS resolver for the Qubes PC. When the Qubes PC boots, sys-net picks up a DHCP lease and automatically receives an IP address (in the `10.10.10.50–150` range), the mini PC as its default gateway (`10.10.10.1`), and the mini PC as its DNS server. The dnsmasq configuration (`/etc/dnsmasq.conf`) uses `bind-interfaces` (not `bind-dynamic`) to avoid a conflict with Ubuntu's dnsmasq systemd helper script. Local DNS entries map `<name>.lan` and `<name>-secure.lan` to `10.10.10.1`, using the `.lan` TLD instead of `.local` because `.local` is reserved by mDNS/Bonjour (RFC 6762) and many operating systems refuse to forward `.local` queries to standard DNS servers. However, even `.lan` names are not reliably accessible from Qubes disposable qubes due to Qubes' layered DNS architecture, disposable qubes use internal DNS servers (`10.139.1.x` via sys-firewall) that do not forward custom records from dnsmasq. For this reason, IP-based URLs (`http://10.10.10.1:3000` and `http://10.10.10.1:3001`) are the primary access method. The DNS entries are kept as a convenience for non-Qubes clients on the LAN and for resolution from the host itself.

Dnsmasq does not resolve DNS queries itself for external domains. It forwards all non-local queries to Unbound, a recursive DNS resolver running on the same host at `127.0.0.1:5353`. The forwarding configuration lives in `/etc/dnsmasq.d/unbound-upstream.conf`, which sets `server=127.0.0.1#5353`, disables dnsmasq's own cache (`cache-size=0`) to avoid double-caching, and enables `proxy-dnssec` to pass DNSSEC information through to clients. Unbound performs full recursive resolution from the root servers with DNSSEC validation, caches results with optimized TTL settings, and logs every query and reply to `/var/log/unbound/unbound.log` for DNS tunneling detection.

The host's `/etc/resolv.conf` is set to `nameserver 127.0.0.1` and locked with `chattr +i` (the immutable flag) to prevent any process from silently overwriting it. systemd-resolved is disabled entirely so that dnsmasq owns port 53 without conflict.

NAT masquerading in nftables translates the Qubes PC's private `10.10.10.x` address to the mini PC's WAN address for outbound internet traffic. Separate masquerade rules exist for both `enp171s0` (Ethernet WAN) and `wlan0` (WiFi WAN), so NAT works regardless of which WAN is active. Traffic destined for `10.10.10.1` (the \<name\> services) stays on the local subnet and never hits NAT.

The nftables firewall configuration (`/etc/nftables.conf`) defines an `inet filter` table with input, forward, and output chains, plus an `ip nat` table for masquerading. The input chain drops everything by default and explicitly accepts established connections, loopback, LAN traffic, ICMP, WAN SSH, and traffic from VM subnets and Docker networks. The forward chain allows the Qubes PC to reach the internet through WAN interfaces, allows DNAT'd traffic from the LAN into VM bridges for port forwarding, allows the insecure VM's NAT bridge to reach the internet, explicitly drops and logs any forwarding attempt from the secure VM's isolated bridge to the internet, allows Docker container-to-container traffic, and drops everything else. A separate `inet ollama_restrict` table constrains Ollama's outbound connections to local subnets only, if traffic from port 11434 attempts to reach any destination outside `127.0.0.0/8`, `10.10.10.0/24`, `192.168.100.0/24`, and `192.168.200.0/24`, it is logged and dropped.

---

## The virtualization layer: KVM for hardware-enforced isolation

Docker containers sharing a Linux kernel create a container-escape risk: if the internet-connected \<name\> instance were compromised via a malicious web page fetched by SearXNG, an attacker could theoretically break out of the container, compromise the host OS, and access the confidential instance's data. To eliminate this risk, the system uses KVM virtual machines that provide hardware-enforced isolation using Intel VT-x.

The architecture has three layers on the mini PC:

The bare-metal host runs Ubuntu Server 24.04 with Ollama running in a Docker container using IPEX-LLM for Intel iGPU acceleration. The original architecture intended Ollama as a bare-metal systemd service, but Intel's iGPU requires the SYCL/oneAPI compute stack provided by the IPEX-LLM Docker image (`intelanalytics/ipex-llm-inference-cpp-xpu:latest`). The container runs with `--network host`, so from the perspective of everything else, KVM VMs, port forwarding, firewall, Ollama's API still appears at `0.0.0.0:11434` on the host, identical to bare-metal operation. The host also handles all physical networking (LAN, WAN Ethernet, WiFi), runs dnsmasq and Unbound, runs nftables, manages the KVM hypervisor via libvirt, runs tcpdump for continuous packet capture, and manages the HMAC-chained audit logging system.

The Secure VM is a lightweight Ubuntu 24.04 minimal KVM virtual machine allocated 16 GB of RAM and 4 vCPUs with `cpu host-passthrough`. It runs Docker with two containers: Open WebUI (branded as "\<name\> Secure") and Docling (AI-driven PDF extraction). All cross-conversation features in Open WebUI are disabled, memories off, web search off, community sharing off, direct connections off, channels off, webhooks off, API keys off, HuggingFace set to offline mode. It has its own separate SQLite database, its own separate ChromaDB vector store, and its own separate Docker volumes. This VM is connected to a libvirt isolated network (`virbr1`, subnet `192.168.100.x`) that has no `<forward>` element in its XML definition, meaning there is physically no route to the internet. The only external resource this VM can reach is the host's Ollama API at `192.168.100.1:11434`. Even if every piece of software inside this VM were compromised, the attacker would find themselves in a VM with no internet route, no access to the other VM's memory or filesystem, and no way to reach the host's filesystem (KVM's hardware memory isolation prevents this). The Qubes PC reaches this instance via port forwarding: `10.10.10.1:3000` on the host forwards via iptables DNAT to port `8080` inside the secure VM.

The Insecure VM is another KVM virtual machine allocated 16 GB of RAM and 6 vCPUs (more CPU because it runs additional services). It runs Docker with six containers: Open WebUI (branded as "\<name\>"), nginx (reverse proxy bridging internal and external Docker networks), SearXNG (meta-search engine with academic engines), Docling (AI-driven PDF extraction), Local Deep Research (autonomous research agent), and Redis (SearXNG caching backend). This VM is connected to a libvirt NAT network (`virbr2`, subnet `192.168.200.x`) that has a `<forward mode='nat'>` element, giving it internet access through the host's WAN interface. The Qubes PC reaches Open WebUI at `10.10.10.1:3001` (forwarded to the VM's nginx on port `8080`) and Local Deep Research at `10.10.10.1:5000` (forwarded to LDR's port `5000`).

Why Ollama can safely be shared between the two VMs: Ollama is completely stateless for inference. Each API request is independent, the client (Open WebUI) sends the full conversation history as a messages array every time, and Ollama maintains zero server-side session state. The `keep_alive` parameter only controls how long model weights stay loaded in GPU memory; it retains no conversation data. There is no mechanism by which a prompt sent to Ollama from the insecure VM could access or be influenced by a prompt previously sent from the secure VM. The two VMs reach Ollama through different virtual bridges on different subnets with no cross-routing.

The default libvirt network (`virbr0`, `192.168.122.0/24`) has been destroyed, disabled from autostart, and undefined. Leaving it active would create a security concern, a VM accidentally attached to it would get unmonitored internet access.

Port forwarding from the host LAN interface to the VMs uses iptables DNAT rules. Three ports are forwarded: port `3000` to the secure VM's port `8080` (Open WebUI), port `3001` to the insecure VM's port `8080` (nginx, which proxies to Open WebUI), and port `5000` to the insecure VM's port `5000` (Local Deep Research). A MASQUERADE rule rewrites the source IP for traffic entering the secure VM's isolated bridge, without this, the VM receives packets from `10.10.10.x` but has no route back (its only known subnet is `192.168.100.0/24`). MASQUERADE translates the source to `192.168.100.1` (the host's bridge IP), which the VM can reply to.

Libvirt recreates its own iptables chains (`LIBVIRT_FWI` and `LIBVIRT_FWO`) from scratch every time `libvirtd` starts, overwriting any custom rules. A systemd service (`<name>-portforward.service`, with `After=libvirtd.service`) executes `/usr/local/bin/<name>-portforward.sh` after libvirt finishes starting. This script dynamically reads the VM IP addresses using `virsh domifaddr`, waits up to 60 seconds for VMs to obtain DHCP leases, then injects DNAT rules, MASQUERADE rules, and `LIBVIRT_FWI`/`LIBVIRT_FWO` overrides that allow DNAT'd traffic into the VM bridges. The script uses `-C` (check) before `-A` (append) for DNAT and MASQUERADE rules to prevent duplicates if the service runs more than once.

---

## The Ollama inference engine (IPEX-LLM)

Ollama runs inside a Docker container on the host using Intel's IPEX-LLM image (`intelanalytics/ipex-llm-inference-cpp-xpu:latest`) for Intel Arc iGPU acceleration via the SYCL/oneAPI compute stack. The container runs with `--network host`, `--device /dev/dri` for GPU passthrough, `--shm-size 16g` for shared memory, and `--security-opt apparmor=docker-ollama-ipex` for kernel-level confinement. The IPEX-LLM image's default entrypoint is `/bin/bash` which exits immediately in non-interactive mode, so the container overrides it with a `bash -c` command that initializes the SYCL environment (`source ipex-llm-init --gpu --device iGPU`), launches the Ollama server (`bash start-ollama.sh`), and keeps the container alive (`tail -f /dev/null`).

Key environment variables: `DEVICE=iGPU` targets the integrated GPU. `OLLAMA_NUM_GPU=999` forces all model layers onto the GPU, without this, inference silently falls back to CPU. `OLLAMA_KEEP_ALIVE=-1` keeps models loaded in GPU memory forever, which is critical because on Intel Arc with SYCL, unloading and reloading a model triggers JIT kernel recompilation that takes 136+ seconds for a 32B model, exceeding Open WebUI's HTTP timeout and producing "504: Server Connection Error." The original v4.1 deployment used `OLLAMA_KEEP_ALIVE=10m`, which was changed to `-1` in the v6.0 integration to eliminate this timeout failure. `OLLAMA_MAX_LOADED_MODELS=1` limits GPU memory to one model at a time, model swaps between large models (e.g., switching from DeepSeek-R1:70b to Qwen3:32b) take 10+ minutes on the iGPU and appear completely frozen during that time. `SYCL_CACHE_PERSISTENT=1` caches compiled GPU kernels to disk so the first model load takes minutes but subsequent loads are fast. `ZES_ENABLE_SYSMAN=1` enables the system management interface for GPU telemetry. A custom `PATH` variable is set because the IPEX-LLM image places the Ollama binary at a non-standard path deep inside the Python package directory.

Model data is stored on a Docker named volume (`ollama-models`) mounted at `/root/.ollama`, which persists independently of the container. This means the container can be recreated (for environment variable changes, image updates, or AppArmor profile attachment) without losing any models.

The very first run of each model triggers SYCL GPU kernel compilation specific to the hardware, which takes 2–5 minutes of complete silence before tokens begin streaming. This is a one-time cost per model, subsequent runs start generating within seconds because the compiled kernels are cached on disk.

---

## The Docker architecture inside each VM

### Insecure VM

The insecure VM's Docker stack implements a critical security property: Open WebUI has zero direct internet route. Only SearXNG, nginx, and Local Deep Research bridge to the external network. If a malicious community tool or a compromised Open WebUI process tried to phone home, the request would fail because Open WebUI literally has no route to any external IP.

Two Docker networks exist inside this VM. The `internal` network has the `internal: true` flag, which means no default gateway, containers connected only to this network cannot reach any external IP. The `external` network is a standard bridge with a default gateway that provides internet access.

Six containers run on these networks:

nginx (on both internal and external networks) is the reverse proxy that bridges published ports to the internal network. It listens on port `80` (proxying browser traffic to `open-webui:8080` on the internal network) and on port `11434` (proxying Ollama API requests from the internal network to the host at `192.168.200.1:11434`). The Ollama proxy is necessary because Open WebUI, being on the internal-only network, cannot reach the host's bridge IP directly, nginx, sitting on both networks, routes these requests through the external network's gateway to the host. The nginx configuration (`~/<name>-insecure/nginx/default.conf`) sets `proxy_buffering off` (critical, without this, nginx re-chunks Server-Sent Events and LLM streaming breaks with garbled markdown and missing tokens), WebSocket support headers (`proxy_http_version 1.1`, `Upgrade`, `Connection "upgrade"`), 600-second timeouts (DeepSeek-R1-70B can take 15+ minutes for complex reasoning), and `client_max_body_size 50M` for large PDF uploads. nginx is published on the VM host as port `8080`, which the host's iptables DNAT forwards from `10.10.10.1:3001`.

Open WebUI (on internal network only) is the main chat interface. It connects to Ollama via `http://nginx:11434` (the nginx proxy), to SearXNG via `http://searxng:8080` for web search, and to Docling via `http://docling-serve:5001` for PDF extraction. Environment variables include: `WEBUI_NAME=<name>`, `ENABLE_PERSISTENT_CONFIG=true` (env vars serve as factory defaults that seed the database on first launch; Admin Panel changes persist across restarts), `CONTENT_EXTRACTION_ENGINE=docling`, `ENABLE_RAG_WEB_SEARCH=true` with SearXNG as the engine, `ENABLE_API_KEYS=true` (the watchdog uses a non-expiring API key), `JWT_EXPIRES_IN=-1` (non-expiring tokens), and `PYTHONUNBUFFERED=1` (forces Python to flush stdout immediately, without this, Docker's detached mode buffers output and `docker logs` shows nothing). A custom Dockerfile removes the "(Open WebUI)" suffix from the name (`sed -i` on `env.py`) and replaces all five favicon/logo files with custom \<name\> branding.

SearXNG (on both internal and external networks) is a self-hosted meta-search engine. It receives search queries from Open WebUI on the internal network, fetches results from the internet via the external network, and returns text. It is configured with academic search engines enabled: Google Scholar, Semantic Scholar, arXiv, PubMed, CrossRef, and BASE. JSON format is enabled for API access by Local Deep Research. Redis caching is configured at `redis://redis:6379/0`. The settings live in `~/<name>-insecure/searxng/settings.yml`.

Docling (on internal network only) is an AI-driven document extraction server developed by IBM Research. It uses deep learning models for layout detection, reading-order inference, and table structure recognition. Unlike Tika's PDFBox backend (which linearizes text left-to-right and often interleaves columns in multi-column documents), Docling correctly reads multi-column academic papers, the standard format for Physical Review, APL, NIM, and other physics journals. The tradeoff is speed: Docling processes approximately 3 seconds per page on CPU versus near-instant extraction with Tika. `UVICORN_WORKERS` is set to `1` because multiple workers cause "Task Not Found (404)" errors, Docling's default orchestrator stores task state in per-worker memory. On first startup, Docling downloads its AI models (approximately 500 MB from HuggingFace), which takes 3–5 minutes.

Local Deep Research (on both internal and external networks) is an autonomous research agent that runs multi-step workflows: generating search queries, searching via SearXNG, synthesizing results, and producing structured reports. It connects to Ollama on the host at `192.168.200.1:11434` (directly, not via nginx, since LDR is on the external network) and to SearXNG for web search. It uses a single model (`qwen3:32b`) for all operations, planning, search synthesis, and final report generation. The original architecture intended a dual-model workflow (Qwen3-32B for quality synthesis, Qwen3-30B-A3B for fast intermediate steps), but Local Deep Research does not support multi-model workflows. LDR is published on the VM host as port `5000`, forwarded from `10.10.10.1:5000`.

Redis (on internal network only) provides caching for SearXNG using the Valkey 7 Alpine image.

### Secure VM

The secure VM's Docker stack is simpler, two containers on a single network.

The Docker network (`secure-net`) is a standard bridge, it does not use `internal: true`. While `internal: true` sounds like a good security measure, it silently prevents Docker from publishing ports, meaning no traffic can reach Open WebUI from outside the container. Security isolation is already enforced at the KVM layer: this VM sits on `virbr1`, an isolated libvirt network with no internet route.

Open WebUI (branded "\<name\> Secure") connects to Ollama directly at `http://192.168.100.1:11434` (no nginx proxy needed since the network is not `internal: true`) and to Docling at `http://docling-serve:5001`. The security lockdown is comprehensive: `USER_PERMISSIONS_FEATURES_MEMORIES=false`, `ENABLE_RAG_WEB_SEARCH=false`, `ENABLE_COMMUNITY_SHARING=false`, `ENABLE_DIRECT_CONNECTIONS=false`, `ENABLE_CHANNELS=false`, `ENABLE_USER_WEBHOOKS=false`, `ENABLE_API_KEYS=false`, `HF_HUB_OFFLINE=1`, `ENABLE_OPENAI_API=false`. `JWT_EXPIRES_IN=-1` creates non-expiring tokens, this is required by the knowledge base watchdog script (Phase 22), which authenticates via JWT signin since API keys are disabled. `ENABLE_PERSISTENT_CONFIG=true` is set so that these env vars seed the database on first launch and the Admin Panel becomes the authoritative configuration source.

Docling runs identically to the insecure VM instance but with `DOCLING_SERVE_ENABLE_UI=false` (no need for the debug UI in the secure environment).

---

## The LLM models

All models are installed in Ollama on the bare-metal host via `docker exec -it ollama-ipex ollama pull` and are accessible to both VMs. The user switches between them from a dropdown in either Open WebUI instance.

DeepSeek-R1:70b is the maximum-reasoning model for the hardest physics and mathematics problems. It generates transparent chain-of-thought reasoning in `<think>...</think>` blocks and runs at approximately 1.4–1.7 tokens per second on the iGPU. A complex physics derivation takes 15–25 minutes.

Qwen3:32b is the daily driver for general research, coding, and moderate STEM problems. It supports hybrid thinking mode, handles 128K context via YaRN, and runs at approximately 3.0–3.5 tokens per second on the iGPU. Apache 2.0 licensed.

Qwen3:30b-a3b is the fast interactive model. A Mixture-of-Experts architecture with 30B total parameters but only 3B active per token, achieving approximately 18–22 tokens per second, fast enough for conversational coding and making agentic research workflows feasible. It outperforms GPT-4o on multiple benchmarks despite its small active parameter count.

nomic-embed-text (137M parameters, approximately 275 MB) is the embedding model used by Open WebUI's RAG system in both VMs. It has an 8192-token context window (compared to the typical 512 of older embedding models), which is important for physics content where a single derivation with surrounding text can easily exceed 512 tokens.

When better models release, swapping is two commands: `docker exec -it ollama-ipex ollama pull new-model` on the host, and the new model appears in both VMs' dropdowns automatically. However, because `OLLAMA_MAX_LOADED_MODELS=1`, switching between large models triggers a full SYCL kernel recompilation that takes 10+ minutes. The recommended practice is to designate one model as the always-loaded primary and only switch to other models when explicitly needed.

---

## The persistent knowledge bases (RAG)

Each VM has its own completely separate knowledge base, separate ChromaDB vector stores, separate uploaded documents, separate collections, separate SQLite databases, separate Docker volumes. This is critical for NDA compliance: documents uploaded to the secure instance never exist in the insecure instance's database, and vice versa.

In each Open WebUI instance, the Knowledge workspace (accessed via Workspace → Knowledge in the sidebar) allows creating named collections organized by subject. PDFs, textbooks, and papers are uploaded to each collection. Open WebUI processes each document through a pipeline: content extraction via Docling (which uses IBM Research AI models for layout detection and reading-order inference, correctly handling multi-column academic papers), chunking into 1024-token segments with 100-token overlap using the tiktoken `cl100k_base` tokenizer (`RAG_TEXT_SPLITTER=token`), markdown header-aware splitting (`ENABLE_MARKDOWN_HEADER_TEXT_SPLITTER=true`) that keeps equations grouped with their surrounding context, embedding via nomic-embed-text into 768-dimensional vectors, and storage in ChromaDB. The chunk size of 1024 with overlap of 100 is optimized for physics and mathematics content, smaller chunks keep each derivation or theorem with its surrounding explanation rather than spanning across unrelated sections.

When chatting, the user types `#` in the message box to see a dropdown of available knowledge collections, selects the relevant ones, and the model performs hybrid search (`ENABLE_RAG_HYBRID_SEARCH=true`) combining BM25 keyword matching with vector cosine similarity. The hybrid approach is critical for physics content: BM25 matches exact LaTeX tokens like `\nabla`, `\vec`, `\int` while vector search finds semantic similarity. A custom RAG template with LaTeX awareness and citation format `[id]` is configured via the Admin Panel (not via environment variable, because the full template with special characters is too complex for YAML encoding).

A knowledge base watchdog script (`/opt/knowledge-watcher/watcher.py`) runs as a systemd service (`knowledge-watcher.service`) inside each VM, monitoring `/srv/knowledge-drop`. When a file is created in the drop folder, the watchdog uploads it to Open WebUI via its REST API, polls the processing status until complete, and adds it to the knowledge base. When a file is deleted, the watchdog removes the file and its embeddings from ChromaDB. The insecure VM authenticates using a non-expiring Open WebUI API key (`sk-*` format, generated from the admin account). The secure VM, where API keys are disabled, authenticates via JWT signin, it logs in with username/password credentials, receives a JWT token, and uses it for API requests. `JWT_EXPIRES_IN=-1` ensures these tokens never expire (PyJWT only validates expiration if the `exp` claim exists, and `-1` omits it entirely). Both watchdog instances implement automatic token renewal on HTTP 401 responses. The watchdog monitors files with extensions `.pdf`, `.md`, `.docx`, and `.csv`, `.txt` is excluded due to an extraction bug in Open WebUI.

For the secure VM, files are transferred offline, SCP from the Qubes PC to the host, then from the host to the secure VM. For the insecure VM, files can also be downloaded from the internet and placed directly.

A known limitation of the RAG pipeline: Docling (and all current PDF extraction engines in their default configuration) cannot extract LaTeX equations from rendered PDFs, it outputs `<!-- formula-not-decoded -->` placeholders instead of the actual math. The workaround is to preprocess PDFs on the Qubes PC using Nougat (Meta's neural OCR for arXiv papers) or MinerU (UniMERNet equation extraction), or to convert `.tex` sources with pandoc, and upload the resulting `.md` files instead of raw PDFs. This preprocessing pipeline is documented in a separate research report but is not yet implemented.

---

## The answer style and model profiles

Both Open WebUI instances have admin-level model profiles (created in Workspace → Models) with system prompts that enforce an explanatory, step-by-step teaching style. The prompt instructs the model to always show its reasoning, use LaTeX for mathematics (`$inline$` and `$$display$$`), define terms before using them, use markdown headers for organization, bold key concepts, and maintain a patient teaching tone. This is set at the admin level so it cannot be accidentally overridden.

Three model profiles exist in both instances, each carrying the same instructional style:

\<name\> Fast uses qwen3:30b-a3b with a 65536-token context window.

\<name\> Deep uses qwen3:32b with a 65536-token context window.

\<name\> Maximum uses deepseek-r1:70b with an 8192-token context window (reduced from the theoretical maximum to keep inference manageable on the iGPU).

---

## The branding

Both instances are branded as \<name\>. The `WEBUI_NAME` environment variable is set to "\<name\>" (or "\<name\> Secure" for the confidential instance), and a custom Dockerfile (`Dockerfile.<name>`) removes the "(Open WebUI)" suffix that Open WebUI's source code automatically appends by patching `env.py`. Custom favicon and logo files replace all five icon paths that Open WebUI uses in different contexts: `favicon.png` (root level), `static/favicon.png`, `static/favicon-96x96.png`, `static/favicon-dark.png`, and `static/logo.png`. The browser tab, login page, and chat header all display the \<name\> name.

---

## Tools and integrations

Model management (pulling new models, listing installed models, removing old ones) is handled via the host CLI: `docker exec -it ollama-ipex ollama pull/rm/list`. This approach is more reliable and gives direct control compared to a chat-based tool.

The LDR Deep Research Tool is a custom Open WebUI Tool installed in the insecure instance that bridges Local Deep Research into the chat UI. Instead of opening a separate browser tab at `http://10.10.10.1:5000`, the user can trigger deep multi-source research directly from a \<name\> conversation and receive the report inline. The Tool submits queries to LDR's REST API (`http://local-deep-research:5000`), authenticates via session-based login, polls for completion at configurable intervals (default 10 seconds, maximum wait 1200 seconds), and returns the research report as a formatted message. It uses `asyncio.to_thread` for blocking I/O operations and `asyncio.sleep` for non-blocking polling.

Web search in the insecure instance uses Open WebUI's built-in web search feature with SearXNG. Two bypass toggles are enabled in Admin → Settings → Web Search: "Bypass Web Loader" and "Bypass Embedding and Retrieval." These are critical because Open WebUI's default web search pipeline has a two-phase process, Phase 1 queries SearXNG (works fine), then Phase 2 fetches the actual web pages from the result URLs and embeds them. Phase 2 fails in Docker environments because the URL validator (`safe_validate_urls()`) rejects URLs that resolve to Docker-internal IPs. With both bypasses enabled, SearXNG snippets are passed directly to the model without fetching full pages, avoiding the crash entirely.

---

## The security architecture

Privacy and security are enforced through thirteen overlapping layers, each of which would need to be independently defeated for data to escape:

Layer 1: Physical WiFi removal. The internal Intel AX201 WiFi card has been physically removed from the NucBox K9. The only wireless interface is the Panda USB adapter, which is physically controlled by the operator.

Layer 2: KVM hardware isolation. The secure and insecure Open WebUI instances run in separate KVM virtual machines with hardware-enforced memory isolation via Intel VT-x. A compromised insecure VM cannot access the secure VM's memory, filesystem, or network.

Layer 3: Libvirt network isolation. The secure VM's virtual network (`virbr1`) has no `<forward>` element, there is physically no route to the internet from inside this VM. Belt-and-suspenders nftables rules on the host explicitly log and DROP any forwarding between the isolated bridge and external interfaces.

Layer 4: Docker dual-network isolation (insecure VM). Inside the insecure VM, Open WebUI lives on a Docker network marked `internal: true` (no internet gateway). Only nginx and SearXNG bridge to the internet-capable external network. nginx proxies browser traffic inward and Ollama API requests outward. SearXNG is the sole path for web search queries. Even if Open WebUI in the insecure VM were compromised, it has no direct internet route.

Layer 5: nftables firewall. The host firewall manages NAT for the Qubes PC, restricts forwarding between network segments, and blocks the secure VM from reaching the internet. A separate `inet ollama_restrict` table constrains Ollama's outbound connections to local subnets only, dropping and logging any attempt to reach external IPs from port 11434.

Layer 6: AppArmor profiles. An AppArmor profile (`docker-ollama-ipex`) loaded into the kernel constrains the Ollama IPEX-LLM container's filesystem access (restricting it to Ollama binaries, model data, GPU devices, Intel oneAPI libraries, and system libraries), capabilities (allowing only what Docker requires plus GPU access), and network sockets (allowing `inet stream` and `inet dgram` for TCP/UDP but denying `raw` and `packet` sockets that could enable packet sniffing or ARP spoofing). IP-level network filtering is handled by the companion nftables rules rather than AppArmor, because AppArmor 4.0's fine-grained IP/port rules are not reliable on the 6.11 HWE kernel.

Layer 7: DNS monitoring. Unbound runs as a recursive DNS resolver on the host at port 5353 with full query and reply logging to `/var/log/unbound/unbound.log`, DNSSEC validation, and aggressive caching. A DNS tunneling detection script (`/usr/local/bin/dns-tunnel-detect.sh`) analyzes the query logs for three classic exfiltration signatures: Shannon entropy greater than 3.5 in subdomain labels (random-looking strings that likely encode data), domain names longer than 52 characters (DNS tunneling uses long labels to maximize data per query), and domains with more than 90% unique subdomains at over 100 queries per hour (characteristic of data channels).

Layer 8: Continuous packet capture. tcpdump runs as systemd template services (`tcpdump@.service`) on all network interfaces (`enp170s0`, `enp171s0`, `wlan0`, the WiFi capture is triggered by a udev rule at `/etc/udev/rules.d/90-tcpdump-wifi.rules` that starts the service when the adapter is plugged in). Captures rotate hourly, are compressed, and retained for 7 days in `/var/log/pcap/`. Post-hoc analysis with tshark can verify that no unexpected traffic left the system during a session.

Layer 9: Open WebUI application-level lockdown (secure instance). The secure Open WebUI instance has memories disabled, web search disabled, API keys disabled, community sharing disabled, direct connections disabled, channels disabled, webhooks disabled, OpenAI API disabled, and HuggingFace set to offline mode. There are zero cross-conversation data pathways.

Layer 10: The offline toggle with isolation verification. A single command (`sudo llm-toggle offline`) on the host brings down both WAN interfaces, adds nftables DROP rules blocking all forwarding and outbound WAN traffic, manipulates the insecure VM's libvirt network XML, using `virsh net-update` to physically remove the `<forward mode='nat'>` element from the network definition, power-cycles the insecure VM so its virtual NIC reconnects to the rebuilt bridge without an internet route, flushes DNS caches, and cleans up stale iptables MASQUERADE rules left by libvirt during the network rebuild. Immediately after cutting internet, the toggle runs a 12-test verification suite: external ping (should fail), DNS resolution (should fail), HTTP/HTTPS connections to known endpoints (should fail), checking for established outbound connections (should find none), WAN interface status (should be down), LAN operational (should work), Ollama accessible (should respond), nftables DROP rules present, libvirt XML state (no `<forward>` element), MASQUERADE cleanup verified, and listening ports audit. Results are compiled into a formatted security report with pass/fail indicators, providing provable evidence that the system is fully air-gapped. `sudo llm-toggle online` reverses everything: restores the `<forward>` element, restarts the insecure VM, removes DROP rules, brings up WAN interfaces, and re-applies port forwarding. The `verify` subcommand re-runs the test suite without changing any state. The script uses `set -u` only (not `set -euo pipefail`) because `pipefail` causes silent script death when `grep` returns no matches inside pipelines, a common occurrence in wait loops that poll for VM IP addresses.

Layer 11: Tamper-evident audit logging. An HMAC-SHA256 chained logger (`/opt/audit-logger/logger.py`) records security-relevant events. Each log entry contains a timestamp, event description, the HMAC of the previous entry (chaining), and the HMAC of the current entry. The chaining formula follows the Thales HSM pattern: `IC[n] = HMAC(key, timestamp|event|IC[n-1])`. The genesis entry uses 64 zero characters as the initial chain value. Deleting or modifying any entry breaks the chain because subsequent entries reference the modified entry's HMAC. The HMAC key is stored at `/etc/airgap/hmac.key`. The logger uses `fcntl` file locking for concurrency, without this, simultaneous udev events during boot (e.g., multiple USB controllers enumerating) would all read the same "last HMAC" before any finishes writing, causing all entries to reference the same predecessor and breaking the chain. The audit log is written to `/var/log/audit/audit_chain.log`. GPG public-key encryption seals the log: a key pair was generated on the Qubes vault qube (ed25519 cert-only master key with a cv25519 encryption subkey), and only the public key was transferred to the mini PC. An hourly systemd timer (`<name>-seal-logs.timer`) runs a sealing script (`/usr/local/bin/<name>-seal-logs.sh`) that snapshots the current audit log, encrypts it with the public key using `gpg --encrypt`, removes the unencrypted snapshot, and stores only the `.gpg` file in `/var/log/audit/sealed/`. The mini PC can encrypt but cannot decrypt these files, only the Qubes vault holds the private key. This means even root access on the mini PC cannot read sealed audit logs, providing stronger tamper-evidence than the originally designed local signing approach.

Layer 12: USB forensic monitoring. USBGuard provides kernel-level device whitelisting with `ImplicitPolicyTarget=block`, blocking all non-whitelisted USB devices before they can interact with the system. `AuditBackend=LinuxAudit` integrates events with auditd. udev rules (`/etc/udev/rules.d/99-usb-forensic.rules`) call `/usr/local/bin/usb-forensic-log.sh` on every USB add/remove event, logging the vendor ID, product ID, and serial number to `/var/log/usb-forensic.log`, syslog, and the HMAC audit chain. auditd rules (`/etc/audit/rules.d/99-usb-forensic.rules`) capture mount/unmount syscalls, file operations on USB mount paths, kernel module loading, and tamper attempts on the forensic log itself. The forensic log is protected with `chattr +a` (append-only even for root).

Layer 13: NVMe tamper detection. A baseline of NVMe SMART attributes is captured at `/etc/nvme-tamper/baseline.json`, including the unsafe shutdown counter, power cycle count, serial number, firmware revision, and media error count. An hourly systemd timer (`nvme-tamper-check.timer`) runs `/usr/local/sbin/nvme-tamper-check.sh`, which compares current SMART values against the baseline. The NVMe specification guarantees that the unsafe shutdown counter increments whenever power is lost without a proper Shutdown Notification, physical removal of the drive is a surprise power loss, so the counter is guaranteed to increment. Any unexpected increment triggers a CRITICAL alert logged to the HMAC audit chain. The script also checks for serial number changes (drive swap), firmware changes (unauthorized reflash), and media error increases. The baseline auto-updates after a clean check to accommodate normal power cycles.

---

## The Qubes OS client-side architecture

On the Qubes PC, two named disposable qubes are created based on a shared DVM template (`<name>-dvm`). Named disposable qubes retain their name, firewall rules, and configuration across reboots, but wipe all internal state (browser history, cookies, cached pages, any malware) every time they shut down.

`<name>-secure` (green window border) has Qubes firewall rules that allow only connections to `10.10.10.1:3000`, the secure \<name\> instance. No internet, no DNS, no access to the insecure instance.

`<name>-insecure` (red window border) has firewall rules that allow connections to `10.10.10.1:3001` (the insecure \<name\> instance), `10.10.10.1:5000` (Local Deep Research), and full internet access.

Firefox bookmarks are pre-configured in the DVM template so that every disposable qube spawned from it has bookmarks for both instances (`http://10.10.10.1:3000` and `http://10.10.10.1:3001`), eliminating the need to remember port numbers.

The unforgeable colored window borders enforced by Qubes prevent accidentally typing confidential data into the wrong qube. Switching from confidential to non-confidential mode is as simple as closing the green-bordered window and opening the red-bordered one. Qubes' clipboard isolation requires explicit Ctrl+Shift+C / Ctrl+Shift+V to copy between qubes, there is no silent clipboard leakage.

Client-side Qubes isolation is orthogonal to server-side KVM isolation, they protect against different threats. Server-side KVM prevents the insecure instance from attacking the secure instance's database on the server. Client-side Qubes prevents a malicious AI response or web exploit from escaping the browser to access local files, the other browser session, or the clipboard on the workstation.

---

## The daily workflow

Power on the mini PC (press the button or plug it in, BIOS is configured to auto-power-on after AC power loss). Wait about 60–90 seconds for Ubuntu to boot, both KVM VMs to start, and all Docker containers within them to come up. The entire stack is managed as systemd services that start automatically on boot and stop gracefully on shutdown.

For non-confidential work: Open the `<name>-insecure` disposable qube (red border). Navigate to `http://10.10.10.1:3001`. Select the model from the dropdown, Qwen3-30B-A3B for fast interactive chat, Qwen3-32B for serious research, DeepSeek-R1-70B for the hardest problems. Web search and deep research are available. Type `#` to reference the knowledge base. Open `http://10.10.10.1:5000` for standalone deep research sessions.

For confidential NDA work: Optionally run `sudo llm-toggle offline` from the Qubes PC via SSH to the mini PC to cut all internet and receive the isolation verification report. Open the `<name>-secure` disposable qube (green border). Navigate to `http://10.10.10.1:3000`. Work freely, the system is air-gapped at the hardware level with no cross-conversation data leakage possible. When finished, close the green qube (it wipes) and optionally run `sudo llm-toggle online` to restore internet.

To shut down: SSH into the mini PC and run `sudo shutdown now`. Ollama handles shutdown gracefully, it catches the SIGTERM signal, unloads models cleanly, and model files are read-only blobs immune to corruption.

---

## Updates and maintenance

Every component is genuinely free and open-source with zero license keys, no phone-home telemetry, and no expiration timers. Ollama (MIT), Open WebUI (BSD-3), SearXNG (AGPL-3), Docker CE (Apache 2.0), Ubuntu Server (free), KVM/QEMU (GPL), libvirt (LGPL), Docling (MIT), Local Deep Research (MIT), nginx (BSD-2), Unbound (BSD), USBGuard (GPL-2). None of them will stop working if the system never connects to the internet again. The system runs offline indefinitely.

For security patches (recommended monthly, acceptable quarterly), a USB-based offline update workflow is available: generate an update manifest on the mini PC with `apt-offline`, carry it on a USB stick to any internet-connected computer, download the packages there, bring the USB back, and install. For the insecure VM, which has internet, standard `apt update && apt upgrade` works directly. Docker images can be updated via `docker save`/`docker load` for the secure VM (air-gapped transfer). Ollama models are updated via `docker exec -it ollama-ipex ollama pull`.

Ubuntu 24.04 LTS receives security patches through April 2029, extendable to 2034 with free Ubuntu Pro.

---

## Known limitations

PDF equation extraction: Docling (and all current extraction engines in their default configuration) cannot extract LaTeX equations from rendered PDFs, it outputs `<!-- formula-not-decoded -->` placeholders. The workaround is preprocessing PDFs on the Qubes PC using Nougat, MinerU, or pandoc before uploading to the knowledge base. This preprocessing pipeline is documented but not yet implemented.

Local Deep Research single-model limitation: LDR uses a single model for all operations (planning, search synthesis, final report). The dual-model workflow described in the original architecture (Qwen3-32B for quality synthesis, Qwen3-30B-A3B for fast intermediate steps) is not supported by the LDR upstream.

OLLAMA_KEEP_ALIVE=-1 required: Without this, 10-minute model unload causes 136-second SYCL cold-start on next request, exceeding Open WebUI's timeout. Models stay permanently loaded in GPU memory.

Qubes DNS: Custom `.lan` records are not resolvable from disposable qubes. IP-based URLs are the primary access method.

Model swap latency: Switching between large models (e.g., 70B to 32B) takes 10+ minutes on the iGPU due to full SYCL kernel recompilation. The system appears frozen during this time.

---

## The future eGPU upgrade path

When budget allows (approximately $800–1,100), a used Razer Core X enclosure plus a used RTX 3090 (24 GB GDDR6X) connected via Thunderbolt 4 would dramatically accelerate inference: Qwen3-32B from approximately 3.4 tok/s to approximately 35 tok/s, and DeepSeek-R1-70B from approximately 1.4 tok/s to approximately 5–8 tok/s in hybrid CPU+GPU mode. The TB4 connection provides PCIe 3.0 x4 bandwidth (approximately 5 GB/s), which is not a bottleneck for LLM inference since weights are read from VRAM, not streamed over the bus. eGPUs deliver approximately 90% of desktop inference performance for LLM workloads. This upgrade requires only installing NVIDIA drivers and the Container Toolkit, then reconfiguring Ollama for GPU offloading, no changes to the VM architecture, networking, or security layers.

---

## Pending implementation

RAG preprocessing pipeline on Qubes PC: A system using Nougat (Meta's neural OCR for arXiv papers) or MinerU (UniMERNet equation extraction) to convert PDFs with rendered equations into markdown with preserved LaTeX, plus pandoc for `.tex` source conversion. Documented in a separate research report, not yet deployed.

---

## What was redacted and reduced in this file

- the earlier name of the reference build, as "the reference build": 3
- the earlier name, in the title, as "[The reference build]": 1
- the earlier name, inside a name or a path, as `<name>`: 36
- em-dashes replaced by a comma or a colon (the title's included): 68
- credentials, mail addresses, host names of a machine, hardware addresses, WAN addresses, user names, key fingerprints: none
- reductions (statements removed): none
