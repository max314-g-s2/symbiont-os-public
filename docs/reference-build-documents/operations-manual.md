# [The reference build] Operations Manual v1.0

> **Where this comes from.** The operations manual of the reference build, the hand-built system that SymbiontOS
> re-implements as an installer. The original carries the date February 2026.
>
> **What this file is.** A publication-safe version of that manual, made by redaction and reduction only. The
> reference build's earlier name is gone: in the title it reads "[The reference build]", elsewhere `<name>`. A user
> name reads `<user>` and a password `<password>`. Every em-dash of the original is replaced by a comma or a colon
> (docs/spec.md section 11). Three things were removed: the table of the section of credentials, one sentence that
> pointed to a document that is not published, and the second sentence of the closing line. No other statement was
> removed and no other word was changed. The counts stand in the list at the end.
>
> **What it is not.** The reference build is trusted and not tested. Every number, every command and every claim
> below is the reference build's own statement. It says how the reference build was operated by hand, over SSH; it
> does not say how SymbiontOS is used. What this repository has measured stands in docs/reference.md with its
> locator; what was captured from the reference build on 2026-11-18 stands in docs/reference-build.md.

**Everything a user needs to know to operate the \<name\> system on a daily basis.**

**Companion to:** \<name\> Implementation Guide v4.1, Integration Guide v6.0, Update Guide v4.1, Security & Logging Guide v1.0
**System:** GMKtec NucBox K9, Ubuntu Server 24.04 LTS, Qubes OS 4.2 Client
**Version:** 1.0 (February 2026)

---

# Quick Reference Card

| What | How |
|------|-----|
| **Secure instance (NDA work)** | `http://10.10.10.1:3000` |
| **Insecure instance (research)** | `http://10.10.10.1:3001` |
| **Local Deep Research** | `http://10.10.10.1:5000` |
| **SSH to host** | `ssh <user>@10.10.10.1` |
| **Host password** | Your `<user>` user password |
| **Secure VM password** | `<password>` |
| **Insecure VM password** | `<password>` |
| **Go air-gapped** | `sudo llm-toggle offline` |
| **Restore internet** | `sudo llm-toggle online` |
| **List models** | `sudo docker exec -it ollama-ipex ollama list` |
| **Pull/update a model** | `sudo docker exec -it ollama-ipex ollama pull <model>:<tag>` |
| **Remove a model** | `sudo docker exec -it ollama-ipex ollama rm <model>:<tag>` |
| **Restart Ollama** | `sudo docker restart ollama-ipex` |
| **Shut down system** | `sudo shutdown now` |
| **Trigger web search** | Type your query in the insecure instance, web search is automatic |
| **Trigger deep research** | Type `/` then select the **LDR (Local Deep Research)** tool in the insecure instance |
| **Use knowledge base** | Type `#` in the message box, select a collection |
| **Drop folder (insecure VM)** | `/srv/knowledge-drop` inside the insecure VM |
| **Drop folder (secure VM)** | `/srv/knowledge-drop` inside the secure VM |

---

# 1. System Startup

Press the power button on the NucBox K9. If auto-power-on is configured in BIOS, it starts automatically whenever power is connected.

