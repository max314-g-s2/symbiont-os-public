# Troubleshooting and gotcha register

G1 to G38 come from building the GandalfAI reference system by hand (February 2026). G39 and G40
come from the reference box in T06a (November 2026), each with its run record under
`docs/runs/2026-11-24_T06a/`. CLAUDE.md makes them law until proven otherwise on hardware. Each one
is paraphrased and becomes a design choice, a test or a code comment in SymbiontOS, or is recorded
as superseded by a plan decision. The user-facing troubleshooting guide is added to this file in
S12.

Values from the hand-built system (interface names, usernames, VM addresses, container, service and
file names) appear only on lines marked **Reference build example**. They are context, never
values to reuse. In SymbiontOS every such value comes from `config.json`, from detection
(`hardware.json`) or from `installer/symbiont_install/defaults.py`.

Each entry gives:

- **Rule:** what SymbiontOS does.
- **Disposition:** `design` (built into how the code works), `test` (a unit or verify test enforces
  it), `comment` (noted at the place in the code), `superseded` (a plan decision removes the cause),
  `roadmap` or `accepted` (a stated non-guarantee).
- **Phase:** the installer phase or component it touches.

Cite gotchas as `G<n>` in commits and code comments.

## Containers

**G1. Recreate containers instead of restarting them.**
- Rule: apply any compose or environment change with `docker compose down` followed by
  `docker compose up -d`. `restart` keeps the old container, its environment and its open file
  handles. Named volumes survive the recreation.
- Disposition: design and comment (the stack helper in phase 07 and the Console never call
  `restart`).
- Phase: 07, Console.

**G2. Python services need unbuffered output.**
- Rule: set `PYTHONUNBUFFERED=1` in every Open WebUI container (and any other Python service).
  Without a TTY, Python buffers stdout and `docker logs` lags behind by hours.
- Disposition: test (the compose render test asserts the variable, S6). The installer's own progress
  stream flushes every line for the same reason (`progress.py`, S0).
- Phase: 07.

**G3. The vendor inference container exited immediately.**
- Rule: not applicable. The engine is a native systemd service (D2), so there is no container
  entrypoint to keep alive.
- Disposition: superseded (D2).
- Phase: 04.
- Reference build example: the IPEX-LLM image needed an entrypoint override ending in `tail -f /dev/null`.

**G4. Unloading idle models caused front-end timeouts.**
- Rule: the default model stays loaded. A reload on the iGPU can take longer than the front end's
  request timeout. S2 and S4 confirm the unload behaviour of llama-server's router mode and set
  `--models-max` and the presets so that idle unloading does not happen.
- Disposition: superseded in mechanism (no Ollama); carried over as a design check.
- Phase: 04, 05.
- Reference build example: the 10-minute default keep-alive led to a 136-second SYCL reload and a 504; fixed with `OLLAMA_KEEP_ALIVE=-1`.

**G5. A model swap can take many minutes and looks like a hang.**
- Rule: treat a model switch as a long operation with visible progress. S2 measures swap time per
  backend; the Console shows the loading state; Open WebUI's llama.cpp provider shows the loaded
  model.
- Disposition: design.
- Phase: 04, 05, Console.

**G6. Docker's FORWARD policy can block the VM bridges.**
- Rule: the host's forwarding rules for the VM bridges are declared explicitly in the host ruleset,
  never inherited from a container runtime's defaults. SymbiontOS runs no Docker on the host
  (Docker lives only inside the VMs), which removes the original cause.
- Disposition: superseded on the host; design for the declared ruleset.
- Phase: 06, 08.

**G7. libvirt rebuilds its firewall chains every time it starts.**
- Rule: host port forwarding and masquerade rules are applied by a unit ordered after libvirtd, or
  expressed through libvirt's nftables backend where the installed libvirt has one. They are never
  added by hand. Applying them twice must give the same ruleset, and a changed VM address must
  replace the old rule, not sit behind it. Static DHCP reservations (phase 06) keep VM addresses
  fixed in the first place.
- Disposition: superseded for v0.1 (D83): phase 08 adds no forwarding and no masquerade rule; the
  three ports are carried by socket proxies on the host, which libvirt's chains do not touch. The
  rule stands for any forwarding rule a later version adds.
