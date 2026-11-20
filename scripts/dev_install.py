#!/usr/bin/env python3
# ruff: noqa: E501
# The step table below reproduces the approved T03 plan's `--list` line for line, so its lines keep
# their length; everything else in this file follows the 100-column rule by hand.
"""The dev driver of T03: symbiont-install phases 00 to 03 on the K9, over SSH from the dev qube.

Developer tool, standard library only (Python 3.12), built like ``scripts/bench_engine.py``:

- In the dev qube (the default role) it runs the committed step list (``STEP_TABLE``, printed by
  ``--list``), one ``ssh -o BatchMode=yes`` per step, with explicit return codes, and writes every
  fetched output, redacted, under ``docs/runs/<UTC date of the first step>_T03/`` with the command
  record ``commands.jsonl``. It never runs a command that is not a step of the list or one of the
  forms of the list's header. Originals stay outside the clone (``--fetched``).
- On the box, uploaded with the installer to ``/opt/symbiont/tree``, it is the box side
  (``box ...``): the digest of the tree, the dev ``config.json`` (mode 600, the appliance password
  generated on the box, never printed or fetched), the Wi-Fi merge, and ``show``/``run``, which
  mask the values of config.json (the admin password, the Wi-Fi password, the network's name)
  before any output leaves the box.
- In the qube with sudo, run by Max (``qube dhcp-discover``): one DHCPDISCOVER on the dev link; it
  configures nothing.

Nothing in this file names a machine: the three aliases are arguments without defaults, the login
and the host name are read from the box and masked, interface names come from the box.

Exit codes: 0 done (or stopped at ``--through``); 1 the box does not answer; 2 usage; 3 a stop
condition (the record and the message say which); 4 waiting for Max (the unlock, a cable, the
discover; then ``--resume``); 5 a lost connection in the middle of a step (``--resume``).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import io
import ipaddress
import json
import os
import re
import secrets
import shlex
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Protocol

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "installer"))

from symbiont_install import defaults  # noqa: E402

TREE = "/opt/symbiont/tree"
CONFIG = "/opt/symbiont/config.json"
REDACT_FILE = "/opt/symbiont/dev-redact.json"
STATE = defaults.STATE_DIR
FETCHED = "~/symbiont-archive/t03-fetched"
RUNS = REPO / "docs" / "runs"
UPLOADED = ("bootstrap.sh", "installer", "scripts/dev_install.py")

SSH_OPTIONS = (
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "-o",
    "ServerAliveInterval=15",
    "-o",
    "ServerAliveCountMax=4",
)
POLL_S = 15.0
LOST_AFTER_S = 600.0
UNLOCK_POLL_S = 10.0
UNLOCK_WAIT_S = 600.0
TIMEOUTS = {"ssh": 900.0, "upload": 600.0, "local": 120.0}

# The dev config's test values (no person, no machine).
DEV_CONFIG = {
    "server_name": "SymbiontOS dev",
    "admin_username": "researcher",
    "timezone": "UTC",
    "lan_iface": "auto",
    "wan_iface": "auto",
}

# --- the committed step list ------------------------------------------------------------------

LIST_HEADER = """\
dev_install.py: the T03 step list. Every command reaches the box as
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <alias> '<command>'
aliases: router = --host (symbiont-box), lan = --lan-host (symbiont-box-lan), unlock = --unlock-host (symbiont-box-unlock)
placeholders: @T@=/opt/symbiont/tree  @C@=/opt/symbiont/config.json  @S@=/var/lib/symbiont
              @B@=sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box
              @LAN@ and @WAN@ = the roles of @S@/network.json (read with @B@ show network)
              @UNIT@=symbiont-install-<slug>-<attempt>   @SINCE@ = the UTC time of ask/dhcp-discover
              @COMMIT@ = the working tree's commit (the tree must be clean)
start <p>: sudo -n systemd-run --quiet --unit=@UNIT@ -p RemainAfterExit=yes @T@/bootstrap.sh --config @C@ --phase <p>
           before it: @B@ show progress --count; then every 15 s: systemctl show -p ActiveState -p SubState -p ExecMainStatus @UNIT@
           after it: @B@ show progress --from <count>; @B@ show state; @B@ show network; @B@ run -- journalctl -u @UNIT@ -o cat --no-pager
           run/02 started on router polls lan first, then router; the first answer on lan makes lan the path of every later step;
           neither answering for 600 s is the stop "the box is lost" (exit 3)
hows: router, lan, unlock (ssh -v -o BatchMode=yes -o ConnectTimeout=5 -o PreferredAuthentications=none <unlock alias> true, every 10 s
      up to 600 s; only its "Server host key" line is kept), local (dev qube), max (a command Max runs in the qube; exit 4), ask (exit 4)
marks: read-only; writing:upload (/opt/symbiont/tree only); writing:config (/opt/symbiont/config.json only); writing:install (a phase
       of symbiont-install, with the changes the T03 plan names); writing:reboot; writing:repo (files in the clone)
redaction on fetch: the login and the host name as whole words; IPv4 except loopback, unspecified, netmasks, 192.0.2.0/24, the LAN
       subnet and package versions; IPv6 except ::1, :: and multicast; MACs and wlx names; every UUID; disk ids; the qube's home
"""

STEP_TABLE = """\

label                       mark             how     command
== part 1: the starting state (read-only) ==
probe/connect               read-only        router  true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id                    read-only        router  id
    expect: uid=<n>(<login>) ... sudo among the groups; fills the login for redaction
probe/hostname              read-only        router  hostname
    expect: one line; fills the host name for redaction; never written under the run folder
probe/uname                 read-only        router  uname -r
    expect: 7.0.0-43-generic (row k9_state_before_t03)
probe/os-release            read-only        router  cat /etc/os-release
    expect: VERSION="24.04.5 LTS (Noble Numbat)"; also the fixture
probe/packages              read-only        router  dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools wpasupplicant snapd ubuntu-server-minimal dnsmasq unbound nftables dropbear-initramfs cryptsetup-initramfs initramfs-tools netplan.io systemd-resolved cloud-init
    expect: the four of D42, snapd, cryptsetup-initramfs, initramfs-tools, netplan.io, systemd-resolved ii; wpasupplicant, dnsmasq, unbound, dropbear-initramfs not ii; exit 0 or 1
probe/sim-upgrade           read-only        router  apt-get -s upgrade --with-new-pkgs
    expect: Inst lines (29 upgradable on 2026-11-19; the lists may have moved), "0 to remove"; a Remv stops (exit 3)
probe/sim-install           read-only        router  apt-get -s install linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools wpasupplicant dnsmasq unbound nftables dropbear-initramfs
    expect: Inst wpasupplicant, dnsmasq, unbound, dropbear-initramfs (nftables if absent) and dependencies; "0 to remove"; a Remv stops (exit 3)
probe/sim-purge-snapd       read-only        router  apt-get -s purge snapd
    expect: Purg snapd, at most Remv/Purg ubuntu-server-minimal; any other removal stops (exit 3, a question to the thread)
probe/timers                read-only        router  systemctl list-timers --all --no-pager
    expect: apt-daily, apt-daily-upgrade, fwupd-refresh among them
probe/vgs                   read-only        router  sudo -n vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free
    expect: ubuntu-vg 996906369024, free 889532186624; also the fixture vgs_k9.json
probe/lvs-root              read-only        router  sudo -n lvs --reportformat json --units b --nosuffix -o vg_name,lv_name,lv_size "$(findmnt -no SOURCE /)"
    expect: ubuntu-lv 107374182400
probe/df-root               read-only        router  df -B1 -T /
    expect: ext4 on the root volume, about 105 GB
probe/links                 read-only        router  ip -br link
    expect: lo and two Ethernet ports UP, both LOWER_UP (router cable, dev-link cable); MACs redacted
probe/addr                  read-only        router  ip -br addr
    expect: the WAN port with its router-side address, the LAN port with fe80 only; addresses redacted
probe/route                 read-only        router  ip route show default
    expect: one line: default via <ipv4> dev <wan port> proto dhcp
probe/networkctl            read-only        router  networkctl --no-pager list
    expect: WAN routable configured; LAN without a lease (row k9_fresh_netplan)
probe/netplan-files         read-only        router  sudo -n ls -l /etc/netplan/
    expect: one installer file, mode -rw-------
probe/netplan-ethernets     read-only        router  sudo -n netplan get ethernets
    expect: both ports dhcp4: true (row k9_fresh_netplan); the ethernets subtree only
probe/cloud-init-net        read-only        router  sudo -n ls -l /etc/cloud/cloud.cfg.d/
    expect: file names and modes only (no content: 99-installer.cfg holds the login, R6 b); 90-installer-network.cfg or a disable file; reported
probe/wait-online-template  read-only        router  systemctl cat systemd-networkd-wait-online@.service
    expect: the template with ExecStart=... systemd-networkd-wait-online -i %i (R3); its absence stops the driver (exit 3, a question to the thread)
probe/resolv                read-only        router  ls -l /etc/resolv.conf; systemctl is-active systemd-resolved; systemctl is-enabled systemd-resolved
    expect: symlink to ../run/systemd/resolve/stub-resolv.conf; active; enabled
probe/listening             read-only        router  sudo -n ss -tulpn
    expect: sshd on 22, systemd-resolved on 53 of 127.0.0.53 and 127.0.0.54; addresses redacted