Wait approximately 60–90 seconds. During this time, Ubuntu boots, the Docker engine starts, the IPEX-LLM Ollama container initializes (IPEX-LLM is Intel's optimization layer for running LLMs on Intel GPUs; SYCL is the GPU programming framework it uses), both KVM (Kernel-based Virtual Machine) virtual machines auto-start, and all systemd services (dnsmasq, nftables, tcpdump, USBGuard, knowledge watchers, audit timers) come online.

Open your browser on the Qubes PC and navigate to the appropriate instance. Everything is already running, no manual intervention is needed.

---

# 2. Accessing the Web Interfaces

## 2.1: From the Qubes PC

The Qubes PC connects to the NucBox via a single Ethernet cable. All web interfaces are accessed through the mini PC's LAN IP address (`10.10.10.1`) on different ports.

**Secure instance (port 3000):** Open the **green** `<name>-secure` disposable qube from the Qubes application menu. Firefox opens with the bookmark pre-configured. Navigate to `http://10.10.10.1:3000`. This instance has no internet, no web search, no memories, and its own isolated database. Use this for confidential NDA work. (If the disposable qubes are not yet configured on your Qubes PC, see the Qubes-side setup section of the Implementation Guide v4.1.)

**Insecure instance (port 3001):** Open the **red** `<name>-insecure` disposable qube from the Qubes application menu. Navigate to `http://10.10.10.1:3001`. This instance has full internet, web search, Local Deep Research, and all features enabled. Use this for general research.

**Local Deep Research (port 5000):** From the red insecure qube, navigate to `http://10.10.10.1:5000` for the standalone LDR web interface. You can also trigger LDR directly from chat (see Section 6).

**Why DNS names don't work:** Qubes' internal DNS architecture (`10.139.1.x` via `sys-firewall`) cannot resolve custom `.lan` records served by dnsmasq on the host. Always use IP-based URLs.

## 2.2: Logging In

The first time you access each instance, create an admin account. The first account created automatically becomes the admin. Subsequent users are created through the admin panel.

Both instances connect to the same Ollama backend on the host. Models are shared, pulling or updating a model on the host makes it available in both instances immediately.

---

# 3. SSH Access

All system administration is done via SSH from the Qubes PC. There are three SSH targets.

## 3.1: SSH to the Host

```bash
ssh <user>@10.10.10.1
```

Use your `<user>` user password. This gives you access to the bare-metal Ubuntu Server host where Ollama, Docker, libvirt, and all security services run.

## 3.2: SSH to the Secure VM

From the host (not directly from Qubes, the VMs are on internal bridge networks):

```bash
ssh <user>@<SECURE_VM_IP>
# Password: <password>
```

To find the secure VM's IP address:

```bash
sudo virsh domifaddr secure-vm
# or
sudo virsh net-dhcp-leases isolated
```

The IP will be in the `192.168.100.x` range. The secure VM is on the `isolated` network (virbr1) with no internet access.

## 3.3: SSH to the Insecure VM

From the host:

```bash
ssh <user>@<INSECURE_VM_IP>
# Password: <password>
```

To find the insecure VM's IP address:

```bash
sudo virsh domifaddr insecure-vm
# or
sudo virsh net-dhcp-leases nat-network
```

The IP will be in the `192.168.200.x` range. The insecure VM is on the `nat-network` (virbr2) with internet access via NAT.

---

# 4. Model Management

All model operations are performed on the host via the IPEX-LLM Ollama container. Both Open WebUI instances share the same models.

## 4.1: List Installed Models

```bash
sudo docker exec -it ollama-ipex ollama list
```

Shows all installed models with their sizes, parameter counts, and modification dates.

## 4.2: Pull or Update a Model

```bash
sudo docker exec -it ollama-ipex ollama pull <model_name>:<tag>
```

If the model is already installed and up to date, this completes instantly. If an update exists, Ollama downloads only the changed layers. If the model is new, it downloads the full model.

**Currently installed models and expected performance:**

| Model | Tag | Size | Speed (iGPU) | Use Case |
|-------|-----|------|--------------|----------|
| Qwen3 | `qwen3:30b-a3b` | ~17 GB | ~18–22 tok/s | Fast everyday use (MoE architecture: 30B total params, 3B active per token) |
| Qwen3 | `qwen3:32b` | ~19 GB | ~3.0–3.5 tok/s | Deep reasoning, complex problems |
| DeepSeek-R1 | `deepseek-r1:70b` | ~42 GB | ~1.4–1.7 tok/s | Maximum reasoning, hardest problems |
| nomic-embed-text | `nomic-embed-text` | ~274 MB | N/A | RAG (Retrieval-Augmented Generation) embedding model (not for chat) |

**Important: RAM pressure when switching models:** The NucBox K9 has 96 GB of DDR5 RAM shared between Ollama and both VMs. With Qwen3:32b loaded (~34 GB for Ollama + OS overhead), approximately 46 GB remains for VMs, plenty for the default allocation of 16 GB each. When loading DeepSeek-R1:70b (~52 GB for Ollama), only ~28 GB remains for VMs. At default allocations, this is tight and can cause VM swapping or OOM kills under heavy load. If you use the 70B model frequently, consider reducing VM RAM to 12 GB each via `virsh edit <vm-name>` (still comfortable for running Open WebUI and a few Docker containers). KVM supports memory ballooning, so VMs only consume physical RAM as the guest actually touches pages.

**Important: SYCL cold start:** After pulling a new model or updating an existing one, the first inference takes 2–5 minutes of silence while SYCL compiles GPU kernels for that specific model. This is a one-time cost per model after each update. Subsequent inferences are at normal speed.

**Important: model swap latency:** Switching between large models (e.g., from DeepSeek-R1:70b to Qwen3:32b) takes 10+ minutes on the Intel iGPU due to SYCL kernel recompilation. The Ollama container is configured with `OLLAMA_KEEP_ALIVE=-1` to keep the active model loaded in GPU memory indefinitely, avoiding repeated cold starts. Only one model fits in GPU memory at a time; loading a different model automatically unloads the current one.

## 4.3: Remove a Model

```bash
sudo docker exec -it ollama-ipex ollama rm <model_name>:<tag>
```

After removing a model, also delete any model profiles that reference it in both Open WebUI instances (Admin Panel → Workspace → Models → delete the profile), otherwise users see a broken option in the dropdown.

## 4.4: Add a New Model

```bash
sudo docker exec -it ollama-ipex ollama pull <new_model>:<tag>
```

The model automatically appears in the model selection dropdown of both Open WebUI instances. No restart or reconfiguration is needed. To create a custom model profile with a system prompt, go to **Workspace** → **Models** → click **"+"** in each instance.

## 4.5: Test a Model

```bash
sudo docker exec -it ollama-ipex ollama run qwen3:30b-a3b "Say hello." --verbose
```

The `--verbose` flag shows the eval rate (tokens per second). Check this against the expected speeds in the table above to verify iGPU acceleration is working.

---

# 5. The Air-Gap Toggle (llm-toggle)

The `llm-toggle` script is the core security mechanism for confidential work. It physically isolates the entire system from the internet.

## 5.1: Go Air-Gapped (Offline)

```bash
ssh <user>@10.10.10.1
sudo llm-toggle offline
```

This command performs all of the following: brings down WAN Ethernet and WiFi interfaces, adds nftables DROP rules for all outbound traffic, removes the `<forward>` element from the insecure VM's libvirt network XML (disabling NAT routing at the hypervisor level), power-cycles the insecure VM to reconnect its NIC to the rebuilt bridge, flushes DNS caches (Unbound and dnsmasq), cleans up stale iptables MASQUERADE rules, and runs a 12-test verification suite.

**Expected output:** `12/12 tests PASSED` followed by `System is CONFIRMED air-gapped.`

After going offline, open the **green** `<name>-secure` qube and work freely at `http://10.10.10.1:3000`. No data can leave the system, this is cryptographically verified and logged to the HMAC (Hash-based Message Authentication Code) audit chain.

## 5.2: Restore Internet (Online)

```bash
sudo llm-toggle online
```

This reverses the air-gap: removes nftables blocking rules, restores the `<forward>` element to the insecure VM's network XML, restarts the VM networking, brings WAN interfaces back up, and restores internet connectivity.

**Expected output:** `Internet connectivity restored.`

## 5.3: Verify Air-Gap Status

```bash
sudo llm-toggle verify
```

Runs the 12-test verification suite without changing any state. Only use this after `llm-toggle offline`, running it while online will show expected failures because the air-gap conditions are not active.

## 5.4: What Gets Logged

Every offline/online toggle is automatically recorded in the HMAC-chained audit log at `/var/log/audit/audit_chain.log` with a cryptographic chain entry. This provides tamper-evident proof of when the system was air-gapped and when internet was restored.

---

# 6. Using Web Search and Deep Research

## 6.1: Web Search (Insecure Instance Only)

Web search is configured in the insecure instance (`http://10.10.10.1:3001`) and works automatically. When you ask a question that benefits from current information, Open WebUI queries SearXNG (a privacy-respecting metasearch engine running locally) and includes the results in the AI's context.

No special syntax is needed, simply ask your question naturally. Open WebUI decides when web search is helpful.

Web search uses two critical bypass settings (Admin Panel → Settings → Web Search) that prevent a known URL validation bug in Docker environments from crashing searches. Both **Bypass Web Loader** and **Bypass Embedding and Retrieval** must be set to ON. If web search stops working after an Open WebUI update, check these toggles first, they may have been reset to OFF when the database was migrated.

Web search is **not available** in the secure instance. The secure VM has no internet access.

## 6.2: Local Deep Research (LDR), In-Chat Tool

The insecure instance has an **LDR Deep Research** tool that triggers multi-source autonomous research directly from a chat conversation.

To use it: in the message input box, type **`/`** (forward slash). A menu of available tools appears. Select **LDR Deep Research**. Then type your research query and send the message.

LDR will autonomously search multiple sources, synthesize the results, and return a comprehensive research report inline in the chat. This can take several minutes depending on the complexity of the query.

## 6.3: Local Deep Research, Standalone Interface

For more control over research parameters, open the standalone LDR web interface at `http://10.10.10.1:5000` from the red insecure qube.

The first time you access LDR, it shows a sign-up page. Create an account, these credentials are separate from Open WebUI. Save them for future sessions.

**Important: LDR Tool valve configuration:** The LDR Deep Research Tool in the insecure Open WebUI instance connects to LDR using credentials stored in its "valves" (tool settings). If you change your LDR password, you must also update the Tool's valves: go to **Workspace** → **Tools** → click the LDR Deep Research Tool → **Valves** (gear icon) → update `LDR_USERNAME` and `LDR_PASSWORD` to match. If these are mismatched, the Tool will fail when triggered from chat.

## 6.4: Web Search and LDR Are Not Available Offline

When the system is air-gapped (`llm-toggle offline`), web search and LDR cannot function because they require internet access. The secure instance at `:3000` never has these features regardless of toggle state.

---

# 7. Using the Knowledge Base (RAG)

## 7.1: Referencing Knowledge in Chat

To use your uploaded documents during a conversation, type **`#`** in the message input box. A dropdown appears listing all your knowledge collections. Select one or more collections, then type your question. The AI retrieves relevant chunks from the selected documents and uses them to inform its response.

## 7.2: Creating Knowledge Collections

Go to **Workspace** → **Knowledge** → click **"+"**. Give the collection a name and description, then drag-and-drop documents into it. Open WebUI chunks and embeds them automatically using the `nomic-embed-text` model.

## 7.3: Automatic Indexing via the Drop Folder

Both VMs have a knowledge base watchdog that monitors a drop folder. Place a file in the folder, and it is automatically uploaded, processed through Docling (for PDFs) or the default extractor, and indexed into a specified knowledge base. Delete a file, and the stale embeddings are automatically removed.

**Insecure VM drop folder:** `/srv/knowledge-drop` (SSH into the insecure VM to access)
**Secure VM drop folder:** `/srv/knowledge-drop` (SSH into the secure VM to access)

To transfer a PDF to the insecure VM's drop folder from the host:

```bash
scp /path/to/document.pdf <user>@<INSECURE_VM_IP>:/srv/knowledge-drop/
```

To transfer a PDF to the secure VM's drop folder (air-gapped, so transfer from host):

```bash
scp /path/to/document.pdf <user>@<SECURE_VM_IP>:/srv/knowledge-drop/
```

## 7.4: RAG Settings

Current RAG configuration (set in Admin Panel → Settings → Documents):

| Setting | Value |
|---------|-------|
| Chunk Size | 1200 tokens (secure) / 1024 tokens (insecure) |
| Chunk Overlap | 200 tokens (secure) / 100 tokens (insecure) |
| Embedding Model | `nomic-embed-text` (via Ollama) |
| Content Extraction Engine | `docling` (AI-driven, handles multi-column PDFs) |
| Top K | 10 |
| Hybrid Search | Enabled (vector + BM25) |

These settings are stored in Open WebUI's database after first launch (`ENABLE_PERSISTENT_CONFIG=true`). Changes made through the Admin Panel persist across container restarts. If the database is ever rebuilt (e.g., Docker volume deleted), the factory defaults from the docker-compose environment variables are restored.

The Content Extraction Engine determines how uploaded PDFs are processed. Docling provides AI-driven layout detection and table recognition, which handles multi-column academic papers well. Other available engines (Tika, Marker, MinerU) can be selected via Admin Panel → Settings → Documents → Content Extraction Engine, but Docling is the recommended default for this system.

## 7.5: Tips for Physics and Mathematics Content

Current PDF extraction (including Docling) cannot reliably handle LaTeX equations in rendered PDFs. Equations are rendered as vector graphics and are lost during text extraction, Docling outputs `<!-- formula-not-decoded -->` placeholders instead of actual math.

**The workaround is to preprocess PDFs into markdown on your Qubes PC before uploading.** The recommended pipeline depends on the source type:

If `.tex` source files are available (e.g., from arXiv), convert them with pandoc: `pandoc paper.tex -f latex -t markdown+tex_math_dollars --wrap=none -o paper.md`. The `+tex_math_dollars` flag preserves `$...$` and `$$...$$` LaTeX delimiters.

For arXiv papers without source, use **Nougat** (`pip install nougat-ocr`), an end-to-end transformer trained on 1.75 million arXiv papers. It produces the highest-fidelity LaTeX output for arXiv-style papers. Requires ~4.2 GB VRAM.

For general PDFs (textbooks, mixed content), use **MinerU** (`pip install mineru[all]`), the strongest all-around option with state-of-the-art equation recognition via UniMERNet.

For fast batch processing, use **Marker** (`pip install marker-pdf`), 4–10x faster than Nougat with good (but not perfect) equation handling.

Upload the resulting `.md` files to the knowledge base instead of raw PDFs. Open WebUI loads `.md` files with zero PDF parsing overhead, preserving all LaTeX notation. Qwen3:32b handles LaTeX natively, it reads and writes `$...$` / `$$...$$` delimiters without issue.

---

# 8. Model Profiles

Three pre-configured model profiles are available in both instances:

**\<name\> Fast**: Uses `qwen3:30b-a3b` (MoE architecture). Best for everyday questions, quick answers, and interactive conversations. ~18–22 tok/s. Context window: 65,536 tokens.

**\<name\> Deep**: Uses `qwen3:32b` (dense architecture). Best for complex reasoning, multi-step problems, and detailed analysis. ~3.0–3.5 tok/s. Context window: 65,536 tokens.

**\<name\> Maximum**: Uses `deepseek-r1:70b` (dense architecture). Best for the hardest problems, advanced physics derivations, complex mathematical proofs. ~1.4–1.7 tok/s. Context window: 8,192 tokens (shorter due to memory constraints).

Select profiles from the model dropdown in the chat interface. Remember that switching between models incurs a cold-start delay (see Section 4.2).

---

# 9. System Administration

## 9.1: Checking System Health

From the host:

```bash
# All critical services
sudo systemctl status dnsmasq --no-pager | head -3
sudo systemctl status nftables --no-pager | head -3
sudo systemctl status libvirtd --no-pager | head -3
sudo systemctl status docker --no-pager | head -3
sudo systemctl status <name>-portforward --no-pager | head -3

# Ollama
curl -s http://localhost:11434/api/version

# VMs
sudo virsh list --all

# Docker containers (on host)
sudo docker ps --format "table {{.Names}}\t{{.Status}}"

# HMAC audit chain integrity
sudo python3 /opt/audit-logger/logger.py verify

# NVMe tamper check
sudo /usr/local/sbin/nvme-tamper-check.sh

# USBGuard
sudo usbguard list-devices | head -5

# iGPU status
lspci -k | grep -A3 VGA | grep "driver in use"
ls /dev/dri/renderD128
```

## 9.2: Restarting the Ollama Container

If Ollama becomes unresponsive:

```bash
sudo docker restart ollama-ipex
```

Wait 20 seconds for SYCL initialization, then verify:

```bash
curl http://localhost:11434/api/version
```

The first inference after a restart triggers a SYCL kernel recompilation (2–5 minutes of silence).

## 9.3: Restarting a VM

```bash
# Graceful restart
sudo virsh shutdown secure-vm
# Wait for it to shut down
sudo virsh start secure-vm

# Force restart (if VM is unresponsive)
sudo virsh destroy secure-vm
sudo virsh start secure-vm
```

Replace `secure-vm` with `insecure-vm` for the insecure VM.

## 9.4: Re-Injecting Port Forwarding Rules

If port forwarding breaks (browser returns "connection refused" on `:3000` or `:3001`):

```bash
sudo /usr/local/bin/<name>-portforward.sh
```

If this fails with `No chain/target/match by that name`:

```bash
sudo systemctl restart libvirtd
sleep 5
sudo /usr/local/bin/<name>-portforward.sh
```

## 9.5: Checking Docker Containers Inside VMs

SSH into the VM, then:

```bash
sudo docker ps -a
# If a container is stopped:
cd ~/<name>-secure  # or ~/<name>-insecure
sudo docker compose up -d
```

## 9.6: Viewing Ollama Logs

```bash
sudo docker logs ollama-ipex --tail 50
```

## 9.7: Viewing Open WebUI Logs

```bash
# Inside the insecure VM:
sudo docker logs <name>-insecure --tail 50

# Inside the secure VM:
sudo docker logs <name>-secure --tail 50
```

---

# 10. Shutting Down the System

## 10.1: Graceful Shutdown

```bash
ssh <user>@10.10.10.1
sudo shutdown now
```

The KVM VMs receive ACPI shutdown signals and shut down gracefully. Docker containers stop cleanly. Ollama model files are read-only blobs immune to corruption, no special shutdown procedure is needed.

## 10.2: Shutting Down VMs Only (Keeping Host Running)

```bash
sudo virsh shutdown secure-vm
sudo virsh shutdown insecure-vm
```

## 10.3: Power Loss Recovery

If power is lost unexpectedly, the system recovers automatically on next boot. Auto-start is enabled for both VMs. The Docker container has `--restart unless-stopped`. All systemd services are enabled. The NVMe tamper detection script will flag the unexpected shutdown, check it with `sudo /usr/local/sbin/nvme-tamper-check.sh` and update the baseline if the power loss was expected.

---

# 11. USB Device Management

USBGuard blocks all USB devices not in the whitelist. If you plug in a new USB device (e.g., a flash drive for data transfer):

```bash
# See blocked devices
sudo usbguard list-devices

# Allow temporarily (this session only)
sudo usbguard allow-device <device-id>

# Allow permanently (add to whitelist)
sudo usbguard allow-device <device-id> --permanent
```

Every USB insertion and removal is forensically logged with vendor ID, product ID, serial number, and timestamp. These events are also recorded in the HMAC audit chain.

---

# 12. Troubleshooting Quick Reference

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Browser can't reach `:3000` or `:3001` | Port forwarding rules lost | `sudo /usr/local/bin/<name>-portforward.sh` |
| Port forwarding script fails | libvirt chains not created | `sudo systemctl restart libvirtd && sleep 5` then retry |
| Ollama returns no response | Container crashed or SYCL init | `sudo docker restart ollama-ipex`, wait 20s |
| Very slow inference (<10 tok/s for qwen3:30b-a3b) | iGPU not active, CPU fallback | Check `ls /dev/dri/renderD128` and restart container |
| Model switch takes 10+ minutes | Normal SYCL recompilation | Wait, this is expected on first switch |
| First inference after update is very slow | SYCL kernel cache invalidated | Wait 2–5 minutes, one-time cost per model |
| VM has no IP address | DHCP failed or nftables overwritten | `sudo systemctl restart libvirtd && sleep 5` |
| SSH to VM returns "Permission denied" | Password auth disabled by update | Use `sudo virsh console <vm-name>` to fix SSH config |
| `llm-toggle offline` shows failures | Actual air-gap problem | Review which tests failed, check interfaces manually |
| `llm-toggle verify` shows failures when online | Expected behavior | `verify` tests for air-gap conditions, only meaningful after `offline` |
| Web search returns errors | SearXNG container down or bypass not set | Check insecure VM: `sudo docker ps` |
| Web search returns "INVALID_URL" crash | SearXNG bypass toggles reset after Open WebUI update | In Admin Panel → Settings → Web Search: set **Bypass Web Loader** and **Bypass Embedding and Retrieval** both to ON |
| 504 timeout after ~10 min idle | `OLLAMA_KEEP_ALIVE` was reset during container recreation | Recreate Ollama container with `-e OLLAMA_KEEP_ALIVE=-1` (see Implementation Guide) |
| LDR Deep Research Tool returns error from chat | LDR API changed after update or credentials mismatch | Check LDR container logs: `ssh <user>@<VM_IP> "sudo docker logs <name>-ldr --tail 20"`. Update Tool valve credentials in Workspace → Tools |
| VM becomes unresponsive after loading 70B model | Not enough RAM for VM (70B uses ~52 GB of 96 GB total) | Wait for swapping to settle, or reduce VM RAM via `virsh edit` (12 GB each is safe) |
| Knowledge watchdog silently stops indexing files | API key/JWT token expired or Open WebUI container rebuilt | Inside VM: `sudo journalctl -xeu knowledge-watcher \| tail -20`. Regenerate API key if needed |
| HMAC chain verification fails | Chain broken by concurrent writes or corruption | See Security & Logging Guide for chain reset procedure |
| `SYCL_CACHE_PERSISTENT` warnings | Normal on first run after container rebuild | Wait for compilation to complete |

---

# 13. Network Architecture Reference

```
QUBES PC (10.10.10.x via DHCP from dnsmasq)
    │
    │ Single Ethernet cable
    │
HOST (10.10.10.1) ─── enp170s0 (LAN)
    │                  enp171s0 (WAN → router, metric 100)
    │                  wlan0 (WiFi backup, metric 600)
    │
    ├── Ollama (IPEX-LLM Docker) → 0.0.0.0:11434
    │
    ├── SECURE VM (virbr1, 192.168.100.x, isolated, NO internet)
    │   └── Open WebUI → port-forwarded to 10.10.10.1:3000
    │       └── Docling (internal Docker network only)
    │
    └── INSECURE VM (virbr2, 192.168.200.x, NAT → internet)
        ├── nginx (proxy on both networks) → port-forwarded to 10.10.10.1:3001 (via :8080)
        ├── Open WebUI (internal Docker network only, no internet)
        ├── SearXNG (both networks, the only container with internet)
        ├── Docling (internal Docker network only)
        └── Local Deep Research → port-forwarded to 10.10.10.1:5000
```

**How the nginx proxy works in the insecure VM:** Inside the insecure VM, the Docker network architecture uses two separate networks, an internal network (no internet route) where Open WebUI and LDR live, and an external network with internet access where SearXNG makes search queries. The `nginx` container bridges both networks, proxying requests from the internal side to the host's Ollama API at `192.168.200.1:11434` (via the external network's gateway). It also serves as the reverse proxy on port 8080 for the Open WebUI interface. This is why the insecure instance's port forwarding goes to port 8080 (nginx) rather than directly to Open WebUI.

