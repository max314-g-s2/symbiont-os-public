# Answers during the run: T05 (the T05 companion thread, 2026-11-21)

What the session asked after the plan's approval and what the thread answered (D73: a step, or a command inside a phase, that changes the box and is not in the approved plan waits for the thread's answer). Each answer is the text Max pasted into the session.

## 1. The systemd upgrade that the host's install brings

The session's question, as Max relayed it on 2026-11-21 (before upload/tree; nothing had changed on the box):

```
Before run/all: the host's install of the eight packages (`apt-get -s install --no-install-recommends`, step 7) also upgrades the 11 systemd packages that Ubuntu's phasing had deferred, 255.4-1ubuntu8.18 to 8.19, because systemd-container (pulled in by libvirt-daemon-system) depends on that exact systemd version. 119 new, 11 upgraded, 0 removed, no kernel, so no stop condition fires. The plan never named a systemd upgrade under the running engine (D73). Proceed with run/all, or wait for the thread's answer?
```

The thread's answer, given to Max at about 03:32 UTC (2863 bytes with its final newline, sha256 `4fd81301ed808c7293e1f5c639e69dd5847cc216d3c4e37d4f29bea8106bc8c8`):

```
T05 thread, answer to the session's question before run/all (D73): proceed.

1. The upgrade of the eleven systemd packages from 255.4-1ubuntu8.18 to 255.4-1ubuntu8.19 is accepted as part of the named install of the eight packages. It is forced, not chosen: libvirt-daemon-system depends on libvirt-daemon-system-systemd, that on systemd-container, and systemd-container 255.4-1ubuntu8.19 on libsystemd-shared of exactly its own version (the packages' control fields). No removal and no kernel package, so no stop condition fires. Upload the tree and run run/all as planned.

2. What the upgrade does on the box, read from the maintainer scripts of the 8.19 packages: the manager re-executes (`systemctl daemon-reexec`), systemd-networkd and systemd-journald are restarted if they are active, systemd-udevd is restarted, and udev's trigger rebuilds the initramfs. apt.py runs apt with NEEDRESTART_MODE=l, so needrestart restarts nothing. By its changelog entry 8.19 changes resolved, networkd and the journal, and nothing in the manager.

3. The plan's own checks cover the outcome, and nothing joins the asserted set: phase 06's verify inside run/all (the loopback codes with and without the key, the namespace probe of 4.12) runs after the install; steps 36 and 37 follow; at step 49 phase 03 must report "already in place", and its check() reads every initramfs image for dropbear, the key file, the address and the unlock script, so a rebuilt image that lacks one of them is caught there, before the reboot; at step 68 the initramfs's host key must equal phase 03's. If phase 03 reports anything but "already in place" at step 49, that is a stop before step 67.

4. One read-only step is added after run/all, reported and not asserted; name it to Max before it runs (qc §B item 8). Label probe/engine-through-upgrade, command `@B@ run -- sh -c "systemctl show -p Id -p ActiveEnterTimestamp -p MainPID @UNITS@; grep -E '^(Start-Date|End-Date):' /var/log/apt/history.log | tail -4; systemctl --version | head -1"`. Expected: systemd 255 (255.4-1ubuntu8.19); each engine unit's ActiveEnterTimestamp earlier than the Start-Date of the install, which says the engine ran through the re-exec. A later one says the unit was restarted: report which, it is no stop.

5. The pull request body lists the eleven upgrades with both versions, and says in one sentence that the install of the eight packages upgraded systemd under the running engine and what step probe/engine-through-upgrade showed.

For the record, a consistency check and not the box: in the thread's workspace (systemd 255.4-1ubuntu8.19 before and after, so no change of version; stand-ins for the engine) a re-exec of the manager left 21 of 21 units active and the twelve main processes in place, all nine sockets answered as before, and proxies started after it still joined their engine's namespace.
```

What the answer rests on.

- The dependency: the control fields of the binary packages in noble's indexes as the thread's workspace holds them (`libvirt-daemon-system-systemd` 10.0.0-2ubuntu8.19 depends on `systemd-container`; `systemd-container` 255.4-1ubuntu8.19 on `libsystemd-shared (= 255.4-1ubuntu8.19)`). The thread's own stand-in simulation shows the same eleven upgrades (`docs/runs/2026-11-21_T05/thread/plan_review/host_packages/host_simulation.txt`): libnss-systemd, libpam-systemd, libsystemd-shared, libsystemd0, libudev1, systemd, systemd-dev, systemd-resolved, systemd-sysv, systemd-timesyncd, udev.
- What the upgrade does: the maintainer scripts of the 8.19 packages as installed in the workspace: `systemd.postinst` lines 81 to 102 (the re-exec, the user managers' re-exec, `try-restart` of systemd-networkd and systemd-journald), `udev.postinst` lines 43 to 49 (the restart of systemd-udevd), `udev.triggers` (`activate-noawait update-initramfs`). needrestart: `installer/symbiont_install/apt.py` line 32. The changelog entry of 255.4-1ubuntu8.19 (2026-10-15): resolved's TCP reset loop, networkd's route MTU and a networkd segfault, the user journal on btrfs.
- The guards in the approved plan: its 4.10 (verify) and steps 36, 37, 49 and 68; phase 03's `check()` reads every initramfs image (`installer/symbiont_install/phases/p03_encryption.py` lines 43 to 51 and 212 to 238).
- The run: `docs/runs/2026-11-21_T05/thread/run_answers/reexec/` (the runner and its transcript, 03:28 UTC; the launcher, the units and the helpers are those of `plan_review/sockets/`). A consistency check: the same systemd version before and after, stand-ins for the engine, a private instance. It shows that a re-executed manager keeps the units, their processes and the shared namespaces, and that a proxy started afterwards joins its engine's namespace. It does not show the step from 8.18 to 8.19 on the box.

Erratum on the plan review: the stand-in simulations of round 1 already showed "11 upgraded", and the thread did not read which packages they were (P8 of the expectations file names only that nothing is removed and no kernel comes). R3 or R4 could have named the systemd upgrade. No effect on the box: the session's step 7 found it before run/all.