- Phase: 08.
- Reference build example: `gandalfai-portforward.service` ran `gandalfai-portforward.sh`; its check-before-append logic left a stale DNAT rule in front when a VM's address changed.

## Network

**G8. Netplan's networkd backend rejects `match:` for Wi-Fi.**
- Rule: give a USB Wi-Fi adapter a stable name before netplan runs (a systemd `.link` file matched
  on the detected adapter, Plan 4.1), then refer to that name in netplan without a `match:` block.
- Disposition: design and test (template render test).
- Phase: 02.
- Reference build example: a udev rule `70-wifi-rename.rules` matched driver `mt7921u` and renamed the adapter to `wlan0`.

**G9. dnsmasq needs `bind-interfaces`, never `bind-dynamic`.**
- Rule: Ubuntu's dnsmasq helper already passes `--bind-interfaces`. The config uses
  `bind-interfaces` and lists `except-interface=` for every interface dnsmasq must stay off.
- Disposition: design and test (the rendered config contains `bind-interfaces` and never
  `bind-dynamic`).
- Phase: 02.

**G10. dnsmasq fails when the LAN interface has no address yet.**
- Rule: the LAN interface gets its address before dnsmasq starts. Netplan must apply cleanly, the
  LAN is configured without carrier (G13), and an optional section such as Wi-Fi must never abort
  the network apply.
- Disposition: design and verify (phase 02 verify checks the DHCP lease).
- Phase: 02.
- Reference build example: "unknown interface enp170s0" after the Wi-Fi section broke netplan.

**G11. Use `.lan`, not `.local`.**
- Rule: local DNS names use the `.lan` TLD, because `.local` belongs to mDNS (RFC 6762). IP-based
  URLs stay the primary access method, because Qubes disposables use Qubes' own resolvers and do
  not see the box's DNS.
- The internal Open WebUI account addresses of D15 (`username@vault.local`) are never resolved
  through DNS, so this rule does not touch them. S6 checks that Open WebUI accepts that domain.
- Disposition: design.
- Phase: 02, docs/host-qubes.md.
- Reference build example: `gandalfai.lan` and `gandalfai-secure.lan`.

**G12. Lock `/etc/resolv.conf`.**
- Rule: point `/etc/resolv.conf` at the local resolver and make it immutable (`chattr +i`) so that
  no other service rewrites it. Any later rewrite by the installer clears the flag first: deleting
  or replacing a locked file fails, which matters when phase 02 runs a second time.
- Disposition: design and test (idempotent re-run of phase 02).
- Phase: 02.

**G13. The LAN address needs `ConfigureWithoutCarrier=yes`.**
- Rule: a systemd-networkd override for the detected LAN interface sets `ConfigureWithoutCarrier=yes`,
  so the box's LAN address exists even before the host is cabled. The override's file name is
  derived from the detected interface name.
- Disposition: design and test (template render test).
- Phase: 02.
- Reference build example: `/etc/systemd/network/10-enp170s0.network`.

