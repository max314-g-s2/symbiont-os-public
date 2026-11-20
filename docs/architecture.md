# Architecture

Stub written in S0. Each section is filled in by the session that implements the phase. Before
touching a phase, read its section here and the gotchas it lists in
[troubleshooting.md](troubleshooting.md) (CLAUDE.md, "How to work").

## Overview

The box runs Ubuntu Server 24.04.x with LUKS on the root filesystem. It is the gateway between
the user's Fedora host (LAN cable) and the router (WAN cable): `appliance` network mode (D17).

- **Engine:** `symbiont-llm` (llama.cpp `llama-server`) runs natively under systemd with an
  API key and a systemd sandbox, each of its three units in a network namespace of its own
  (D68). Its key-checking ports are carried out by `systemd-socket-proxyd` and are reachable only
  from loopback (from T04 on) and the two VM bridges (from the phase that creates them); nothing
  else of the engine can be reached from the host.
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
Built in T04 (`phases/p04_engine.py`, `engine.py`, `download.py`, templates `engine/`). In this
order, `check()` first and without network:

1. `backend`: `auto` is resolved after phase 01's packages, from `lspci` and `vulkaninfo
   --summary`: an Intel or AMD GPU with a Vulkan device that is not of type CPU gives `vulkan`,
   no GPU gives `cpu`; an NVIDIA GPU, or `backend: cuda`, stops here and downloads nothing (O14);
   an Intel or AMD GPU without such a device stops and names `backend: cpu`. The result is kept in
   `/var/lib/symbiont/engine.json` for phase 05.
2. `packages`: `libgomp1` (D52), after a simulation that may remove nothing (`apt.py`).
3. `archive`: the pinned release archive of the backend from the release's asset URL, by size and
   sha256 (D52); a difference removes the file and stops. The checked archive stays under
   `/opt/symbiont-llm/archives/`.
4. `unpack`: into `/opt/symbiont-llm/<backend>/` with tarfile's `data` filter; its tree digest goes
   to `engine.json`.
5. `version`: `llama-server --version` as the engine's account (never as root); build 12359 and a
   commit that is a prefix of the pinned one, read from stderr and stdout, never the label.
6. `dirs` and `key`: `/srv/symbiont/models`, `/etc/symbiont/secrets` (0700), `/etc/symbiont/engine`;
   the key is made with `secrets` into `/etc/symbiont/secrets/engine-api-key` (root 0600) unless a
   key is there, and joins the installer's redactor at once.
7. `units`: nine units in `/etc/systemd/system` and the start helper `/opt/symbiont-llm/wait-health`,
   checked with `systemd-analyze verify --recursive-errors=one` in a root-only scratch directory
   before anything is installed (a non-zero exit or a message that names one of the nine stops):
   - `symbiont-llm.service`, the router (`--models-preset`, `--models-max 1`, `--no-webui`, no model
     option on its command line); `symbiont-llm-embed.service` and `symbiont-llm-rerank.service`,
     plain servers with `--embedding` or `--rerank`, `--device none`, `-c 8192`, `--cache-ram 0`;
   - per port a `symbiont-llm-proxy-<role>.socket` on `127.0.0.1` (8081, 8082, 8083) and a
     `symbiont-llm-proxy-<role>.service` that runs `systemd-socket-proxyd` inside its engine's
     namespace (`JoinsNamespaceOf=`, `Requires=`, `After=`); a later phase adds a socket unit for a
     bridge's gateway address that names the same proxy service, and no engine unit changes;
   - every engine unit and proxy: the account `symbiont-llm`, `PrivateNetwork=yes` (one namespace
     per engine unit, shared only with its proxy), the key as a systemd credential
     (`LoadCredential=`, `--api-key-file %d/engine-key`), and the sandbox of `engine.SANDBOX`
     (`ProtectSystem=strict`, `NoNewPrivileges=yes`, an empty capability set, the Protect and
     Restrict directives, `SystemCallFilter=@system-service`); the GPU router gets
     `DevicePolicy=closed` with `DeviceAllow=` the detected render nodes, every other unit
     `PrivateDevices=yes`; the shader cache is `CacheDirectory=symbiont-llm`;
   - the start condition: `Type=exec` and `ExecStartPost=` the helper, which waits up to 300 s for
     the unit's own `/health` to answer 200 (the server sends systemd no notification), so the
     proxy, ordered after it, never meets a port that does not listen yet.
   The preset with `[*]` only is written when none exists; its content is phase 05's.
8. `start`: the router and its socket enabled and started; they come back after a boot by
   themselves.

Verify: the router and its socket active; `/health` through the proxied port 200; `/v1/models`
401 without the key and with a wrong one, 200 with it; the namespace probe: the ports an engine
process listens on are found from the unit's cgroup, the processes' socket inodes and
`/proc/<pid>/net/tcp` of their own namespace, and none accepts a connection from the host's
namespace but the proxy's sockets; each engine namespace differs from the host's and equals its
proxy's. A passed verify is recorded in `engine.json`; a phase whose verify failed runs again.
Gotchas: 3, 4, 5, 28.

### 05 models
Built in T04 (`phases/p05_models.py`):

1. `select`: the entries of D71 (an empty `models` list is the default lineup, six entries, a list
   names exactly those; an unknown name is a config error in the loader) and the place of each
   (D50: the manifest's `device` for the backend, the CPU where it has no key or on `cpu`); the
   physical cores from `/proc/cpuinfo` (one thread per core for the models on the CPU).
2. `space`: the free bytes of `/srv/symbiont/models` against the missing bytes; too little stops
   before a byte is fetched.
3. `download-<name>`: to `<file>.part` beside the target, resumed with a range request, started
   again when the server answers a range request with the whole file; a minute without a byte is
   a stall, five failures in a row without a new byte stop and keep the partial file; the sha256
   of the whole file decides, a difference removes it and stops naming the entry; progress events
   carry the bytes done and the total. A file counts as complete by its size and a record in
   `/var/lib/symbiont/model-files.json` of its verified sha256 with its inode and mtime, so no run
   hashes 119 GB again.
4. `preset`: `/etc/symbiont/engine/presets.ini` (D69): `[*]` with `c = 8192` and `cache-ram = 0`;
   one section per selected chat entry with `model`; on the GPU `n-gpu-layers = 99` and
   `flash-attn = off` (D50); on the CPU `device = none`, `threads` = the physical cores and
   `flash-attn` = `ENGINE_CPU_FLASH_ATTN` (off, settled by T04's eight cells,
   `docs/runs/2026-11-20_T04/cells.txt`); `load-on-startup = true` for `fast` (G4).
5. `servers`: the router restarted when the preset changed; the embedding and reranker servers with
   their sockets enabled and started when their entries are selected, disabled when not.

Verify: each chat entry answers T02's prompt 1 through the router's proxied port with the key
(temperature 0, seed 42, 256 tokens, `reasoning_budget_tokens: 0`; limit 360 s, which covers the
swap), in turn and ending with `fast`; the embedding server returns one finite vector; the
reranker scores the relevant one of three documents highest; both servers refuse a request
without the key; the namespace probe with the instance of `fast` up. A wrong or empty reply stops
the phase with the reply (C10). The final event carries per chat entry the resident size and the
DRM memory keys of its instance, the evidence of where its weights sit at the default verbosity.
Gotcha: 5.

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
