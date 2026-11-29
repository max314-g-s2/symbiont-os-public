# T06a addendum 4: needrestart restarts nothing on its own; Ubuntu's automatic upgrades (A24 part II a)

This file sits beside addenda 1 to 3, which stand as approved. It answers A24 part II a: points 1 to 3 of part I show that an automatic upgrade of Ubuntu's restarted the units. It is a plan only. No code of it runs on the box before the thread's review. It adds no decision number; the values it needs are questions to the thread (section 6).

Every locator `rw:N` is line N of `docs/runs/2026-11-24_T06a/probe-restart-window.txt` (commit 24f97dc).

## 1. The defect

At 06:56:22 UTC on 2026-11-26, `apt-daily-upgrade.timer` started `apt-daily-upgrade.service` (rw:3, rw:1643). Its unattended-upgrade installed 11 packages in four dpkg runs from 06:56:30 to 06:57:00 (rw:1317 to 1319, rw:1321 to 1460).
- **The hook:** after each run, apt's `DPkg::Post-Invoke` hook called `/usr/lib/needrestart/apt-pinvoke -m u` (rw:1570).
- **The default mode:** needrestart 3.6-7ubuntu4.6 (rw:1546) has no restart mode configured on the box (rw:1557, its setting commented). With `-m u` that is Ubuntu's mode: restart automatically (rw:1555 to 1556).
- **What it restarted:**
  - after libexpat1: polkit, `symbiont-llm-embed.service`, `symbiont-llm-rerank.service`, `symbiont-llm.service`, `symbiont-t06a-trial-log-deep-moe-1.service` and unbound (rw:1333);
  - after krb5: fwupd, packagekit and ssh (rw:1371);
  - after elfutils: packagekit and the three engine units again (rw:1412).
- **The request:** the router stopped at 06:56:32.806 (rw:26) and unloaded deep-moe (rw:33), whose instance cancelled task 0, the trial's request at 45 percent of its prompt, at 06:56:33.837 (rw:59).
- **The second request:** systemd started the trial's transient unit anew at 06:56:32.826 (rw:30). Its box side ran from the beginning and sent a second chat that no one named. That chat got nginx's 502 page after 13.4 s, and the unit exited 3 at 06:57:03 (rw:280).
- **What ran on:** the domains (rw:1698 to 1700) and libvirt's DHCP servers (rw:525 to 528); needrestart itself deferred libvirtd's restart (rw:1376).

## 2. The change that is settled: needrestart restarts nothing on its own

### 2.1 Where the package reads its mode, at the box's version

On the box (needrestart 3.6-7ubuntu4.6):
- the hook passes `-m u` (`/etc/apt/apt.conf.d/99needrestart` line 8, rw:1570);
- `needrestart.conf` lines 33 to 40 name the three modes, and their Ubuntu note says the APT hook's default is 'a' unless a UI is configured (rw:1550 to 1557);
- `/usr/sbin/needrestart`:
  - line 217 clears the mode under `-m u`;
  - line 264 is the branch taken when a mode is configured;
  - lines 270 and 272 are the two defaults;
  - line 278 takes `NEEDRESTART_MODE` from the environment first;
  - line 279 takes the configured value (rw:1599 to 1604);
- `/etc/needrestart/conf.d/README.needrestart` lines 1 to 5 say files ending in `.conf` there are parsed by the default configuration file, in order, and override what came before (rw:1564 to 1567).

In the source of that version, read online (git.launchpad.net, `ubuntu/+source/needrestart`, read-only), which also covers the lines the box's reading did not print:
- `debian/patches/ubuntu-mode.patch` at `import/3.6-7ubuntu4.6`. Its hunks stand 21 lines lower than the box's numbers, read from the hunk headers, not counted on the box. It shows:
  - under `-m u` the mode is cleared, then the configuration is evaluated;
  - a configured mode turns Ubuntu's mode off and is kept;
  - a configured UI gives 'i';
  - nothing configured gives 'a';
  - only 'a' restarts.
- `ex/needrestart.conf` at `applied/3.6-7ubuntu4.6` evaluates `/etc/needrestart/conf.d/*.conf` near its end. That the installed `needrestart.conf` does the same is not read on the box; the proof reads it (section 8).