**G14. Interface names differ between chipsets.**
- Rule: never hardcode interface names. Detect them (`hw.py`), find the cable roles by function and
  let the user confirm them in the wizard (D55; the LED blink of the Plan is refused by the
  reference box's driver), and keep them in `config.json`. A unit test fails if
  interface-name or address literals appear in the installer source.
- Disposition: design and test (S0: `hw.detect_nics`, `tests/test_literals.py`).
- Phase: 00, 02, every template.
- Reference build example: LAN `enp170s0` and WAN `enp171s0` on the K9. An earlier guide assumed `enp86s0`/`enp87s0`.

## Shell and subprocesses

**G15. Some tools return non-zero on success.**
- Rule: no `set -e`. Every subprocess return code is checked against the codes that mean success
  for that tool. For example, `smartctl` returns a bitmask that is often non-zero on a healthy
  drive.
- Disposition: design (S0: `proc.Runner.run` never raises on a non-zero exit; callers pass
  `ok_codes`).
- Phase: all, notably 09.

**G16. `pipefail` turns "no match" into a crash.**
- Rule: no `pipefail` or `set -e` in scripts. "grep found nothing" is a normal result in wait loops.
  Prefer Python to shell pipelines.
- Disposition: design (CLAUDE.md, `bootstrap.sh` uses `set -u` only; S0 `proc.py`).
- Phase: 10 and every wrapper script.

**G17. `sudo` does not apply to shell redirection.**
- Rule: the installer runs as root and writes files from Python, with an atomic write and an
  explicit mode. There are no `sudo cmd > file` constructs anywhere.
- Disposition: design (S0: `state.py` atomic writes; the template writer follows in S3).
- Phase: all.

## Audit chain

**G18. Concurrent loggers break the HMAC chain at boot.**
- Rule: the audit logger holds an exclusive `fcntl` lock around the whole cycle: read the last HMAC,
  compute, append, save. udev fires many events at once during boot.
- Disposition: design and test (a concurrency test in S7). The installer's own state file uses the
  same pattern (`install.lock`, S0).
- Phase: 09.

**G19. A chain reset must delete the state file, not empty it.**
- Rule: resetting the chain removes the last-HMAC state file. An empty file is not the genesis value
  and breaks the first entry. The log itself may be truncated. The Console's chain reset requires a
  confirmation (CLAUDE.md).
- Disposition: test (S7: an empty state file is rejected, never read as genesis).
- Phase: 09, Console.
- Reference build example: `/var/lib/audit-logger/last_hmac`.

**G20. Directory permissions block access despite correct ACLs.**
- Rule: every directory on a path needs execute permission for the user that reads a file inside it.
  Set the owning group and mode on the directories, not only ACLs on the files, and verify by
  reading the file as that user.
- Disposition: design and verify (S7).
- Phase: 09.
- Reference build example: the sealing user could not read `/var/log/audit/*` until the directory was given to group `audit-sealer`.

## Open WebUI

**G21. Web search needs both bypass toggles.**
- Rule: Studio enables "Bypass Web Loader" and "Bypass Embedding and Retrieval". Fetching the
  result pages fails on container-internal addresses, so the model works from SearXNG's snippets.
- Disposition: design (phase 07 sets both; re-checked against the pinned version in S6).
- Phase: 07.

**G22. Persistent config: the database wins after first start.**
- Rule: with `ENABLE_PERSISTENT_CONFIG=true`, environment variables only seed the database on
  first start; after that the Admin Panel settings win. The installer seeds initial values through
  the environment. It applies later changes, and long multi-line values such as RAG templates,
  through the API, never through compose.
- Disposition: design.
- Phase: 07, Console.

**G23. Duplicate keys in SearXNG's `settings.yml` silently override each other.**
- Rule: `settings.yml` is generated whole from one template, never patched. A test rejects duplicate
  keys in the rendered file.
- Disposition: test (S6).
- Phase: 07.

**G24. Open WebUI tools run inside its container.**
- Rule: tools reach other services only over HTTP. Host shell and host files are out of reach by
  design. The Deep Research tool talks to Local Deep Research's HTTP API.
- Disposition: comment.
- Phase: 07.

## KVM and libvirt

**G25. The isolated VM was given temporary NAT to install Docker.**
- Rule: forbidden. The Vault VM never gets a NAT or forward element, not even temporarily
  (CLAUDE.md). It starts from a base image prepared with Docker preinstalled and receives
  container images with `docker save` and `scp` over the isolated bridge. VM logins are SSH-key
  only.
- Disposition: superseded (Plan Sections 2 and 6).
- Phase: 06, 07.
- Reference build example: the secure VM was switched to NAT for the Docker install, and cloud-init enabled password SSH.

**G26. `virsh domifaddr` is unreliable without a guest agent.**
- Rule: VM addresses come from static DHCP reservations that the installer defines. When an
  address must be read, use the libvirt network's DHCP lease list (`virsh net-dhcp-leases`).
- Disposition: design.
- Phase: 06, 08.

**G27. The air-gap verification fails while online.**
- Rule: the verification report states the mode it ran in. The tests that only hold offline are
  expected to fail online, and the Console labels them that way.
- Disposition: design and test (S8).
- Phase: 10, 12, Console.

## Engine and API security

**G28. An unauthenticated inference API was exposed.**
- Rule: nothing unauthenticated listens beyond loopback. The engine requires its per-install API key
  (`--api-key-file`), and nftables admits only loopback and the two VM bridges. Phase 04's verify
  step checks that a request without the key is refused. The pinned engine's router starts its
  model instances on loopback ports that answer without the key, so the engine runs in a network
  namespace of its own and only its key-checking ports are carried out of it (D68).
- Disposition: superseded in mechanism (D2); design and test.
- Phase: 04, 09.
- Reference build example: Ollama on port 11434, protected only by its loopback binding.

**G29. Long-lived API keys and tokens.**
- Rule: no non-expiring tokens. v0.1 has no API keys (Studio API keys are roadmap).
  `symbiont-ingest` and the knowledge uploader use the trusted header on the internal Docker
  network instead of stored tokens (D15). S6 sets a bounded session lifetime; the Addenda's 168-hour
  figure is not adopted.
- Disposition: design.
- Phase: 07.
- Reference build example: `JWT_EXPIRES_IN=-1`, with a stored admin token for the knowledge watcher.

**G30. Knowledge bases can be extracted through ordinary queries.**
- Rule: anyone who can query an instance can extract its knowledge base (RAG-Thief class).
  Confidential material belongs in the Vault, not in Studio.
- Disposition: accepted, stated in `docs/security-model.md` (Plan Section 8).
- Phase: docs.

**G31. Never enable API access on the Vault.**
- Rule: the Vault's Open WebUI keeps API keys, web search, memories, community sharing, direct
  connections, channels and webhooks disabled. Verification asserts this.
- Disposition: design and test (S6, S8).
- Phase: 07, 12.

**G32. Block the engine's management routes at the proxy.**
- Rule: the nginx in front of the engine path exposes only the routes Open WebUI needs; model
  download, delete and other management routes are blocked as defence in depth. The route list for
  llama-server's router mode is decided in S6 (Open WebUI needs the unload route).
- Disposition: design (S6).
- Phase: 07.
- Reference build example: nginx returned 404 for Ollama's `/api/pull`, `/api/push`, `/api/delete`, `/api/create`, `/api/copy` and `/api/blobs`.

**G33. LiteLLM is deferred after its supply-chain compromise.**
- Rule: LiteLLM stays out of v0.1 and v0.2 (Plan 2b, CLAUDE.md). The broader lesson for this
  repository: CI actions are pinned by commit SHA and tool versions are pinned in
  `requirements-dev.txt`, because that compromise arrived through a poisoned CI action.
- Disposition: roadmap; design for CI (S0 `lint.yml`).
- Phase: CI.

**G34. Audit-log API traffic once API access exists.**
- Rule: when Studio API keys arrive, Open WebUI's request and response audit logging feeds the
  HMAC chain, with its storage cost planned.
- Disposition: roadmap (v0.2, with API keys).
- Phase: 07, 09.

**G35. Tailscale needs hardened ACLs.**
- Rule: explicit ACLs instead of the default allow-all, Tailnet Lock enabled, Funnel never used.
- Disposition: roadmap (v0.2).
- Phase: optional.

**G36. An SSH drop mid-phase can leave partial state.**
- Rule: every phase is idempotent and resumable. The state file and the install lock prevent
  overlapping runs. The installer survives SIGHUP and a broken stdout, and keeps writing its
  progress file so a reconnecting Companion can catch up. A half-configured dpkg is repaired
  (`dpkg --configure -a`) before any package work.
- Disposition: design.
  - S0: `state.py` lock, `progress.py` broken-pipe handling, `cli.py` SIGHUP.
  - Phase 01: the dpkg repair.
  - S10: the Companion starts the installer detached.
- Phase: all.

**G37. sudo password prompts stall an unattended install.**
- Rule: the Companion's connection test configures passwordless sudo for the install user in
  `/etc/sudoers.d/symbiont-install`. After the install it is narrowed to the Console allowlist
  (Plan Section 6). Preflight checks that the installer runs as root.
- Disposition: design (S10); check in phase 00 (S0).
- Phase: 00, 11.

**G38. Two install paths drifted apart on quoting.**
- Rule: there is one install path: the Companion uploads `config.json` and runs the installer. The
  lesson stays: values with spaces, quotes and non-ASCII characters must pass through config
  loading, templating and progress output unchanged, and tests cover this.
- Disposition: superseded in form (no `curl | bash` path); test (S0 config and progress tests).
- Phase: all.

## Host kernel and packages

**G39. i915 cancels a GPU request after 20 s.**
- Symptom: deep into a long prompt on the GPU, the answer is written from a state that was never
  computed (in stage 1 of T06a, 256 tokens of "1" and "#"), with no error on the page. Only the
  kernel's journal shows it, with the line "Fence expiration time out".
- Cause: the i915 driver ends a request on the GPU that runs longer than its request timeout,
  20000 ms as Ubuntu's kernel ships it (`CONFIG_DRM_I915_REQUEST_TIMEOUT`; read on the box in
  `docs/runs/2026-11-24_T06a/probe-gpu-module-limit.txt`). A physical batch of the prompt grows
  with its depth: 34.1 s per batch of 512 tokens at a depth of about 100000
  (`probe-depth-log-fast-f16-wd0.txt`, 2048 tokens in 136.25 s over 102400 to 104448).
