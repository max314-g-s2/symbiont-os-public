# [The reference build] Architecture Diagram: As Built

> **Where this comes from.** The architecture diagram of the reference build, the hand-built system that SymbiontOS
> re-implements as an installer. The original is a text diagram and belongs to the as-built description of
> February 2026.
>
> **What this file is.** A publication-safe version of that diagram, made by redaction only. The reference build's
> earlier name is gone: in the names of two qubes it reads `<name>`, and blanks after each name keep the boxes in
> line. The one em-dash of the original, in the title of the host's box, is replaced by a comma
> (docs/spec.md section 11). No label was removed and no other character was changed. The title of this file and
> the fence around the diagram are this file's own. The counts stand in the list at the end.
>
> **What it is not.** The reference build is trusted and not tested. Every label and every number below is the
> reference build's own statement. What this repository has measured stands in docs/reference.md with its locator;
> what was captured from the reference build on 2026-11-18 stands in docs/reference-build.md.

```text
┌───────────────────────────────────────────────────────────────┐
│  QUBES OS PC (daily driver)                                   │
│                                                               │
│  ┌──────────────────┐  ┌──────────────────────┐               │
│  │ <name>-secure    │  │ <name>-insecure      │  Other VMs    │
│  │ [GREEN border]   │  │ [RED border]         │  (browsing,   │
│  │ 10.10.10.1:3000  │  │ 10.10.10.1:3001      │   coding,     │
│  │ NO internet      │  │ 10.10.10.1:5000 LDR  │   etc.)       │
│  │ Wipes on close   │  │ Full internet        │               │
│  └────────┬─────────┘  └──────────┬───────────┘               │
│           └────────────┬──────────┘                           │
│                  sys-firewall                                 │
│                     sys-net                                   │
│                        │ Ethernet (10.10.10.x)                │
└────────────────────────┼──────────────────────────────────────┘
                         │ Single LAN cable
┌────────────────────────┼──────────────────────────────────────┐
│  GMKTEC NUCBOX K9, Ubuntu Server 24.04 HOST                   │
│                        │                                      │
│   enp170s0 (LAN) ──────┘  10.10.10.1                          │
│  enp171s0 (WAN) ──── Router/Internet (metric 100)             │
│  wlan0 (WiFi) ────── WiFi backup (metric 600)                 │
│                                                               │
│  Ollama (IPEX-LLM Docker, --network host)                     │
│    ├ listens 0.0.0.0:11434                                    │
│    ├ AppArmor: docker-ollama-ipex (enforce)                   │
│    ├ nftables: ollama_restrict (local subnets only)           │
│    └ OLLAMA_KEEP_ALIVE=-1 (permanent model load)              │
│  Models: qwen3:30b-a3b, qwen3:32b, deepseek-r1:70b            │
│  Embedding: nomic-embed-text                                  │
│                                                               │
│  dnsmasq (DHCP + DNS) → Unbound :5353 (recursive + logging)   │
│  nftables (firewall + NAT + Ollama restriction)               │
│  tcpdump (continuous pcap: enp170s0, enp171s0, wlan0)         │
│  HMAC audit logger → GPG-sealed logs (Qubes vault decrypts)   │
│  USBGuard (kernel device whitelist) + udev forensic logging   │
│  NVMe tamper detection (hourly SMART baseline comparison)     │
│  llm-toggle (offline/online/verify air-gap control)           │
│                                                               │
│  ┌──────────────────────┐  ┌──────────────────────────────┐   │
│  │  SECURE VM (KVM)     │  │  INSECURE VM (KVM)           │   │
│  │  16 GB / 4 vCPU      │  │  16 GB / 6 vCPU              │   │
│  │  virbr1 (isolated    │  │  virbr2 (NAT → internet)     │   │
│  │  192.168.100.x       │  │  192.168.200.x               │   │
│  │  NO internet         │  │                              │   │
│  │                      │  │  Docker (dual network):      │   │
│  │  Docker:             │  │   ┌─────────────────────┐    │   │
│  │   ┌────────────────┐ │  │   │  external network   │    │   │
│  │   │ secure-net     │ │  │   │  ├ nginx :80/:11434 │    │   │
│  │   │ ├ Open WebUI   │ │  │   │  ├ SearXNG :8080    │    │   │
│  │   │ │  :3000       │ │  │   │  └ LDR :5000        │    │   │
│  │   │ │  (locked)    │ │  │   └─────────────────────┘    │   │
│  │   │ │  Memories OFF│ │  │   ┌─────────────────────┐    │   │
│  │   │ │  Search OFF  │ │  │   │  internal network   │    │   │
│  │   │ │  API keys OFF│ │  │   │  ├ nginx            │    │   │
│  │   │ └ Docling :5001│ │  │   │  ├ Open WebUI :3001 │    │   │
│  │   └────────────────┘ │  │   │  │  (NO internet)   │    │   │
│  │  Own ChromaDB        │  │   │  ├ SearXNG          │    │   │
│  │  Own SQLite DB       │  │   │  ├ Docling :5001    │    │   │
│  │  Watchdog (JWT auth) │  │   │  └ Redis            │    │   │
│  │                      │  │   └─────────────────────┘    │   │
│  │                      │  │  Own ChromaDB                │   │
│  │                      │  │  Own SQLite DB               │   │
│  │                      │  │  Watchdog (API key auth)     │   │
│  └──────────────────────┘  └──────────────────────────────┘   │
└───────────────────────────────────────────────────────────────┘

Traffic flow (insecure VM):
  Browser → Host DNAT :3001 → nginx :80 (external) → Open WebUI (internal)
  Open WebUI → nginx :11434 (internal) → Ollama on host (external → 192.168.200.1)
  Open WebUI → SearXNG (internal) → Internet (external)
  Open WebUI → Docling (internal)

Security layers:
  L1  Physical WiFi removal (Intel AX201 removed)
  L2  KVM hardware isolation (Intel VT-x)
  L3  Libvirt network isolation (virbr1: no <forward>)
  L4  Docker dual-network isolation (Open WebUI: internal only)
  L5  nftables firewall + NAT + Ollama restriction
  L6  AppArmor profile (docker-ollama-ipex)
  L7  DNS monitoring (Unbound + tunneling detection)
  L8  Continuous packet capture (tcpdump on all interfaces)
  L9  Open WebUI lockdown (secure instance)
  L10 Offline toggle + 12-test verification suite
  L11 HMAC-chained audit logs + GPG public-key encryption
  L12 USB forensic monitoring (USBGuard + udev + auditd)
  L13 NVMe tamper detection (SMART baseline comparison)
```

---

## What was redacted and reduced in this file

- the earlier name of the reference build, inside the names of two qubes, as `<name>`: 2
- blanks added after those two names so that the boxes stay in line: 6
- em-dashes replaced by a comma (one blank added after the label): 1
- credentials, mail addresses, host names of a machine, hardware addresses, WAN addresses, user names, key fingerprints: none
- reductions (labels removed): none