### 2.2 The change

- **The file:** phase 01 writes `/etc/needrestart/conf.d/<name>.conf` (root 0644, the provenance header) holding `$nrconf{restart} = 'l';`. It writes it before its first apt call, and `check()` compares it.
- **Ubuntu's runs:** every run of apt's hook then takes the branch of line 264, so Ubuntu's mode is off and the mode is 'l': list only.
- **The installer's runs:** they keep `NEEDRESTART_MODE=l` (`apt.py` line 32), which line 278 reads first.
- **Why phase 01:** it owns apt (`apt.py`) and is the first phase that runs apt. On a fresh box, Ubuntu's own runs before phase 01 can restart only Ubuntu's services, since no unit of the product exists yet.

### 2.3 What then tells that a restart is due

Phase 01's final event, beside `reboot_required` (`p01_base.py` line 382), gains `restart_due`: needrestart's own list in batch mode (`needrestart -b`). The source is `README.batch.md` at `import/3.6-7ubuntu4.6`:
- batch mode shows no dialog and restarts nothing;
- it prints one `NEEDRESTART-SVC:` line per service;
- `NEEDRESTART-KSTA` gives the kernel's state.

Between two runs of the installer nothing of v0.1 shows that list. The dashboard of spec §4.2 item 2 names no due restart, and the Console's update-apply stands in spec §7.2, the v0.2 backlog. Which task shows the list between installs is a question to the thread, not settled here.

What stays true with 'l': an automatic upgrade still replaces libraries under running processes, which keep the old code until their next restart. No request is ended by it.

## 3. The change that is Max's: two ways

### 3.1 What Ubuntu's automatic upgrades changed on this box since T01b (2026-11-18)

From apt's history (rw:529 to 1162) and unattended-upgrades' log (rw:1231 to 1319):

| when (UTC) | the run | what it changed |
|---|---|---|
| 2026-11-18 06:25:37 to 06:26:03 | `/usr/bin/unattended-upgrades -v`, inside T01b's install, 40 s after its installer's last own apt run (06:21:10 to 06:24:57) | 73 upgrades, among them systemd 255.4-1ubuntu8.17 to 8.18, openssl 3.0.13-0ubuntu3.15 to 3.16, udev, apt |
| 2026-11-19 06:19:28 | unattended-upgrade | libgstreamer1.0-0 1.24.2-1ubuntu0.1 to 0.2 |
| 2026-11-20 06:15:50 to 06:15:59 | unattended-upgrade, five runs | removed the unused kernel 6.8.0-149: its image, modules, modules-extra, two headers and two tools packages |
| 2026-11-26 06:56:31 to 06:56:58 | unattended-upgrade, four runs | 11 packages (libexpat1; five of krb5; four of elfutils; libpcap), with the restarts of section 1 |

No other run of the script changed a package: each other start ends in "No packages found" or is a download-only start of `apt-daily` (rw:1231 to 1319).

