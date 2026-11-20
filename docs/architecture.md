# Architecture

Stub written in S0. Each section is filled in by the session that implements the phase. Before
touching a phase, read its section here and the gotchas it lists in
[troubleshooting.md](troubleshooting.md) (CLAUDE.md, "How to work").

## Overview

The box runs Ubuntu Server 24.04.x with LUKS on the root filesystem. It is the gateway between
the user's Fedora host (LAN cable) and the router (WAN cable): `appliance` network mode (D17).

- **Engine:** `symbiont-llm` (llama.cpp `llama-server`) runs natively under systemd with an
  API key and a systemd sandbox, in a network namespace of its own (D68). Its key-checking ports
  are carried out by `systemd-socket-proxyd` and are reachable only from loopback and the two VM
  bridges; nothing else of the engine can be reached from the host.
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

- OS Ubuntu 24.04.x, root, UEFI x86_64, VT-x, RAM (at least 89 GiB, D54), disk, NICs, GPU, LUKS
  on root, TPM, internet.
- The `nics` check names every wired port that is administratively down (the `flags` attribute,
  `admin_up` in `hardware.json`) as a warning inside a passing check: phase 02 configures both
  ports, and until then the box cannot be found over a cable in such a port (D31, C7).
- Runs without a config for the Companion's connection test; the report is also emitted as the
  final progress event.
- Verify: every required check passes or is waived in `preflight_waivers`.
- Gotchas: 14, 36, 37.

### 01 base
In this order, every package operation after a simulation that may remove only what the phase
names (`apt.py`):

1. `dpkg --configure -a` (G36), `apt-get update`; dpkg and apt wait up to
   `APT_LOCK_TIMEOUT_S` for a lock held by Ubuntu's own apt services.
2. `apt-get upgrade --with-new-pkgs`: the installed packages up to date, new dependencies
   allowed, nothing removed, Ubuntu's phasing respected.
3. The HWE kernel (`linux-generic-hwe-24.04` with its recommends, D4, D42), the Vulkan driver,
   loader and tools (D42) and `wpasupplicant` (D40).
4. snapd purged; `ubuntu-server-minimal`, a metapackage that depends on it, is the only other
   removal allowed; a pin keeps snapd away.
5. `/etc/sysctl.d/60-symbiont.conf`: IPv4 forwarding (the gateway role), no ICMP redirects,
   strict reverse-path filtering. IPv6 stays on (D31).
6. The CPU governor (`CPU_GOVERNOR`) of every core through `/etc/tmpfiles.d/`.
7. The engine's account `symbiont-llm` with the groups of the render node (render, video).
8. The logical volume of `/` into all free space of its volume group, then `resize2fs`; checked in
   the same step: the filesystem's block count times its block size equals the volume (D29).

`check()` needs no network. The final progress event carries the packages installed, upgraded
and removed with their versions and whether a reboot is pending; the phase does not reboot.
Verify: `dpkg-query`, the sysctl and governor readbacks, the account, the volume. Gotchas: 15, 17, 36.

### 02 network
- Cable roles found by function (`network.py`, D55, D40): the WAN carries the default route (the
  lowest metric, never the LAN), a wired port or, where none carries it, the USB Wi-Fi adapter;
  the LAN is the kept LAN or the wired port that is not the WAN, the one with a cable among
  several. Undecidable cases stop and name the ports. The roles are kept in
  `/var/lib/symbiont/network.json`; a run after the uplink changed (cable to Wi-Fi, or back)
  takes the new WAN and keeps the LAN.
- Packages: dnsmasq, unbound, nftables.
- Every file is checked by its tool before anything changes, in a root-only scratch directory
  that is removed afterwards (`netplan generate --root-dir`, the LAN file alone first;
  `dnsmasq --test`; `unbound-checkconf`; `nft -c -f`). A side effect on the running system:
  `netplan generate` reloads udevd and systemd after it wrote its files, with `--root-dir` as
  well (row `netplan_generate_reloads_udev` of `reference.md`).