**WiFi failover:** The host has two WAN paths, Ethernet (enp171s0, metric 100) and WiFi via the Panda USB adapter (wlan0, metric 600). Linux's routing table automatically prefers the lower metric. When Ethernet is plugged in, all traffic flows through it. Unplug it, and traffic falls to WiFi. Plug it back in, and it takes over again. No scripts or manual intervention needed, this is handled natively by systemd-networkd via the netplan configuration.

---

# 14. Complete Password and Credential Reference

[This section listed the credentials of the reference build in one table. It is removed in this version.]

---

# 15. File and Path Reference

## Host Paths

| Path | Purpose |
|------|---------|
| `/usr/local/bin/llm-toggle` | Air-gap toggle script |
| `/usr/local/bin/<name>-portforward.sh` | Port forwarding injection script |
| `/usr/local/bin/<name>-seal-logs.sh` | GPG log sealing script |
| `/usr/local/bin/usb-forensic-log.sh` | USB forensic logging script |
| `/usr/local/sbin/nvme-tamper-check.sh` | NVMe tamper detection script |
| `/opt/audit-logger/logger.py` | HMAC-chained audit logger |
| `/var/log/audit/audit_chain.log` | HMAC-chained audit log |
| `/var/log/audit/sealed/*.gpg` | GPG-encrypted audit log snapshots |
| `/var/log/pcap/` | Packet capture files |
| `/var/log/usb-forensic.log` | USB forensic events |
| `/var/log/nvme-tamper-alerts.log` | NVMe tamper alerts |
| `/var/log/unbound/unbound.log` | DNS query log |
| `/etc/nvme-tamper/baseline.json` | NVMe SMART baseline |
| `/etc/airgap/hmac.key` | HMAC signing key (root only) |
| `/etc/nftables.conf` | Firewall rules |
| `/etc/netplan/01-<name>.yaml` | Network configuration |
| `/etc/dnsmasq.conf` | DHCP and DNS configuration |

