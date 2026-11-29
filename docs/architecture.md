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
  from loopback (phase 04) and from the two VM bridges on their gateway addresses (phase 06);
  nothing else of the engine can be reached from the host.
- **Vault:** a KVM VM on an isolated libvirt network that has no forward element, ever.
- **Studio:** a KVM VM on a NAT libvirt network, which the air-gap toggle removes.
- **VM stacks:** both VMs run nginx (login and trusted header), Open WebUI and Docling (T06);
  `symbiont-ingest` follows in T06b. Studio adds SearXNG and Valkey; Local Deep Research is left
  out of T06.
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

- OS Ubuntu 24.04.x, root, UEFI x86_64, VT-x, RAM (at least `MIN_RAM_BYTES`, the memory sum's floor
  for the default lineup, D112 and D120; D54's 89 GiB before T06a), disk, NICs, GPU, LUKS on root, TPM,
  internet.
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

0. Before its first apt call, `/etc/needrestart/conf.d/symbiont.conf` (`NEEDRESTART_CONF`) with
   `$nrconf{restart} = 'l';`: needrestart lists what needs a restart and restarts nothing on its
   own, at the installer's runs as at Ubuntu's automatic upgrades (D118). Without it apt's hook
   (`-m u`) gives needrestart's Ubuntu mode, which restarts every service on old libraries at once
   (G40). The installer's own runs also carry `NEEDRESTART_MODE=l`.
1. `dpkg --configure -a` (G36), `apt-get update`; dpkg and apt wait up to
   `APT_LOCK_TIMEOUT_S` for a lock held by Ubuntu's own apt services.
2. `apt-get upgrade --with-new-pkgs`: the installed packages up to date, new dependencies
   allowed, nothing removed, Ubuntu's phasing respected.
3. The HWE kernel (`linux-generic-hwe-24.04` with its recommends, D4, D42), the Vulkan driver,
   loader and tools (D42) and `wpasupplicant` (D40).
4. snapd purged; `ubuntu-server-minimal`, a metapackage that depends on it, is the only other
   removal allowed; a pin keeps snapd away.
5. Ubuntu's automatic upgrades as the reference build had them (D119): they stay on and leave
   alone what this phase upgrades under its checks. `/etc/apt/apt.conf.d/52symbiont-unattended-upgrades`
   (`UNATTENDED_CONF`, no dot in the name, so apt reads it) holds the blacklist `linux-` (the
   kernel's packages and linux-firmware), `libvirt`, `nftables$` and the GPU's user space: every
   installed binary package of the source package `mesa` and `libvulkan1`, each as its escaped name
   with `$`, read from dpkg at the run. The entries are Python regular expressions matched from the
   start of a package's name. A drop-in `symbiont.conf` for `apt-daily.timer` and for
   `apt-daily-upgrade.timer` sets `Persistent=false`, so a run missed while the box was off is not
   made up at the next boot; then one `systemctl daemon-reload`. With `linux-` in the list Ubuntu no
   longer removes unused kernels either (unattended-upgrade keeps a blacklisted auto-removable
   package); nothing removes them, and they gather in `/boot` (row `t06a_boot_kernels`).
6. `/etc/sysctl.d/60-symbiont.conf`: IPv4 forwarding (the gateway role), no ICMP redirects,
   strict reverse-path filtering. IPv6 stays on (D31).
7. The CPU governor (`CPU_GOVERNOR`) of every core through `/etc/tmpfiles.d/`.
8. The engine's account `symbiont-llm` with the groups of the render node (render, video).
9. The logical volume of `/` into all free space of its volume group, then `resize2fs`; checked in
   the same step: the filesystem's block count times its block size equals the volume (D29).
10. `restart_due`: needrestart's own list in batch mode (`needrestart -b`, which shows no dialog
    and restarts nothing): the units of its `NEEDRESTART-SVC` lines and the kernel's state
    (`NEEDRESTART-KCUR`, `-KEXP`, `-KSTA`); "not read" where needrestart is not installed. The call
    goes through the wait reports of `waits.py`. Between two runs of the installer nothing of v0.1
    shows this list (`docs/limits.md`, the row of the timers' window).

`check()` needs no network; it compares every file of steps 0 and 5 with its render, the
blacklist with dpkg's reading of the moment, so a mesa package installed later makes the phase
run again. The final progress event carries the packages installed, upgraded and removed with
their versions, whether a reboot is pending, the files written (or, in a dry run, to write) and
`restart_due` with its seconds; the phase does not reboot.
Verify: `dpkg-query`, the sysctl and governor readbacks, the account, the volume, the files of
steps 0 and 5. Gotchas: 15, 17, 36, 40.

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
7. `render-node` (D115, D117): where the backend has render nodes, the udev rule
   `/etc/udev/rules.d/72-symbiont-render.rules` gives each node a device unit, and a drop-in of
   that unit sets `JobRunningTimeoutSec=infinity`; the router's unit `Requires=` and `After=` its
   nodes' device units. A node that has not come is no failure: the router's start waits for it
   with no limit, and the start step names the device unit it waits for (that case ran on the fake
   runner alone).
8. `units`: nine units in `/etc/systemd/system` and the start helper `/opt/symbiont-llm/wait-health`,
   checked with `systemd-analyze verify --recursive-errors=one` in a root-only scratch directory
   before anything is installed (a non-zero exit or a message that names one of the nine stops):
   - `symbiont-llm.service`, the router (`--models-preset`, `--models-max 1`, `--no-webui`,
     `--timeout 2147483` (`ENGINE_ROUTER_TIMEOUT_S`, D114: the largest whole number of seconds
     whose milliseconds fit the pinned HTTP library's C int; at the server's default of 3600 s the
     router's proxy ended a request whose prompt took longer than an hour), no model option on its
     command line); `symbiont-llm-embed.service` and `symbiont-llm-rerank.service`, plain servers
     with `--embedding` or `--rerank`, `--device none`, the window and the slot count from their
     environment files `embed.env` and `rerank.env` (`EnvironmentFile=` without a dash, so a
     missing file fails the start), `--kv-unified-per-slot`, `--parallel`, the 8-bit cache, flash
     attention on, `--fit off`, `--cache-ram 0`, no `-c` (T06a);
   - per port a `symbiont-llm-proxy-<role>.socket` on `127.0.0.1` (8081, 8082, 8083) and a
     `symbiont-llm-proxy-<role>.service` that runs `systemd-socket-proxyd` inside its engine's
     namespace (`JoinsNamespaceOf=`, `Requires=`, `After=`); phase 06 adds per bridge and port a
     socket on the bridge's gateway address with a proxy of its own, joined to the same engine
     namespace, and no engine unit changes (the comment in `engine/proxy.socket.tmpl` still names
     the other way, D75; A3 of the T05 plan review);
   - every engine unit and proxy: the account `symbiont-llm`, `PrivateNetwork=yes` (one namespace
     per engine unit, shared only with its proxy), the key as a systemd credential
     (`LoadCredential=`, `--api-key-file %d/engine-key`), and the sandbox of `engine.SANDBOX`
     (`ProtectSystem=strict`, `NoNewPrivileges=yes`, an empty capability set, the Protect and
     Restrict directives, `SystemCallFilter=@system-service`); the GPU router gets
     `DevicePolicy=closed` with `DeviceAllow=` the detected render nodes, every other unit
     `PrivateDevices=yes`; the shader cache is `CacheDirectory=symbiont-llm`;
   - the start condition: `Type=exec` and `ExecStartPost=` the helper, which polls the unit's own
     `/health` until it answers 200 (the server sends systemd no notification), so the proxy,
     ordered after it, never meets a port that does not listen yet. The wait has no limit
     (`TimeoutStartSec=infinity`); past each `ENGINE_START_MEASURED_S` the helper writes one line
     to the journal, and the installer's own wait reports once per further duration (`waits.py`;
     D96 point 3, D104).
   The preset with `[*]` only is written when none exists; its content is phase 05's.
9. `i915-timeout` (D108, G39): where a GPU's driver is i915 and the kernel has the parameter,
   `/etc/modprobe.d/symbiont-i915.conf` sets `request_timeout_ms=0`. The module takes it at the
   next start of the box; until then the phase's final data and the invocation's summary line say
   `reboot_due`. An initramfs image that lists `i915.ko` is rebuilt with phase 03's functions and
   checked against phase 03's entries (way (i) of addendum 1, on the fake runner alone).
10. `start`: the router and its socket enabled and started; they come back after a boot by
   themselves. A change of the units restarts the router only: the two servers are phase 05's,
   which writes their environment files first (R4).

Verify: the router and its socket active; `/health` through the proxied port 200; `/v1/models`
401 without the key and with a wrong one, 200 with it; the namespace probe: the ports an engine
process listens on are found from the unit's cgroup, the processes' socket inodes and
`/proc/<pid>/net/tcp` of their own namespace, and none accepts a connection from the host's
namespace but the proxy's sockets; each engine namespace differs from the host's and equals its
proxy's. A passed verify is recorded in `engine.json`; a phase whose verify failed runs again.
Gotchas: 3, 4, 5, 28.

### 05 models
Built in T04 (`phases/p05_models.py`); the windows, the slots and the memory sum in T06a:

1. `select`: the entries of D71 (an empty `models` list is the default lineup, six entries, a list
   names exactly those; an unknown name is a config error in the loader) and the place of each
   (D50: the manifest's `device` for the backend, the CPU where it has no key or on `cpu`); the
   physical cores from `/proc/cpuinfo` (one thread per core for the models on the CPU). A selected
   entry whose memory at its own window was not measured (a null field of the sum in the
   manifest) stops here, before any load.
2. `domains`: the memory of each defined domain, read-only (`virsh dominfo`); a domain that holds
   more than `vm_ram_gb` stops the phase before any load and names both values and that phase 06
   changes it first (D106). No libvirt or no domain yet: the config's value counts.
3. `space`: the free bytes of `/srv/symbiont/models` against the missing bytes; too little stops
   before a byte is fetched.
4. `download-<name>`: to `<file>.part` beside the target, resumed with a range request, started
   again when the server answers a range request with the whole file; a minute without a byte is
   a stall, five failures in a row without a new byte stop and keep the partial file; the sha256
   of the whole file decides, a difference removes it and stops naming the entry; progress events
   carry the bytes done and the total. A file counts as complete by its size and a record in
   `/var/lib/symbiont/model-files.json` of its verified sha256 with its inode and mtime, so no run
   hashes 119 GB again.
5. `windows`: each selected file's own context length from its GGUF header (`gguf.py`, standard
   library only, the header read as data and the tensors never), recorded beside the file's
   verified record (D93). That is the model's window.
6. `memory`: the memory sum (`memory.py`; D104, D105). For a chat entry with n slots it needs
   `min_ram + n * (window_ram + checkpoint_ram)` of the manifest, against the box's total memory
   as the preflight reads it, less the two VMs (`vm_ram_gb` each plus `VM_QEMU_RAM_BYTES` per
   instance), the two small servers and the host (`HOST_RAM_BYTES`). It never reads MemAvailable
   of the moment, so the same box, config and selection always give the same slot counts. Each
   chat entry gets `SLOTS` (2, D110) or fewer where the box holds fewer; the small servers get
   `SLOTS_EMBED` and `SLOTS_RERANK` (1 each). Where the box holds no whole window of an entry, the
   phase stops before it writes the preset and names the entry, its window, what one window needs
   and what the box holds; it never starts a model with a smaller window.
7. `preset`: `/etc/symbiont/engine/presets.ini` (D69): `[*]` with `cache-ram = 0` and no context;
   one section per selected chat entry with `model`, its window per slot (`kv-unified-per-slot`),
   its slots (`parallel`), the 8-bit cache (`cache-type-k`, `cache-type-v` = `CACHE_TYPE`, D95),
   `flash-attn = on` for every model (the 8-bit V cache needs it) and `fit = off` (the window, the
   layers and the device are all named, so nothing is fitted to the free memory of the moment);
   on the GPU `n-gpu-layers = 99`; on the CPU `device = none` and `threads` = the physical cores;
   `load-on-startup = true` for `fast` (G4).
8. `servers`: the router restarted when the preset changed; for each selected small server its
   environment file (`embed.env`, `rerank.env`: `SYMBIONT_WINDOW`, `SYMBIONT_SLOTS`), then a restart
   where the file was written anew or its running command line (`/proc/<MainPID>/cmdline`) differs
   from what its unit and file give, then its unit and socket enabled and started; disabled when
   not selected. Phase 05 alone starts the two servers, always after their files (R4).

The waits for a start and for a known answer are reports, not limits (`waits.py`; D96 point 3,
D104): the call runs with no timeout of ours, and each `ENGINE_START_MEASURED_S` or
`KNOWN_ANSWER_MEASURED_S` that passes with it still working gives one running event with the
seconds so far.

Verify: each chat entry answers T02's prompt 1 through the router's proxied port with the key
(temperature 0, seed 42, 256 tokens, `reasoning_budget_tokens: 0`), in turn and ending with
`fast`; then its load line in the router's journal since the router's main process started
(`n_slots`, `n_ctx_slot`, `kv_unified = 'false'`) and the instance's own `/props` and `/slots`
must name the slots and the window the phase gave it, else the phase fails with both values. After
a GPU entry's answer its instance must hold a drm client with device memory (D116), else it ran on
the CPU and the phase fails naming both readings. The embedding server returns one finite vector;
the reranker scores the relevant one of three documents highest; both name their slots and window
the same way; both refuse a request without the key; the namespace probe with the instance of
`fast` up. A wrong or empty reply stops the phase with the reply (C10). The final event carries per
entry its window, slots and the sum's bound, and per chat entry the resident size and the DRM
memory keys of its instance.
Gotchas: 4, 5.

### 06 kvm
Built in T05 (`phases/p06_kvm.py`, `kvm.py`, `vmimage.py`, templates `libvirt/`, `kvm/`, `vm/`).
In this order, `check()` first and read-only:

1. `inputs`: the roles phase 02 kept (the WAN) and the include line at the end of phase 02's
   ruleset (D75 item 1); without it the phase stops and names phase 02.
2. `packages`: `qemu-system-x86`, `qemu-utils`, `libvirt-daemon-system`, `libvirt-clients`,
   `guestfs-tools`, `libxml2-utils`, `dnsmasq-base` and `isc-dhcp-client` (the DHCP client the
   appliance of the image tools needs), without recommends, after a simulation that may remove
   nothing (`apt.py`).
3. `kvm`: `/dev/kvm` and `virt-host-validate qemu` without a FAIL line.
4. `libvirt`: the system instance answers as its packages set it up and is enabled, so that it
   starts the networks and the domains at boot.
5. `default-network`: libvirt's default network stopped and removed.
6. `firewall`: the bridges' part `/etc/symbiont/nftables.d/06-bridges.nft`, which joins the table
   of phase 02 (`table inet symbiont`, `NFT_TABLE`): from the Vault's bridge DHCP and the engine's
   three ports on its gateway address, from the Studio's bridge DHCP, DNS and the same ports,
   everything else from a bridge dropped (a VM cannot ping its gateway); the Studio's forwarding
   to the WAN (libvirt does the NAT); nothing forwarded from or to the Vault's bridge; and first in
   the input chain the guard that drops the engine's ports from every interface but loopback and
   the two bridges, whatever address a packet names (G28). The part is checked with `nft -c -f` in a
   root scratch directory before it is written; a load is always a load of `/etc/nftables.conf`,
   which leaves libvirt's own iptables tables alone, and no phase stops or restarts
   `nftables.service` (its stop flushes the whole ruleset).
7. `networks`: the Vault's network has no forward element, ever: the template holds none, the
   renderer refuses one, the phase refuses it in libvirt's read-back before the network starts,
   `check()` and the verify refuse it in the live definition. The Studio's is NAT. Each has one
   static reservation for its VM (G26) and no range; the Vault's runs no DNS.
8. `space`, `image`: the image directory `/var/lib/libvirt/images/symbiont` (root, 0711); the
   pinned cloud image of D77, by size and sha256, kept once verified.
9. `base`: a `qemu-img` copy of the cloud image grown in place (`qemu-img resize`, then
   `growpart` and `resize2fs` in a pass of `virt-customize` without network, so the partitions
   keep their numbers), then three passes with the user-mode network of the libguestfs appliance:
   the upgrade and the install of Docker with compose v2, pandoc and python3-venv (D77), each after
   a simulation the host reads back and guards; the account with sudo, the SSH drop-in (keys only,
   no root), no host key, no random seed, the package record, and last an empty machine id. A base
   is finished only under its own name with its record in `vms.json`.
10. `keypair`: the host's key pair for the VMs, made on the box (root 0600), kept.
11. `disks`: per VM an overlay of 40 GiB on the base with its NoCloud seed, its SSH host key (made
    on the host, its public half in `vm-known-hosts` before the first connection) and the login
    key, written by a pass without network that ends with an empty machine id. cloud-init grows
    the root filesystem into the disk at the first boot.
12. `domains`, `boot`: the hardened domains (Q35, virtio disk and network only, no USB controller,
    no memory balloon, memory locked and not shared, `vm_ram_gb`, BIOS, a serial console logged on
    the host, no display) validated, guarded to one interface on their own network, defined, read
    back and judged element by element, autostarted, started; SSH by key with the known host key
    and no other, then cloud-init. A defined domain whose only difference is its memory
    (`vm_ram_gb` changed, T06a, D106) takes this path: one event before the first command that
    changes it says that the VM restarts and that what its stack is working on ends with it (D107);
    `virsh shutdown --mode acpi`, then the state read until "shut off", a wait that reports after
    each `VM_SHUTDOWN_MEASURED_S` and never forces the guest off; the inactive definition with only
    `<memory>` and `<currentMemory>` changed, guarded and validated, defined, read back (any other
    difference defines the old definition again and stops, the domain shut off); then the start
    and the boot step as above. The memory before and after and the shutdown's seconds go into
    `vms.json` (`domains_resized`). Docker in the guest stops each container with SIGTERM and after
    its own 10 s SIGKILL; phase 07 in the same invocation brings up what did not come back.
13. `sockets`: per bridge and selected role a socket on the gateway address with `FreeBind=yes`,
    started from `sockets.target` and bound to no device, so no boot waits for a bridge, and a proxy
    of its own joined to the engine's namespace (D68). A stop of the Studio's network leaves the
    sockets bound; they answer again when it starts.

Verify: both networks active and autostarted as rendered, the Vault's without a forward element;
both domains running with the row's hardening; inside each VM over SSH Docker, compose v2, pandoc
and python3 answer and Docker is active; the machine ids differ and neither is the host's; from
inside each VM, without the key, `/health` 200 and `/v1/models` 401 on the engine's ports at its
gateway; the loopback ports 200 with the key and 401 without and with a wrong one; the namespace
probe of phase 04, which counts an engine port as reached through a proxy only at loopback and at
the two gateways. Gotchas: 6, 7, 25, 26, 28.

### 07 vm-stacks
Built in T06 (`phases/p07_vm_stacks.py`, `stacks.py`, `stack_vm.py`, `stack_webui.py`, templates
`stack/`). Vault: nginx, Open WebUI, Docling. Studio: the same and SearXNG with Valkey. The
PaddleOCR layout service and `symbiont-ingest` are T06b's (D82); Local Deep Research is left out
of T06: at 2.0.2 it requires accounts of its own whose password is the key of the user's
encrypted database, and it has no trusted-header mode (the T06 thread's answer before the plan).
In this order, `check()` first:

1. `inputs`: phase 06's verified record and SSH by key into both VMs; the engine's key (it joins
   the redactor at once); the selection's embedding and reranker entries; per VM Docker's image
   store (the containerd store; the classic one stops) and the free bytes of `/`.
2. `secrets`: on the host, root 0600 in `/etc/symbiont/secrets/`, per install: each instance's
   session secret, SearXNG's secret and nginx's users line. The hash is SHA-512 crypt by
   `openssl passwd -6 -stdin` with the password on standard input; a kept line is checked with
   its own salt, which joins the redactor before the command runs.
3. `space`: the images' bytes against each VM's and the host's free space, 4 bytes per compressed
   byte still to pull (`STACK_SPACE_FACTOR`, the thread's replica) and the one archive in flight.
4. `pull`: in the Studio only, each pin by its linux/amd64 manifest digest, never by tag (D80);
   the image id the containerd store shows is that digest.
5. `carry`: per Vault image `docker save` in the Studio, `chown` to the VMs' account, `scp` to the
   host's `/var/lib/symbiont/images` (root 0700), `scp` over the isolated bridge into the Vault's
   `/var/tmp/symbiont-images` (the account's 0700), sha256 checked at every stop and each copy
   removed after its leg; `docker load` judged by its exit and its output; the wholeness test (a
   container created from the image with `--pull never --network none` and removed, nothing
   started, after a leftover of that name was removed); the local tag `symbiont-pin` in the
   image's own repository, without which a loaded image has no name. A damaged load is removed
   and loaded once more; an image that a running container uses is never removed. The Vault's
   Docker is never asked to pull: every `up` and `create` there runs with `--pull never` and its
   compose file says `pull_policy: never`.
6. `files`: per VM the stack's files under `/opt/symbiont/stack` (root 0700), sent as one bundle
   on standard input to a helper that writes each changed one atomically and prints `same` or
   `written`, never content: `compose.yml`, `nginx.conf`, nginx's `users` (root:101 0640),
   `webui.env` (root 0600: the session secret and the engine's key), in the Studio
   `searxng-settings.yml` and `searxng.env` (root 0600).
7. `up`: after a change `docker compose down` and `up -d --pull never --wait`; never `restart`
   (G1).
8. `admin`: inside Open WebUI's container the trusted-header sign-in on 127.0.0.1; the only user
   becomes admin with sign-up off (D15, D26); a refusal stops with Open WebUI's answer (C4).
9. `settings`: inside the same container, every setting read back through Open WebUI's own
   routes, a group that differs written and read again (G22: the database wins after the first
   start), verdicts by name and never a value. The retrieval template is the image's own default,
   read with `ast` and checked by its sha256, after a paragraph on LaTeX; the strict form (for the
   Symbiont Console) drops the default's guideline that allows an answer from the model's own
   knowledge. One profile per chat entry with the one system prompt and `params.function_calling`
   set to "legacy" (D92, `stacks.PROFILE_FUNCTION_CALLING`); `fast-vision` as a text model (D81).
   Why the mode: at v0.13.4 a chat from the page runs "native" unless the request or the profile
   says otherwise (main.py lines 1324 to 1328 at `0666e59`), and with a session it then carries
   Open WebUI's built-in tools (utils/middleware.py lines 2086 to 2090); in that mode the page's
   chats use neither the retrieval template (utils/tools.py lines 618 to 623) nor the web search
   pipeline that the settings above configure (utils/middleware.py lines 2396 to 2405). The mode is
   written and read back like every other field of a profile, and `check()` compares it. The
   Vault's G31 list: API keys, web search, memories, community sharing, channels and
   webhooks off; direct connections have no setting at the pin and nginx refuses Tether's route
   (D89). The whole-text number (`RAG_FULL_TEXT_CHAR_THRESHOLD`, D100, D101; T06a): the smallest,
   over the selected chat entries, of the window phase 05 recorded times the entry's characters
   over its tokens in `WHOLE_TEXT_CHARS_PER_TOKEN`, rounded down; an entry without a pair stops
   the phase. It goes into the environment's seed and through the retrieval route, read back. A
   document under it reaches the model whole, one above it through retrieval's pieces. Docling's
   synchronous wait (`DOCLING_SERVE_MAX_SYNC_WAIT`) is `DOCLING_SYNC_WAIT_S`, docling-serve's own
   limit of a conversion (604800 s).

The networks (D91): Open WebUI shares its Docker network with nginx alone; Docling shares one with
nginx alone; in the Studio SearXNG shares `edge` with nginx alone and `cache` with Valkey. nginx is
the only service with a published port, on the VM's address, and the only way between the
services: its inner servers, published nowhere, pass exactly what Open WebUI calls at v0.13.4, to
Docling (`POST /v1/convert/file`), to SearXNG (`GET /search`) and to the engine at the bridge's
gateway (`/v1/models`, `/v1/chat/completions`, `/models`, `/models/sse`, `/models/load`,
`/models/unload` on 8081, `/v1/embeddings` on 8082, `/v1/rerank` on 8083; G32), each with the body
limit and the timeouts of `NGINX_BODY_LIMIT` and `NGINX_TIMEOUT_S` (T06a: `client_max_body_size 0`,
no size check; `proxy_read_timeout` and `proxy_send_timeout` at 4611686018427387 s, 2^62 ms, since
nginx has no value that switches them off; `docs/limits.md`). nginx answers its inner servers
on every network it is on, so Docling's container can reach SearXNG's search route through nginx
and SearXNG's container Docling's convert route; the engine's routes still need the key and nginx's
published server the pair (the thread's measurement at round 2 of the plan review, R15 b).

The login (D15, D26, D88): nginx admits a request with valid Basic credentials against the users
file, or with a session that Open WebUI confirms on its own session route through `auth_request`;
the trusted header is set only on the sign-in route, from the name Basic established, and every
other route drops a client's own header of that name. A token Open WebUI issued works without the
Basic login until it expires after `SESSION_LIFETIME` (24h since T06a, D97; G29). A container whose published
address is missing when Docker starts is not restarted by Docker (R15 a); phase 07's `up` brings
it back.

Verify: through nginx from the host 401 without credentials and with wrong ones, and with them the
sign-in names the admin with the `.invalid` address; sign-up off; Open WebUI's port unanswered on
the VM's address; every container running from its pinned image; only nginx published; Open
WebUI's network nginx's and its own; in the Vault Tether's route refused (403). Gotchas: 1, 2, 21,
22, 23, 24, 29, 31, 32.

### 08 portforward
Built in T06 (`phases/p08_portforward.py`, templates `portforward/`; D83). Per instance a socket on
the LAN address (the first host of `lan_subnet`) with `FreeBind=yes`, bound to no device and wanted
by `sockets.target`, so no boot waits for it, and a `systemd-socket-proxyd` service with a user of
its own (`DynamicUser=yes`) and the engine's sandbox without `PrivateNetwork`, which carries each
connection to the VM's nginx on the port it publishes. The units are checked with
`systemd-analyze verify --recursive-errors=one` before they are installed. No DNAT, no MASQUERADE,
no rule: from the LAN phase 02's input chain admits the ports, from the router's side and from both
bridges they are dropped, and the proxy's own connection returns as an established one. Port 5000
gets no socket while Local Deep Research is left out. Verify: both sockets active and enabled, and
each port on the LAN address answers with nginx's Basic challenge. Gotchas: 6, 7, 26.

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