- Then, in this order: the nftables base ruleset (`table inet symbiont`: input dropped but for
  loopback, established, ICMP, the LAN, DHCP replies and SSH on the WAN (O11); forwarding from the
  LAN to the WAN; masquerading of `lan_subnet` on the WAN; interfaces by name only); the Wi-Fi
  adapter's stable name from `10-symbiont-wifi.link` (G8), applied at once with the adapter down,
  `udevadm control --reload` (udevd would otherwise handle the event with the link files it had
  loaded, as on the K9 in T03) and `udevadm trigger --action=add` on its device; netplan: the
  Ubuntu installer's files moved to `/var/lib/symbiont/network-backup/`, `60-symbiont-lan.yaml`
  (the first host of `lan_subnet`, no gateway) and exactly one `60-symbiont-wan.yaml`, Ethernet or Wi-Fi (D40), every
  stanza optional so no boot waits for a cable, the LAN's networkd drop-in with
  `ConfigureWithoutCarrier=yes` (G13), cloud-init's network rendering off; Unbound on
  `127.0.0.1:RESOLVER_PORT` with query logging to the journal; systemd-resolved masked;
  `/etc/resolv.conf` on loopback and immutable, the flag cleared before a rewrite (G12); dnsmasq
  on the LAN and loopback with `bind-interfaces` (G9), the pool, `.lan` (G11), held back at boot
  by a drop-in until networkd has configured the LAN (G10).
- The SSID and the Wi-Fi password are masked in every output of the installer.

Verify: the LAN address and its drop-in, dnsmasq and Unbound active, a name resolves through the
local resolver, the ruleset loaded, the default route with the lowest metric on the WAN. The DHCP
lease of a host is not verified by the phase (no client). Gotchas: 8, 9, 10, 11, 12, 13, 14.

### 03 encryption
- Root not on LUKS: done, nothing installed.
- `luks_unlock: ssh`: `dropbear-initramfs` on port `UNLOCK_SSH_PORT`; `authorized_keys` with the
  key of `features.unlock_pubkey` (D59) as its only entry, restricted to `cryptroot-unlock`, no
  forwarding; the LAN address static in the initramfs (`IP=` in
  `/etc/initramfs-tools/conf.d/symbiont-unlock`, the LAN role of phase 02; C6); the boot script
  `scripts/init-bottom/symbiont-netplan`, which removes the netplan file initramfs-tools writes for
  the unlock's network (gateway 0.0.0.0) before `/run` moves into the system; the host keys'
  fingerprints in `/var/lib/symbiont/unlock.json` and the final progress event;
  `update-initramfs -u -k all`.
- `luks_unlock: tpm` (D16): the crypttab line is rendered; the phase stops at `tpm-enrol`, because
  the enrolment needs the disk passphrase and v0.1 has no channel for it (O10).

Verify, without a reboot: every initramfs lists dropbear, the key file, the address, the boot
script, `cryptroot-unlock` and the udev naming rules. The reboot and the unlock from the Companion
(or a terminal) prove the rest.

### 04 engine
Not built yet (T04); the design as decided:

- the llama.cpp release binary for the backend by its pinned sha256 (D52);
- three units in a network namespace of their own (D68): the router for the chat models, the
  embeddings server and the reranker, each with `--api-key-file` and a key made per install;
- `systemd-socket-proxyd` carries the key-checking ports to sockets on the host's loopback; the
  phase that creates the bridges adds the sockets on their gateway addresses;
- systemd sandbox; the layout and presets of D69.

Verify: `/v1/models` answers with the key and refuses without it; no other port of the engine
answers from the host's namespace. Gotchas: 3, 4, 5, 28.

### 05 models
Not built yet (T04): manifest download with sha256, resumable, for the selected entries (D71);
preset INI (D69).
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