## VM Paths

| Path | VM | Purpose |
|------|----|---------|
| `~/<name>-secure/` | Secure VM | Docker compose directory |
| `~/<name>-insecure/` | Insecure VM | Docker compose directory |
| `/srv/knowledge-drop/` | Both VMs | Knowledge watchdog drop folder |
| `/etc/knowledge-watcher/config.env` | Both VMs | Watchdog configuration |

---

## Appendix: Future eGPU Upgrade Path

The NucBox K9 has a Thunderbolt 4 port that supports an external GPU. A used Razer Core X enclosure (~$200) plus a used RTX 3090 (24 GB GDDR6X, ~$600–900) would dramatically accelerate inference: Qwen3:32b from ~3.4 tok/s to ~35 tok/s, and DeepSeek-R1:70b from ~1.4 tok/s to ~5–8 tok/s in hybrid CPU+GPU mode. The Thunderbolt 4 connection provides PCIe 3.0 x4 bandwidth (~5 GB/s), which is not a bottleneck for LLM inference since weights are read from VRAM, not streamed over the bus. This upgrade requires installing NVIDIA drivers and the Container Toolkit, then reconfiguring Ollama for GPU offloading, no changes to the VM architecture, networking, or security layers.

---

*Your data never leaves your physical control.*

---

## What was redacted and reduced in this file

- the earlier name of the reference build, in the title, as "[The reference build]": 1
- the earlier name, in the name of a product, a document or a model profile, as `<name>`: 5
- the earlier name, inside a name or a path, as `<name>`: 17
- user names, as `<user>`: 11
- passwords, as `<password>`: 4
- em-dashes replaced by a comma or a colon: 35
- mail addresses, host names of a machine, hardware addresses, WAN addresses, key fingerprints, outside the removed table: none
- reductions: the table of the section of credentials (10 rows; its heading stays, with one line in brackets): 1
- reductions: one sentence that pointed to a document that is not published: 1
- reductions: the second sentence of the closing line: 1