- Rule: phase 04 writes `/etc/modprobe.d/symbiont-i915.conf` (`I915_MODPROBE_CONF`) with
  `options i915 request_timeout_ms=0` (`I915_REQUEST_TIMEOUT_MS`, D108) where a GPU's driver is
  i915; another driver, no GPU, or a kernel built without the parameter gets nothing and its event
  says so. The module takes the value when it takes the device, so it holds from the next start of
  the box. Until that restart the running device keeps 20000 ms: phase 04 and the invocation's
  summary line report `reboot_due` with the words "Until the box restarts, long requests on the
  GPU can come back wrong, with no error: restart the box before long work". The product sets
  nothing more in that gap; the Companion's part is T09.
- Check after the boot: `/sys/module/i915/parameters/request_timeout_ms` reads 0. The kernel marks
  itself tainted (TAINT_USER, 64) and logs "Setting dangerous option request_timeout_ms - tainting
  kernel" once per boot (`probe-i915-limit.a2.txt`). Over stage 2's trial no fence line stood in
  the kernel's journal (`probe-fence-trial.txt`).
- Disposition: design and test (`test_p04_i915.py`).
- Phase: 04.

**G40. An automatic upgrade of Ubuntu's restarted the engine in the middle of a request.**
- Symptom: at 06:56:22 UTC on 2026-11-26, `apt-daily-upgrade.timer` started unattended-upgrade,
  which installed 11 packages in four dpkg runs. After each run, apt's hook called
  `apt-pinvoke -m u`; with no mode configured that is needrestart's Ubuntu mode, which restarts
  at once every service still running on an old library. It restarted the three engine units and
  the trial's transient unit, among others. The router unloaded deep-moe, whose instance cancelled
  the trial's request at 45 percent of its prompt, and systemd started the trial's unit anew,
  which sent a second request that nobody had named
  (`docs/runs/2026-11-24_T06a/probe-restart-window.txt`; addendum 4, section 1).
- Cause: needrestart 3.6-7ubuntu4.6 clears the mode under `-m u` and, where no mode is configured,
  takes 'a', automatic (`/usr/sbin/needrestart` lines 216 to 218 and 262 to 275). The upgrade
  timer is `Persistent=true` as shipped, so a run missed while the box was off is made up at the
  next boot.
- Rule: phase 01 writes `/etc/needrestart/conf.d/symbiont.conf` with `$nrconf{restart} = 'l';`
  before its first apt call (D118): needrestart then lists and restarts nothing, at every apt run.
  Phase 01's final event carries needrestart's list as `restart_due`; between two installs nothing
  of v0.1 shows it (`docs/limits.md`). Ubuntu's automatic upgrades stay on as the reference build
  had them (D119): a blacklist leaves the kernel's packages and linux-firmware, libvirt, nftables
  and the GPU's user space to phase 01, and both apt timers get `Persistent=false`. An upgraded
  library stays unused by a running service until that service's next restart; no request is ended
  by an upgrade.
- Disposition: design and test (`test_p01_automatic_upgrades.py`).
- Phase: 01.