probe/sysctl                read-only        router  sysctl net.ipv4.ip_forward net.ipv4.conf.all.rp_filter net.ipv4.conf.default.rp_filter net.ipv4.conf.all.accept_redirects net.ipv4.conf.all.send_redirects
    expect: 0, 2, 2, 1, 1 (Ubuntu's defaults; reported)
probe/cpufreq               read-only        router  cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor /sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors
    expect: intel_pstate, powersave, "performance powersave"
probe/dri                   read-only        router  ls -l /dev/dri/; getent group render video
    expect: renderD128 group render, card group video; both groups exist
probe/kernels               read-only        router  ls /boot
    expect: vmlinuz and initrd.img of 6.8.0-149-generic and 7.0.0-43-generic
probe/nft                   read-only        router  sudo -n nft list ruleset
    expect: empty or Ubuntu's default; exit 0, or 1 or 127 if nftables is not installed
== part 1b: fixture captures (read-only; the commands of the fixtures README) ==
capture/lspci               read-only        router  lspci -nn
    expect: the Arc iGPU [8086:7d55], two RTL8125 [10ec:8125], the 990 PRO controller
capture/sys-class-net       read-only        router  ls -l /sys/class/net
    expect: enp...s0 twice and lo (names as the box gives them)
capture/sys-class-net-attrs read-only        router  for i in /sys/class/net/*/; do n=$(basename "$i"); echo "$n type=$(cat "$i/type") flags=$(cat "$i/flags") op=$(cat "$i/operstate") carrier=$(cat "$i/carrier" 2>&1) speed=$(cat "$i/speed" 2>&1) drv=$(basename "$(readlink -f "$i/device/driver")") sub=$(basename "$(readlink -f "$i/device/subsystem")") wireless=$(test -e "$i/wireless" && echo 1)"; done
    expect: one line per interface; r8169 on pci for both ports; no address is read
capture/free                read-only        router  free -b
    expect: Mem total near 100781694976 (row k9_mem_total)
capture/lsblk               read-only        router  lsblk -J -b -o NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,TRAN,RM,RO
    expect: one NVMe "Samsung SSD 990 PRO 1TB", crypt, lvm at / (row k9_fresh_disk_layout)
capture/vulkaninfo          read-only        router  sudo -n vulkaninfo --summary
    expect: GPU0 deviceID 0x7d55, Mesa 25.2.8 (row k9_hwe_stack); the two UUID lines redacted (as root, as the installer runs it)
capture/cpuinfo             read-only        router  cat /proc/cpuinfo
    expect: 18 processors, Intel(R) Core(TM) Ultra 5 125H, vmx
capture/proc-net-route      read-only        router  cat /proc/net/route
    expect: the default route on the WAN port; addresses replaced by 192.0.2.0/24 in the fixture
capture/ubuntu-sources      read-only        router  cat /etc/apt/sources.list.d/ubuntu.sources
    expect: deb822 stanzas; a mirror under ubuntu.com stays as captured; any other host stops local/fixtures with a question to the thread (A7)
== part 2: the tree, the config, the dry preflight ==
upload/tree                 writing:upload   router  sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py)
probe/tree                  read-only        router  @B@ tree-digest
    expect: the digest the driver computes from the same archive
config/write                writing:config   router  @B@ write-config
    expect: "config written, mode 600, unlock key ssh-ed25519"; no value printed (stdin: the unlock key's type and body)
dry/preflight               read-only        router  sudo -n @T@/bootstrap.sh --config @C@ --phase preflight --dry-run
    expect: JSON lines; every required check pass (ram 93.9 GiB against 89.0, disk with "extended", luks, nics with both ports); exit 0
local/compare-v1            writing:repo     local   compare-v1
    expect: (V1) key paths only in one side, type differences, hardware values that differ (no MAC, no login); written to the run folder
local/fixtures              writing:repo     local   fixtures
    expect: git diff --stat lists the fixture files and the README; an apt source host outside ubuntu.com stops here (exit 3, A7)
== part 3: phases 00 and 01 (router, detached) ==
run/00                      writing:install  router  start 00
    expect: exit 0; 00_preflight done; hardware.json written (never fetched)
run/01                      writing:install  router  start 01
    expect: exit 0; steps dpkg-repair to root-volume, verify, done; final data: packages with versions, reboot_required (lasting: packages, the snapd purge, the root volume)
probe/after-01              read-only        router  dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools wpasupplicant snapd ubuntu-server-minimal; sysctl net.ipv4.ip_forward; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; id symbiont-llm; sudo -n vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free; sudo -n lvs --reportformat json --units b --nosuffix -o lv_name,lv_size; df -B1 -T /
    expect: the five ii, snapd and ubuntu-server-minimal not installed; 1; performance on 18 lines; groups render and video; vg_free 0; lv_size 996906369024; ext4 about 981 GB
probe/sim-autoremove        read-only        router  apt-get -s autoremove
    expect: reported (R6 d); a Remv of a package the product needs (cryptsetup, cryptsetup-initramfs, lvm2 or apparmor among them) is a finding for the thread; nothing is removed
== part 4: phase 02 (detached; the path can change) ==
run/02                      writing:install  router  start 02
    expect: exit 0; roles lan and wan; neither alias answering for 600 s is the stop "the box is lost" (exit 3)
probe/router-after-02       read-only        router  true
    expect: exit 0 (SSH on the WAN side, O11); reported once
probe/lan-addr              read-only        lan     ip -br addr show @LAN@; networkctl --no-pager list; sudo -n networkctl --no-pager cat "@@LAN@"
    expect: the LAN address of lan_subnet; LAN and WAN routable; netplan's .network for the LAN (root-only, so sudo) with the drop-in ConfigureWithoutCarrier=yes
probe/services              read-only        lan     systemctl is-active dnsmasq unbound nftables; systemctl is-enabled dnsmasq unbound nftables systemd-resolved; systemctl is-active systemd-resolved
    expect: active x3; enabled x3, masked; inactive
probe/resolver              read-only        lan     ls -l /etc/resolv.conf; lsattr /etc/resolv.conf; cat /etc/resolv.conf; getent ahostsv4 github.com
    expect: a regular file with the i flag, nameserver 127.0.0.1; addresses (redacted): the name resolves
probe/sockets               read-only        lan     sudo -n ss -ulpn
    expect: dnsmasq on port 53 of the LAN address and of 127.0.0.1, and on port 67; unbound on 127.0.0.1:5353
probe/ruleset               read-only        lan     sudo -n nft list table inet symbiont
    expect: input, forward, postrouting as rendered
probe/route-02              read-only        lan     ip route show default
    expect: one line: default via <ipv4> dev @WAN@
probe/dnsmasq-start         read-only        lan     sudo -n journalctl -u dnsmasq -o cat --no-pager -n 30
    expect: the DHCP range of the pool with lease time 1d; reported
probe/backup                read-only        lan     sudo -n ls -l @S@/network-backup/
    expect: the installer's netplan file, kept
ask/dhcp-discover           read-only        max     sudo python3 -I scripts/dev_install.py qube dhcp-discover --iface <dev-link interface>
    expect: one DHCPDISCOVER sent; "offer of <address> from <address>" or "no offer seen in the qube"; no address, route or file changed in the qube
probe/dnsmasq-offer         read-only        lan     sudo -n journalctl -u dnsmasq -o cat --no-pager --since '@SINCE@'
    expect: DHCPDISCOVER(@LAN@) <mac> and DHCPOFFER(@LAN@) <an address of the pool> <mac>; MACs redacted
== split point (fallback of the handoff): everything below moves to a second session ==
== part 5: phase 03 and the second run (lan) ==
run/03                      writing:install  lan     start 03
    expect: exit 0; final data: three host-key fingerprints, the IP line, port 22
probe/initramfs             read-only        lan     for k in /boot/initrd.img-*; do echo "$k"; sudo -n lsinitramfs "$k" | grep -E 'dropbear|authorized_keys|conf.d/symbiont-unlock|init-bottom/symbiont-netplan|cryptroot-unlock|net-setup-link|99-default.link'; done
    expect: every kernel lists all seven kinds (the images are root-only, UMASK=0077, R6 a)
run/all                     writing:install  lan     start all
    expect: exit 1: 00 done, 01 to 03 "already in place, nothing to do", 04 failed "not implemented yet (phase 04_engine is implemented in S4)"
== part 6: the reboot and the unlock ==
box/reboot                  writing:reboot   lan     sudo -n systemctl reboot
    expect: sent once, whatever ssh returns
wait/unlock                 read-only        unlock  true
    expect: "Server host key: <type> SHA256:<fp>", exit 255 (no authentication, nothing runs); equal to phase 03's fingerprint of that type, else a stop (C6); then exit 4: Max unlocks from his own terminal, then --resume
wait/lan                    read-only        lan     true
    expect: exit 0 (every 10 s, up to 600 s after --resume)
probe/after-boot            read-only        lan     uname -r; systemd-analyze; systemd-analyze blame --no-pager; systemctl show -p ActiveState -p Result -p ConditionResult systemd-networkd-wait-online.service
    expect: the kernel booted (after the upgrade possibly newer than 7.0.0-43); systemd-networkd-wait-online.service absent from blame or skipped (R2); reported
probe/after-boot-net        read-only        lan     ip route show default; ls /run/netplan/; getent ahostsv4 github.com; ip -br addr show @LAN@; networkctl --no-pager list
    expect: one line, on @WAN@ (R1 d); no file for the LAN in /run/netplan (the directory may be absent); addresses (redacted); the LAN address after the handover
probe/after-boot-services   read-only        lan     systemctl is-active dnsmasq unbound nftables; sudo -n ss -ulpn; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor; sysctl net.ipv4.ip_forward
    expect: active three times; dnsmasq on port 53 of the LAN address and of 127.0.0.1 and on port 67; unbound on 127.0.0.1:5353 (R3); performance and 1 (reported)
probe/after-boot-state      read-only        lan     sudo -n lvs --reportformat json --units b --nosuffix -o lv_name,lv_size; df -B1 -T /; sudo -n nft list table inet symbiont
    expect: the extended volume; the ruleset loaded at boot
run/all-after-boot          writing:install  lan     start all
    expect: as run/all
== part 7: Wi-Fi as the only uplink (D40) ==
ask/wifi                    read-only        ask     Max: pull the WAN cable, plug the Wi-Fi adapter in, then run --resume
    expect: exit 4
probe/wifi-adapter          read-only        lan     ip -br link; ls -l /sys/class/net/
    expect: a USB wireless interface (its MAC-based name redacted); the WAN port NO-CARRIER
config/merge-wifi           writing:config   lan     @B@ merge-wifi
    expect: "wifi key merged" (no value); exit 2 = not the agreed JSON form (message names no value) (stdin: the Wi-Fi file)
run/02-wifi                 writing:install  lan     start 02
    expect: exit 0; roles: wan symwifi0 (wifi), lan unchanged; no lease within 90 s is the stop of the handoff
probe/wifi-rename           read-only        lan     @B@ run -- ip -br link; @B@ run -- sh -c 'for i in /sys/class/net/*; do echo "$(basename "$i") assign=$(cat "$i/name_assign_type" 2>&1) flags=$(cat "$i/flags") drv=$(basename "$(readlink -f "$i/device/driver")")"; done'; @B@ run -- sh -c 'for w in /sys/class/net/*/wireless; do udevadm info -q property "${w%/wireless}" | grep -E "^(INTERFACE|ID_NET_NAME|ID_NET_LINK_FILE|ID_RENAMING|ID_NET_DRIVER)="; done'; @B@ run -- sh -c 'journalctl -k -b -o cat --no-pager | grep -E "renamed|symwifi"'; @B@ run -- journalctl -u systemd-udevd -b -o cat --no-pager -n 40
    expect: reported (added after run/02-wifi stopped at wifi-link, 2026-11-20): each interface's name, name_assign_type, flags and driver; the adapter's udev properties (no serial: ID_SERIAL is not printed); the kernel's rename lines and udevd's messages of this boot; nothing changes
probe/wifi-route           read-only        lan     @B@ run -- ip route show default
    expect: default via <ipv4> dev symwifi0
probe/wifi-resolve          read-only        lan     @B@ run -- getent ahostsv4 github.com
    expect: addresses (redacted): resolved over Wi-Fi
probe/wifi-links            read-only        lan     @B@ run -- ip -br addr; @B@ run -- networkctl --no-pager list
    expect: symwifi0 routable
run/all-wifi                writing:install  lan     start all
    expect: exit 1: 00 done (internet over Wi-Fi), 01 to 03 already in place, 04 not implemented
== part 8: back to the cable ==
ask/cable                   read-only        ask     Max: put the WAN cable back, unplug the Wi-Fi adapter, then run --resume
    expect: exit 4
config/drop-wifi            writing:config   lan     @B@ drop-wifi
    expect: "wifi key removed"
run/02-cable                writing:install  lan     start 02
    expect: exit 0; wan the wired port; the .link file removed
probe/cable-route           read-only        lan     @B@ run -- ip route show default; @B@ run -- ip -br addr; @B@ run -- networkctl --no-pager list
    expect: one line: default via <ipv4> dev the wired WAN port
probe/netplan-dirs          read-only        lan     @B@ run -- ls /etc/netplan /run/netplan
    expect: the two symbiont files in /etc/netplan; no wpa file in /run/netplan, which may be absent; exit 0 or 2
run/all-cable               writing:install  lan     start all
    expect: exit 1 at 04; 00 to 03 done. T04 meets the box here
local/record                writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
"""

MARKS = (
    "read-only",
    "writing:upload",
    "writing:config",
    "writing:install",
    "writing:reboot",
    "writing:repo",
)
HOWS = ("router", "lan", "unlock", "local", "max", "ask")
SPLIT_MARKER = "split point"
NO_OUTPUT = {"probe/hostname"}
# Exit codes that are the expected answer of a step; every other code stops the driver (exit 3).
CODES: dict[str, tuple[int, ...]] = {
    "probe/packages": (0, 1),
    "probe/nft": (0, 1, 127),
    "probe/services": (0, 1, 3),
    "probe/initramfs": (0, 1),
    "probe/after-boot-net": (0, 1, 2),
    "probe/netplan-dirs": (0, 2),
    "box/reboot": (0, 255),
    "wait/unlock": (255,),
    "config/merge-wifi": (0,),
}
ALL_RUN = re.compile(r"^run/all")
STDIN_STEPS = {
    "upload/tree": "archive",
    "config/write": "unlock key",
    "config/merge-wifi": "wifi file",
}


@dataclass(frozen=True)
class Step:
    label: str
    mark: str
    how: str
    command: str
    expect: str
    section: str
    index: int

    @property
    def slug(self) -> str:
        return self.label.replace("/", "-")

    @property
    def phase(self) -> str | None:
        """The ``--phase`` of a ``start`` step."""
        m = re.fullmatch(r"start (\S+)", self.command)
        return m.group(1) if m else None


def parse_table(text: str) -> tuple[Step, ...]:
    steps: list[Step] = []
    section = ""
    pending: list[str] | None = None
    for line in text.splitlines():
        if not line.strip() or line.startswith("label "):
            continue
        if line.startswith("== "):
            section = line.strip("= ").strip()
            continue
        if line.startswith("    expect: "):
            if pending is None:
                raise ValueError(f"expect line without a step: {line!r}")
            label, mark, how, command = pending
            steps.append(Step(label, mark, how, command, line[12:], section, len(steps)))
            pending = None
            continue
        fields = line.split(None, 3)
        if len(fields) != 4 or fields[1] not in MARKS or fields[2] not in HOWS:
            raise ValueError(f"bad step line: {line!r}")
        pending = fields
    if pending is not None:
        raise ValueError("a step without an expect line")
    return tuple(steps)


STEPS = parse_table(STEP_TABLE)
STEP_BY_LABEL = {s.label: s for s in STEPS}


def list_lines() -> list[str]:
    return LIST_HEADER.rstrip("\n").split("\n") + STEP_TABLE.rstrip("\n").split("\n")


BOX = f"sudo -n python3 -I {TREE}/scripts/dev_install.py box"
PLACEHOLDERS = {"@T@": TREE, "@C@": CONFIG, "@S@": STATE, "@B@": BOX}


def fill(command: str, values: dict[str, str]) -> str:
    for key, value in PLACEHOLDERS.items():
        command = command.replace(key, value)
    for key in ("LAN", "WAN", "UNIT", "SINCE"):
        if f"@{key}@" in command:
            if key not in values:
                raise KeyError(f"@{key}@ has no value yet")
            command = command.replace(f"@{key}@", values[key])
    return command


def start_command(phase: str, unit: str) -> str:
    return (
        f"sudo -n systemd-run --quiet --unit={unit} -p RemainAfterExit=yes "
        f"{TREE}/bootstrap.sh --config {CONFIG} --phase {phase}"
    )


def poll_command(unit: str) -> str:
    return f"systemctl show -p ActiveState -p SubState -p ExecMainStatus {unit}"


def fetch_commands(unit: str, since: int) -> dict[str, str]:
    return {
        "progress": f"{BOX} show progress --from {since}",
        "state": f"{BOX} show state",
        "network": f"{BOX} show network",
        "journal": f"{BOX} run -- journalctl -u {unit} -o cat --no-pager",
    }


COUNT_COMMAND = f"{BOX} show progress --count"


def ssh_argv(alias: str, command: str) -> list[str]:
    return ["ssh", *SSH_OPTIONS, alias, command]


def unlock_argv(alias: str) -> list[str]:
    return [
        "ssh",
        "-v",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=5",
        "-o",
        "PreferredAuthentications=none",
        alias,
        "true",
    ]


# --- redaction on fetch (R7) ------------------------------------------------------------------

MAC_RE = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
KEPT_MACS = {"ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"}
WLX_RE = re.compile(r"\bwlx[0-9a-f]{12}\b")
UUID_RE = re.compile(
    r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f])"
)
DISK_ID_FORMS = (
    (re.compile(r"(/dev/disk/by-id/dm-uuid-)[A-Za-z0-9][A-Za-z0-9._:+-]*"), r"\1<id>"),
    (re.compile(r"(/dev/disk/by-uuid/)[A-Za-z0-9][A-Za-z0-9-]*"), r"\1<uuid>"),
    (re.compile(r"(?<![a-z])(UUID=)(?:\"[^\"\s]*\"|[A-Za-z0-9][A-Za-z0-9-]*)"), r"\1<uuid>"),
    # systemd's unit names escape "-" inside a path component as \x2d (systemd-escape(1)):
    # systemd-fsck@dev-disk-by\x2duuid-<id>.service in systemd-analyze blame
    (
        re.compile(r"(dev-disk-by\\x2d(?:uuid|partuuid|id)-)(?:[A-Za-z0-9_:+]|\\x[0-9A-Fa-f]{2})+"),
        r"\1<id>",
    ),
)
_EDGE = r"[\w.+~-]"
IPV4_RE = re.compile(
    rf"(?<!{_EDGE})(?P<addr>\d{{1,3}}(?:\.\d{{1,3}}){{3}})(?P<pfx>/\d{{1,2}})?(?!{_EDGE}|\.)"
)
IPV6_RE = re.compile(
    r"(?<![\w.+~:-])\[?(?P<addr>(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?P<zone>%[\w.-]+)?\]?(?P<pfx>/\d{1,3})?(?![\w.+~:-])"
)
APT_LINE = re.compile(
    r"^(?:Inst|Remv|Purg|Conf|Setting up|Unpacking|Preparing to unpack|Selecting|Removing|Purging) "
)
DPKG_QUERY_LINE = re.compile(r"^[a-z0-9][a-z0-9+.:-]* (?P<ver>\S+) [a-zA-Z ]{2,3}\s*$")
DOC_NET = ipaddress.IPv4Network("192.0.2.0/24")


def _netmask(addr: ipaddress.IPv4Address) -> bool:
    value = int(addr)
    return value != 0 and (value | (value - 1)) == 0xFFFFFFFF if value & 0x80000000 else False


CONFORMANCE = re.compile(r"\s*conformanceVersion = $")


def version_position(line: str, start: int, end: int) -> bool:
    """R7 a: an IPv4-shaped token where apt or dpkg print a package version, or vulkaninfo the
    version of the conformance test suite (T02's finding F1)."""
    before = line[:start]
    after = line[end:]
    if CONFORMANCE.fullmatch(before):
        return True
    if APT_LINE.match(line) and (before.endswith(("(", "[", "_")) or after.startswith("_")):
        return True
    m = DPKG_QUERY_LINE.match(line)
    return bool(m and m.start("ver") == start)


def redact_text(
    text: str,
    *,
    login: str | None = None,
    host: str | None = None,
    home: str | None = None,
    lan_subnet: str = defaults.LAN_SUBNET,
) -> str:
    lan = ipaddress.IPv4Network(lan_subnet)
    if home:
        text = text.replace(home, "~")
    for pattern, repl in DISK_ID_FORMS:
        text = pattern.sub(repl, text)
    text = UUID_RE.sub("<uuid>", text)
    for name, mask in ((login, "<login>"), (host, "<host>")):
        if name:
            text = re.sub(rf"(?<![0-9A-Za-z_]){re.escape(name)}(?![0-9A-Za-z_])", mask, text)
    text = WLX_RE.sub("wlx<mac>", text)
    text = MAC_RE.sub(lambda m: m.group(0) if m.group(0).lower() in KEPT_MACS else "<mac>", text)
    out_lines = []
    for line in text.split("\n"):

        def v4(m: re.Match[str], line: str = line) -> str:
            try:
                addr = ipaddress.IPv4Address(m.group("addr"))
            except ValueError:
                return m.group(0)
            if version_position(line, m.start("addr"), m.end("addr")):
                return m.group(0)
            if addr.is_loopback or addr.is_unspecified or addr in DOC_NET or addr in lan:
                return m.group(0)
            if _netmask(addr) or addr.is_multicast or str(addr) == "255.255.255.255":
                return m.group(0)
            return "<ipv4>" + (m.group("pfx") or "")

        line = IPV4_RE.sub(v4, line)

        def v6(m: re.Match[str]) -> str:
            try:
                addr = ipaddress.IPv6Address(m.group("addr"))
            except ValueError:
                return m.group(0)
            if addr.is_loopback or addr.is_unspecified or addr.is_multicast:
                return m.group(0)
            return "<ipv6>"

        out_lines.append(IPV6_RE.sub(v6, line))
    return "\n".join(out_lines)


def redact_route(text: str) -> str:
    """/proc/net/route prints addresses as hex: every destination and gateway but 0.0.0.0, the
    loopback, link-local and the LAN subnet becomes <ipv4>; masks and the header stay."""
    lan = ipaddress.IPv4Network(defaults.LAN_SUBNET)
    out = []
    for i, line in enumerate(text.splitlines()):
        fields = line.split("\t")
        if i > 0 and len(fields) > 7:
            for j in (1, 2):
                token = fields[j].strip()
                if re.fullmatch(r"[0-9A-Fa-f]{8}", token):
                    addr = ipaddress.IPv4Address(bytes(reversed(bytes.fromhex(token))))
                    if int(addr) and not (addr.is_loopback or addr.is_link_local or addr in lan):
                        fields[j] = "<ipv4>"
        out.append("\t".join(fields))
    return "\n".join(out) + "\n"


SHAPERS: dict[str, Callable[[str], str]] = {"capture/proc-net-route": redact_route}


def redact_progress(text: str, **names: Any) -> str:
    """progress.jsonl: every string redacted, except the package versions of the data (R7 a)."""
    out = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            out.append(redact_text(line, **names))
            continue

        def walk(node: Any, keep: bool = False) -> Any:
            if isinstance(node, str):
                return node if keep else redact_text(node, **names)
            if isinstance(node, list):
                return [walk(v, keep) for v in node]
            if isinstance(node, dict):
                return {
                    redact_text(str(k), **names): walk(v, keep or k in ("packages", "named"))
                    for k, v in node.items()
                }
            return node

        out.append(json.dumps(walk(event), ensure_ascii=True, separators=(",", ":")))
    return "\n".join(out) + ("\n" if out else "")


# --- running commands -------------------------------------------------------------------------


@dataclass
class Result:
    returncode: int
    stdout: bytes = b""
    stderr: bytes = b""
    duration: float = 0.0
    timed_out: bool = False


class Runner(Protocol):
    def run(
        self, argv: list[str], timeout: float, stdin: bytes | IO[bytes] | None = None
    ) -> Result: ...


class SubprocessRunner:
    """argv lists only, its own session, LC_ALL=C, explicit return codes; stdin bytes or a file."""

    def run(
        self, argv: list[str], timeout: float, stdin: bytes | IO[bytes] | None = None
    ) -> Result:
        env = dict(os.environ)
        env["LC_ALL"] = "C"
        start = time.monotonic()
        if stdin is None or isinstance(stdin, bytes):
            pipe: Any = subprocess.PIPE if isinstance(stdin, bytes) else subprocess.DEVNULL
        else:
            pipe = stdin  # an open file: the child reads it, this process never does
        try:
            proc = subprocess.Popen(
                argv,
                stdin=pipe,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                start_new_session=True,
            )
        except FileNotFoundError as exc:
            return Result(127, b"", str(exc).encode(), time.monotonic() - start)
        try:
            out, err = proc.communicate(
                input=stdin if isinstance(stdin, bytes) else None, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, err = proc.communicate()
            return Result(proc.returncode, out, err, time.monotonic() - start, timed_out=True)
        return Result(proc.returncode, out, err, time.monotonic() - start)


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Stop(Exception):
    def __init__(self, message: str, code: int = 3) -> None:
        super().__init__(message)
        self.code = code


# --- the driver in the dev qube ----------------------------------------------------------------


class Driver:
    def __init__(
        self,
        *,
        host: str,
        lan_host: str,
        unlock_host: str,
        runner: Runner,
        unlock_key: Path | None = None,
        wifi_file: Path | None = None,
        out_root: Path = RUNS,
        fetched: Path | None = None,
        clock: Callable[[], dt.datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        say: Callable[[str], None] = print,
        home: str | None = None,
        repo: Path = REPO,
    ) -> None:
        self.aliases = {"router": host, "lan": lan_host, "unlock": unlock_host}
        self.runner = runner
        self.unlock_key = unlock_key
        self.wifi_file = wifi_file
        self.out_root = out_root
        self.fetched = fetched or Path(FETCHED).expanduser()
        self.clock = clock
        self.sleep = sleep
        self.monotonic = monotonic
        self.say = say
        self.home = home if home is not None else str(Path.home())
        self.repo = repo
        self.state_path = self.fetched / "state.json"
        self.state: dict[str, Any] = {"done": [], "attempts": {}, "values": {}, "path": "router"}
        if self.state_path.exists():
            self.state.update(json.loads(self.state_path.read_text()))

    # -- state and record --

    @property
    def values(self) -> dict[str, str]:
        return self.state["values"]

    def save(self) -> None:
        self.fetched.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.fetched, 0o700)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1, sort_keys=True))
        os.chmod(tmp, 0o600)
        tmp.replace(self.state_path)

    @property
    def out(self) -> Path:
        if "DATE" not in self.values:
            self.values["DATE"] = self.clock().strftime("%Y-%m-%d")
        return self.out_root / f"{self.values['DATE']}_T03"

    def record(
        self,
        st: Step,
        attempt: int,
        command: str,
        code: int | None,
        duration: float,
        outputs: dict[str, str],
        status: str,
    ) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        entry = {
            "time": self.clock().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "label": st.label,
            "mark": st.mark,
            "how": st.how,
            "path": self.how(st) if st.how in ("router", "lan") else st.how,
            "attempt": attempt,
            "command": command,
            "exit": code,
            "duration_s": round(duration, 1),
            "outputs": outputs,
            "status": status,
        }
        with (self.out / "commands.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    def names(self) -> dict[str, Any]:
        return {
            "login": self.values.get("USER"),
            "host": self.values.get("HOST"),
            "home": self.home,
        }

    def write(
        self, st: Step, attempt: int, part: str, data: bytes, *, progress: bool = False
    ) -> dict[str, str]:
        """Keep the original outside the clone; write the redacted form under the run folder."""
        if st.label in NO_OUTPUT or not data:
            return {}
        original = self.fetched / st.slug / str(attempt) / part
        original.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        original.write_bytes(data)
        text = data.decode("utf-8", "replace")
        if part == "stdout" and st.label in SHAPERS:
            text = SHAPERS[st.label](text)
        text = (
            redact_progress(text, **self.names()) if progress else redact_text(text, **self.names())
        )
        suffix = "" if attempt == 1 else f".a{attempt}"
        name = f"{st.slug}{suffix}.{part}.txt" if part != "stdout" else f"{st.slug}{suffix}.txt"
        path = self.out / name
        self.out.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return {name: hashlib.sha256(path.read_bytes()).hexdigest()}

    # -- running --

    def ssh(
        self,
        how: str,
        command: str,
        stdin: bytes | IO[bytes] | None = None,
        timeout: float = TIMEOUTS["ssh"],
    ) -> Result:
        return self.runner.run(ssh_argv(self.aliases[how], command), timeout, stdin=stdin)

    def local(self, argv: list[str], stdin: bytes | None = None) -> Result:
        return self.runner.run(argv, TIMEOUTS["local"], stdin=stdin)

    def how(self, st: Step) -> str:
        """After phase 02 the LAN alias is the path of every step (the router side once more)."""
        if (
            st.how == "router"
            and self.state["path"] == "lan"
            and st.label != "probe/router-after-02"
        ):
            return "lan"
        return st.how

    def steps_from(self, resume: bool) -> list[Step]:
        if not resume:
            return list(STEPS)
        done = set(self.state["done"])
        return [s for s in STEPS if s.label not in done]

    def run(
        self, *, resume: bool = False, through: str | None = None, only: str | None = None
    ) -> int:
        for name, label in (("--through", through), ("--only", only)):
            if label is not None and label not in STEP_BY_LABEL:
                self.say(f"{name}: unknown step {label}")
                return 2
        # --only runs one step of the list again (after a fix: upload/tree with the new commit).
        steps = [STEP_BY_LABEL[only]] if only else self.steps_from(resume)
        try:
            for st in steps:
                self.step(st)
                if st.label not in self.state["done"]:
                    self.state["done"].append(st.label)
                self.save()
                if st.how in ("ask", "max") or st.label == "wait/unlock":
                    return 4
                if through == st.label:
                    self.say(f"stopped after {st.label} (--through)")
                    return 0
        except Stop as stop:
            self.save()
            self.say(f"stop: {stop}")
            return stop.code
        self.say("all steps done")
        return 0

    def step(self, st: Step) -> None:
        attempt = self.state["attempts"].get(st.label, 0) + 1
        self.state["attempts"][st.label] = attempt
        self.say(f"-> {st.label} ({st.mark})")
        if st.how == "ask":
            self.record(st, attempt, st.command, None, 0.0, {}, "asked")
            self.say(st.command)
            return
        if st.how == "max":
            self.values["SINCE"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
            self.record(st, attempt, st.command, None, 0.0, {}, "asked")
            self.say(f"Max: run in the qube from the clone: {st.command}; then --resume")
            return
        if st.how == "local":
            getattr(self, "local_" + st.command.replace("-", "_"))(st, attempt)
            return
        if st.how == "unlock":
            self.wait_unlock(st, attempt)
            return
        if st.label == "wait/lan":
            self.wait_lan(st, attempt)
            return
        if st.phase is not None:
            self.run_phase(st, attempt)
            return
        try:
            command = fill(st.command, self.values)
        except KeyError as exc:
            raise Stop(f"{st.label}: {exc.args[0]}") from None
        stdin = self.stdin_for(st)
        try:
            result = self.ssh(self.how(st), command, stdin=stdin)
        finally:
            if hasattr(stdin, "close"):
                stdin.close()
        self.learn(st, result)  # the login and the host name before anything is written
        outputs = self.write(st, attempt, "stdout", result.stdout)
        outputs |= self.write(st, attempt, "stderr", result.stderr)
        codes = CODES.get(st.label, (0,))
        status = "done" if result.returncode in codes else "failed"
        if st.label in STDIN_STEPS:  # what went on stdin, never its content
            note = STDIN_STEPS[st.label]
            if note == "archive":
                note = f"git archive {self.values['COMMIT']} {' '.join(UPLOADED)}"
            command = f"{command}  (stdin: {note})"
        self.record(st, attempt, command, result.returncode, result.duration, outputs, status)
        if result.returncode == 255 and 255 not in codes:
            if st.label == "probe/connect":
                raise Stop("the box does not answer over " + self.aliases["router"], 1)
            raise Stop(f"{st.label}: the connection was lost; run --resume", 5)
        if status != "done":
            raise Stop(f"{st.label} exited {result.returncode}; expected {codes}")
        self.after(st, result)

    def stdin_for(self, st: Step) -> bytes | IO[bytes] | None:
        kind = STDIN_STEPS.get(st.label)
        if kind == "archive":
            return self.archive()[0]
        if kind == "unlock key":
            if self.unlock_key is None:
                raise Stop("config/write needs --unlock-key", 2)
            return self.key_line().encode() + b"\n"
        if kind == "wifi file":
            if self.wifi_file is None:
                raise Stop("config/merge-wifi needs --wifi-file", 2)
            return open(self.wifi_file, "rb")  # noqa: SIM115 - the child reads it; closed after
        return None

    def key_line(self) -> str:
        from symbiont_install.sshkey import PublicKeyError, parse_public_key

        try:
            key = parse_public_key(self.unlock_key.read_text(encoding="utf-8"))
        except (OSError, PublicKeyError) as exc:
            raise Stop(f"--unlock-key is not a public key the installer accepts: {exc}", 2) from exc
        return key.line()  # its comment is dropped

    # -- the archive of the working tree --

    def commit(self) -> str:
        # The uploaded paths must equal the commit; the run folder may be uncommitted meanwhile.
        status = self.local(["git", "-C", str(self.repo), "status", "--porcelain", "--", *UPLOADED])
        if status.returncode != 0 or status.stdout.strip():
            raise Stop("the uploaded paths differ from the commit; commit first", 3)
        head = self.local(["git", "-C", str(self.repo), "rev-parse", "HEAD"])
        return head.stdout.decode().strip()

    def archive(self) -> tuple[bytes, str]:
        commit = self.commit()
        self.values["COMMIT"] = commit
        result = self.local(
            ["git", "-C", str(self.repo), "archive", "--format=tar", commit, *UPLOADED]
        )
        if result.returncode != 0:
            raise Stop("git archive failed", 3)
        return result.stdout, tar_digest(result.stdout)

    # -- after a step: values and stop conditions --

    def learn(self, st: Step, result: Result) -> None:
        text = result.stdout.decode("utf-8", "replace")
        if st.label == "probe/id":
            m = re.search(r"uid=\d+\(([^)]+)\)", text)
            if m:
                self.values["USER"] = m.group(1)
        elif st.label == "probe/hostname" and text.strip():
            self.values["HOST"] = text.strip()

    def after(self, st: Step, result: Result) -> None:
        text = result.stdout.decode("utf-8", "replace")
        if st.label in ("probe/sim-upgrade", "probe/sim-install"):
            removals = sim_removals(text)
            if removals:
                raise Stop(f"{st.label}: the simulation would remove {', '.join(removals)}")
        elif st.label == "probe/sim-purge-snapd":
            unnamed = [r for r in sim_removals(text) if r not in ("snapd", "ubuntu-server-minimal")]
            if unnamed:
                raise Stop(
                    f"purging snapd would also remove {', '.join(unnamed)}: a question to the thread"
                )
        elif st.label == "probe/tree":
            expected = self.archive()[1]
            if text.strip() != expected:
                raise Stop("the tree on the box differs from the archive of the commit")
        elif st.label == "capture/ubuntu-sources":
            hosts = apt_hosts(text)
            others = sorted(
                h for h in hosts if not (h == "ubuntu.com" or h.endswith(".ubuntu.com"))
            )
            self.values["FOREIGN_MIRRORS"] = ",".join(others)

    # -- phases --

    def run_phase(self, st: Step, attempt: int) -> None:
        unit = f"symbiont-install-{st.slug.removeprefix('run-')}-{attempt}"
        self.values["UNIT"] = unit
        how = self.how(st)
        count = self.ssh(how, COUNT_COMMAND)
        if count.returncode != 0:
            raise Stop(
                f"{st.label}: cannot read the progress file's length (exit {count.returncode})", 5
            )
        since = int(count.stdout.decode().strip() or "0")
        command = start_command(st.phase, unit)
        started = self.ssh(how, command)
        self.record(
            st,
            attempt,
            command,
            started.returncode,
            started.duration,
            {},
            "started" if started.returncode == 0 else "failed",
        )
        if started.returncode != 0:
            raise Stop(f"{st.label}: the unit did not start (exit {started.returncode})")
        status = self.poll(st, unit, how)
        outputs: dict[str, str] = {}
        fetched = {}
        for part, cmd in fetch_commands(unit, since).items():
            res = self.ssh(self.state["path"] if how == "router" else how, cmd)
            fetched[part] = res
            outputs |= self.write(st, attempt, part, res.stdout, progress=part == "progress")
        code = int(status.get("ExecMainStatus", "-1") or -1)
        events = [
            json.loads(line)
            for line in fetched["progress"].stdout.decode().splitlines()
            if line.strip()
        ]
        verdict = phase_verdict(st, code, events)
        self.record(
            st,
            attempt,
            poll_command(unit),
            code,
            0.0,
            outputs,
            "done" if verdict is None else "failed",
        )
        self.take_values(st, fetched, events)
        if verdict is not None:
            raise Stop(f"{st.label}: {verdict}")

    def poll(self, st: Step, unit: str, how: str) -> dict[str, str]:
        cmd = poll_command(unit)
        silent_since: float | None = None
        while True:
            paths = (
                ["lan", "router"]
                if st.label == "run/02" and self.state["path"] == "router"
                else [self.state["path"] if how == "router" else how]
            )
            answered = None
            for path in paths:
                res = self.ssh(path, cmd, timeout=60)
                if res.returncode == 0:
                    answered = (path, res)
                    break
            if answered is None:
                now = self.monotonic()
                silent_since = silent_since if silent_since is not None else now
                if now - silent_since >= LOST_AFTER_S:
                    raise Stop(
                        f"{st.label}: the box answered on neither path for {LOST_AFTER_S:.0f} s: "
                        "it counts as lost; Max restores the network at its keyboard (the block of the plan)"
                    )
                self.sleep(POLL_S)
                continue
            silent_since = None
            path, res = answered
            if path == "lan" and self.state["path"] != "lan":
                self.state["path"] = "lan"
                self.save()
                self.say("the LAN alias answers: it is the path of every later step")
            fields = dict(
                line.split("=", 1) for line in res.stdout.decode().splitlines() if "=" in line
            )
            if fields.get("SubState") not in ("running", "start") and fields.get(
                "ActiveState"
            ) not in ("activating", "reloading"):
                return fields
            self.sleep(POLL_S)

    def take_values(
        self, st: Step, fetched: dict[str, Result], events: list[dict[str, Any]]
    ) -> None:
        with contextlib.suppress(json.JSONDecodeError, KeyError, TypeError):
            roles = json.loads(fetched["network"].stdout.decode() or "null")
            if roles:
                self.values["LAN"], self.values["WAN"] = roles["lan"], roles["wan"]
        for event in events:
            if (
                event.get("phase") == "03_encryption"
                and event.get("step") is None
                and event.get("data")
            ):
                keys = event["data"].get("host_keys") or []
                if keys:
                    self.state["fingerprints"] = {k["type"]: k["fingerprint"] for k in keys}

    # -- the reboot --

    def wait_unlock(self, st: Step, attempt: int) -> None:
        """Wait for the initramfs's host key. Right after the reboot command the system's own sshd
        can still answer on the same address with its own key; such answers are passed over until
        the limit, and only the key phase 03 reported ends the wait."""
        deadline = self.monotonic() + UNLOCK_WAIT_S
        argv = unlock_argv(self.aliases["unlock"])
        shown = shlex.join([*argv[:-2], "<unlock alias>", "true"])
        expected = self.state.get("fingerprints") or {}
        other = None
        while True:
            res = self.runner.run(argv, 30.0)
            line = host_key_line(res.stderr.decode("utf-8", "replace"))
            if line is not None:
                key_type, fingerprint = line.split()[-2:]
                if expected.get(key_type) == fingerprint:
                    break
                other = line
            if self.monotonic() >= deadline:
                outputs = (
                    self.write(st, attempt, "stdout", (other + "\n").encode()) if other else {}
                )
                self.record(st, attempt, shown, res.returncode, 0.0, outputs, "failed")
                if other:
                    raise Stop(
                        f"only another host key answered ({other}); phase 03 reported {expected} (C6)"
                    )
                raise Stop("the initramfs did not answer within 600 s (C6)")
            self.sleep(UNLOCK_POLL_S)
        outputs = self.write(st, attempt, "stdout", (line + "\n").encode())  # R6 c: this line only
        self.record(st, attempt, shown, res.returncode, 0.0, outputs, "done")
        self.say(f"the initramfs answers with {key_type} {fingerprint}, the key phase 03 reported.")
        self.say("Max: unlock the box from your own terminal now, then run --resume")

    def wait_lan(self, st: Step, attempt: int) -> None:
        deadline = self.monotonic() + UNLOCK_WAIT_S
        while True:
            res = self.ssh("lan", "true", timeout=30)
            if res.returncode == 0:
                self.record(st, attempt, "true", 0, res.duration, {}, "done")
                return
            if self.monotonic() >= deadline:
                self.record(st, attempt, "true", res.returncode, 0.0, {}, "failed")
                raise Stop("the box did not answer on the LAN within 600 s after the unlock")
            self.sleep(UNLOCK_POLL_S)

    # -- local steps --

    def local_compare_v1(self, st: Step, attempt: int) -> None:
        report = self.preflight_report()
        lines = compare_v1(report, session0_report(self.repo))
        outputs = self.write(st, attempt, "stdout", ("\n".join(lines) + "\n").encode())
        self.record(st, attempt, "compare-v1", 0, 0.0, outputs, "done")

    def preflight_report(self) -> dict[str, Any]:
        source = (
            self.fetched
            / "dry-preflight"
            / str(self.state["attempts"].get("dry/preflight", 1))
            / "stdout"
        )
        for line in reversed(source.read_text().splitlines()):
            event = json.loads(line)
            if event.get("step") == "report" and "data" in event:
                return event["data"]
        raise Stop("the dry preflight carried no report")

    def local_fixtures(self, st: Step, attempt: int) -> None:
        if self.values.get("FOREIGN_MIRRORS"):
            self.record(st, attempt, "fixtures", None, 0.0, {}, "failed")
            raise Stop(
                f"apt sources name {self.values['FOREIGN_MIRRORS']}, a host outside ubuntu.com: a question to the thread (A7)"
            )
        captured = {
            label: (
                self.fetched
                / STEP_BY_LABEL[label].slug
                / str(self.state["attempts"].get(label, 1))
                / "stdout"
            ).read_text()
            for label in FIXTURE_SOURCES.values()
        }
        written = write_fixtures(
            self.repo / "installer" / "tests" / "fixtures", captured, self.local, self.repo
        )
        self.record(st, attempt, "fixtures", 0, 0.0, {}, "done")
        self.say("fixtures written: " + ", ".join(written))

    def redact_again(self, label: str) -> list[str]:
        """Write a step's outputs again from the originals with the current rules, and the new
        sha256 into its record lines (a redaction fixed before anything was committed)."""
        st = STEP_BY_LABEL[label]
        names = []
        for attempt_dir in sorted((self.fetched / st.slug).glob("*")):
            attempt = int(attempt_dir.name)
            for original in sorted(attempt_dir.iterdir()):
                data = original.read_bytes()
                names += list(
                    self.write(
                        st, attempt, original.name, data, progress=original.name == "progress"
                    )
                )
        record = self.out / "commands.jsonl"
        lines = []
        for line in record.read_text().splitlines():
            entry = json.loads(line)
            if entry["label"] == label:
                outputs = entry["outputs"]
                entry["outputs"] = {
                    n: hashlib.sha256((self.out / n).read_bytes()).hexdigest() for n in outputs
                }
                entry["redacted_again"] = self.clock().strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(json.dumps(entry, sort_keys=True))
        record.write_text("\n".join(lines) + "\n")
        return names

    def local_record(self, st: Step, attempt: int) -> None:
        lines = (self.out / "commands.jsonl").read_text().splitlines()
        missing = []
        for line in lines:
            for name, digest in json.loads(line).get("outputs", {}).items():
                path = self.out / name
                if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    missing.append(name)
        status = "done" if not missing else "failed"
        self.record(st, attempt, "record", 0 if not missing else 1, 0.0, {}, status)
        if missing:
            raise Stop("outputs differ from their record: " + ", ".join(missing))


def sim_removals(text: str) -> list[str]:
    names = []
    for line in text.splitlines():
        m = re.match(r"^(?:Remv|Purg) (\S+)", line)
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


def apt_hosts(text: str) -> list[str]:
    hosts = []
    for url in re.findall(r"https?://[^\s/]+", text):
        hosts.append(url.split("://", 1)[1].lower())
    return hosts


def host_key_line(stderr: str) -> str | None:
    m = re.search(r"Server host key: (\S+) (SHA256:\S+)", stderr)
    return f"Server host key: {m.group(1)} {m.group(2)}" if m else None


def phase_verdict(st: Step, code: int, events: list[dict[str, Any]]) -> str | None:
    """None when a run gave what the list expects, else the reason."""
    finals = {
        e["phase"]: e
        for e in events
        if e.get("step") is None and e.get("status") in ("done", "failed")
    }
    if ALL_RUN.match(st.label):
        bad = [
            p
            for p in ("00_preflight", "01_base", "02_network", "03_encryption")
            if finals.get(p, {}).get("status") != "done"
        ]
        engine = finals.get("04_engine", {})
        if code != 1 or bad or "not implemented yet" not in engine.get("msg", ""):
            return (
                f"exit {code}; not done: {', '.join(bad) or 'none'}; phase 04: {engine.get('msg')}"
            )
        return None
    phase = {"00": "00_preflight", "01": "01_base", "02": "02_network", "03": "03_encryption"}[
        st.phase
    ]
    if code != 0 or finals.get(phase, {}).get("status") != "done":
        failed = [e for e in events if e.get("status") == "failed"]
        detail = failed[-1].get("msg") if failed else "no final event"
        return f"exit {code}: {detail}"
    return None


def tar_digest(data: bytes) -> str:
    """sha256 over the sorted lines '<path> <sha256 of the content>' of the regular files."""
    lines = []
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar.getmembers():
            if member.isfile():
                content = tar.extractfile(member).read()
                lines.append(f"{member.name} {hashlib.sha256(content).hexdigest()}")
    return hashlib.sha256("\n".join(sorted(lines)).encode()).hexdigest()


def tree_digest(root: Path) -> str:
    lines = []
    for path in root.rglob("*"):
        # Python writes bytecode into the tree as soon as the box side runs; it is not uploaded.
        if "__pycache__" in path.parts:
            continue
        if path.is_file() and not path.is_symlink():
            rel = path.relative_to(root).as_posix()
            lines.append(f"{rel} {hashlib.sha256(path.read_bytes()).hexdigest()}")
    return hashlib.sha256("\n".join(sorted(lines)).encode()).hexdigest()


# --- V1 and the fixtures --------------------------------------------------------------------------

FIXTURE_SOURCES = {
    "lspci_nn_k9.txt": "capture/lspci",
    "sys_class_net_k9.txt": "capture/sys-class-net",
    "sys_class_net_k9_attrs.json": "capture/sys-class-net-attrs",
    "free_b_k9.txt": "capture/free",
    "lsblk_k9_luks.json": "capture/lsblk",
    "vgs_k9.json": "probe/vgs",
    "vulkaninfo_summary_k9.txt": "capture/vulkaninfo",
    "os_release_ubuntu_24_04_5.txt": "probe/os-release",
    "cpuinfo_k9.txt": "capture/cpuinfo",
    "proc_net_route_k9.txt": "capture/proc-net-route",
    "ubuntu_sources.txt": "capture/ubuntu-sources",
}
SYNTHETIC_RENAMES = {
    "sys_class_net_k9.txt": "sys_class_net_synthetic.txt",
    "sys_class_net_k9_attrs.json": "sys_class_net_synthetic_attrs.json",
    "lsblk_k9_luks.json": "lsblk_synthetic_usb_stick.json",
}
ATTRS_COMMENT = (
    "Captured on the K9 with the attrs loop of README.md (T03), converted: carrier and speed that "
    "the kernel refuses to read are null; addresses from the RFC 7042 documentation range, in "
    "sorted order (no address was read from the box); subsystem and driver become the device's "
    "links in tests/helpers.py, omitted for virtual interfaces."
)


def session0_report(repo: Path) -> dict[str, Any]:
    """detect_all on the Session 0 fixtures (the working tree before local/fixtures)."""
    import tempfile

    sys.path.insert(0, str(repo / "installer"))
    from tests.helpers import build_k9_host

    from symbiont_install import hw

    with tempfile.TemporaryDirectory() as tmp:
        return hw.detect_all(build_k9_host(Path(tmp)))


def _shape(node: Any, path: str = "$") -> dict[str, str]:
    shapes: dict[str, str] = {}
    if isinstance(node, dict):
        shapes[path] = "object"
        for k, v in node.items():
            shapes |= _shape(v, f"{path}.{k}")
    elif isinstance(node, list):
        shapes[path] = "list"
        for v in node:
            for k, t in _shape(v, f"{path}[]").items():
                shapes.setdefault(k, t)
    else:
        shapes[path] = type(node).__name__
    return shapes


V1_VALUES = (
    ("memory total", lambda r: (r.get("memory") or {}).get("total_bytes")),
    ("CPU", lambda r: (r.get("cpu") or {}).get("model")),
    ("logical CPUs", lambda r: (r.get("cpu") or {}).get("logical_cpus")),
    ("root on LUKS", lambda r: ((r.get("storage") or {}).get("root") or {}).get("luks")),
    (
        "disk models",
        lambda r: [d.get("model") for d in (r.get("storage") or {}).get("disks") or []],
    ),
    (
        "volume groups",
        lambda r: [
            (v["name"], v["size_bytes"], v["free_bytes"])
            for v in (r.get("storage") or {}).get("volume_groups") or []
        ],
    ),
    (
        "wired ports",
        lambda r: [
            (n["name"], n.get("driver"), n.get("bus"))
            for n in r.get("nics") or []
            if n.get("physical") and not n.get("wireless")
        ],
    ),
    (
        "GPUs",
        lambda r: [
            (g["vendor_id"], g["device_id"], g.get("driver"))
            for g in (r.get("graphics") or {}).get("gpus") or []
        ],
    ),
    (
        "Vulkan devices",
        lambda r: [
            d.get("deviceName")
            for d in ((r.get("graphics") or {}).get("vulkan") or {}).get("devices") or []
        ],
    ),
    ("TPM", lambda r: r.get("tpm")),
)


def compare_v1(real: dict[str, Any], session0: dict[str, Any]) -> list[str]:
    ignore = ("$.preflight", "$._generated")
    a, b = _shape(real), _shape(session0)
    lines = [
        "V1: hardware.json of the real preflight (the dry run's report) against Session 0's fixtures",
        "",
        "format:",
    ]
    only_real = sorted(k for k in a if k not in b and not k.startswith(ignore))
    only_s0 = sorted(k for k in b if k not in a and not k.startswith(ignore))
    differ = sorted(k for k in a if k in b and a[k] != b[k] and "NoneType" not in (a[k], b[k]))
    lines += [f"  only in the real report: {k} ({a[k]})" for k in only_real] or [
        "  no key only in the real report"
    ]
    lines += [f"  only in the fixtures' report: {k} ({b[k]})" for k in only_s0] or [
        "  no key only in the fixtures' report"
    ]
    lines += [f"  type differs: {k}: real {a[k]}, fixtures {b[k]}" for k in differ] or [
        "  no type differs"
    ]
    lines += ["", "values as measured (hardware description only):"]
    for label, get in V1_VALUES:
        real_v, s0_v = get(real), get(session0)
        mark = "same" if real_v == s0_v else "differs"
        lines.append(f"  {label}: {mark}: real {real_v!r}; fixtures {s0_v!r}")
    return lines


def convert_attrs(text: str) -> str:
    """The attrs loop's lines -> the JSON form of sys_class_net_k9_attrs.json."""
    attrs: dict[str, Any] = {"_comment": ATTRS_COMMENT}
    rows = []
    for line in text.splitlines():
        fields = line.split()
        if not fields:
            continue
        name, values = fields[0], {}
        for token in re.findall(r"(\w+)=(.*?)(?= \w+=|$)", line[len(name) :].strip()):
            values[token[0]] = token[1].strip()
        rows.append((name, values))
    for i, (name, v) in enumerate(sorted(rows), start=1):
        carrier = v.get("carrier", "")
        speed = v.get("speed", "")
        entry = {
            "type": v.get("type"),
            "address": "00:00:00:00:00:00" if name == "lo" else f"00:00:5e:00:53:{i:02x}",
            "flags": v.get("flags"),
            "operstate": v.get("op"),
            "carrier": carrier if carrier in ("0", "1") else None,
            "speed": speed if re.fullmatch(r"-?\d+", speed or "") else None,
        }
        if v.get("sub") not in (None, "", ".", "virtual", "net"):
            entry["subsystem"] = v["sub"]
            entry["driver"] = v.get("drv")
        if v.get("wireless") == "1":
            entry["wireless"] = True
        attrs[name] = entry
    lines = ["{", f'  "_comment": {json.dumps(ATTRS_COMMENT)},']
    names = [n for n in attrs if n != "_comment"]
    for j, name in enumerate(names):
        comma = "," if j < len(names) - 1 else ""
        lines.append(f"  {json.dumps(name)}: {json.dumps(attrs[name])}{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def route_fixture(text: str) -> str:
    """/proc/net/route with every address of the box's network moved into 192.0.2.0/24."""

    def hexaddr(token: str) -> str:
        if not re.fullmatch(r"[0-9A-F]{8}", token):
            return token
        addr = ipaddress.IPv4Address(bytes(reversed(bytes.fromhex(token))))
        if (
            int(addr) == 0
            or addr.is_link_local
            or addr in ipaddress.IPv4Network(defaults.LAN_SUBNET)
        ):
            return token
        moved = ipaddress.IPv4Address(f"192.0.2.{int(addr) & 0xFF}")
        return bytes(reversed(moved.packed)).hex().upper()

    out = []
    for i, line in enumerate(text.splitlines()):
        if i == 0:
            out.append(line)
            continue
        fields = line.split("\t")
        if len(fields) > 7:
            fields[1], fields[2] = hexaddr(fields[1].strip()), hexaddr(fields[2].strip())
        out.append("\t".join(fields))
    return "\n".join(out) + "\n"


def vulkan_fixture(text: str) -> str:
    counter = iter(range(1, 100))
    return UUID_RE.sub(lambda m: f"00000000-0000-0000-0000-{next(counter):012d}", text)


def _fixture_mac(m: re.Match[str]) -> str:
    """A MAC that is neither kept nor already from the documentation range gets one of it."""
    mac = m.group(0).lower()
    return mac if mac in KEPT_MACS or mac.startswith("00:00:5e:00:53:") else "00:00:5e:00:53:ff"


def write_fixtures(
    folder: Path, captured: dict[str, str], local: Callable, repo: Path
) -> list[str]:
    for old, new in SYNTHETIC_RENAMES.items():
        if (folder / old).exists() and not (folder / new).exists():
            res = local(["git", "-C", str(repo), "mv", str(folder / old), str(folder / new)])
            if res.returncode != 0:
                raise Stop(f"git mv {old} failed", 3)
    written = []
    for name, label in FIXTURE_SOURCES.items():
        text = captured[label]
        if name == "sys_class_net_k9_attrs.json":
            text = convert_attrs(text)
        elif name == "proc_net_route_k9.txt":
            text = route_fixture(text)
        elif name == "vulkaninfo_summary_k9.txt":
            text = vulkan_fixture(text)
        text = MAC_RE.sub(_fixture_mac, text)
        (folder / name).write_text(text, encoding="utf-8")
        written.append(name)
    return written


# --- the box side ------------------------------------------------------------------------------


def _box_redactor() -> Callable[[str], str]:
    """The installer's Redactor with the values of config.json (and the kept network name)."""
    from symbiont_install.config import load_config
    from symbiont_install.progress import Redactor

    secrets_, words = [], []
    with contextlib.suppress(Exception):
        cfg = load_config(CONFIG)
        secrets_, words = cfg.secrets(), cfg.redacted_words()
    with contextlib.suppress(OSError, json.JSONDecodeError, KeyError):
        from symbiont_install.config import yaml_quoted

        ssid = json.loads(Path(REDACT_FILE).read_text())["ssid"]
        words += [ssid, yaml_quoted(ssid)[1:-1]]
    return Redactor(secrets_, words=words)


def _write_config(data: dict[str, Any]) -> None:
    from symbiont_install.config import ConfigError, parse_config
    from symbiont_install.state import atomic_write_text

    try:
        parse_config(data)
    except ConfigError as exc:
        # The loader's messages name keys and limits, never values.
        raise ValueError("config: " + "; ".join(exc.errors)) from exc
    Path(CONFIG).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    atomic_write_text(Path(CONFIG), json.dumps(data, indent=2, ensure_ascii=False) + "\n", 0o600)


def _read_config() -> dict[str, Any]:
    return json.loads(Path(CONFIG).read_text(encoding="utf-8"))


def box_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="dev_install.py box")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tree-digest")
    sub.add_parser("write-config")
    sub.add_parser("merge-wifi")
    sub.add_parser("drop-wifi")
    show = sub.add_parser("show")
    show.add_argument("what", choices=("progress", "state", "network", "unlock"))
    show.add_argument("--from", dest="start", type=int, default=0)
    show.add_argument("--count", action="store_true")
    run = sub.add_parser("run")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        return _box(args)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2


def _box(args: argparse.Namespace) -> int:
    if args.cmd == "tree-digest":
        print(tree_digest(Path(TREE)))
        return 0
    if args.cmd == "write-config":
        line = sys.stdin.readline().strip()
        data = dict(DEV_CONFIG)
        data["admin_password"] = secrets.token_urlsafe(18)  # generated here, never printed
        data["features"] = {"unlock_pubkey": line}
        _write_config(data)
        print(f"config written, mode 600, unlock key {line.split(' ', 1)[0]}")
        return 0
    if args.cmd == "merge-wifi":
        raw = sys.stdin.buffer.read()
        try:
            wifi = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            print("the Wi-Fi file is not UTF-8 JSON (no value shown)", file=sys.stderr)
            return 2
        if (
            not isinstance(wifi, dict)
            or set(wifi) != {"ssid", "psk"}
            or not all(isinstance(v, str) for v in wifi.values())
        ):
            print(
                "the Wi-Fi file is not one object with exactly ssid and psk (no value shown)",
                file=sys.stderr,
            )
            return 2
        data = _read_config()
        data["wifi"] = wifi
        _write_config(data)
        from symbiont_install.state import atomic_write_text

        atomic_write_text(Path(REDACT_FILE), json.dumps({"ssid": wifi["ssid"]}) + "\n", 0o600)
        print("wifi key merged")
        return 0
    if args.cmd == "drop-wifi":
        data = _read_config()
        data.pop("wifi", None)
        _write_config(data)
        print("wifi key removed")
        return 0
    redact = _box_redactor()
    if args.cmd == "show":
        name = {
            "progress": defaults.PROGRESS_FILE,
            "state": defaults.STATE_FILE,
            "network": defaults.NETWORK_FILE,
            "unlock": defaults.UNLOCK_FILE,
        }[args.what]
        path = Path(STATE) / name
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        if args.count:
            print(len(text.splitlines()))
            return 0
        if args.what == "progress":
            text = "".join(line + "\n" for line in text.splitlines()[args.start :])
        sys.stdout.write(redact(text))
        return 0
    command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    env = dict(os.environ, LC_ALL="C")
    proc = subprocess.run(command, capture_output=True, env=env, check=False)
    sys.stdout.write(redact(proc.stdout.decode("utf-8", "replace")))
    sys.stderr.write(redact(proc.stderr.decode("utf-8", "replace")))
    return proc.returncode


# --- the qube side: one DHCPDISCOVER (A6) ---------------------------------------------------------

DHCP_MAGIC = b"\x63\x82\x53\x63"


def discover_packet(mac: bytes, xid: int) -> bytes:
    header = struct.pack(
        "!BBBBIHH4s4s4s4s", 1, 1, 6, 0, xid, 0, 0x8000, b"\0" * 4, b"\0" * 4, b"\0" * 4, b"\0" * 4
    )
    chaddr = mac + b"\0" * (16 - len(mac))
    options = bytes([53, 1, 1, 55, 4, 1, 3, 6, 15, 255])
    return header + chaddr + b"\0" * 64 + b"\0" * 128 + DHCP_MAGIC + options


def parse_offer(data: bytes, xid: int) -> tuple[str, str | None] | None:
    if (
        len(data) < 240
        or data[0] != 2
        or struct.unpack("!I", data[4:8])[0] != xid
        or data[236:240] != DHCP_MAGIC
    ):
        return None
    yiaddr = str(ipaddress.IPv4Address(data[16:20]))
    i, kind, server = 240, None, None
    while i < len(data) and data[i] != 255:
        code = data[i]
        if code == 0:
            i += 1
            continue
        length = data[i + 1]
        value = data[i + 2 : i + 2 + length]
        if code == 53:
            kind = value[0]
        elif code == 54 and length == 4:
            server = str(ipaddress.IPv4Address(value))
        i += 2 + length
    return (yiaddr, server) if kind == 2 else None


def qube_discover(
    iface: str,
    *,
    sock_factory: Callable[[], Any] | None = None,
    mac: bytes | None = None,
    xid: int | None = None,
    say: Callable[[str], None] = print,
) -> int:
    if mac is None:
        text = Path(f"/sys/class/net/{iface}/address").read_text().strip()
        mac = bytes.fromhex(text.replace(":", ""))
    xid = xid if xid is not None else secrets.randbits(32)
    sock = (sock_factory or (lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM)))()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode())
        sock.bind(("0.0.0.0", 68))  # noqa: S104 - a DHCP client, bound to its device above
        sock.sendto(discover_packet(mac, xid), ("255.255.255.255", 67))
        sock.settimeout(5.0)
        say("one DHCPDISCOVER sent; no REQUEST follows, nothing is configured")
        while True:
            try:
                data, _ = sock.recvfrom(2048)
            except TimeoutError:
                say(
                    "no offer seen in the qube (its firewall may drop the reply); see the box's journal"
                )
                return 0
            offer = parse_offer(data, xid)
            if offer:
                say(f"offer of {offer[0]} from {offer[1]}")
                return 0
    finally:
        sock.close()


# --- the command line ---------------------------------------------------------------------------


def main(argv: list[str] | None = None, runner: Runner | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["box"]:
        return box_main(argv[1:])
    if argv[:2] == ["qube", "dhcp-discover"]:
        p = argparse.ArgumentParser(prog="dev_install.py qube dhcp-discover")
        p.add_argument("--iface", required=True)
        return qube_discover(p.parse_args(argv[2:]).iface)
    parser = argparse.ArgumentParser(description="The T03 dev driver (see --list).")
    parser.add_argument("--list", action="store_true", help="print the committed step list")
    parser.add_argument("--host")
    parser.add_argument("--lan-host")
    parser.add_argument("--unlock-host")
    parser.add_argument("--unlock-key", type=Path)
    parser.add_argument("--wifi-file", type=Path)
    parser.add_argument("--fetched", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--through")
    parser.add_argument("--only", help="run this one step of the list again")
    parser.add_argument(
        "--redact-again", metavar="LABEL", help="rewrite a step's outputs from the originals"
    )
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(list_lines()))
        return 0
    if not (args.host and args.lan_host and args.unlock_host):
        parser.error("--host, --lan-host and --unlock-host are required (no defaults)")
    driver = Driver(
        host=args.host,
        lan_host=args.lan_host,
        unlock_host=args.unlock_host,
        runner=runner or SubprocessRunner(),
        unlock_key=args.unlock_key,
        wifi_file=args.wifi_file,
        fetched=args.fetched,
    )
    if args.redact_again:
        print("rewritten: " + ", ".join(driver.redact_again(args.redact_again)))
        return 0
    return driver.run(resume=args.resume, through=args.through, only=args.only)


if __name__ == "__main__":
    sys.exit(main())