probe/stack's list is as stage 1 read it (rw:1675 to 1691 against `probe-stack.txt`); the kernel reads 7.0.0-44 by A18's reboot. Each of the list's packages was last changed by:
- systemd: an installer run on 2026-11-21 03:34:47 (8.18 to 8.19);
- openssl: the run inside T01b's install;
- mesa-vulkan-drivers: installed 2026-11-18 23:25:27 by `apt-get install -y mesa-vulkan-drivers libvulkan1 vulkan-tools` (history 23:25:25, T02's session), unchanged since;
- libvirt-daemon-system: installed 2026-11-21 03:34:59;
- nftables: the image.

The settings as they stand:
- 20auto-upgrades has `Update-Package-Lists "1"` and `Unattended-Upgrade "1"` (rw:1607 to 1608);
- 50unattended-upgrades has the origins noble, noble-security and the two ESM origins, and its blacklist block (its lines 21 to 40) holds no entry in force (rw:1610 to 1617);
- `apt-daily-upgrade.timer` runs at 06:00 with up to 1 h of random delay, `apt-daily.timer` at 06:00 and 18:00 with up to 12 h, both `Persistent=yes` (rw:1632 to 1645);
- the zone is Etc/UTC (rw:1653), and no reboot is pending (rw:1654, with its stderr record: no `/run/reboot-required`).

The timer's next run is 2026-11-27 06:23:59 UTC (rw:1642).

### 3.2 Way (i): as the reference build had it (the thread's reading of its update guide)

- **The upgrades stay:** Ubuntu's automatic upgrades stay, with 20auto-upgrades as Ubuntu ships it.
- **No catch-up at a boot:** a drop-in per timer sets `Persistent=false` (`apt-daily.timer`, `apt-daily-upgrade.timer`; systemd.timer(5), `Persistent=`). Both read `Persistent=yes` today.
- **What they leave alone:** a file in `/etc/apt/apt.conf.d/` that sorts after `50unattended-upgrades` adds to `Unattended-Upgrade::Package-Blacklist`:
  - the kernel's images, headers and modules with their metapackages;
  - the firmware (`linux-firmware` and the microcode packages);
  - the libvirt packages (phase 06's `PACKAGES`) and nftables;
  - probe/stack's list (systemd, openssl, nftables, mesa-vulkan-drivers, libvirt-daemon-system);
  - the mesa family: the binary packages built from mesa's source on the box, which the proof lists by source package.
- **How an entry matches** (a regular expression, anchored or not) is in 50unattended-upgrades' own comment above its block. The reading did not print that comment, and Ubuntu's default file was not readable online (404). The proof reads it before the entries are written, so the entries' form follows it.
- **The removal of unused kernels** (2026-11-20) is governed by its own setting in the same file (`Unattended-Upgrade::Remove-Unused-Kernel-Packages`, by name). Whether a blacklist entry also keeps a kernel from that removal is read there too. It is named here, not set.
- **Leaving systemd and openssl alone** means their security fixes wait for the installer's next run. Max weighs that.
- **Everything else** keeps arriving daily, and with section 2 nothing restarts on its own.
- **The proof without a reboot** has three parts:
  - the settings read back: `apt-config dump` for the blacklist, `systemctl show -p Persistent` for both timers;
  - Ubuntu's own dry run, `unattended-upgrade --dry-run --debug`, naming each package it leaves alone;
  - that dry run may fetch package files into apt's cache, so it is a writing step of its own, named with the plan (D73).

### 3.3 Way (ii): off

- **The setting:** `APT::Periodic::Unattended-Upgrade "0"` in a file that sorts after `20auto-upgrades`; apt reads its configuration directory in order, and a later value replaces an earlier one.
- **What changes packages:** only a run of the installer (phase 01's upgrade under its checks).
- **The lists' daily update** (`Update-Package-Lists`) can stay "1", since it changes no package. That is part of the choice.
- **Security fixes** of every package wait for the installer's next run; the Console's update-apply is v0.2 (spec §7.2).
- **The proof without a reboot:** the setting read back by `apt-config dump`.

Both ways carry section 2.

## 4. The VMs

**What point 5 found on the host:**
- both domains running, their QEMU processes since 2026-11-25 07:32:37 and 07:32:38 UTC (rw:1698 to 1699);
- the host up since 06:57:06 that day (rw:1700);
- the guests' uptime 90422.53 and 90423.12 s at the reading (rw:1710, rw:1721).

So neither guest nor its QEMU was restarted. libvirt's DHCP servers kept their processes (rw:525 to 528), and needrestart deferred libvirtd (rw:1376, rw:1417, rw:1448). Inside the VMs nothing was read, because the tree on the box has no such reading (rw:1724).

**What the base image sets:**
- cloud-init: `package_update: false`, `package_upgrade: false`, `package_reboot_if_required: false` (`templates/vm/user-data.tmpl` lines 20 to 22);
- the image build upgrades with `APT_ENV`, so `NEEDRESTART_MODE=l` (`vmimage.py` lines 145 to 175).

Nothing of the product sets a VM's automatic upgrades or its needrestart, so the VMs carry the cloud image's own settings, which were not read. The Vault reaches no mirror; the Studio does.

**No change:** no reading shows a stack restarted by its VM's own upgrade. The reading that would show it is a box-side reading of the driver, read-only in each VM:
- its two apt timers;
- its unattended-upgrades log of three days;
- needrestart's mode;
- each container's `StartedAt`.

It needs an upload of `scripts/dev_install.py` alone, named by the thread before it runs.

## 5. No literal

- **File paths** are values of `defaults.py`, each with its decision line (section 6).
- **The blacklist's entries** are built from the code's own lists where one exists: `p01_base.PACKAGES`, `p06_kvm.PACKAGES` and probe/stack's list. The mesa family is fixed from the proof's listing by source package.
- **No machine-specific value:** no interface, address, host name or path of a model is involved.

## 6. Values the thread names (questions; no number of mine)

1. The needrestart file's name under `/etc/needrestart/conf.d/` and its line `$nrconf{restart} = 'l';`.
2. The field `restart_due` of phase 01's final event.
3. For (i): the apt file's name, its entries, the timers' drop-in names. For (ii): the apt file's name and whether `Update-Package-Lists` stays "1".
4. Which task shows needrestart's list between two runs of the installer (section 2.3).
5. Proposed, for the driver (not the product): before it sends anything, the box side of a measuring or trial unit writes a start mark under `@W@`. A unit that finds its own mark (started anew by anyone but the driver) then stops at once with "started again by another than the driver" and sends nothing. That covers the second request of section 1.

## 7. Tests

- **The file:** the needrestart file renders exactly, header included. On the fake runner, phase 01 writes it before its first apt call; `check()` is false when it is missing or changed; a further run writes nothing.
- **The final event:** `restart_due` comes from a made-up `needrestart -b` output (made-up units, `NEEDRESTART-SVC` and `NEEDRESTART-KSTA` lines). Where needrestart is not installed it reads "not read".
- **Way (i):**
  - the apt file renders;
  - every package of `p01_base.PACKAGES`, phase 06's packages and probe/stack's list is covered;
  - the drop-ins read `Persistent=false`;
  - a further run writes nothing.
- **Way (ii):** the file renders with "0".
- **Throughout:** `test_literals` stays green; no test deleted or skipped.

## 8. The proof on the box, without a reboot

Each step is named by the thread before it runs:
1. An upload (installer files and `scripts/dev_install.py`; files under `installer/symbiont_install` are expected here), its digest, and a dry run.
2. Phase 01 alone. Its upgrade runs with `NEEDRESTART_MODE=l` and installs what is pending then, by name in its final event.
3. Read-only afterwards:
   - the new file;
   - `grep -n conf.d /etc/needrestart/needrestart.conf`;
   - `/usr/sbin/needrestart` lines 210 to 285;
   - `needrestart -m u -b`, as the hook runs it plus batch mode. It restarts nothing, and by the patch it names that Ubuntu's mode is off because a mode is configured;
   - phase 01's final event with `restart_due`;
   - for (i): the blacklist from `apt-config dump`, both timers' `Persistent`, then the dry run of 3.2 (a writing step);
   - for (ii): `apt-config dump`.

Whether and when trial/log-deep-moe runs again is the thread's (A24). Its last projection is 37438 s (`stage1-report.md`, section 11).

## 9. Statements of the documents it touches

- `docs/decision_log.md`, C10's entry: "phase 01 applies Ubuntu's upgrades at every run, so a later install can meet another Mesa or kernel". Ubuntu's automatic upgrades change packages between installs too; since T01b no Mesa and no kernel image, and one kernel removal. Way (i) leaves Mesa and the kernel to phase 01; way (ii) leaves every package to it. The entry is the thread's to edit.
- `installer/symbiont_install/apt.py`, its docstring lines 8 to 14: the needrestart file beside `NEEDRESTART_MODE=l`.
- `docs/architecture.md`, phase 01 (lines 56 to 80): the step that writes the file, `restart_due`, and the way Max chooses.
- `docs/troubleshooting.md`: a gotcha after G39 holding the lines of section 1.
- `docs/limits.md`: the timers' window, and that with 'l' it ends no request.
- `docs/spec.md` (not edited): §4.2 item 2 and §7.2 on who shows a due restart between installs.
- `docs/reference.md`: [traced] rows for needrestart's mode lines at 3.6-7ubuntu4.6 and for the timers' calendars.
