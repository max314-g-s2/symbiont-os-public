# Architecture

Stub written in S0. Each section is filled in by the session that implements the phase. Before
touching a phase, read its section here and the gotchas it lists in
[troubleshooting.md](troubleshooting.md) (CLAUDE.md, "How to work").

## Overview

The box runs Ubuntu Server 24.04.x with LUKS on the root filesystem. It is the gateway between
the user's Fedora host (LAN cable) and the router (WAN cable): `appliance` network mode (D17).

- **Engine:** `symbiont-llm` (llama.cpp `llama-server`) runs natively under systemd with an
  API key, a systemd sandbox and nftables rules keyed on its uid. It is reachable only from
  loopback and the two VM bridges.
- **Vault:** a KVM VM on an isolated libvirt network that has no forward element, ever.
- **Studio:** a KVM VM on a NAT libvirt network, which the air-gap toggle removes.
- **VM stacks:** both VMs run nginx (login and trusted header), Open WebUI, Docling and
  `symbiont-ingest`. Studio adds SearXNG, Valkey and Local Deep Research.
- **Symbiont Console:** a web app on the LAN address. It owns the air-gap toggle, so the toggle
  stays reachable while the box is offline.
- **Product defaults:** subnets, ports and paths live in
  `installer/symbiont_install/defaults.py`. Everything machine-specific comes from `config.json`
  or detection.

## Installer

`sudo python3 -m symbiont_install --config /opt/symbiont/config.json [--phase NAME|all]
[--resume] [--dry-run]`. Rules for every phase:

- `check()` runs before `run()`;
- every file is rendered from a template with a provenance header;
- progress is JSON lines on stdout;
- a failure leaves `state.json` with the failing step and the last 50 log lines;
- no `set -e` bash;
- no literals.

Exit codes: 0 success, 1 phase failed, 2 usage or config error, 3 another installer run holds
the lock.

## Phases

### 00 preflight
Detects the hardware and checks the prerequisites, then writes `hardware.json`:

- OS Ubuntu 24.04.x, root, UEFI x86_64, VT-x, RAM, disk, NICs, GPU, LUKS on root, TPM,
  internet.
- Runs without a config for the Companion's connection test; the report is also emitted as the
  final progress event.
- Verify: every required check passes or is waived in `preflight_waivers`.
- Gotchas: 14, 36, 37.

### 01 base
Packages, HWE stack, snapd purge, sysctl, CPU governor, groups, `symbiont-*` users.
Verify: `dpkg -l` and sysctl readback. Gotchas: 17, 36.

### 02 network
- netplan from the confirmed LAN and WAN interfaces, plus the networkd carrier override;
- dnsmasq (`bind-interfaces`, `.lan`), Unbound with logging, resolv.conf lock, nftables base;
- a Wi-Fi rename rule if a USB adapter is present.

Verify: DHCP lease to the host, DNS resolves, nftables loaded. Gotchas: 8, 9, 10, 11, 12, 13, 14.

### 03 encryption
- `dropbear-initramfs` with a static LAN address in the initramfs, the Companion's unlock key
  and a pinned host key;
- optional TPM2 enrolment (D16).

Verify: reboot and unlock from the Companion without a keyboard.

### 04 engine
- the llama.cpp release binary for the backend, the `symbiont-llm` user;
- router, embeddings and optional reranker units;
- `--api-key-file`, sandbox, nftables uid rules.

Verify: `/v1/models` answers with the key and refuses without it. Gotchas: 3, 4, 5, 28.

### 05 models
Manifest download with sha256, resumable, per tier; preset INI.
Verify: each default model answers a known-answer prompt. Gotcha: 5.

### 06 kvm
- libvirt networks with static reservations; the default network removed;
- base image via `virt-customize`;
- hardened domain XML; host SSH key injected.

Verify: `virsh list`, SSH by key to both VMs. Gotchas: 6, 25, 26.

### 07 vm-stacks
- **Vault:** nginx login and trusted header, Open WebUI, Docling, PaddleOCR layout service,
  `symbiont-ingest`.
- **Studio:** the same plus SearXNG, Valkey and Local Deep Research.
- Images reach the Vault offline.
- RAG settings, templates, model profiles and avatar.

Verify: both UIs log in with the wizard username. Gotchas: 1, 2, 21, 22, 23, 24, 29, 31, 32.

### 08 portforward
Host DNAT and MASQUERADE after libvirtd, or libvirt's nftables backend where available.
Verify: the Vault, Studio and Deep Research ports are reachable from the host. Gotchas: 6, 7, 26.

### 09 security
- engine restriction, tcpdump, HMAC logger, sealing;
- USBGuard, auditd, NVMe tamper baseline;
- KSM off, container hardening, digest pins.

Verify: each layer's self-test. Gotchas: 15, 16, 17, 18, 19, 20.

### 10 airgap
`symbiont-airgap` with air-gap tests 1 to 12 and HMAC-logged transitions.
Verify: offline 12/12, online restores the internet. Gotchas: 16, 27.

### 11 console
Console service, self-signed certificate, sudo allowlist, admin credentials.
Verify: login works and `/status` answers. Gotcha: 37.

### 12 verify
Full verification suite, JSON report, install report for the Companion. Gotcha: 27.
