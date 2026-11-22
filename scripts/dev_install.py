#!/usr/bin/env python3
# ruff: noqa: E501
# The step table below reproduces the approved T03 plan's `--list` line for line, so its lines keep
# their length; everything else in this file follows the 100-column rule by hand.
"""The dev driver of T03, T04 and T05: symbiont-install on the K9, over SSH from the dev qube.

Developer tool, standard library only (Python 3.12), built like ``scripts/bench_engine.py``:

- In the dev qube (the default role) it runs a task's committed step list (``--task T03`` or
  ``--task T04``; ``--list`` prints every task's list), one ``ssh -o BatchMode=yes`` per step, with
  explicit return codes, and writes every fetched output, redacted, under
  ``docs/runs/<UTC date of the first step>_<task>/`` with the command record ``commands.jsonl``
  (D64). It never runs a command that is not a step of the list or one of the forms of the list's
  header. Originals stay outside the clone (``--fetched``, by default
  ``~/symbiont-archive/<task>-fetched``).
- T04 (phases 04 and 05): the engine's key never leaves the box: every output after the key
  exists comes through the box side, which masks it, and no command reads the key file but
  ``stat``. The box side's ``engine`` commands make the authenticated requests with the key read
  as root and print status codes and judged answers.
- T05 (phase 06): the box side's ``kvm`` commands read libvirt, the ruleset and the VMs (over
  SSH by key with the known host key, as the installer does) and print verdicts and counts,
  never a hardware address, a machine id or a key; the probe from the dev link is the thread's
  block, which Max runs in the qube.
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
import base64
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
import stat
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

from symbiont_install import defaults, engine, kvm, stacks, vmimage  # noqa: E402

TREE = "/opt/symbiont/tree"
CONFIG = "/opt/symbiont/config.json"
REDACT_FILE = "/opt/symbiont/dev-redact.json"
STATE = defaults.STATE_DIR
FETCHED = "~/symbiont-archive/{task}-fetched"
RUNS = REPO / "docs" / "runs"
UPLOADED = ("bootstrap.sh", "installer", "scripts/dev_install.py")
LONG_RUN_LIMIT_S = 3 * 3600.0  # T04's run/all: 4.4 times the 41 minutes of the download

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
    # T04
    "writing:engine",
    "writing:cells",
    "writing:diag",
    # T05
    "writing:vm-route",
    "writing:requests",
    # T06
    "writing:convert",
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
CODES_T04: dict[str, tuple[int, ...]] = {
    "probe/packages": (0, 1),
    "probe/router-side": (0, 255),
    "probe/engine-absent": (0, 2),
    "box/reboot": (0, 255),
    "wait/unlock": (255,),
}


CODES_T05: dict[str, tuple[int, ...]] = {
    "probe/packages": (0, 1),
    "probe/router-side": (0, 255),
    "probe/iptables": (0, 2),
    "probe/host-validate": (0, 1),
    "probe/libvirt-guests": (0, 1),
    "probe/oom": (0, 1),
    "probe/oom-after-ka": (0, 1),
    "box/reboot": (0, 255),
    "wait/unlock": (255,),
}
CODES_T06: dict[str, tuple[int, ...]] = {
    "probe/router-side": (0, 255),
    "probe/oom": (0, 1),
    "probe/oom-after-ka": (0, 1),
    "dry/d92": (1,),
    "box/reboot": (0, 255),
    "wait/unlock": (255,),
}
CODES_BY_TASK = {"T03": CODES, "T04": CODES_T04, "T05": CODES_T05, "T06": CODES_T06}


def codes_for(st: Step) -> tuple[int, ...]:
    return CODES_BY_TASK[st.task].get(st.label, (0,))


ALL_RUN = re.compile(r"^run/all")
STDIN_STEPS = {
    "upload/tree": "archive",
    "upload/tree-2": "archive",
    "upload/tree-d92": "archive",
    "upload/tree-r18": "archive",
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
    task: str = "T03"

    @property
    def slug(self) -> str:
        return self.label.replace("/", "-")

    @property
    def phase(self) -> str | None:
        """The ``--phase`` of a ``start`` step."""
        m = re.fullmatch(r"start (\S+)", self.command)
        return m.group(1) if m else None

    @property
    def cell(self) -> tuple[int, str] | None:
        """The number and the llama-bench arguments of a ``cell`` step (T04)."""
        m = re.fullmatch(r"cell (\d+) (.+)", self.command)
        return (int(m.group(1)), m.group(2)) if m else None


def parse_table(text: str, task: str = "T03") -> tuple[Step, ...]:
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
            steps.append(Step(label, mark, how, command, line[12:], section, len(steps), task))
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

# --- T04: phases 04 and 05, the eight cells, the reboot ----------------------------------------

ENGINE_UNITS = " ".join(engine.ROLES[r].unit for r in ("chat", "embed", "rerank"))
ENGINE_SOCKETS = " ".join(engine.ROLES[r].socket for r in ("chat", "embed", "rerank"))
ENGINE_PROXIES = " ".join(engine.ROLES[r].proxy_service for r in ("chat", "embed", "rerank"))
CELLS_DIR = f"{STATE}/t04-cells"
BACKGROUND_UNITS = (
    "apt-daily.service",
    "apt-daily-upgrade.service",
    "fwupd-refresh.service",
    "man-db.service",
    "logrotate.service",
    "e2scrub_all.service",
    "dpkg-db-backup.service",
    "motd-news.service",
    "update-notifier-download.service",
)

LIST_HEADER_T04 = """\
dev_install.py: the T04 step list (phases 04 and 05, the eight cells, the reboot). Every command reaches the box as
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <alias> '<command>'
aliases: router = --host (symbiont-box, probed once), lan = --lan-host (symbiont-box-lan, every other step), unlock = --unlock-host (symbiont-box-unlock)
placeholders: @T@, @C@, @S@, @B@, @COMMIT@ as in T03; @K@=/etc/symbiont/secrets/engine-api-key (only stat touches it); @M@=/srv/symbiont/models
              @L@=/opt/symbiont-llm/<the backend of phase 04's final data>/llama-b12359   @CORES@ = threads of phase 05's final data
              @UNITS@=symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
              @SOCKETS@ and @PROXIES@ = symbiont-llm-proxy-chat, -embed, -rerank .socket and .service
              @RUNSTART@ = the UTC time run/all started   @UNIT@=symbiont-install-t04-<slug>-<attempt>
start <p>: as in T03 (sudo -n systemd-run --quiet --unit=@UNIT@ -p RemainAfterExit=yes @T@/bootstrap.sh --config @C@ --phase <p>, polled every
           15 s, then @B@ show progress --from <count>, show state, show network, run -- journalctl -u @UNIT@), plus @B@ show engine;
           --resume re-attaches to the unit of the last attempt while it runs; run/all has a limit of 3 h from its start (exit 3, the unit
           is left running); neither alias answering for 600 s is the stop "the box is lost" (exit 3)
cell <n> <args>: sudo -n systemd-run --quiet --unit=symbiont-t04-cell-<n>-<attempt> -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm
           -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:@S@/t04-cells/cell-<n>-<attempt>.json
           -p StandardError=file:@S@/t04-cells/cell-<n>-<attempt>.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C @L@/llama-bench <args>;
           before and after it the background check; polls as start; after it sudo -n cat of the two files; a cell with a background
           service active or activating before or after it runs once more (attempt + 1), both are recorded and the second counts
background: @B@ run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service
           logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
hows: router, lan, unlock (as in T03: ssh -v ... PreferredAuthentications=none, every 10 s up to 600 s), local (dev qube)
marks: read-only; writing:upload (/opt/symbiont/tree only); writing:install (a phase of symbiont-install, with the changes the T04 plan names);
       writing:engine (systemctl stop and start of the engine's units); writing:cells (@S@/t04-cells and the cells' transient units);
       writing:diag (the transient units of diag/sandbox, nothing lasting); writing:reboot; writing:repo (files in the clone)
conditions: diag/sandbox runs only when local/known-answers finds a GPU entry whose weights are not on the device (the plan's 3.5);
       upload/tree-2, probe/tree-2 and run/05 only when local/cells changed the CPU presets' flash-attention state
the key: every output after the key exists comes through @B@, which masks the key on the box; no command reads the key file but stat
redaction on fetch: as in T03
"""

STEP_TABLE_T04 = """\

label                       mark             how     command
== part 1: the starting state (read-only) ==
probe/connect               read-only        lan     true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id                    read-only        lan     id
    expect: uid=<n>(<login>) ... sudo among the groups; fills the login for redaction
probe/hostname              read-only        lan     hostname
    expect: one line; fills the host name for redaction; never written under the run folder
probe/router-side           read-only        router  true
    expect: exit 0 (SSH on the WAN side, O11) or 255; reported once
probe/uname                 read-only        lan     uname -r
    expect: 7.0.0-43-generic (row k9_state_before_t04)
probe/packages              read-only        lan     dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' libgomp1 linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools systemd util-linux python3
    expect: libgomp1 not ii (D56); the others ii; exit 0 or 1
probe/sim-gomp              read-only        lan     apt-get -s install libgomp1
    expect: Inst libgomp1 (14.2.0-4ubuntu2~24.04.1 or newer), "0 to remove"; a Remv stops (exit 3)
probe/sim-upgrade           read-only        lan     apt-get -s upgrade --with-new-pkgs
    expect: what phase 01's check would find (Ubuntu's updates since T03), "0 to remove"; reported; a Remv stops (exit 3)
probe/df                    read-only        lan     df -B1 -T /
    expect: ext4, about 926576893952 available; under 119230212864 stops (exit 3)
probe/meminfo               read-only        lan     grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
    expect: MemTotal 100777136128 (row k9_mem_total); MemAvailable reported: the memory before the engine starts
probe/governor              read-only        lan     cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c
    expect: 18 performance (D65)
probe/listening             read-only        lan     sudo -n ss -tlnpH
    expect: sshd on 22, dnsmasq on 53, unbound on 5353; nothing on 8081, 8082, 8083; addresses redacted
probe/services              read-only        lan     systemctl is-active dnsmasq unbound nftables
    expect: active three times
probe/timers                read-only        lan     systemctl list-timers --all --no-pager
    expect: apt-daily, apt-daily-upgrade, fwupd-refresh, man-db among them; reported (for the cells)
probe/vulkan-engine         read-only        lan     sudo -n runuser -u symbiont-llm -- vulkaninfo --summary
    expect: GPU0 Intel(R) Arc(tm) Graphics (MTL), PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU, as the engine's account; UUIDs redacted
probe/dev-config            read-only        lan     sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json
    expect: 600 root:root <bytes>; the file is never printed
probe/engine-absent         read-only        lan     ls -d /opt/symbiont-llm /srv/symbiont /etc/symbiont /var/cache/symbiont-llm
    expect: "No such file or directory" for each; exit 2
probe/state                 read-only        lan     @B@ show state
    expect: 00 to 03 done (T03's state.json); messages masked
== part 2: the tree and the long run ==
upload/tree                 writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py)
probe/tree                  read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
dry/preflight               read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase preflight --dry-run
    expect: JSON lines; every required check passes; the dev config loads under the new loader (backend auto, no models key: the default lineup); exit 0
run/all                     writing:install  lan     start all
    expect: exit 1: 00 done; 01 to 03 already in place (01 may apply what probe/sim-upgrade listed, its own step, reported); 04 done (vulkan from auto, libgomp1, the archive checked, build 12359 at b1b770d90, the key made, the units verified, the router and its socket active, 200, 401, 401, 200, the namespace check); 05 done (six files, 119230212864 bytes, the preset, the two servers; known-answers pass for fast-vision, deep, deep-moe, fast; the vector finite; the reranker's top index 0); 06 "not implemented yet"; limit 3 h
local/known-answers         writing:repo     local   known-answers
    expect: known-answers.txt in the run folder from run/all's progress; sets the condition of diag/sandbox (the plan's 3.5)
== part 3: after the run (read-only; every output through @B@) ==
probe/stack                 read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1; uname -r"
    expect: the versions the run and the cells measure on, beside T02's (mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5, kernel 7.0.0-43-generic); a difference is reported, not a stop (R4)
probe/units                 read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @PROXIES@; systemctl is-enabled @UNITS@ @SOCKETS@'
    expect: active nine times, enabled six times; any other line stops (exit 3)
probe/unit-files            read-only        lan     @B@ run -- systemctl cat @UNITS@ @SOCKETS@ @PROXIES@
    expect: the rendered units with their provenance headers; the key appears only as a credential path
probe/host-listeners        read-only        lan     @B@ run -- ss -tlnpH
    expect: of the engine's ports only 127.0.0.1:8081, 8082 and 8083, held by systemd (pid 1); addresses redacted
probe/engine-ns             read-only        lan     @B@ engine probe
    expect: per unit its listeners inside its namespace; from the host's namespace each refused but the three proxy ports, addresses as scope and count; the instance's port inside without the key 200; three engine namespaces, each equal to its proxy's, none the host's (R6); exit 3 on any other accepted connection
probe/status                read-only        lan     @B@ engine status
    expect: 8081: /health 200, /v1/models 401, 401, 200 (ids fast, fast-vision, deep, deep-moe); 8082 and 8083 the same codes; /models with each model's status (a memory field is not expected, R8); exit 1 on a differing code
probe/models                read-only        lan     @B@ run -- sh -c 'ls -l --time-style=+%s /srv/symbiont/models; cat @S@/model-files.json'
    expect: six files with the manifest's sizes, no .part file; six records with the manifest's sha256
probe/preset                read-only        lan     @B@ run -- cat /etc/symbiont/engine/presets.ini
    expect: the table of the plan's 3.3: [*] with c 8192 and cache-ram 0; fast, fast-vision, deep, deep-moe
probe/memory                read-only        lan     @B@ engine memory
    expect: MemAvailable with fast loaded; VmRSS and VmHWM of the router, the fast instance, the two servers; DRM keys where the driver reports them; reported
probe/engine-journal        read-only        lan     @B@ run -- journalctl -u symbiont-llm.service -u symbiont-llm-embed.service -u symbiont-llm-rerank.service -u symbiont-llm-proxy-chat.service -u symbiont-llm-proxy-embed.service -u symbiont-llm-proxy-rerank.service --since '@RUNSTART@' -o short-iso-precise --no-pager
    expect: the six units' lines since run/all started; masked for the key; reported
diag/sandbox                writing:diag     lan     @B@ engine diag-sandbox
    expect: (only on the condition of the plan's 3.5) per variant whether llama-server --list-devices names the Arc device; then the stop (exit 3)
== split point (fallback of the handoff): everything below moves to a second session ==
== part 4: the second invocation ==
probe/key-before            read-only        lan     sudo -n stat -c '%i %Y %a %U:%G' @K@
    expect: <inode> <mtime> 600 root:root; never the content
run/all-again               writing:install  lan     start all
    expect: exit 1: 00 done; 04 and 05 "already in place, nothing to do", 0 bytes fetched, the archive not fetched; 01 to 03 already in place, or 01 done with its upgrade step (reported, R5); 06 not implemented
probe/key-after             read-only        lan     sudo -n stat -c '%i %Y %a %U:%G' @K@
    expect: the line of probe/key-before (else a stop, exit 3)
probe/models-again          read-only        lan     ls -l --time-style=+%s /srv/symbiont/models
    expect: the sizes and mtimes of probe/models
== part 5: the eight cells ==
cells/stop                  writing:engine   lan     sudo -n systemctl stop @SOCKETS@ @PROXIES@ @UNITS@
    expect: exit 0
probe/cells-before          read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: inactive six times; 18 performance; nothing on 8081 to 8083; an "active" line stops (exit 3)
cells/dir                   writing:cells    lan     sudo -n install -d -m 0700 @S@/t04-cells
    expect: exit 0
cell/1                      writing:cells    lan     cell 1 -m @M@/Qwen3.6-35B-A3B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -ngl 99 -fa 0 -d 0,4096
    expect: four results, build 12359, commit a prefix of the pin; valid only with backends Vulkan, gpu_info the Arc iGPU, devices auto and n_gpu_layers 99 (R7), else a stop
cell/2                      writing:cells    lan     cell 2 -m @M@/Qwen3.8-27B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -ngl 99 -fa 0 -d 0
    expect: two results; valid as cell/1
cell/3                      writing:cells    lan     cell 3 -m @M@/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 1 -d 0,4096
    expect: four results; devices none, n_threads @CORES@
cell/4                      writing:cells    lan     cell 4 -m @M@/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 0 -d 0,4096
    expect: as cell/3
cell/5                      writing:cells    lan     cell 5 -m @M@/gemma-4-26B-A4B-it-Q4_0.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 1 -d 0,4096
    expect: as cell/3
cell/6                      writing:cells    lan     cell 6 -m @M@/gemma-4-26B-A4B-it-Q4_0.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 0 -d 0,4096
    expect: as cell/3
cell/7                      writing:cells    lan     cell 7 -m @M@/Qwen3.6-35B-A3B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 1 -d 0
    expect: two results; devices none
cell/8                      writing:cells    lan     cell 8 -m @M@/Qwen3.8-27B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 1 -d 0
    expect: two results; devices none
cells/clean                 writing:cells    lan     sudo -n rm -r @S@/t04-cells
    expect: exit 0 (every file fetched before)
probe/cells-after           read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: as probe/cells-before; 18 performance
cells/start                 writing:engine   lan     sudo -n systemctl start @SOCKETS@ @UNITS@
    expect: exit 0 (the proxies start with the first connection)
probe/status-after-cells    read-only        lan     @B@ engine status
    expect: as probe/status
local/cells                 writing:repo     local   cells
    expect: cells.txt: the eight cells with pp512 beside tg128 at each depth (R7), T02's values beside cells 1, 2, 3, 7, 8 read from T02's committed raw files, the flash-attention rule, D50 read again; when the rule gives off: exit 4, the session commits the new default with its test, then --resume
upload/tree-2               writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: (only after a changed default) exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py)
probe/tree-2                read-only        lan     @B@ tree-digest
    expect: (only then) the digest of the new archive
run/05                      writing:install  lan     start 05
    expect: (only then) exit 0; 05 done, the preset changed and nothing else; 0 bytes fetched; the known-answers pass, the CPU entries among them
== part 6: the reboot ==
box/reboot                  writing:reboot   lan     sudo -n systemctl reboot
    expect: sent once, whatever ssh returns
wait/unlock                 read-only        unlock  true
    expect: "Server host key: <type> SHA256:<fp>", exit 255; equal to phase 03's fingerprint (from run/all's progress), else a stop (C6); then exit 4: Max unlocks from his own terminal (block 11 of docs/dev_link.md), then --resume
wait/lan                    read-only        lan     true
    expect: exit 0 (every 10 s, up to 600 s after --resume)
probe/after-boot-units      read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@; systemctl is-enabled @UNITS@ @SOCKETS@'
    expect: active six times, enabled six times, without a step of the installer
probe/after-boot-status     read-only        lan     @B@ engine status
    expect: 200 with the key, 401 without and with a wrong key (acceptance 8)
probe/after-boot-first      read-only        lan     @B@ engine first-answer
    expect: fast's known-answer passes; seconds from the router's start to the reply (they include the wait for the unlock); the times of the router's lines "(startup) loading model fast", "spawning server instance with name=fast" and "model loaded" of this boot (R3)
probe/after-boot-memory     read-only        lan     @B@ engine memory
    expect: as probe/memory; the rule of the plan's 3.5 applies (R3)
probe/after-boot-blame      read-only        lan     @B@ run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager'
    expect: the boot's times; the engine's lines (symbiont-llm) reported; disk ids masked
probe/after-boot-ns         read-only        lan     @B@ engine probe
    expect: as probe/engine-ns
== part 7: the state for T05 ==
probe/final-state           read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1; uname -r; df -B1 -T /; du -sb /opt/symbiont-llm /srv/symbiont/models /var/cache/symbiont-llm; systemctl is-active @UNITS@ @SOCKETS@"
    expect: the versions and the kernel after the reboot (R4), the free space, the sizes, active six times; reported
local/record                writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
"""

STEPS_T04 = parse_table(STEP_TABLE_T04, "T04")

# --- T05: phase 06, the probes, the second invocation, the measurements, the reboot -----------

# The phase's own limits sum to 19800 s, 5.5 h, by the code (row vm_limits_s); this limit ends the
# driver's polling only: the unit goes on and --resume attaches again (D84).
T05_RUN_LIMIT_S = 4 * 3600.0
T05_CELLS_DIR = f"{STATE}/t05-cells"

LIST_HEADER_T05 = """\
dev_install.py: the T05 step list (phase 06, the probes, the second invocation, the measurements, the probe from the dev link, the reboot). Every command reaches the box as
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <alias> '<command>'
aliases: router = --host (symbiont-box, probed once), lan = --lan-host (symbiont-box-lan, every other step), unlock = --unlock-host (symbiont-box-unlock)
placeholders: @T@, @C@, @S@, @B@, @COMMIT@, @UNIT@, @RUNSTART@, @M@, @L@, @CORES@, @UNITS@, @SOCKETS@, @PROXIES@ as in T04
              @BSOCKETS@ and @BPROXIES@ = symbiont-llm-proxy-<chat, embed, rerank>-<vault, studio> .socket and .service (phase 06's)
              @PKGS@ = qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients guestfs-tools libxml2-utils dnsmasq-base isc-dhcp-client
              @LOGIN@ = /etc/symbiont/secrets/vm-login (only stat touches it)   @KASTART@ = the UTC time measure/known-answers started
              @UNIT@=symbiont-install-t05-<slug>-<attempt>
start <p>: as in T04 (polled every 15 s, then @B@ show progress --from <count>, show state, show network, run -- journalctl -u @UNIT@, show engine),
           plus @B@ show kvm; --resume re-attaches to the unit of the last attempt while it runs; run/all and run/all-again have a limit of 4 h
           from their start (exit 3, the unit is left running); neither alias answering for 600 s is the stop "the box is lost" (exit 3)
cell <n> <args>: as in T04, its folder @S@/t05-cells and its unit symbiont-t05-cell-<n>-<attempt>; the background check before and after it
hows: router, lan, unlock (as in T03), local (dev qube), max (Max runs the thread's block in the qube and pastes its output; exit 4, then --resume)
marks: read-only; writing:upload (/opt/symbiont/tree only); writing:install (a phase of symbiont-install, with the changes the T05 plan names);
       writing:vm-route (a default route inside the Vault VM for one probe, removed after it); writing:requests (two known-answer requests through
       8081: deep-moe loaded, then fast again); writing:engine (systemctl stop and start of the engine's units, sockets and proxies, the bridges'
       included); writing:cells (@S@/t05-cells and the cell's transient unit); writing:reboot; writing:repo (files in the clone)
conditions: diag/serial and diag/engine-journal run only with --only, after run/all stopped at a VM's boot or measure/known-answers failed
the secrets: the engine's key and the VMs' login key never leave the box: every output after upload/tree comes through @B@, which masks the key
       and the config's values; only stat touches @LOGIN@; the box side prints verdicts and counts, never a hardware address, a machine id or a key
redaction on fetch: as in T03, plus the engine's own log stamp kept, and the two VM subnets of defaults.py kept
"""

STEP_TABLE_T05 = """\

label                       mark             how     command
== part 1: the starting state (read-only) ==
probe/connect               read-only        lan     true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id                    read-only        lan     id
    expect: uid=<n>(<login>) ... sudo among the groups; fills the login for redaction
probe/hostname              read-only        lan     hostname
    expect: one line; fills the host name for redaction; never written under the run folder
probe/router-side           read-only        router  true
    expect: exit 0 (SSH on the WAN side, O11) or 255; reported once
probe/stack                 read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1 nftables iptables; uname -r"
    expect: as row k9_state_before_t05 (kernel 7.0.0-43-generic, mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5); iptables reported
probe/packages              read-only        lan     dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' @PKGS@ iptables dhcpcd-base
    expect: QEMU, libvirt, guestfs-tools and libxml2-utils not installed; dnsmasq-base ii (phase 02); isc-dhcp-client and dhcpcd-base as the box has them; exit 0 or 1
probe/sim-kvm               read-only        lan     apt-get -s install --no-install-recommends @PKGS@
    expect: Inst lines with versions, "0 to remove"; a Remv stops (exit 3); an Inst of linux-image, linux-modules or linux-headers stops for the thread (exit 3)
probe/sim-upgrade           read-only        lan     apt-get -s upgrade --with-new-pkgs
    expect: what phase 01's check would find, "0 to remove"; reported; a Remv stops (exit 3)
probe/df                    read-only        lan     df -B1 -T /
    expect: ext4, about 807510806528 available (row k9_state_before_t05); under the cloud image and the base's 8 GiB stops (exit 3)
probe/meminfo               read-only        lan     grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
    expect: MemTotal 98415172 kB; MemAvailable reported: the memory before the VMs
probe/links                 read-only        lan     @B@ run -- ip -br link
    expect: the box's links with their states; no bridge; MACs redacted
probe/ruleset               read-only        lan     @B@ run -- sh -c 'nft list tables; nft list table inet symbiont'
    expect: only table inet symbiont, as phase 02 wrote it
probe/iptables              read-only        lan     @B@ run -- sh -c 'iptables --version; update-alternatives --query iptables'
    expect: the variant (nf_tables expected) or absent; exit 0 or 2
probe/nftables-unit         read-only        lan     systemctl cat nftables.service
    expect: ExecStart and ExecReload load /etc/nftables.conf; ExecStop flushes the ruleset (why no phase stops or restarts it)
probe/nft-include           read-only        lan     printf 'include "%s/*.nft"\\n' /etc/symbiont/nftables.d | sudo -n nft -c -f -
    expect: exit 0: an include of a directory that does not exist yet is no error
probe/units                 read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@; systemctl is-enabled @UNITS@ @SOCKETS@'
    expect: active six times, enabled six times; any other line stops (exit 3)
probe/status                read-only        lan     @B@ engine status
    expect: 8081, 8082, 8083: /health 200, /v1/models 401, 401, 200; exit 1 on a differing code
probe/listening             read-only        lan     sudo -n ss -tlnpH
    expect: the engine's three sockets on 127.0.0.1 only, held by systemd; addresses redacted
probe/kvm-device            read-only        lan     sh -c 'ls -l /dev/kvm; grep -c -w vmx /proc/cpuinfo'
    expect: a character device of group kvm; the count of logical CPUs
probe/dev-config            read-only        lan     sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json
    expect: 600 root:root <bytes>; the file is never printed
probe/state                 read-only        lan     @B@ show state
    expect: 00 to 05 done
== part 2: the tree and the long run ==
upload/tree                 writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py)
probe/tree                  read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
dry/preflight               read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase preflight --dry-run
    expect: JSON lines; every required check passes; exit 0
run/all                     writing:install  lan     start all
    expect: exit 1: 00 done; 01 in place (or done with its upgrade step, reported); 02 done once with /etc/nftables.conf its only changed file (the include, D75); 03 to 05 already in place; 06 done (the steps of the plan's 4.13, its verify passed); 07 "not implemented yet"; limit 4 h
== part 3: after the run (read-only; every output through @B@) ==
probe/engine-through-upgrade read-only       lan     @B@ run -- sh -c "systemctl show -p Id -p ActiveEnterTimestamp -p MainPID @UNITS@; grep -E '^(Start-Date|End-Date):' /var/log/apt/history.log | tail -4; systemctl --version | head -1"
    expect: (the thread's answer before run/all) systemd 255 (255.4-1ubuntu8.19); each engine unit's ActiveEnterTimestamp earlier than the Start-Date of the install: the engine ran through the re-exec; a later one is reported (which unit), no stop
probe/kvm-packages          read-only        lan     @B@ run -- dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' @PKGS@ iptables dhcpcd-base
    expect: the versions installed on the host
probe/host-validate         read-only        lan     @B@ run -- virt-host-validate qemu
    expect: PASS lines; WARN lines reported; no FAIL; exit 0 or 1
probe/virsh-list            read-only        lan     @B@ run -- virsh --connect qemu:///system list
    expect: both domains running (acceptance 4)
probe/networks              read-only        lan     @B@ kvm networks
    expect: both active, persistent, autostarted; the Vault's: no forward element: yes, one reservation, no range, DNS off; the Studio's: nat; the default network absent; exit 3 otherwise
probe/domains               read-only        lan     @B@ kvm domains
    expect: both running and autostarted; per domain the row's verdicts from libvirt's live dump, the hardware address equals the reservation's: yes; each QEMU process's VmLck; exit 3 on a false verdict
probe/leases                read-only        lan     @B@ kvm leases
    expect: per network one lease, the reservation's hardware address at the reservation's address: yes (verdicts only)
probe/images                read-only        lan     @B@ kvm images
    expect: virtual and allocated bytes of the cloud image, the base and each disk; the image directory root:root 0711; the bytes available on /
probe/image-packages        read-only        lan     @B@ kvm image-packages
    expect: the image's packages as the build recorded them, D77's four with versions, the simulations' counts
probe/ruleset-after         read-only        lan     @B@ kvm ruleset
    expect: the stateless table (the guard first, the two jumps, the part's chains), the tables beside it; libvirt's tables present: yes; the Vault's bridge in no forward rule: yes; exit 3 otherwise
probe/listeners             read-only        lan     @B@ kvm listeners
    expect: 8081 to 8083 on both gateways held by systemd; libvirt's dnsmasq on the Studio gateway's 53 and on 67; phase 02's dnsmasq on the LAN and loopback only
probe/bridge-sockets        read-only        lan     @B@ run -- sh -c 'systemctl is-active @BSOCKETS@; systemctl is-enabled @BSOCKETS@'
    expect: active six times, enabled six times; any other line stops (exit 3)
probe/engine-ns             read-only        lan     @B@ engine probe
    expect: per proxied port loopback and bridge through the proxy, lan and other refused; instance ports refused everywhere; three engine namespaces, each equal to its proxies'; exit 3 on any other accepted connection
probe/vm-vault              read-only        lan     @B@ kvm probe vault
    expect: SSH by key with the known host key; versions; docker active; no default route, no IPv6 default route, no IPv6 address of global scope; no resolution; no connection to the internet address, the box's LAN and WAN addresses, the Studio's gateway and VM; its gateway's engine ports connect; /health 200 and /v1/models 401 on the three; apt hosts ubuntu.com only; exit 3 on any reach
probe/vm-vault-routed       writing:vm-route lan     @B@ kvm probe vault --with-route
    expect: the same with a default route via its gateway added for the probe and removed after it: no resolution, no connection beyond the bridge, the two IPv6 verdicts; routes after: none; exit 3 on any reach
probe/vm-studio             read-only        lan     @B@ kvm probe studio
    expect: a default route via its gateway; a resolved name; a connection to the internet address; none to the box's LAN address or the Vault's gateway (reported); /health 200 and /v1/models 401; versions; exit 3 without the internet
probe/vm-identity           read-only        lan     @B@ kvm identity
    expect: the machine ids differ and neither is the host's; the host keys differ and each equals its known-hosts entry (verdicts only)
probe/libvirt-guests        read-only        lan     @B@ run -- sh -c "systemctl is-enabled libvirt-guests.service libvirtd.service; grep -E '^[A-Z_]+=' /etc/default/libvirt-guests"
    expect: what a reboot does to the VMs; reported; exit 0 or 1
probe/libvirt-journal       read-only        lan     @B@ run -- journalctl -u libvirtd.service --since '@RUNSTART@' -o short-iso-precise --no-pager
    expect: libvirtd's lines since run/all started; reported
probe/oom                   read-only        lan     @B@ run -- journalctl -k --since '@RUNSTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: the kernel's lines since run/all started: no entry (exit 1); a line is a finding, reported
probe/memory-vms            read-only        lan     @B@ kvm memory
    expect: MemAvailable with both VMs running and fast loaded; VmRSS, VmHWM and VmLck of each QEMU process; the engine's units
diag/serial                 read-only        lan     @B@ kvm serial-tail
    expect: (only with --only) the last 200 lines of each VM's serial log, masked
== split point (fallback of the handoff): everything below moves to a second session ==
== part 4: the second invocation ==
probe/login-stat-before     read-only        lan     sudo -n stat -c '%i %Y %a %U:%G' @LOGIN@
    expect: <inode> <mtime> 600 root:root; never the content
probe/marks-before          read-only        lan     @B@ kvm marks
    expect: per domain its id and its VM's uptime; inode and mtime of the cloud image and the base; the digest of the stateless ruleset
run/all-again               writing:install  lan     start all
    expect: exit 1: 00 done; 01 to 06 "already in place, nothing to do" (01 may be done with its upgrade step, R5 of T04); 06: no byte fetched, nothing built or started; 07 not implemented; limit 4 h
probe/login-stat-after      read-only        lan     sudo -n stat -c '%i %Y %a %U:%G' @LOGIN@
    expect: the line of probe/login-stat-before (else a stop, exit 3)
probe/marks-after           read-only        lan     @B@ kvm marks
    expect: the ids equal, the uptimes grown, the files and the ruleset equal (else a stop, exit 3)
== part 5: the measurements ==
measure/known-answers       writing:requests lan     @B@ engine known-answers
    expect: deep-moe, then fast, each passes through 8081 with the key; MemAvailable before, with deep-moe loaded and after fast; deep-moe's VmRSS; each QEMU's VmLck; exit 1 on a failure (the row's stop: then diag/engine-journal with --only)
probe/oom-after-ka          read-only        lan     @B@ run -- journalctl -k --since '@KASTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: the kernel's lines since the requests began: no entry (exit 1)
diag/engine-journal         read-only        lan     @B@ run -- journalctl -u symbiont-llm.service -k --since '@KASTART@' -o short-iso-precise --no-pager
    expect: (only with --only) the router's and the kernel's lines since the requests began
cells/stop                  writing:engine   lan     sudo -n systemctl stop @BSOCKETS@ @BPROXIES@ @SOCKETS@ @PROXIES@ @UNITS@
    expect: exit 0
probe/cells-before          read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: inactive twelve times; 18 performance; nothing on 8081 to 8083; MemAvailable with the VMs running; an "active" line stops (exit 3)
cells/dir                   writing:cells    lan     sudo -n install -d -m 0700 @S@/t05-cells
    expect: exit 0
cell/4                      writing:cells    lan     cell 4 -m @M@/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 0 -d 0
    expect: two results, build 12359, devices none, n_threads @CORES@; beside T04's 11.34 ± 0.05 tok/s; a disturbed cell runs once more
cells/clean                 writing:cells    lan     sudo -n rm -r @S@/t05-cells
    expect: exit 0 (every file fetched before)
probe/cells-after           read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: as probe/cells-before
cells/start                 writing:engine   lan     sudo -n systemctl start @SOCKETS@ @BSOCKETS@ @UNITS@
    expect: exit 0 (the proxies start with the first connection)
probe/status-after-cells    read-only        lan     @B@ engine status
    expect: as probe/status
local/measurements          writing:repo     local   measurements
    expect: measurements.txt: disk, times, memory, cell 4 beside T04's (the plan's section 6)
== part 6: the probe from the dev link (with Max) ==
probe/guard-before          read-only        lan     @B@ kvm guard
    expect: the guard first in the input chain; its packet count
max/dev-link-probe          read-only        max     the thread's block, run by Max in the dev qube
    expect: exit 4: the session asks Max for the probe from the dev link and waits; Max pastes the block's output; its last line begins with RESULT: pass
probe/guard-after           read-only        lan     @B@ kvm guard
    expect: the count grew by at least 6 (one SYN for each port on each gateway; retransmissions add to it); reported
== part 7: the reboot ==
box/reboot                  writing:reboot   lan     sudo -n systemctl reboot
    expect: sent once, whatever ssh returns
wait/unlock                 read-only        unlock  true
    expect: "Server host key: <type> SHA256:<fp>", exit 255; equal to phase 03's fingerprint (from run/all's progress), else a stop (C6); then exit 4: Max unlocks from his own terminal (block 11 of docs/dev_link.md), then --resume
wait/lan                    read-only        lan     true
    expect: exit 0 (every 10 s, up to 600 s after --resume)
probe/after-boot-networks   read-only        lan     @B@ kvm networks
    expect: as probe/networks, without a step of the installer
probe/after-boot-domains    read-only        lan     @B@ kvm domains
    expect: as probe/domains; both running
probe/after-boot-vault      read-only        lan     @B@ kvm probe vault
    expect: as probe/vm-vault (SSH by key; the codes; the VM's uptime tells a boot from a restore)
probe/after-boot-studio     read-only        lan     @B@ kvm probe studio
    expect: as probe/vm-studio
probe/after-boot-status     read-only        lan     @B@ engine status
    expect: as probe/status
probe/after-boot-ruleset    read-only        lan     @B@ kvm ruleset
    expect: the stateless table equal to probe/ruleset-after's (the load at boot), else a stop (exit 3)
probe/after-boot-analyze    read-only        lan     @B@ run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager; systemd-analyze critical-chain --no-pager'
    expect: the boot's times; libvirtd's and nftables's lines; no unit of this task in the chain; disk ids masked
probe/after-boot-engine-ns  read-only        lan     @B@ engine probe
    expect: as probe/engine-ns
== part 8: the state for T06 ==
probe/final-state           read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' @PKGS@ iptables dhcpcd-base; uname -r; df -B1 -T /; systemctl is-active libvirtd.service @UNITS@ @SOCKETS@ @BSOCKETS@; virsh --connect qemu:///system net-list --all; virsh --connect qemu:///system list --all"
    expect: the versions, the kernel, the free space, the units, the networks and the domains; reported
local/record                writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
"""

STEPS_T05 = parse_table(STEP_TABLE_T05, "T05")

# --- T06: phases 07 and 08, the probes, Max's look, the second invocation, the reboot ----------

T06_RUN_LIMIT_S = 4 * 3600.0  # ends the driver's polling only; the unit goes on (as T05)
# The state value that holds each before-reading of ``stack marks``.
MARKS_VALUE = {"probe/marks-before": "STACK_MARKS", "probe/marks-d92-before": "STACK_MARKS_D92"}
T06_READY_WAIT_S = 900.0  # part 7: both VMs and every service of both stacks after a boot
T06_CELLS_DIR = f"{STATE}/t06-cells"

LIST_HEADER_T06 = """\
dev_install.py: the T06 step list (phases 07 and 08, the probes, Max's look, the second invocation, the measurements, the reboot). Every command reaches the box as
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <alias> '<command>'
aliases: router = --host (symbiont-box, probed once), lan = --lan-host (symbiont-box-lan, every other step), unlock = --unlock-host (symbiont-box-unlock)
placeholders: @T@, @C@, @S@, @B@, @COMMIT@, @UNIT@, @RUNSTART@, @M@, @L@, @CORES@, @UNITS@, @SOCKETS@, @PROXIES@, @BSOCKETS@, @BPROXIES@ as in T05
              @RUN2START@ = the UTC time run/all-again started   @UNIT@=symbiont-install-t06-<slug>-<attempt>
              @SINCE@ = the UTC time the last max step began (R16 C1's window starts at Max's first look)
start <p>: as in T05 (polled every 15 s, then @B@ show progress --from <count>, show state, show network, run -- journalctl -u @UNIT@, show engine, show kvm),
           plus @B@ show stack; --resume re-attaches; run/all and run/all-again have a limit of 4 h from their start (the driver's polling only; exit 3,
           the unit is left running); neither alias answering for 600 s is the stop "the box is lost" (exit 3)
cell <n> <args>: as in T05, its folder @S@/t06-cells and its unit symbiont-t06-<slug>-<attempt>; the background check before and after it
hows: router, lan, unlock (as in T03), local (dev qube), max (Max runs the plan's blocks A and B in the qube, writes block A's output and his
      sentences into a file; exit 4, then --resume --max-file <file>)
marks: read-only; writing:upload (/opt/symbiont/tree only); writing:install (a phase of symbiont-install, with the changes the T06 plan names);
       writing:requests (requests through Open WebUI or the engine that write: sign-ins, an upload and its deletion, known-answer requests);
       writing:convert (one asynchronous conversion in the Vault's Docling, its task file in @S@); writing:engine (systemctl stop and start of the
       engine's units, sockets and proxies, the bridges' included); writing:cells (@S@/t06-cells and the cell's transient unit); writing:reboot;
       writing:repo (files in the clone)
the secrets: the engine's key, the dev config's password, nginx's users hash and the session secrets never leave the box: every output after
       upload/tree comes through @B@, which masks them and the config's values; only stat touches the secret files; the box side prints
       verdicts and counts, never an address, a container or image identifier beyond the pins, a key, a hash or a token
redaction on fetch: as in T05
"""

STEP_TABLE_T06 = """\

label                       mark             how     command
== part 1: the starting state (read-only; T05's box side) ==
probe/connect               read-only        lan     true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id                    read-only        lan     id
    expect: uid=<n>(<login>) ... sudo among the groups; fills the login for redaction
probe/hostname              read-only        lan     hostname
    expect: one line; fills the host name for redaction; never written under the run folder
probe/router-side           read-only        router  true
    expect: exit 0 (SSH on the WAN side, O11) or 255; reported once
probe/stack                 read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' systemd openssl nftables mesa-vulkan-drivers; uname -r"
    expect: as T05 left it; openssl installed (else a stop, exit 3: the users hash needs it)
probe/df                    read-only        lan     df -B1 -T /
    expect: ext4, about 802242871296 available (STATUS 1)
probe/meminfo               read-only        lan     grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
    expect: the four lines
probe/state                 read-only        lan     @B@ show state
    expect: 00 to 06 done
probe/units                 read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@; systemctl is-enabled @UNITS@ @SOCKETS@ @BSOCKETS@'
    expect: active twelve times, enabled twelve times; any other line stops (exit 3)
probe/engine-times-before   read-only        lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: the three units' timestamps
probe/status                read-only        lan     @B@ engine status
    expect: 8081, 8082, 8083: /health 200, /v1/models 401, 401, 200; exit 1 on a differing code
probe/virsh-list            read-only        lan     @B@ run -- virsh --connect qemu:///system list
    expect: both domains running
probe/vm-disks-before       read-only        lan     @B@ kvm images
    expect: each VM's disk allocated before the run, the base, the cloud image, the bytes available on /
probe/dev-config            read-only        lan     sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json
    expect: 600 root:root <bytes>; the file is never printed
probe/ruleset               read-only        lan     @B@ kvm ruleset
    expect: the stateless table as T05 left it; libvirt's tables present
probe/listening             read-only        lan     sudo -n ss -tlnpH
    expect: nothing on 3000, 3001, 5000; addresses redacted
== part 2: the tree, this task's box side, the long run ==
upload/tree                 writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py)
probe/tree                  read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
probe/memory                read-only        lan     @B@ engine memory
    expect: MemAvailable and SwapFree; per engine process VmRSS, VmHWM, VmSwap, RssAnon and RssFile (C12)
probe/chunk                 read-only        lan     @B@ engine chunk
    expect: D90: 200 on 8082 and 8083 with each server's token count and both servers' VmRSS after; a refusal stops with the server's message (exit 3)
probe/vm-docker-vault       read-only        lan     @B@ stack facts vault
    expect: Docker and compose versions, the image store containerd (the classic store stops for the thread, exit 3), 0 images, the free bytes of /, MemTotal, MemAvailable, uptime
probe/vm-docker-studio      read-only        lan     @B@ stack facts studio
    expect: the same for the Studio
dry/preflight               read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase preflight --dry-run
    expect: JSON lines; every required check passes; exit 0
run/all                     writing:install  lan     start all
    expect: exit 1: 00 done; 01 in place (or done with its upgrade step, reported); 02 to 06 "already in place, nothing to do" (04 in place, D90); 07 done (the T06 plan's 6.1, its verify passed); 08 done; 09 "not implemented yet"; limit 4 h
== part 3: after the run (read-only unless marked; every output through @B@) ==
probe/engine-times-after    read-only        lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: all three timestamps equal to probe/engine-times-before's (D90; else a stop, exit 3)
probe/chunk-cl100k          read-only        lan     @B@ stack chunk-tokens
    expect: the chunk's count of cl100k_base tokens by tiktoken inside the Studio's Open WebUI container (added after the approval, named to Max)
probe/images-vault          read-only        lan     @B@ stack images vault --since '@RUNSTART@'
    expect: the three pins with their ids (verdicts), named by their local tag, sizes; no other image; image events since run/all: load 3, tag 3, pull 0 (exit 3 on a differing id or a pull)
probe/images-studio         read-only        lan     @B@ stack images studio --since '@RUNSTART@'
    expect: the five pins with their ids, sizes; pull 5, save 3
probe/containers-vault      read-only        lan     @B@ stack containers vault
    expect: nginx, open-webui, docling running and healthy from their pins; only nginx published, on the VM's address; Open WebUI's network nginx's and its own only (D91); creation times; a container not running with its exit code and the kind of its error (exit 3)
probe/containers-studio     read-only        lan     @B@ stack containers studio
    expect: the five, the same verdicts
probe/model-dirs-studio     read-only        lan     @B@ stack model-dirs studio
    expect: the model directories inside Docling's and Open WebUI's containers with the revisions their caches record (for THIRD_PARTY.md)
probe/webui-port            read-only        lan     @B@ stack webui-port
    expect: per VM 8080 on the VM's address from the host and from inside the VM: refused or no answer, never connected (else the row's stop, exit 3)
probe/isolation-vault       read-only        lan     @B@ stack isolation vault
    expect: D91: from inside Docling's container the sign-in with a hand-written header at open-webui:8080 gets no answer (else exit 3)
probe/isolation-studio      read-only        lan     @B@ stack isolation studio
    expect: the same from Docling's and from SearXNG's container
probe/login-vault           writing:requests lan     @B@ stack login vault
    expect: 401, 401, 200 with role admin and researcher@vault.invalid; sign-up off; D88: a made-up Bearer 401, a made-up token cookie 401, a made-up Bearer with a header of its own 401 on / and on the sign-in, the user count 1 before and after; Tether 403 (exit 3 otherwise)
probe/login-studio          writing:requests lan     @B@ stack login studio
    expect: the same with researcher@studio.invalid; Tether not 403 (its code reported)
probe/settings-vault        read-only        lan     @B@ stack settings vault
    expect: every setting of the plan's section 7 true; the G31 list as verdicts; the version route's latest equal to current (exit 3 on a false verdict)
probe/settings-studio       read-only        lan     @B@ stack settings studio
    expect: every setting true; both bypass toggles on; the engines SearXNG did not register, from its log (reported)
probe/chat-vault            writing:requests lan     @B@ stack chat vault
    expect: T02's prompt 1 to fast through nginx and Open WebUI: the judge passes (exit 3 otherwise)
probe/chat-studio           writing:requests lan     @B@ stack chat studio
    expect: the same
probe/document-vault        writing:requests lan     @B@ stack document vault
    expect: uploaded, converted by Docling, embedded (the embedding unit's slot lines counted), found by the query, deleted; the reranker's slot lines and Open WebUI's two rerank error counts reported (exit 3 on a false verdict)
probe/document-studio       writing:requests lan     @B@ stack document studio
    expect: the same
probe/vm-vault              read-only        lan     @B@ kvm probe vault
    expect: as T05: no default route, no resolution, nothing beyond its bridge, with the stack running (exit 3 on any reach)
probe/lan-ports             read-only        lan     @B@ stack lan-ports
    expect: from the box's own LAN address: 3000 and 3001 401 with the Basic challenge, 5000 refused (exit 3 otherwise)
probe/port-units            read-only        lan     @B@ run -- sh -c 'systemctl is-active symbiont-port-vault.socket symbiont-port-studio.socket; systemctl is-enabled symbiont-port-vault.socket symbiont-port-studio.socket'
    expect: active twice, enabled twice; any other line stops (exit 3)
probe/listeners             read-only        lan     @B@ kvm listeners
    expect: as T05, plus 3000 and 3001 on the LAN address held by systemd
probe/ruleset-after         read-only        lan     @B@ kvm ruleset
    expect: the stateless table equal to probe/ruleset's: phase 08 added no rule (else a stop, exit 3)
probe/oom                   read-only        lan     @B@ run -- journalctl -k --since '@RUNSTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: the kernel's lines since run/all started: no entry (exit 1)
== split point (fallback of the handoff): everything below moves to a second session ==
== part 4: Max ==
max/ports-and-look          read-only        max     the plan's blocks A and B, run by Max in the dev qube
    expect: exit 4: the session asks Max for block A and his look in the browser; he writes block A's output and his three sentences per instance into a file
== part 4b: R16 (D92): the readings before the change, the profiles written, Max's step again ==
upload/tree-d92             writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with D92 and R16's box side); upload/tree repeated, only /opt/symbiont/tree changes (named to Max)
probe/tree-d92              read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
probe/look-journal          read-only        lan     @B@ stack look-journal --since '@SINCE@'
    expect: R16 C1, since Max's step began: per model child its load line (n_slots, n_ctx_slot, kv_unified), the lines "failed to find a memory slot", "failed to find free space in the KV cache", "purging slot", the engine's errors and the slots' launches and releases with their times, and at each failure the count of busy tasks; only the matched part of a line is printed, every other line counted
probe/usage-vault           read-only        lan     @B@ stack usage vault
    expect: R16 C2: per chat of the admin, per answer its time, model, done, error yes or no and the numbers of its stored usage; no text; the sign-in inside the container that probe/settings-vault makes
probe/usage-studio          read-only        lan     @B@ stack usage studio
    expect: the same for the Studio
probe/marks-d92-before      read-only        lan     @B@ stack marks
    expect: R16 C3: the reading to compare with after the change
probe/engine-times-d92-before read-only      lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: the three timestamps equal to probe/engine-times-before's (else a stop, exit 3)
dry/d92                     read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase all --dry-run
    expect: exit 1: 01 to 06 and 08 "already in place, nothing to do"; 07 a dry run, no VM touched; 09 not implemented; any other phase not in place (an upgrade of phase 01 among them) stops here for the thread (exit 3)
run/d92                     writing:install  lan     start all
    expect: exit 1: 01 to 06 and 08 "already in place, nothing to do"; 07 done with the profiles written and nothing else (nothing pulled, carried, tested, written as a file or started); 09 not implemented; limit 4 h
probe/marks-d92-after       read-only        lan     @B@ stack marks
    expect: equal to probe/marks-d92-before's: no container made anew, no file or unit changed (else a stop, exit 3)
probe/engine-times-d92-after read-only       lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: equal to probe/engine-times-before's (else a stop, exit 3)
probe/settings-vault-d92    read-only        lan     @B@ stack settings vault
    expect: every setting of the plan's section 7 true; every profile's function_calling legacy (D92); exit 3 otherwise
probe/settings-studio-d92   read-only        lan     @B@ stack settings studio
    expect: the same for the Studio
max/look-d92                read-only        max     the thread's blocks, run by Max in the dev qube
    expect: exit 4: Max's step again with the thread's blocks; he writes block A's output and his sentences per instance into a file
local/max-report            writing:repo     local   max-report
    expect: max-ports.txt (block A's output, its last line RESULT: pass) and max-look.txt (his sentences), each with its sha256 in the record
probe/usage-vault-2         read-only        lan     @B@ stack usage vault
    expect: R16 C2 once more, with Max's new answers
probe/usage-studio-2        read-only        lan     @B@ stack usage studio
    expect: the same for the Studio
== part 5: the second invocation ==
probe/marks-before          read-only        lan     @B@ stack marks
    expect: per VM the containers' creation times and image ids; the stat lines of the host's secret files and of each users file; the digests of phase 08's units; T05's kvm marks
run/all-again               writing:install  lan     start all
    expect: exit 1: 00 done; 01 to 08 "already in place, nothing to do" (01 may be done with its upgrade step); 09 not implemented; limit 4 h
probe/marks-after           read-only        lan     @B@ stack marks
    expect: equal to probe/marks-before's (else a stop, exit 3)
probe/images-again-studio   read-only        lan     @B@ stack images studio --since '@RUN2START@'
    expect: pull 0, save 0 since run/all-again started
probe/images-again-vault    read-only        lan     @B@ stack images vault --since '@RUN2START@'
    expect: pull 0, load 0, tag 0 since run/all-again started
== part 6: the measurements ==
measure/stack-memory        read-only        lan     @B@ stack memory
    expect: per VM MemTotal, MemAvailable and each container's memory, the stacks idle; the host's memory probe
measure/known-answers       writing:requests lan     @B@ engine known-answers
    expect: deep-moe, then fast, pass beside the running stacks; MemAvailable before, with deep-moe loaded and after; exit 1 on a failure (the row's stop, with the memory figures)
probe/oom-after-ka          read-only        lan     @B@ run -- journalctl -k --since '@KASTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: the kernel's lines since the requests began: no entry (exit 1)
cells/stop                  writing:engine   lan     sudo -n systemctl stop @BSOCKETS@ @BPROXIES@ @SOCKETS@ @PROXIES@ @UNITS@
    expect: exit 0
probe/cells-before          read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: inactive twelve times; 18 performance; nothing on 8081 to 8083; an "active" line stops (exit 3)
cells/dir                   writing:cells    lan     sudo -n install -d -m 0700 @S@/t06-cells
    expect: exit 0
cell/4                      writing:cells    lan     cell 4 -m @M@/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 0 -d 0
    expect: two results, build 12359, devices none, n_threads @CORES@; beside T04's 11.34 and T05's 11.31 tok/s; a disturbed cell runs once more
convert/start               writing:convert  lan     @B@ stack convert-start vault
    expect: a 40-page form of the test document sent to the Vault's Docling asynchronously; its task accepted
cell/4-converting           writing:cells    lan     cell 4 -m @M@/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t @CORES@ -fa 0 -d 0
    expect: the same cell while Docling converts in the Vault
convert/wait                read-only        lan     @B@ stack convert-wait vault
    expect: done; its duration; the Vault VM's MemAvailable and Docling's memory during it (sampled); running at the cell's start and end
cells/clean                 writing:cells    lan     sudo -n rm -r @S@/t06-cells
    expect: exit 0 (every file fetched before)
probe/cells-after           read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
    expect: as probe/cells-before
cells/start                 writing:engine   lan     sudo -n systemctl start @SOCKETS@ @BSOCKETS@ @UNITS@
    expect: exit 0 (the proxies start with the first connection)
probe/status-after-cells    read-only        lan     @B@ engine status
    expect: as probe/status
probe/df-after              read-only        lan     @B@ run -- df -B1 -T /
    expect: the bytes available after
probe/vm-disks              read-only        lan     @B@ kvm images
    expect: each VM's disk allocated after
local/measurements          writing:repo     local   measurements
    expect: measurements.txt: scope item 8 beside T04's and T05's values
== part 7: the reboot ==
box/reboot                  writing:reboot   lan     sudo -n systemctl reboot
    expect: sent once, whatever ssh returns
wait/unlock                 read-only        unlock  true
    expect: "Server host key: <type> SHA256:<fp>", exit 255; equal to phase 03's fingerprint, else a stop (C6); then exit 4: Max unlocks from his own terminal (block 11 of docs/dev_link.md), then --resume
wait/lan                    read-only        lan     true
    expect: exit 0 (every 10 s, up to 600 s after --resume)
wait/stacks                 read-only        lan     @B@ stack wait-ready
    expect: both VMs answer and every service of both stacks runs (healthy where it has a check) within 900 s; the seconds; for a container not running its exit code and the kind of its error (exit 3 past the limit)
probe/after-boot-containers-vault read-only  lan     @B@ stack containers vault
    expect: as probe/containers-vault, with the creation times of probe/marks-after (restarted, not made anew)
probe/after-boot-containers-studio read-only lan     @B@ stack containers studio
    expect: the same for the Studio
probe/after-boot-login-vault writing:requests lan    @B@ stack login vault
    expect: as probe/login-vault
probe/after-boot-login-studio writing:requests lan   @B@ stack login studio
    expect: as probe/login-studio
probe/after-boot-chat-vault writing:requests lan     @B@ stack chat vault
    expect: as probe/chat-vault
probe/after-boot-chat-studio writing:requests lan    @B@ stack chat studio
    expect: as probe/chat-studio
probe/after-boot-ports      read-only        lan     @B@ stack lan-ports
    expect: as probe/lan-ports
probe/after-boot-vault      read-only        lan     @B@ kvm probe vault
    expect: as probe/vm-vault
probe/after-boot-analyze    read-only        lan     @B@ run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager; systemd-analyze critical-chain --no-pager'
    expect: the boot's times; no unit of this task in the critical chain; disk ids masked
== part 7b: R18, the engine's journal behind R17's count (the read-only step named by R18) ==
upload/tree-r18             writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with R18's box side); upload/tree repeated, only /opt/symbiont/tree changes (named to Max)
probe/tree-r18              read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
probe/look-journal-r18      read-only        lan     @B@ stack look-journal --previous-boot --since '2026-11-22 05:10:00 UTC' --until '2026-11-22 05:22:00 UTC'
    expect: the boot before this one, 05:10 to 05:22 UTC: per task of fast its slot, its start, how its slot was chosen, the tokens read anew and written, n_tokens at its release; reported, not asserted; a journal that cannot be read says so (read false) and the list goes on
== part 8: the state for T06b ==
probe/final-state           read-only        lan     @B@ stack final
    expect: per VM the images with ids and sizes, the containers, the settings' verdicts; the bytes available on /
local/record                writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
"""

STEPS_T06 = parse_table(STEP_TABLE_T06, "T06")
TASKS: dict[str, tuple[str, str, tuple[Step, ...]]] = {
    "T03": (LIST_HEADER, STEP_TABLE, STEPS),
    "T04": (LIST_HEADER_T04, STEP_TABLE_T04, STEPS_T04),
    "T05": (LIST_HEADER_T05, STEP_TABLE_T05, STEPS_T05),
    "T06": (LIST_HEADER_T06, STEP_TABLE_T06, STEPS_T06),
}
# T05: steps that run only when the session names them with --only (a diagnosis after a stop).
ONLY_T05 = {"diag/serial", "diag/engine-journal"}
# T04: steps that run only on a condition the driver records (values[<name>] == "1").
CONDITIONAL = {
    "diag/sandbox": "DIAG",
    "upload/tree-2": "FA_CHANGED",
    "probe/tree-2": "FA_CHANGED",
    "run/05": "FA_CHANGED",
}


def list_lines(task: str | None = None) -> list[str]:
    """One task's header and table, or every task's in order (T03's first, unchanged)."""
    lines: list[str] = []
    for name, (header, table, _steps) in TASKS.items():
        if task in (None, name):
            lines += header.rstrip("\n").split("\n") + table.rstrip("\n").split("\n")
    return lines


BOX = f"sudo -n python3 -I {TREE}/scripts/dev_install.py box"
BACKGROUND_COMMAND = (
    f"{BOX} run -- sh -c 'systemctl is-active {' '.join(BACKGROUND_UNITS)}; cat /proc/loadavg'"
)
BRIDGE_SOCKETS = " ".join(
    kvm.bridge_unit_names(k, r)[0] for k in kvm.INSTANCES for r in ("chat", "embed", "rerank")
)
BRIDGE_PROXIES = " ".join(
    kvm.bridge_unit_names(k, r)[1] for k in kvm.INSTANCES for r in ("chat", "embed", "rerank")
)


def _host_packages() -> str:
    from symbiont_install.phases.p06_kvm import PACKAGES

    return " ".join(PACKAGES)


PLACEHOLDERS = {
    "@T@": TREE,
    "@C@": CONFIG,
    "@S@": STATE,
    "@B@": BOX,
    "@K@": engine.key_path(),
    "@M@": defaults.MODELS_DIR,
    "@UNITS@": ENGINE_UNITS,
    "@SOCKETS@": ENGINE_SOCKETS,
    "@PROXIES@": ENGINE_PROXIES,
    # T05 (placeholders of longer names first: @BSOCKETS@ before @SOCKETS@)
    "@BSOCKETS@": BRIDGE_SOCKETS,
    "@BPROXIES@": BRIDGE_PROXIES,
    "@PKGS@": _host_packages(),
    "@LOGIN@": vmimage.login_key(),
}


def fill(command: str, values: dict[str, str]) -> str:
    # The longer names first, so that @BSOCKETS@ is not read as @B@ followed by "SOCKETS@".
    for key, value in sorted(PLACEHOLDERS.items(), key=lambda kv: -len(kv[0])):
        command = command.replace(key, value)
    for key in ("LAN", "WAN", "UNIT", "SINCE", "L", "CORES", "RUNSTART", "RUN2START", "KASTART"):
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


def fetch_commands(unit: str, since: int, task: str = "T03") -> dict[str, str]:
    commands = {
        "progress": f"{BOX} show progress --from {since}",
        "state": f"{BOX} show state",
        "network": f"{BOX} show network",
        "journal": f"{BOX} run -- journalctl -u {unit} -o cat --no-pager",
    }
    if task in ("T04", "T05", "T06"):
        commands["engine"] = f"{BOX} show engine"
    if task in ("T05", "T06"):
        commands["kvm"] = f"{BOX} show kvm"
    if task == "T06":
        commands["stack"] = f"{BOX} show stack"
    return commands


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
# The engine's own log stamp, %d.%02d.%03d.%03d before the level letter (row engine_log_stamp):
# a token of that shape followed by a space, a level letter and a space is kept (T05).
ENGINE_STAMP = re.compile(r"\d+\.\d{2}\.\d{3}\.\d{3}")
ENGINE_LEVEL = re.compile(r" [DIWE] ")


def engine_stamp_position(line: str, start: int, end: int) -> bool:
    return bool(ENGINE_STAMP.fullmatch(line[start:end]) and ENGINE_LEVEL.match(line[end : end + 3]))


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
    kept: tuple[str, ...] = (),
) -> str:
    """``kept``: further networks whose addresses stay (T05: the two VM subnets of defaults.py)."""
    lan = ipaddress.IPv4Network(lan_subnet)
    kept_nets = [ipaddress.IPv4Network(n) for n in kept]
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
            if engine_stamp_position(line, m.start("addr"), m.end("addr")):
                return m.group(0)
            if addr.is_loopback or addr.is_unspecified or addr in DOC_NET or addr in lan:
                return m.group(0)
            if any(addr in net for net in kept_nets):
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
        task: str,
        host: str,
        lan_host: str,
        unlock_host: str,
        runner: Runner,
        unlock_key: Path | None = None,
        wifi_file: Path | None = None,
        max_file: Path | None = None,
        out_root: Path = RUNS,
        fetched: Path | None = None,
        clock: Callable[[], dt.datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        say: Callable[[str], None] = print,
        home: str | None = None,
        repo: Path = REPO,
    ) -> None:
        if task not in TASKS:
            raise ValueError(f"unknown task {task!r}")
        self.task = task
        self.steps = TASKS[task][2]
        self.by_label = {s.label: s for s in self.steps}
        self.aliases = {"router": host, "lan": lan_host, "unlock": unlock_host}
        self.runner = runner
        self.unlock_key = unlock_key
        self.wifi_file = wifi_file
        self.max_file = max_file
        self.out_root = out_root
        self.fetched = fetched or Path(FETCHED.format(task=task.lower())).expanduser()
        self.clock = clock
        self.sleep = sleep
        self.monotonic = monotonic
        self.say = say
        self.home = home if home is not None else str(Path.home())
        self.repo = repo
        self.only_mode = False
        self.state_path = self.fetched / "state.json"
        self.state: dict[str, Any] = {
            "done": [],
            "attempts": {},
            "values": {},
            "path": "router",
            "units": {},
        }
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
        return self.out_root / f"{self.values['DATE']}_{self.task}"

    def record(
        self,
        st: Step,
        attempt: int,
        command: str,
        code: int | None,
        duration: float,
        outputs: dict[str, str],
        status: str,
        note: str | None = None,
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
        if note is not None:
            entry["note"] = note
        with (self.out / "commands.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    def names(self) -> dict[str, Any]:
        names: dict[str, Any] = {
            "login": self.values.get("USER"),
            "host": self.values.get("HOST"),
            "home": self.home,
        }
        if self.task in ("T05", "T06"):
            names["kept"] = engine.VM_SUBNETS
        return names

    def write(
        self,
        st: Step,
        attempt: int,
        part: str,
        data: bytes,
        *,
        progress: bool = False,
        extension: str = "txt",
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
        if part == "stdout" or extension != "txt":
            name = f"{st.slug}{suffix}.{extension}"
        else:
            name = f"{st.slug}{suffix}.{part}.txt"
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
            and st.label not in ("probe/router-after-02", "probe/router-side")
        ):
            return "lan"
        return st.how

    def steps_from(self, resume: bool) -> list[Step]:
        if not resume:
            return list(self.steps)
        done = set(self.state["done"])
        return [s for s in self.steps if s.label not in done]

    def run(
        self, *, resume: bool = False, through: str | None = None, only: str | None = None
    ) -> int:
        for name, label in (("--through", through), ("--only", only)):
            if label is not None and label not in self.by_label:
                self.say(f"{name}: unknown step {label}")
                return 2
        # --only runs one step of the list again (after a fix: upload/tree with the new commit).
        self.only_mode = only is not None
        steps = [self.by_label[only]] if only else self.steps_from(resume)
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
        condition = CONDITIONAL.get(st.label) if st.task == "T04" else None
        if condition is not None and self.values.get(condition) != "1":
            self.record(st, 0, st.command, None, 0.0, {}, f"skipped: {condition} not set")
            self.say(f"-- {st.label} skipped ({condition} not set)")
            return
        if st.task == "T05" and st.label in ONLY_T05 and not self.only_mode:
            self.record(st, 0, st.command, None, 0.0, {}, "skipped: runs only with --only")
            self.say(f"-- {st.label} skipped (runs only with --only)")
            return
        if st.task in ("T05", "T06") and st.label == "measure/known-answers":
            self.values["KASTART"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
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
            if st.task == "T05":
                self.say(
                    "Max: run the thread's block for the probe from the dev link in the qube, "
                    "paste its output to the session, then --resume"
                )
            elif st.task == "T06" and st.label == "max/look-d92":
                self.say(
                    "Max: run the thread's blocks for the second look in the qube, look at both "
                    "instances in the browser, write block A's output and your sentences per "
                    "instance into a file, then --resume --max-file <file>"
                )
            elif st.task == "T06":
                self.say(
                    "Max: run blocks A and B of the T06 plan's section 11 in the qube, look at both "
                    "instances in the browser, write block A's output and your three sentences per "
                    "instance into a file, then --resume --max-file <file>"
                )
            else:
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
        if st.cell is not None:
            self.run_cell(st, attempt)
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
        codes = codes_for(st)
        status = "done" if result.returncode in codes else "failed"
        if st.label in STDIN_STEPS:  # what went on stdin, never its content
            note = STDIN_STEPS[st.label]
            if note == "archive":
                note = f"git archive {self.values['COMMIT']} {' '.join(UPLOADED)}"
            command = f"{command}  (stdin: {note})"
        self.record(st, attempt, command, result.returncode, result.duration, outputs, status)
        if result.returncode == 255 and 255 not in codes:
            if st.label == "probe/connect":
                raise Stop("the box does not answer over " + self.aliases[self.how(st)], 1)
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
        elif st.label in ("probe/tree", "probe/tree-d92", "probe/tree-r18"):
            expected = self.archive()[1]
            if text.strip() != expected:
                raise Stop("the tree on the box differs from the archive of the commit")
        elif st.label == "capture/ubuntu-sources":
            hosts = apt_hosts(text)
            others = sorted(
                h for h in hosts if not (h == "ubuntu.com" or h.endswith(".ubuntu.com"))
            )
            self.values["FOREIGN_MIRRORS"] = ",".join(others)
        elif st.task == "T04":
            self.after_t04(st, text)
        elif st.task == "T05":
            self.after_t05(st, text)
        elif st.task == "T06":
            self.after_t06(st, text)

    def after_t05(self, st: Step, text: str) -> None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if st.label in ("probe/sim-kvm", "probe/sim-upgrade"):
            removals = sim_removals(text)
            if removals:
                raise Stop(f"{st.label}: the simulation would remove {', '.join(removals)}")
            kernels = kernel_installs(text)
            if kernels:
                raise Stop(
                    f"{st.label}: the simulation would install {', '.join(kernels)}: "
                    "a question to the thread before run/all"
                )
        elif st.label == "probe/tree":
            if text.strip() != self.archive()[1]:
                raise Stop("the tree on the box differs from the archive of the commit")
        elif st.label == "probe/df":
            available = df_available(text)
            need = vmimage.CLOUD_IMAGE.size + defaults.VM_BASE_GB * 1024**3
            if available is None or available < need:
                raise Stop(f"{st.label}: {available} bytes available, the images need {need}")
        elif st.label in ("probe/units", "probe/bridge-sockets"):
            odd = [line for line in lines if line not in ("active", "enabled")]
            if odd:
                raise Stop(f"{st.label}: not every unit is active and enabled: {odd}")
        elif st.label in ("probe/cells-before", "probe/cells-after"):
            if "active" in lines:
                raise Stop(f"{st.label}: an engine unit is active during the cell")
        elif st.label == "probe/login-stat-before":
            self.values["LOGIN_STAT"] = text.strip()
        elif st.label == "probe/login-stat-after" and text.strip() != self.values.get("LOGIN_STAT"):
            raise Stop("the VMs' login key file changed between the two invocations")
        elif st.label == "probe/marks-before":
            self.values["MARKS"] = text.strip()
        elif st.label == "probe/marks-after":
            why = marks_differ(self.values.get("MARKS", ""), text)
            if why:
                raise Stop(f"the second invocation changed the box: {why}")
        elif st.label == "probe/ruleset-after":
            self.values["RULESET"] = stateless_table(text)
        elif st.label == "probe/after-boot-ruleset" and stateless_table(text) != self.values.get(
            "RULESET"
        ):
            raise Stop("the ruleset loaded at boot differs from the one after the run")

    def after_t06(self, st: Step, text: str) -> None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if st.label == "probe/stack":
            if not any(line.startswith("openssl ") for line in lines):
                raise Stop("probe/stack: openssl is not installed; phase 07's users hash needs it")
        elif st.label in ("probe/units", "probe/port-units"):
            odd = [line for line in lines if line not in ("active", "enabled")]
            if odd:
                raise Stop(f"{st.label}: not every unit is active and enabled: {odd}")
        elif st.label == "probe/engine-times-before":
            self.values["ENGINE_TIMES"] = text.strip()
        elif st.label in (
            "probe/engine-times-after",
            "probe/engine-times-d92-before",
            "probe/engine-times-d92-after",
        ):
            if text.strip() != self.values.get("ENGINE_TIMES"):
                raise Stop(f"{st.label}: an engine unit was restarted (D90 expects none)")
        elif st.label == "probe/ruleset":
            self.values["RULESET"] = stateless_table(text)
        elif st.label == "probe/ruleset-after":
            if stateless_table(text) != self.values.get("RULESET"):
                raise Stop("the ruleset changed: phase 08 must add no rule (D83)")
        elif st.label in ("probe/marks-before", "probe/marks-d92-before"):
            self.values[MARKS_VALUE[st.label]] = text
        elif st.label in ("probe/marks-after", "probe/marks-d92-after"):
            name = MARKS_VALUE[st.label.replace("-after", "-before")]
            before = _json_or_none(self.values.get(name, "")) or {}
            after = _json_or_none(text) or {}
            for part in ("stack", "users_files", "secrets", "units"):
                if before.get(part) != after.get(part):
                    raise Stop(f"{st.label}: the invocation changed the {part} (a container anew?)")
            why = marks_differ(json.dumps(before.get("kvm")), json.dumps(after.get("kvm")))
            if why:
                raise Stop(f"{st.label}: {why}")
        elif st.label == "dry/d92":
            why = dry_verdict_d92(text)
            if why:
                raise Stop(f"dry/d92: {why}; run/d92 waits for the thread")
        elif st.label in ("probe/settings-vault-d92", "probe/settings-studio-d92"):
            settings = (_json_or_none(text) or {}).get("settings") or {}
            profiles = {k: v for k, v in settings.items() if k.startswith("profile ")}
            odd = sorted(k for k, v in profiles.items() if v.get("function_calling") is not True)
            if not profiles or odd:
                raise Stop(f"{st.label}: a profile not in the legacy mode (D92): {odd or 'none'}")
        elif st.label.startswith("probe/images-again"):
            events = (_json_or_none(text) or {}).get("events") or {}
            moved = {k: v for k, v in events.items() if k in ("pull", "load", "tag", "save") and v}
            if moved:
                raise Stop(f"{st.label}: the second invocation moved images: {moved}")
        elif st.label in ("probe/cells-before", "probe/cells-after") and "active" in lines:
            raise Stop(f"{st.label}: an engine unit is active during the cells")

    def local_max_report(self, st: Step, attempt: int) -> None:
        """Max's block A and his sentences, from --max-file, into the run folder with their
        sha256 (handoff scope item 7)."""
        if self.max_file is None or not self.max_file.exists():
            raise Stop(
                "local/max-report needs --max-file with block A's output and the sentences", 2
            )
        text = redact_text(self.max_file.read_text(encoding="utf-8"), **self.names())
        lines = text.splitlines()
        cut = next((i for i, line in enumerate(lines) if line.startswith("RESULT:")), None)
        if cut is None:
            raise Stop("local/max-report: block A's RESULT line is missing from --max-file")
        outputs = self.write_local(st, attempt, "max-ports.txt", lines[: cut + 1])
        outputs |= self.write_local(st, attempt, "max-look.txt", lines[cut + 1 :])
        result = lines[cut]
        self.record(st, attempt, "max-report", 0, 0.0, outputs, "done", note=result)
        if result.strip() != "RESULT: pass":
            raise Stop(f"Max's block A: {result} (acceptance item 9; a question to the thread)")

    def after_t04(self, st: Step, text: str) -> None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if st.label == "probe/sim-gomp":
            removals = sim_removals(text)
            if removals:
                raise Stop(f"{st.label}: the simulation would remove {', '.join(removals)}")
        elif st.label == "probe/tree-2":
            if text.strip() != self.archive()[1]:
                raise Stop("the tree on the box differs from the archive of the commit")
        elif st.label == "probe/df":
            available = df_available(text)
            if available is None or available < manifest_default_bytes():
                raise Stop(f"{st.label}: {available} bytes available, the lineup needs more")
        elif st.label in ("probe/units", "probe/after-boot-units"):
            odd = [line for line in lines if line not in ("active", "enabled")]
            if odd:
                raise Stop(f"{st.label}: not every unit is active and enabled: {odd}")
        elif st.label in ("probe/cells-before", "probe/cells-after"):
            if "active" in lines:
                raise Stop(f"{st.label}: an engine unit is active during the cells")
        elif st.label == "probe/key-before":
            self.values["KEY_STAT"] = text.strip()
        elif st.label == "probe/key-after" and text.strip() != self.values.get("KEY_STAT"):
            raise Stop("the key file changed between the two invocations (inode or mtime)")

    # -- phases --

    def unit_fields(self, how: str, unit: str) -> dict[str, str] | None:
        res = self.ssh(how, poll_command(unit), timeout=60)
        if res.returncode != 0:
            return None
        return dict(line.split("=", 1) for line in res.stdout.decode().splitlines() if "=" in line)

    @staticmethod
    def still_running(fields: dict[str, str] | None) -> bool:
        return bool(fields) and (
            fields.get("SubState") in ("running", "start")
            or fields.get("ActiveState") in ("activating", "reloading")
        )

    def run_phase(self, st: Step, attempt: int) -> None:
        how = self.how(st)
        prior = self.state.setdefault("units", {}).get(st.label)
        if prior and self.still_running(self.unit_fields(how, prior["unit"])):
            # --resume after a lost connection: the run goes on on the box; poll it again.
            unit, since, attempt = prior["unit"], prior["since"], prior["attempt"]
            self.state["attempts"][st.label] = attempt
            self.values["UNIT"] = unit
            self.say(f"re-attached to {unit}, which still runs")
        else:
            prefix = {"T04": "t04-", "T05": "t05-", "T06": "t06-"}.get(st.task, "")
            unit = f"symbiont-install-{prefix}{st.slug.removeprefix('run-')}-{attempt}"
            self.values["UNIT"] = unit
            count = self.ssh(how, COUNT_COMMAND)
            if count.returncode != 0:
                raise Stop(
                    f"{st.label}: cannot read the progress file's length (exit {count.returncode})",
                    5,
                )
            since = int(count.stdout.decode().strip() or "0")
            if st.task in ("T04", "T05", "T06") and st.label == "run/all":
                self.values["RUNSTART"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
            if st.task == "T06" and st.label == "run/all-again":
                self.values["RUN2START"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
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
            if st.task in ("T04", "T05", "T06"):
                self.state["units"][st.label] = {"unit": unit, "since": since, "attempt": attempt}
                self.save()
        limit = {"T04": LONG_RUN_LIMIT_S, "T05": T05_RUN_LIMIT_S, "T06": T06_RUN_LIMIT_S}.get(
            st.task
        )
        status = self.poll(st, unit, how, limit=limit)
        outputs: dict[str, str] = {}
        fetched = {}
        for part, cmd in fetch_commands(unit, since, st.task).items():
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

    def poll(self, st: Step, unit: str, how: str, limit: float | None = None) -> dict[str, str]:
        cmd = poll_command(unit)
        silent_since: float | None = None
        deadline = self.monotonic() + limit if limit is not None else None
        while True:
            if deadline is not None and self.monotonic() >= deadline:
                raise Stop(
                    f"{st.label}: {unit} did not finish within {limit:.0f} s; it is left running, "
                    "--resume re-attaches to it"
                )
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
            if event.get("step") is None and event.get("status") == "done" and event.get("data"):
                data = event["data"]
                if event.get("phase") == "04_engine" and data.get("backend"):
                    self.values["BACKEND"] = data["backend"]
                    self.values["L"] = engine.server_dir(data["backend"])
                if event.get("phase") == "05_models" and data.get("threads"):
                    self.values["CORES"] = str(data["threads"])

    # -- T04: the cells --

    def run_cell(self, st: Step, attempt: int) -> None:
        number, args = st.cell
        try:
            filled = fill(args, self.values)
        except KeyError as exc:
            raise Stop(f"{st.label}: {exc.args[0]}") from None
        prefix, cells_dir = cell_place(st.task)
        name = st.slug if st.task == "T06" else f"cell-{number}"
        for rerun in (False, True):
            unit = f"symbiont-{prefix}-{name}-{attempt}"
            base = f"{cells_dir}/{name}-{attempt}"
            before = self.background(st, attempt, "background-before")
            command = cell_command(number, attempt, self.values["L"], filled, st.task, name)
            started = self.ssh("lan", command)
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
                raise Stop(f"{st.label}: the cell's unit did not start (exit {started.returncode})")
            status = self.poll(st, unit, "lan")
            code = int(status.get("ExecMainStatus", "-1") or -1)
            result = self.ssh("lan", f"sudo -n cat {base}.json")
            errors = self.ssh("lan", f"sudo -n cat {base}.stderr")
            outputs = self.write(st, attempt, "json", result.stdout, extension="json")
            outputs |= self.write(st, attempt, "stderr", errors.stdout)
            after = self.background(st, attempt, "background-after")
            why = cell_validity(result.stdout, args, self.values.get("CORES"))
            ok = code == 0 and why is None
            self.record(
                st, attempt, poll_command(unit), code, 0.0, outputs, "done" if ok else "failed"
            )
            if not ok:
                raise Stop(f"{st.label}: exit {code}; {why or 'the cell failed'}")
            self.values[f"CELL{number}"] = str(attempt)
            if not rerun and (disturbed(before) or disturbed(after)):
                self.say(f"{st.label}: a background service ran; the cell runs once more")
                attempt += 1
                self.state["attempts"][st.label] = attempt
                self.save()
                continue
            return

    def background(self, st: Step, attempt: int, part: str) -> str:
        res = self.ssh("lan", BACKGROUND_COMMAND)
        outputs = self.write(st, attempt, part, res.stdout)
        self.record(st, attempt, BACKGROUND_COMMAND, res.returncode, res.duration, outputs, "done")
        return res.stdout.decode("utf-8", "replace")

    # -- T04: local steps --

    def fetched_text(self, label: str, part: str = "stdout", attempt: int | None = None) -> str:
        st = self.by_label[label]
        n = attempt if attempt is not None else self.state["attempts"].get(label, 1)
        path = self.fetched / st.slug / str(n) / part
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def local_known_answers(self, st: Step, attempt: int) -> None:
        events = [
            json.loads(line)
            for line in self.fetched_text("run/all", "progress").splitlines()
            if line.strip()
        ]
        final = next(
            (
                e
                for e in reversed(events)
                if e.get("phase") == "05_models" and e.get("step") is None and e.get("data")
            ),
            None,
        )
        if final is None:
            self.record(st, attempt, "known-answers", 1, 0.0, {}, "failed")
            raise Stop("run/all's progress carries no final event of phase 05")
        lines, diag = known_answer_table(final["data"], engine_sizes())
        self.values["DIAG"] = "1" if diag else "0"
        outputs = self.write_local(st, attempt, "known-answers.txt", lines)
        self.record(st, attempt, "known-answers", 0, 0.0, outputs, "done")
        if diag:
            self.say(
                "a GPU entry's weights are not on the device (the plan's 3.5): diag/sandbox runs"
            )

    def local_cells(self, st: Step, attempt: int) -> None:
        cells = {}
        for n in range(1, 9):
            label = f"cell/{n}"
            counted = int(self.values.get(f"CELL{n}", "0") or 0)
            text = self.fetched_text(label, "json", counted) if counted else ""
            cells[n] = json.loads(text) if text.strip() else []
        t02 = {n: json.loads((REPO / path).read_text()) for n, path in T02_CELLS.items()}
        lines, state, findings = cells_report(cells, t02)
        changed = state != defaults.ENGINE_CPU_FLASH_ATTN
        self.values["FA_CHANGED"] = "1" if changed else "0"
        self.values["FA_STATE"] = state
        outputs = self.write_local(st, attempt, "cells.txt", lines)
        self.record(st, attempt, "cells", 0, 0.0, outputs, "done")
        for finding in findings:
            self.say(f"finding for the thread: {finding}")
        if changed:
            self.state["done"].append(st.label)
            self.save()
            raise Stop(
                f"the rule sets the CPU presets' flash attention to {state!r}; commit the new "
                "default of ENGINE_CPU_FLASH_ATTN with its test, then --resume",
                4,
            )

    def write_local(self, st: Step, attempt: int, name: str, lines: list[str]) -> dict[str, str]:
        self.out.mkdir(parents=True, exist_ok=True)
        path = self.out / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {name: hashlib.sha256(path.read_bytes()).hexdigest()}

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
                / self.by_label[label].slug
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
        st = self.by_label[label]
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

    def local_measurements(self, st: Step, attempt: int) -> None:
        report = measurements_report_t06 if st.task == "T06" else measurements_report
        lines = report(self.fetched_text, self.values, REPO)
        outputs = self.write_local(st, attempt, "measurements.txt", lines)
        self.record(st, attempt, "measurements", 0, 0.0, outputs, "done")

    def local_record(self, st: Step, attempt: int) -> None:
        """Every output must hold the digest of the last record that names it. A local step writes
        its file under the same name at every attempt (write_local), so an earlier attempt of the
        same step names a digest that the later attempt replaced: that record is superseded and
        listed in the note, not a difference. Any other mismatch stops."""
        entries = [
            json.loads(line) for line in (self.out / "commands.jsonl").read_text().splitlines()
        ]
        last: dict[str, tuple[str, str]] = {}
        for entry in entries:
            for name, digest in entry.get("outputs", {}).items():
                last[name] = (entry["label"], digest)
        missing, superseded = [], []
        for entry in entries:
            for name, digest in entry.get("outputs", {}).items():
                label, final = last[name]
                if digest != final and label == entry["label"]:
                    superseded.append(f"{name} of {label} attempt {entry['attempt']}")
                    continue
                path = self.out / name
                if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    missing.append(name)
        status = "done" if not missing else "failed"
        note = "superseded by a later attempt: " + ", ".join(superseded) if superseded else None
        self.record(st, attempt, "record", 0 if not missing else 1, 0.0, {}, status, note=note)
        if note:
            self.say(note)
        if missing:
            raise Stop("outputs differ from their record: " + ", ".join(missing))


# --- T04: the cells, the known-answer table and the evidence of the plan's 3.5 ------------------

# T02's raw files beside cells 1, 2, 3, 7 and 8 (the T04 handoff's table).
T02_CELLS = {
    1: "docs/benchmarks/2026-11-k9/2026-11-19_run-vulkan-fast-bench-fa0.json",
    2: "docs/benchmarks/2026-11-k9/2026-11-19_run-vulkan-deep-alt-bench-fa0.json",
    3: "docs/benchmarks/2026-11-k9/2026-11-19_run-vulkan-moe-bench-devnone.json",
    7: "docs/benchmarks/2026-11-k9/2026-11-19_run-vulkan-fast-bench-devnone.a2.json",
    8: "docs/benchmarks/2026-11-k9/2026-11-19_run-cpu-deep-alt-bench-t14.json",
}
CELL_NAMES = {
    1: ("fast", "GPU, all layers, off"),
    2: ("deep", "GPU, all layers, off"),
    3: ("deep-moe", "no device, one thread per physical core, on"),
    4: ("deep-moe", "no device, one thread per physical core, off"),
    5: ("fast-vision", "no device, one thread per physical core, on"),
    6: ("fast-vision", "no device, one thread per physical core, off"),
    7: ("fast", "no device, one thread per physical core, on"),
    8: ("deep", "no device, one thread per physical core, on"),
}


def cell_place(task: str) -> tuple[str, str]:
    return {"T05": ("t05", T05_CELLS_DIR), "T06": ("t06", T06_CELLS_DIR)}.get(
        task, ("t04", CELLS_DIR)
    )


def cell_command(
    number: int,
    attempt: int,
    server_dir: str,
    args: str,
    task: str = "T04",
    name: str | None = None,
) -> str:
    """The cell's transient unit; T06 names a cell by its step, so that one cell runs twice."""
    prefix, cells_dir = cell_place(task)
    name = name or f"cell-{number}"
    base = f"{cells_dir}/{name}-{attempt}"
    return (
        f"sudo -n systemd-run --quiet --unit=symbiont-{prefix}-{name}-{attempt} "
        f"-p RemainAfterExit=yes --uid={defaults.ENGINE_USER} --gid={defaults.ENGINE_USER} "
        "-p SupplementaryGroups=render -p SupplementaryGroups=video "
        f"-p StandardOutput=file:{base}.json -p StandardError=file:{base}.stderr "
        f"-E XDG_CACHE_HOME={defaults.ENGINE_CACHE_DIR} -E LC_ALL=C {server_dir}/llama-bench {args}"
    )


def disturbed(background: str) -> bool:
    """A background service active or activating (the last line is /proc/loadavg)."""
    return any(line.strip() in ("active", "activating") for line in background.splitlines())


def cell_validity(raw: bytes, args: str, cores: str | None) -> str | None:
    """None for a valid cell, else the reason (R7: a GPU row is told by devices and layers)."""
    try:
        rows = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "no JSON from llama-bench"
    depths = re.search(r"-d (\S+)", args)
    expected = 2 * len(depths.group(1).split(",")) if depths else 2
    if not isinstance(rows, list) or len(rows) != expected:
        return f"{len(rows) if isinstance(rows, list) else 'no'} results, {expected} expected"
    gpu = "-ngl 99" in args
    for row in rows:
        if row.get("build_number") != engine.BUILD or not engine.COMMIT.startswith(
            str(row.get("build_commit", "x"))
        ):
            return "a result of another build"
        if gpu:
            if not (
                "Vulkan" in str(row.get("backends"))
                and "Arc" in str(row.get("gpu_info"))
                and row.get("devices") == "auto"
                and row.get("n_gpu_layers") == 99
            ):
                return "a GPU row that names no GPU device (R7)"
        elif row.get("devices") != "none" or (cores and str(row.get("n_threads")) != cores):
            return "a CPU row with a device or another thread count"
    return None


def cell_rows(rows: list[dict[str, Any]]) -> dict[tuple[str, int], tuple[float, float]]:
    """(test, depth) -> (mean, sd) of tokens per second; test pp512 or tg128."""
    out = {}
    for row in rows:
        test = f"pp{row['n_prompt']}" if row.get("n_prompt") else f"tg{row['n_gen']}"
        out[(test, int(row.get("n_depth", 0)))] = (float(row["avg_ts"]), float(row["stddev_ts"]))
    return out


def winner(on: tuple[float, float] | None, off: tuple[float, float] | None) -> str:
    """The state with the higher tg128; a difference under the sum of the two sds is a tie."""
    if on is None or off is None:
        return "missing"
    if abs(on[0] - off[0]) < on[1] + off[1]:
        return "tie"
    return "on" if on[0] > off[0] else "off"


def flash_attention_rule(cells: dict[int, list[dict[str, Any]]]) -> tuple[str, dict[str, str]]:
    """The handoff's rule at depth 4096: both entries name the same winner, else off."""
    verdicts = {}
    for name, on, off in (("deep-moe", 3, 4), ("fast-vision", 5, 6)):
        a = cell_rows(cells.get(on, [])).get(("tg128", 4096))
        b = cell_rows(cells.get(off, [])).get(("tg128", 4096))
        verdicts[name] = winner(a, b)
    values = set(verdicts.values())
    state = values.pop() if len(values) == 1 and values <= {"on", "off"} else "off"
    return state, verdicts


def fmt(value: tuple[float, float] | None) -> str:
    return "n/a" if value is None else f"{value[0]:.2f} ± {value[1]:.2f}"


def cells_report(
    cells: dict[int, list[dict[str, Any]]], t02: dict[int, list[dict[str, Any]]]
) -> tuple[list[str], str, list[str]]:
    lines = [
        "T04: the eight cells (llama-bench of the installed build, tok/s mean ± sd over 3)",
        "",
        "cell entry device and flash attention: depth pp512 tg128 devices n_gpu_layers n_threads",
    ]
    for n in range(1, 9):
        name, how = CELL_NAMES[n]
        rows = cell_rows(cells.get(n, []))
        first = (cells.get(n) or [{}])[0]
        for depth in sorted({d for _t, d in rows}):
            lines.append(
                f"{n} {name} {how}: {depth} {fmt(rows.get(('pp512', depth)))} "
                f"{fmt(rows.get(('tg128', depth)))} {first.get('devices')} "
                f"{first.get('n_gpu_layers')} {first.get('n_threads')}"
            )
    lines += ["", "beside T02's (under powersave), tg128 and pp512 at depth 0:"]
    for n, rows in sorted(t02.items()):
        mine, theirs = cell_rows(cells.get(n, [])), cell_rows(rows)
        lines.append(
            f"{n} {CELL_NAMES[n][0]}: T04 tg128 {fmt(mine.get(('tg128', 0)))}, pp512 "
            f"{fmt(mine.get(('pp512', 0)))}; T02 tg128 {fmt(theirs.get(('tg128', 0)))}, pp512 "
            f"{fmt(theirs.get(('pp512', 0)))}"
        )
    state, verdicts = flash_attention_rule(cells)
    lines += [
        "",
        "flash attention of the CPU presets (depth 4096; a difference under sd1 + sd2 is a tie,",
        "about 1.7 to 2.4 standard errors of the difference at three repetitions):",
        *(f"  {name}: {verdict}" for name, verdict in verdicts.items()),
        f"  the CPU presets take: {state} (the default was {defaults.ENGINE_CPU_FLASH_ATTN})",
    ]
    moe_cell = 3 if state == "on" else 4
    lines.append(
        f"  the lineup's rate of deep-moe: cell {moe_cell}, tg128 at depth 0 "
        f"{fmt(cell_rows(cells.get(moe_cell, [])).get(('tg128', 0)))}"
    )
    findings = []
    lines += ["", "D50 read again under the shipped governor (tg128 at depth 0):"]
    for name, gpu, cpu in (("fast", 1, 7), ("deep", 2, 8)):
        g = cell_rows(cells.get(gpu, [])).get(("tg128", 0))
        c = cell_rows(cells.get(cpu, [])).get(("tg128", 0))
        if g is None or c is None:
            lines.append(f"  {name}: a cell is missing")
            continue
        lower = c[0] - g[0] > g[1] + c[1]
        note = "GPU below the CPU by more than sd1 + sd2: a finding" if lower else "no finding"
        lines.append(f"  {name}: GPU {fmt(g)}, CPU {fmt(c)}: {note}")
        if lower:
            findings.append(f"D50: {name} GPU {fmt(g)} below CPU {fmt(c)}")
    return lines, state, findings


def engine_sizes() -> dict[str, int]:
    from symbiont_install import manifest

    return {e.name: e.size for e in manifest.load()}


def manifest_default_bytes() -> int:
    from symbiont_install import manifest

    return manifest.total_bytes(manifest.select(manifest.load(), []))


def gpu_evidence_missing(answer: dict[str, Any], size: int) -> bool:
    """The plan's 3.5: a GPU entry whose VmRSS exceeds half its file size and whose DRM keys name
    no memory counts as not loaded on the device."""
    instance = answer.get("instance") or {}
    rss = instance.get("VmRSS")
    drm = [k for keys in instance.get("drm") or [] for k in keys if k.startswith("drm-total")]
    return rss is not None and rss > size / 2 and not drm


def known_answer_table(data: dict[str, Any], sizes: dict[str, int]) -> tuple[list[str], bool]:
    lines = ["T04: the known-answer requests of phase 05 (run/all), in the order asked", ""]
    lines.append("entry place status pass why elapsed_s VmRSS VmHWM drm reply")
    diag = False
    for a in data.get("known_answers") or []:
        inst = a.get("instance") or {}
        lines.append(
            f"{a['entry']} {a['place']} {a['status']} {a['pass']} {a['why']} {a['elapsed_s']} "
            f"{inst.get('VmRSS')} {inst.get('VmHWM')} {inst.get('drm')} {a['content']!r}"
        )
        if a.get("place") == "gpu" and gpu_evidence_missing(a, sizes.get(a["entry"], 0)):
            diag = True
            lines.append(f"  {a['entry']}: the weights are not on the device by the plan's 3.5")
    for key in ("embedding", "rerank"):
        lines.append(f"{key}: {json.dumps(data.get(key), sort_keys=True)}")
    lines.append(f"threads: {data.get('threads')} ({data.get('threads_counted')})")
    lines.append(f"fetched bytes: {data.get('fetched_bytes')}")
    return lines, diag


def df_available(text: str) -> int | None:
    """The Available column of ``df -B1 -T /``."""
    rows = [line.split() for line in text.splitlines() if line.strip()]
    if len(rows) < 2 or "Available" not in rows[0]:
        return None
    column = rows[0].index("Available")
    try:
        return int(rows[1][column])
    except (IndexError, ValueError):
        return None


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


def kernel_installs(text: str) -> list[str]:
    """T05: a host package simulation that would bring a kernel (a question to the thread)."""
    names = []
    for line in text.splitlines():
        m = re.match(r"^Inst (linux-(?:image|modules|headers)\S*)", line)
        if m and m.group(1) not in names:
            names.append(m.group(1))
    return names


def stateless_table(text: str) -> str:
    """The stateless listing of the table of phase 02 in the output of ``box kvm ruleset``."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("== "):
            inside = line.startswith("== nft -s list table")
            continue
        if inside:
            out.append(line)
    return "\n".join(out).strip()


def marks_differ(before: str, after: str) -> str | None:
    """T05: what a second invocation must leave as it was (the plan's step 51)."""
    try:
        a, b = json.loads(before), json.loads(after)
    except json.JSONDecodeError:
        return "the marks are not readable"
    for key in ("domains",):
        for name, mark in (a.get(key) or {}).items():
            other = (b.get(key) or {}).get(name) or {}
            if mark.get("id") != other.get("id"):
                return f"{name} has another domain id (restarted)"
            if (other.get("uptime_s") or 0) <= (mark.get("uptime_s") or 0):
                return f"{name}'s uptime did not grow (rebooted)"
    if a.get("files") != b.get("files"):
        return "an image file changed"
    if a.get("ruleset_digest") != b.get("ruleset_digest"):
        return "the ruleset changed"
    return None


def host_key_line(stderr: str) -> str | None:
    m = re.search(r"Server host key: (\S+) (SHA256:\S+)", stderr)
    return f"Server host key: {m.group(1)} {m.group(2)}" if m else None


IN_PLACE = "already in place, nothing to do"
PHASES_T04 = ("00_preflight", "01_base", "02_network", "03_encryption", "04_engine", "05_models")


def phase_verdict_t04(st: Step, code: int, finals: dict[str, dict[str, Any]]) -> str | None:
    """T04: run/all and run/all-again end at phase 06; run/05 runs phase 05 alone."""

    def status(phase: str) -> str | None:
        return finals.get(phase, {}).get("status")

    def msg(phase: str) -> str:
        return finals.get(phase, {}).get("msg", "") or ""

    if st.phase == "05":
        if code != 0 or status("05_models") != "done":
            return f"exit {code}: {msg('05_models') or 'no final event'}"
        return None
    bad = [p for p in PHASES_T04 if status(p) != "done"]
    kvm = msg("06_kvm")
    if code != 1 or bad or "not implemented yet" not in kvm:
        detail = "; ".join(f"{p}: {msg(p)}" for p in bad) or "none"
        return f"exit {code}; not done: {detail}; phase 06: {kvm}"
    if st.label == "run/all-again":
        for phase in ("02_network", "03_encryption", "04_engine", "05_models"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        data04 = finals["04_engine"].get("data") or {}
        data05 = finals["05_models"].get("data") or {}
        if data04.get("archive_fetched"):
            return "phase 04 fetched the archive again"
        if data05.get("fetched_bytes"):
            return f"phase 05 fetched {data05['fetched_bytes']} bytes"
        # 01 may be "done" with its upgrade step where Ubuntu published upgrades (R5): reported
    return None


PHASES_T05 = (*PHASES_T04, "06_kvm")


def phase_verdict_t05(st: Step, code: int, finals: dict[str, dict[str, Any]]) -> str | None:
    """T05: run/all and run/all-again end at phase 07; phase 02 runs once more in run/all."""

    def status(phase: str) -> str | None:
        return finals.get(phase, {}).get("status")

    def msg(phase: str) -> str:
        return finals.get(phase, {}).get("msg", "") or ""

    bad = [p for p in PHASES_T05 if status(p) != "done"]
    later = msg("07_vm_stacks")
    if code != 1 or bad or "not implemented yet" not in later:
        detail = "; ".join(f"{p}: {msg(p)}" for p in bad) or "none"
        return f"exit {code}; not done: {detail}; phase 07: {later}"
    if st.label == "run/all":
        for phase in ("03_encryption", "04_engine", "05_models"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        if msg("02_network") != IN_PLACE:
            changed = (finals["02_network"].get("data") or {}).get("changed") or []
            if changed != [defaults.NFTABLES_CONF]:
                return f"phase 02 changed {changed}, the plan names {defaults.NFTABLES_CONF} only"
        if msg("06_kvm") == IN_PLACE:
            return "phase 06 was in place before it ran"
    if st.label == "run/all-again":
        for phase in ("02_network", "03_encryption", "04_engine", "05_models", "06_kvm"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        data06 = finals["06_kvm"].get("data") or {}
        if data06.get("image_fetched") or data06.get("fetched_bytes"):
            return "phase 06 fetched bytes again"
        # 01 may be "done" with its upgrade step where Ubuntu published upgrades (R5 of T04)
    return None


def phase_verdict(st: Step, code: int, events: list[dict[str, Any]]) -> str | None:
    """None when a run gave what the list expects, else the reason."""
    finals = {
        e["phase"]: e
        for e in events
        if e.get("step") is None and e.get("status") in ("done", "failed")
    }
    if st.task == "T04":
        return phase_verdict_t04(st, code, finals)
    if st.task == "T05":
        return phase_verdict_t05(st, code, finals)
    if st.task == "T06":
        return phase_verdict_t06(st, code, finals)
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


# --- T05: the measurements of scope item 8 ------------------------------------------------------

T04_CELL4 = "docs/runs/2026-11-20_T04/cell-4.json"


def _json_or_none(text: str) -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def _events(text: str) -> list[dict[str, Any]]:
    out = []
    for line in text.splitlines():
        event = _json_or_none(line)
        if isinstance(event, dict):
            out.append(event)
    return out


def _ts(event: dict[str, Any]) -> dt.datetime:
    return dt.datetime.strptime(event["ts"], "%Y-%m-%dT%H:%M:%S.%fZ")


def step_seconds(events: list[dict[str, Any]], phase: str, step: str | None) -> float | None:
    """From the first ``running`` of a step (or the phase, step None) to its ``done``."""
    mine = [e for e in events if e.get("phase") == phase and e.get("step") == step]
    start = next((e for e in mine if e.get("status") == "running"), None)
    end = next((e for e in reversed(mine) if e.get("status") == "done"), None)
    if start is None or end is None:
        return None
    return round((_ts(end) - _ts(start)).total_seconds(), 1)


def _final(events: list[dict[str, Any]], phase: str) -> dict[str, Any]:
    for e in reversed(events):
        if e.get("phase") == phase and e.get("step") is None and e.get("data"):
            return e["data"]
    return {}


def _mem_kib(text: str, key: str) -> int | None:
    m = re.search(rf"^{key}:\s+(\d+) kB", text, flags=re.M)
    return int(m.group(1)) * 1024 if m else None


def journal_lines(text: str) -> int:
    return len([x for x in text.splitlines() if x.strip() and not x.startswith("-- No entries")])


def measurements_report(
    fetched: Callable[..., str], values: dict[str, str], repo: Path
) -> list[str]:
    lines = ["T05: the measurements of the handoff's scope item 8 (reported, not asserted)", ""]
    images = _json_or_none(fetched("probe/images")) or {}
    lines.append("disk, bytes:")
    lines.append(f"  available on / before the run (probe/df): {df_available(fetched('probe/df'))}")
    lines.append(
        f"  available on / after the run (probe/images): {images.get('available_on_root')}"
    )
    for name, info in (images.get("files") or {}).items():
        lines.append(f"  {name}: virtual {info.get('virtual')}, allocated {info.get('allocated')}")
    disks = 2 * defaults.VM_DISK_GB * 1024**3
    base, cloud, models = (
        defaults.VM_BASE_GB * 1024**3,
        vmimage.CLOUD_IMAGE.size,
        manifest_default_bytes(),
    )
    total, floor = disks + base + cloud + models, defaults.MIN_FREE_DISK_BYTES
    lines += [
        f"  what the two disks can grow to (2 x {defaults.VM_DISK_GB} GiB): {disks}",
        f"  with the base's virtual {base} and the kept cloud image's {cloud}: {disks + base + cloud}",
        f"  with the models' {models}: {total}, {'above' if total > floor else 'within'} the "
        f"preflight's floor of {floor} by {abs(total - floor)}",
        "",
        "time, seconds (the progress events):",
    ]
    run_all = _events(fetched("run/all", "progress"))
    for step in ("packages", "image", "base", "disks", "domains", "boot", "sockets"):
        lines.append(f"  run/all, phase 06, step {step}: {step_seconds(run_all, '06_kvm', step)}")
    passes = [
        e
        for e in run_all
        if e.get("phase") == "06_kvm" and e.get("step") == "base" and e.get("status") == "running"
    ]
    base_done = [
        e
        for e in run_all
        if e.get("phase") == "06_kvm" and e.get("step") == "base" and e.get("status") == "done"
    ]
    # each pass until the next begins; the last one until the step's done event
    for first, end in zip(passes, passes[1:] + base_done[-1:], strict=False):
        lines.append(f"    {first.get('msg')}: {round((_ts(end) - _ts(first)).total_seconds(), 1)}")
    boot = _final(run_all, "06_kvm").get("boot_seconds") or {}
    for key, seconds in sorted(boot.items()):
        lines.append(f"  first boot of {key} until SSH answered by key: {seconds}")
    lines.append(f"  phase 06 as a whole: {step_seconds(run_all, '06_kvm', None)}")
    again = _events(fetched("run/all-again", "progress"))
    if again:
        whole = round((_ts(again[-1]) - _ts(again[0])).total_seconds(), 1)
        lines.append(f"  the second invocation, its first to its last event: {whole}")
        lines.append(f"    its phase 06: {step_seconds(again, '06_kvm', None)}")
    lines += ["", "memory, bytes (MemAvailable):"]
    lines.append(
        f"  before the VMs (probe/meminfo): {_mem_kib(fetched('probe/meminfo'), 'MemAvailable')}"
    )
    vms = _json_or_none(fetched("probe/memory-vms")) or {}
    lines.append(
        f"  with both VMs running and fast loaded (probe/memory-vms): {vms.get('MemAvailable')}"
    )
    for name, qemu in sorted((vms.get("qemu") or {}).items()):
        lines.append(f"    {name}'s QEMU: VmRSS {qemu.get('VmRSS')}, VmLck {qemu.get('VmLck')}")
    answers = _json_or_none(fetched("measure/known-answers")) or {}
    lines.append(f"  before the known answers: {answers.get('before')}")
    for a in answers.get("answers") or []:
        inst = a.get("instance") or {}
        lines.append(
            f"  after {a.get('entry')}'s answer (it stays loaded): {a.get('MemAvailable_after')}; "
            f"pass {a.get('pass')} in {a.get('elapsed_s')} s; its instance VmRSS {inst.get('VmRSS')}"
        )
    lines.append(
        f"  the kernel's out-of-memory lines: run {journal_lines(fetched('probe/oom'))}, "
        f"requests {journal_lines(fetched('probe/oom-after-ka'))}"
    )
    lines += [
        "",
        "cell 4 (deep-moe, no device, one thread per physical core, flash attention off, depth 0):",
    ]
    counted = values.get("CELL4")
    now = cell_rows(_json_or_none(fetched("cell/4", "json", int(counted))) or []) if counted else {}
    before = cell_rows(json.loads((repo / T04_CELL4).read_text()))
    for test in ("pp512", "tg128"):
        lines.append(
            f"  {test}: T05 beside the two VMs {fmt(now.get((test, 0)))}; T04 {fmt(before.get((test, 0)))}"
        )
    return lines


# --- T06: the verdicts of the runs, the measurements, the test document and the chunk -----------

PHASES_T06 = (*PHASES_T05, "07_vm_stacks", "08_portforward")
T05_CELL4 = "docs/runs/2026-11-21_T05/cell-4.json"


def phase_verdict_t06(st: Step, code: int, finals: dict[str, dict[str, Any]]) -> str | None:
    """T06: run/all and run/all-again end at phase 09; 02 to 06 stay in place (04 too, D90)."""

    def status(phase: str) -> str | None:
        return finals.get(phase, {}).get("status")

    def msg(phase: str) -> str:
        return finals.get(phase, {}).get("msg", "") or ""

    bad = [p for p in PHASES_T06 if status(p) != "done"]
    later = msg("09_security")
    if code != 1 or bad or "not implemented yet" not in later:
        detail = "; ".join(f"{p}: {msg(p)}" for p in bad) or "none"
        return f"exit {code}; not done: {detail}; phase 09: {later}"
    if st.label == "run/all":
        for phase in ("02_network", "03_encryption", "04_engine", "05_models", "06_kvm"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        for phase in ("07_vm_stacks", "08_portforward"):
            if msg(phase) == IN_PLACE:
                return f"{phase} was in place before it ran"
    if st.label == "run/all-again":
        for phase in PHASES_T06[2:]:
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
    if st.label == "run/d92":
        for phase in (*PHASES_T06[1:7], "08_portforward"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        return d92_verdict(finals.get("07_vm_stacks", {}))
    return None


def d92_verdict(final: dict[str, Any]) -> str | None:
    """R16 E: phase 07 wrote the profiles and nothing else."""
    if final.get("msg") == IN_PLACE:
        return "07_vm_stacks was in place: no profile was written"
    data = final.get("data") or {}
    moved = {k: data.get(k) for k in ("pulled", "carried", "tested", "started") if data.get(k)}
    files = {k: v for k, v in (data.get("files") or {}).items() if v}
    if moved or files:
        return f"07_vm_stacks did more than the profiles: {moved or ''} {files or ''}".strip()
    written = {k: (v or {}).get("written") or [] for k, v in (data.get("settings") or {}).items()}
    other = sorted({w for ws in written.values() for w in ws if not w.startswith("profile ")})
    if other:
        return f"07_vm_stacks wrote more than the profiles: {', '.join(other)}"
    if not any(written.values()):
        return "07_vm_stacks wrote no profile"
    return None


def dry_verdict_d92(text: str) -> str | None:
    """R16 E's guard: 01 to 06 and 08 in place, 07 only a dry run, 09 not implemented."""
    finals: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        event = _json_or_none(line)
        final = isinstance(event, dict) and event.get("step") is None and event.get("phase")
        if final and event.get("status") in ("done", "failed"):
            finals[event["phase"]] = event
    odd = [
        p
        for p in (*PHASES_T06[1:7], "08_portforward")
        if (finals.get(p) or {}).get("msg") != IN_PLACE
    ]
    if odd:
        return "not in place: " + "; ".join(
            f"{p}: {(finals.get(p) or {}).get('msg') or 'no final event'}" for p in odd
        )
    if (finals.get("07_vm_stacks") or {}).get("status") != "done":
        return "07_vm_stacks: " + str((finals.get("07_vm_stacks") or {}).get("msg"))
    if "not implemented yet" not in ((finals.get("09_security") or {}).get("msg") or ""):
        return "09_security: " + str((finals.get("09_security") or {}).get("msg"))
    return None


# The test document (the plan's section 9): made here from the text below, none of Max's.
TEST_SENTENCE = "The calibration constant of the Symbiont test document is forty-seven point three."
TEST_QUERY = "What is the calibration constant of the Symbiont test document?"
TEST_LINES = (
    "Symbiont test document: a short note on the harmonic oscillator.",
    "The Hamiltonian is H = p^2/(2m) + (1/2) m omega^2 x^2, in LaTeX \\frac{p^2}{2m}.",
    "Its eigenvalues are E_n = \\hbar \\omega (n + 1/2) for n = 0, 1, 2, and so on.",
    "The ladder operators obey [a, a^\\dagger] = 1, with a = \\sqrt{m\\omega/2\\hbar} (x + i p/m\\omega).",
    "The ground state is \\psi_0(x) = (m\\omega/\\pi\\hbar)^{1/4} \\exp(-m\\omega x^2 / 2\\hbar).",
)
CHUNK_SENTENCES = (
    "Consider the action S = \\int d^4x \\sqrt{-g} \\left( \\frac{R}{16\\pi G} - \\frac{1}{4} F_{\\mu\\nu} F^{\\mu\\nu} \\right).",
    "Varying with respect to the metric gives G_{\\mu\\nu} = 8\\pi G T_{\\mu\\nu}, where T_{\\mu\\nu} = F_{\\mu\\alpha} F_\\nu{}^\\alpha - \\frac{1}{4} g_{\\mu\\nu} F^2.",
    "In the weak-field limit we write g_{\\mu\\nu} = \\eta_{\\mu\\nu} + h_{\\mu\\nu} with |h_{\\mu\\nu}| \\ll 1 and impose \\partial^\\mu \\bar{h}_{\\mu\\nu} = 0.",
    "The linearised equations then read \\Box \\bar{h}_{\\mu\\nu} = -16\\pi G T_{\\mu\\nu}, solved by the retarded Green's function.",
    "For a source of mass M at rest, h_{00} = 2GM/r and the Newtonian potential follows as \\Phi = -GM/r.",
    "The energy flux of a wave is t^{0i} = \\frac{1}{32\\pi G} \\langle \\partial^0 h_{jk}^{TT} \\partial^i h_{jk}^{TT} \\rangle.",
    "Maxwell's equations in covariant form are \\partial_\\mu F^{\\mu\\nu} = \\mu_0 J^\\nu and \\partial_{[\\alpha} F_{\\beta\\gamma]} = 0.",
    "The Lorenz gauge \\partial_\\mu A^\\mu = 0 reduces them to \\Box A^\\nu = -\\mu_0 J^\\nu, a wave equation for each component.",
)
CHUNK_TEXT = " ".join(CHUNK_SENTENCES * 6)


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def test_pdf(pages: int = 3) -> bytes:
    """A born-digital PDF 1.4 in Helvetica, the sentence on page 2, the same bytes every time."""
    texts = []
    for n in range(1, pages + 1):
        lines = [f"Page {n} of {pages}.", *TEST_LINES]
        if n == 2:
            lines.insert(1, TEST_SENTENCE)
        texts.append(lines)
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",  # the pages, filled below
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    kids = []
    for lines in texts:
        stream = (
            "BT /F1 10 Tf 50 760 Td 14 TL "
            + " ".join(f"({_pdf_escape(line)}) Tj T*" for line in lines)
            + " ET"
        )
        data = stream.encode("ascii")
        objects.append(b"<< /Length %d >>\nstream\n" % len(data) + data + b"\nendstream")
        content = len(objects)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % content
        )
        kids.append(len(objects))
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids),
        len(kids),
    )
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    )
    return out.getvalue()


def multipart(field: str, filename: str, data: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = "symbiont-" + hashlib.sha256(data).hexdigest()[:24]
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
        f'filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'
    ).encode()
    body = head + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def measurements_report_t06(
    fetched: Callable[..., str], values: dict[str, str], repo: Path
) -> list[str]:
    lines = ["T06: the measurements of the handoff's scope item 8 (reported, not asserted)", ""]
    lines.append("disk, bytes:")
    lines.append(f"  available on / before the run (probe/df): {df_available(fetched('probe/df'))}")
    lines.append(
        f"  available on / after (probe/df-after): {df_available(fetched('probe/df-after'))}"
    )
    for label in ("probe/vm-disks-before", "probe/vm-disks"):
        disks = (_json_or_none(fetched(label)) or {}).get("files") or {}
        for name, info in sorted(disks.items()):
            lines.append(f"  {label}: {name} allocated {info.get('allocated')}")
    for key in ("vault", "studio"):
        images = _json_or_none(fetched(f"probe/images-{key}")) or {}
        for name, info in sorted((images.get("pins") or {}).items()):
            lines.append(f"  the {key}'s image {name}: {info.get('size')}")
    lines += ["", "time, seconds (the progress events):"]
    run_all = _events(fetched("run/all", "progress"))
    for phase in ("07_vm_stacks", "08_portforward"):
        lines.append(f"  run/all, phase {phase}: {step_seconds(run_all, phase, None)}")
        for step in ("pull", "carry", "files", "up", "admin", "settings", "units"):
            seconds = step_seconds(run_all, phase, step)
            if seconds is not None:
                lines.append(f"    step {step}: {seconds}")
    for name, seconds in sorted((_final(run_all, "07_vm_stacks").get("seconds") or {}).items()):
        lines.append(f"    {name}: {seconds}")
    if run_all:
        whole = round((_ts(run_all[-1]) - _ts(run_all[0])).total_seconds(), 1)
        lines.append(f"  run/all, its first to its last event: {whole}")
    again = _events(fetched("run/all-again", "progress"))
    if again:
        whole = round((_ts(again[-1]) - _ts(again[0])).total_seconds(), 1)
        lines.append(f"  the second invocation, its first to its last event: {whole}")
        for phase in ("07_vm_stacks", "08_portforward"):
            lines.append(f"    its phase {phase}: {step_seconds(again, phase, None)}")
    lines += ["", "memory, bytes:"]
    lines.append(
        f"  before the run (probe/meminfo): MemAvailable "
        f"{_mem_kib(fetched('probe/meminfo'), 'MemAvailable')}, SwapFree "
        f"{_mem_kib(fetched('probe/meminfo'), 'SwapFree')}"
    )
    idle = _json_or_none(fetched("measure/stack-memory")) or {}
    for key, vm in sorted((idle.get("vms") or {}).items()):
        lines.append(f"  the {key} VM, its stack idle: MemAvailable {vm.get('MemAvailable')}")
        for name, use in sorted((vm.get("containers") or {}).items()):
            lines.append(f"    {name}: {use}")
    host = idle.get("host") or {}
    lines.append(
        f"  the host, the stacks idle: MemAvailable {host.get('MemAvailable')}, SwapFree {host.get('SwapFree')}"
    )
    convert = _json_or_none(fetched("convert/wait")) or {}
    lines.append(
        f"  while Docling converted in the Vault: lowest MemAvailable {convert.get('min_MemAvailable')}, "
        f"Docling's highest {convert.get('max_docling')}; {convert.get('seconds')} s, {convert.get('status')}"
    )
    answers = _json_or_none(fetched("measure/known-answers")) or {}
    lines.append(f"  before the known answers: {answers.get('before')}")
    for a in answers.get("answers") or []:
        inst = a.get("instance") or {}
        lines.append(
            f"  after {a.get('entry')}'s answer: {a.get('MemAvailable_after')}; pass {a.get('pass')} "
            f"in {a.get('elapsed_s')} s; its instance VmRSS {inst.get('VmRSS')}"
        )
    chunk = _json_or_none(fetched("probe/chunk")) or {}
    for role, info in sorted((chunk.get("servers") or {}).items()):
        lines.append(
            f"  the {role} server after the chunk: status {info.get('status')}, its count "
            f"{info.get('prompt_tokens')}, VmRSS {info.get('VmRSS')}"
        )
    lines.append(
        "    beside row t04_small_servers_mem: after one request each 1041895424 and 1014591488"
    )
    lines += [
        "",
        "cell 4 (deep-moe, no device, one thread per physical core, flash attention off, depth 0):",
    ]
    t04 = cell_rows(json.loads((repo / T04_CELL4).read_text()))
    t05_path = repo / T05_CELL4
    t05 = cell_rows(json.loads(t05_path.read_text())) if t05_path.exists() else {}
    for label in ("cell/4", "cell/4-converting"):
        rows = cell_rows(_json_or_none(fetched(label, "json")) or [])  # its last attempt
        for test in ("pp512", "tg128"):
            lines.append(
                f"  {label} {test}: T06 {fmt(rows.get((test, 0)))}; T05 {fmt(t05.get((test, 0)))}; "
                f"T04 {fmt(t04.get((test, 0)))}"
            )
    return lines


# --- T06: the box side of phases 07 and 08 (verdicts and counts, never an identifier) ----------

HEX_ID = re.compile(r"\b[0-9a-f]{12,64}\b")
MADE_UP_BEARER = "made-up-bearer-value"
MADE_UP_COOKIE = "token=made-up-cookie-value"
CONVERT_TASK = f"{STATE}/t06-convert.json"
DOCLING_ARTIFACTS = "/opt/app-root/src/.cache/docling/models"
WEBUI_CACHE = "/app/backend/data/cache"


def _vm_run(runner, inst, command: str, stdin: str | None = None, timeout: float = 120.0):
    argv = kvm.ssh_argv(
        inst.vm,
        command,
        key=vmimage.login_key(),
        known_hosts=str(vmimage.known_hosts(Path(STATE))),
    )
    return runner.run(
        argv, timeout=timeout, ok_codes=(0, 1, 2, 3, 125, 126, 127, 255), input_text=stdin
    )


def _in_container(runner, inst, service: str, script: str, data: dict, timeout: float = 120.0):
    """``python3 -I -c BOOT`` inside one service's container; the script and data on stdin."""
    payload = json.dumps({"script": script, "data": data})
    command = (
        stacks.compose_command("exec", "-T", service)
        + " "
        + shlex.join(["python3", "-I", "-c", stacks.BOOT])
    )
    res = _vm_run(runner, inst, command, payload, timeout)
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"exit {res.returncode}"}


def _webui(runner, inst, cfg, action: str, **extra) -> dict:
    from symbiont_install import stack_webui

    data = {
        "action": action,
        "webui": f"http://127.0.0.1:{stacks.WEBUI_PORT}",
        "email_header": defaults.TRUSTED_EMAIL_HEADER,
        "name_header": defaults.TRUSTED_NAME_HEADER,
        "username": cfg.admin_username,
        "email": inst.address_of(cfg.admin_username),
        **extra,
    }
    res = _vm_run(
        runner,
        inst,
        stacks.webui_command(),
        stacks.script_input(stack_webui, data),
        defaults.STACK_API_TIMEOUT_S,
    )
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"exit {res.returncode}"}


def _containers(runner, inst) -> list[dict[str, Any]]:
    from symbiont_install.phases.p07_vm_stacks import parse_inspect

    script = (
        f"ids=$({stacks.compose_command('ps', '-a', '-q')}); "
        '[ -z "$ids" ] || sudo -n docker inspect $ids'
    )
    res = _vm_run(runner, inst, f"sh -c {shlex.quote(script)}")
    return parse_inspect(res.stdout) if res.returncode == 0 else []


def _container_verdicts(key: str, inst, found: list[dict[str, Any]], store: str) -> dict:
    from symbiont_install.phases.p07_vm_stacks import HEALTHCHECKED, SERVICES

    by = {c["service"]: c for c in found}
    out: dict[str, Any] = {"services": {}}
    for service in SERVICES[key]:
        c = by.get(service) or {}
        pin = stacks.PINS[service]
        entry = {
            "running": c.get("status") == "running",
            "healthy": c.get("health") == "healthy" if service in HEALTHCHECKED else None,
            "pinned_image": c.get("image") == pin.image_id(store),
            "created": c.get("created"),
        }
        if c and c.get("status") != "running":
            entry["exit_code"] = c.get("exit_code")
            entry["error"] = c.get("error")
        out["services"][service] = entry
    published = {c["service"]: c["published"] for c in found if c["published"]}
    out["only_nginx_published_on_the_vm_address"] = published == {
        "nginx": [f"{inst.vm.address}:{inst.port}"]
    }
    net = f"{defaults.STACK_PROJECT}_webui"
    members = sorted(c["service"] for c in found if net in c["networks"])
    out["webui_network_nginx_and_open_webui_only"] = members == ["nginx", "open-webui"]
    out["ok"] = (
        all(
            e["running"] and e["pinned_image"] and e["healthy"] is not False
            for e in out["services"].values()
        )
        and out["only_nginx_published_on_the_vm_address"]
        and out["webui_network_nginx_and_open_webui_only"]
    )
    return out


def _store(runner, inst) -> str:
    res = _vm_run(runner, inst, "sudo -n docker info --format '{{json .}}'")
    return stacks.image_store(_json_or_none(res.stdout) or {})


def _docker_since(value: str | None) -> str | None:
    """'2026-11-21 10:00:00 UTC' (the driver's stamp) as RFC 3339 for docker events."""
    if not value:
        return None
    return dt.datetime.strptime(value, "%Y-%m-%d %H:%M:%S UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def stack_facts(runner, inst) -> tuple[dict, int]:
    version = _vm_run(runner, inst, "sudo -n docker version --format '{{.Server.Version}}'")
    compose = _vm_run(runner, inst, "sudo -n docker compose version --short")
    images = _vm_run(runner, inst, "sudo -n docker image ls -q")
    df = _vm_run(runner, inst, "df -B1 --output=avail /")
    mem = _vm_run(runner, inst, "grep -E '^(MemTotal|MemAvailable):' /proc/meminfo")
    uptime = _vm_run(runner, inst, "cat /proc/uptime")
    store = _store(runner, inst)
    data = {
        "docker": version.stdout.strip(),
        "compose": compose.stdout.strip(),
        "store": store,
        "images": len([x for x in images.stdout.split() if x.strip()]),
        "free_bytes_of_root": next(
            (int(w) for w in reversed(df.stdout.split()) if w.isdigit()), None
        ),
        "MemTotal": _mem_kib(mem.stdout, "MemTotal"),
        "MemAvailable": _mem_kib(mem.stdout, "MemAvailable"),
        "uptime_s": float(uptime.stdout.split()[0]) if uptime.stdout.split() else None,
    }
    return data, 0 if store == stacks.STORE_CONTAINERD else 3


def stack_images(runner, key: str, inst, since: str | None, now: str) -> tuple[dict, int]:
    store = _store(runner, inst)
    pins: dict[str, Any] = {}
    fmt_id = shlex.quote("{{.Id}}")
    fmt_size = shlex.quote("{{.Size}}")
    for pin in inst.pins:
        ref = shlex.quote(pin.ref)
        got = _vm_run(runner, inst, f"sudo -n docker image inspect --format {fmt_id} {ref}")
        size = _vm_run(runner, inst, f"sudo -n docker image inspect --format {fmt_size} {ref}")
        pins[pin.name] = {
            "pinned_id": got.returncode == 0 and got.stdout.strip() == pin.image_id(store),
            "size": int(size.stdout.strip()) if size.stdout.strip().isdigit() else None,
        }
    listed = _vm_run(runner, inst, "sudo -n docker image ls --no-trunc --format '{{.ID}}'")
    pinned = {p.image_id(store) for p in inst.pins}
    others = [x for x in listed.stdout.split() if x and x not in pinned]
    events: dict[str, int] = {}
    if since:
        cmd = (
            f"sudo -n docker events --since {shlex.quote(since)} --until {shlex.quote(now)} "
            "--filter type=image --format '{{.Action}}'"
        )
        res = _vm_run(runner, inst, cmd)
        for action in res.stdout.split():
            events[action] = events.get(action, 0) + 1
    data = {"store": store, "pins": pins, "other_images": len(others), "events": events}
    bad = not all(p["pinned_id"] for p in pins.values()) or (key == "vault" and events.get("pull"))
    return data, 3 if bad else 0


MODEL_DIRS = """
import json, os

def revisions(root):
    out = {}
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        rev = None
        refs = os.path.join(path, "refs", "main")
        if os.path.isfile(refs):
            rev = open(refs).read().strip()
        meta = os.path.join(path, ".cache", "huggingface", "download")
        if rev is None and os.path.isdir(meta):
            for dirpath, _dirs, files in os.walk(meta):
                for f in files:
                    if f.endswith(".metadata"):
                        rev = open(os.path.join(dirpath, f)).readline().strip()
                        break
                if rev:
                    break
        out[name] = rev
    return out

def main(data):
    print(json.dumps({root: revisions(root) for root in data["roots"]}, sort_keys=True))
    return 0
"""


def stack_model_dirs(runner, inst) -> tuple[dict, int]:
    docling = _in_container(runner, inst, "docling", MODEL_DIRS, {"roots": [DOCLING_ARTIFACTS]})
    roots = [f"{WEBUI_CACHE}/embedding/models", f"{WEBUI_CACHE}/whisper/models"]
    webui = _in_container(runner, inst, "open-webui", MODEL_DIRS, {"roots": roots})
    tiktoken = _vm_run(
        runner,
        inst,
        stacks.compose_command(
            "exec", "-T", "open-webui", "sh", "-c", f"ls {WEBUI_CACHE}/tiktoken | wc -l"
        ),
    )
    return {"docling": docling, "open-webui": webui, "tiktoken_files": tiktoken.stdout.strip()}, 0


PORT_PROBE = """
import json, socket

def main(data):
    s = socket.socket()
    s.settimeout(5)
    try:
        code = s.connect_ex((data["address"], data["port"]))
    except OSError:
        code = -1
    finally:
        s.close()
    print(json.dumps({"connected": code == 0}))
    return 0
"""


def stack_webui_port(host, runner, instances) -> tuple[dict, int]:
    out = {}
    for key, inst in instances.items():
        payload = json.dumps(
            {"script": PORT_PROBE, "data": {"address": inst.vm.address, "port": stacks.WEBUI_PORT}}
        )
        inside = _vm_run(runner, inst, stacks.boot_command(), payload)
        inner = _json_or_none(
            inside.stdout.strip().splitlines()[-1] if inside.stdout.strip() else ""
        )
        out[key] = {
            "from_the_host_connected": bool(host.connect(inst.vm.address, stacks.WEBUI_PORT, 5.0)),
            "from_inside_the_vm_connected": bool((inner or {}).get("connected")),
        }
    bad = any(
        v["from_the_host_connected"] or v["from_inside_the_vm_connected"] for v in out.values()
    )
    return out, 3 if bad else 0


FORGED_SIGNIN = """
import json, urllib.error, urllib.request

def main(data):
    req = urllib.request.Request(
        "http://open-webui:8080/api/v1/auths/signin",
        data=b'{"email": "", "password": ""}',
        method="POST",
        headers={"Content-Type": "application/json", data["header"]: data["email"]},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            answer = f"answered {resp.status}"
    except urllib.error.HTTPError as exc:
        answer = f"answered {exc.code}"
    except Exception as exc:
        answer = "no answer (" + type(exc).__name__ + ")"
    print(json.dumps({"answer": answer}))
    return 0
"""


def stack_isolation(runner, key: str, inst) -> tuple[dict, int]:
    data = {"header": defaults.TRUSTED_EMAIL_HEADER, "email": f"made-up-user@{inst.domain}"}
    services = ["docling", "searxng"] if key == "studio" else ["docling"]
    out = {s: _in_container(runner, inst, s, FORGED_SIGNIN, data).get("answer") for s in services}
    bad = any(not str(v).startswith("no answer") for v in out.values())
    return {"from": out}, 3 if bad else 0


def _users(runner, inst, cfg) -> int | None:
    return _webui(runner, inst, cfg, "users").get("users")


def stack_login(host, runner, inst, cfg) -> tuple[dict, int]:
    user, password = cfg.admin_username, cfg.admin_password.reveal()
    url = stacks.published_url
    get = host.urlopen
    v: dict[str, Any] = {}
    v["no_credentials"] = stacks.http(get, "GET", url(inst))[0]
    v["wrong_credentials"] = stacks.http(
        get, "GET", url(inst), basic=(user, secrets.token_urlsafe(18))
    )[0]
    status, headers, body = stacks.http(
        get,
        "POST",
        url(inst, "/api/v1/auths/signin"),
        body={"email": "", "password": ""},
        basic=(user, password),
    )
    answer = _json_or_none(body.decode("utf-8", "replace")) or {}
    v["signin"] = status
    v["role"] = answer.get("role")
    v["address"] = answer.get("email") == inst.address_of(user)
    _s, _h, cfg_body = stacks.http(get, "GET", url(inst, "/api/config"), basic=(user, password))
    feats = (_json_or_none(cfg_body.decode("utf-8", "replace")) or {}).get("features") or {}
    v["signup_off"] = feats.get("enable_signup") is False
    before = _users(runner, inst, cfg)
    bearer = {"Authorization": "Bearer " + MADE_UP_BEARER}
    v["made_up_bearer"] = stacks.http(get, "GET", url(inst, "/api/v1/auths/"), headers=bearer)[0]
    v["made_up_cookie"] = stacks.http(get, "GET", url(inst), headers={"Cookie": MADE_UP_COOKIE})[0]
    forged = {**bearer, defaults.TRUSTED_EMAIL_HEADER: f"made-up-user@{inst.domain}"}
    v["made_up_bearer_and_header_on_root"] = stacks.http(get, "GET", url(inst), headers=forged)[0]
    v["made_up_bearer_and_header_on_signin"] = stacks.http(
        get,
        "POST",
        url(inst, "/api/v1/auths/signin"),
        body={"email": "", "password": ""},
        headers=forged,
    )[0]
    v["users_before"], v["users_after"] = before, _users(runner, inst, cfg)
    tether = stacks.http(get, "GET", url(inst, stacks.TETHER_ROUTE), basic=(user, password))[0]
    v["tether"] = tether
    ok = (
        v["no_credentials"] == 401
        and v["wrong_credentials"] == 401
        and v["signin"] == 200
        and v["role"] == "admin"
        and v["address"]
        and v["signup_off"]
        and v["made_up_bearer"] == 401
        and v["made_up_cookie"] == 401
        and v["made_up_bearer_and_header_on_root"] == 401
        and v["made_up_bearer_and_header_on_signin"] == 401
        and v["users_before"] == 1
        and v["users_after"] == 1
        and ((tether == 403) if inst.key == "vault" else (tether != 403))
    )
    v["ok"] = bool(ok)
    return v, 0 if ok else 3


def stack_settings(runner, key: str, inst, cfg, entries) -> tuple[dict, int]:
    from symbiont_install.phases.p07_vm_stacks import g31

    payload = stacks.settings_payload(
        inst,
        username=cfg.admin_username,
        engine_key=_engine_key() or "",
        entries=entries,
        avatar_png_b64=cfg.avatar_png_b64,
    )
    answer = _webui(runner, inst, cfg, "read", **payload)
    out = {
        "template": answer.get("template"),
        "settings": answer.get("settings"),
        "errors": answer.get("errors"),
        "ok": bool(answer.get("ok")),
        # what a profile's verdict "function_calling" compares with (D92)
        "profile_function_calling": stacks.PROFILE_FUNCTION_CALLING,
    }
    if key == "vault":
        out["g31"] = g31(answer.get("settings") or {})
    else:
        logs = _vm_run(runner, inst, stacks.compose_command("logs", "--no-color", "searxng"))
        out["searxng_not_registered"] = sorted(
            {
                line.split("|", 1)[-1].strip()[:200]
                for line in logs.stdout.splitlines()
                if "contact_url" in line
            }
        )
    return out, 0 if out["ok"] else 3


def _signed_in(host, inst, cfg) -> str | None:
    status, _h, body = stacks.http(
        host.urlopen,
        "POST",
        stacks.published_url(inst, "/api/v1/auths/signin"),
        body={"email": "", "password": ""},
        basic=(cfg.admin_username, cfg.admin_password.reveal()),
    )
    answer = _json_or_none(body.decode("utf-8", "replace")) or {}
    return answer.get("token") if status == 200 else None


def stack_chat(host, inst, cfg) -> tuple[dict, int]:
    token = _signed_in(host, inst, cfg)
    if token is None:
        return {"signin": False}, 3
    start = time.monotonic()
    status, _h, body = stacks.http(
        host.urlopen,
        "POST",
        stacks.published_url(inst, "/api/chat/completions"),
        body=engine.chat_body("fast"),
        headers={"Authorization": "Bearer " + token},
        timeout=defaults.KNOWN_ANSWER_TIMEOUT_S,
    )
    ok, why = (
        engine.judge(engine.chat_content(body)) if status == 200 else (False, f"status {status}")
    )
    return {
        "status": status,
        "pass": ok,
        "why": why,
        "elapsed_s": round(time.monotonic() - start, 1),
    }, 0 if ok else 3


def _journal_count(runner, unit: str, since: str, needle: str) -> int:
    res = runner.run(
        ["journalctl", "-u", unit, "--since", since, "-o", "cat", "--no-pager"],
        timeout=60,
        ok_codes=(0, 1),
    )
    return sum(1 for line in res.stdout.splitlines() if needle in line)


def _log_count(runner, inst, service: str, since: str, needles) -> int:
    res = _vm_run(
        runner, inst, stacks.compose_command("logs", "--no-color", "--since", since, service)
    )
    return sum(1 for line in res.stdout.splitlines() if any(n in line for n in needles))


def stack_document(host, runner, inst, cfg) -> tuple[dict, int]:
    token = _signed_in(host, inst, cfg)
    if token is None:
        return {"signin": False}, 3
    auth = {"Authorization": "Bearer " + token}
    since_journal = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    since_docker = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    body, ctype = multipart("file", "symbiont-test-document.pdf", test_pdf(), "application/pdf")
    req_headers = {**auth, "Content-Type": ctype}
    import urllib.request

    req = urllib.request.Request(  # noqa: S310
        stacks.published_url(inst, "/api/v1/files/?process=true"),
        data=body,
        method="POST",
        headers=req_headers,
    )
    try:
        with host.urlopen(req, timeout=300) as resp:
            uploaded = _json_or_none(resp.read().decode("utf-8", "replace")) or {}
            status = resp.status
    except Exception:  # noqa: BLE001 - the status is the verdict
        uploaded, status = {}, None
    file_id = uploaded.get("id")
    v: dict[str, Any] = {"uploaded": status == 200 and bool(file_id)}
    state = None
    deadline = time.monotonic() + defaults.STACK_API_TIMEOUT_S
    while file_id and time.monotonic() < deadline:
        _s, _h, raw = stacks.http(
            host.urlopen,
            "GET",
            stacks.published_url(inst, f"/api/v1/files/{file_id}/process/status"),
            headers=auth,
        )
        state = (_json_or_none(raw.decode("utf-8", "replace")) or {}).get("status")
        if state in ("completed", "failed"):
            break
        time.sleep(3)
    v["processing"] = state
    _s, _h, raw = stacks.http(
        host.urlopen, "GET", stacks.published_url(inst, f"/api/v1/files/{file_id}"), headers=auth
    )
    content = ((_json_or_none(raw.decode("utf-8", "replace")) or {}).get("data") or {}).get(
        "content"
    ) or ""
    v["converted_holds_the_sentence"] = TEST_SENTENCE.split(" is ")[0] in content
    v["docling_convert_lines"] = _log_count(
        runner, inst, "docling", since_docker, ("/v1/convert/file",)
    )
    v["embedding_slot_lines"] = _journal_count(
        runner, defaults.ENGINE_EMBED_UNIT, since_journal, "processing task"
    )
    since_query = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    _s, _h, raw = stacks.http(
        host.urlopen,
        "POST",
        stacks.published_url(inst, "/api/v1/retrieval/query/doc"),
        body={"collection_name": f"file-{file_id}", "query": TEST_QUERY},
        headers=auth,
        timeout=300,
    )
    found = json.dumps(_json_or_none(raw.decode("utf-8", "replace")) or {})
    v["found_by_the_query"] = "forty-seven point three" in found
    v["reranker_slot_lines"] = _journal_count(
        runner, defaults.ENGINE_RERANK_UNIT, since_query, "processing task"
    )
    v["webui_rerank_error_lines"] = _log_count(
        runner,
        inst,
        "open-webui",
        since_docker,
        ("Error in external reranking", "No valid scores found"),
    )
    if file_id:
        v["deleted"] = (
            stacks.http(
                host.urlopen,
                "DELETE",
                stacks.published_url(inst, f"/api/v1/files/{file_id}"),
                headers=auth,
            )[0]
            == 200
        )
    ok = (
        v["uploaded"]
        and v["converted_holds_the_sentence"]
        and v["embedding_slot_lines"] > 0
        and v["found_by_the_query"]
    )
    v["ok"] = bool(ok)
    return v, 0 if ok else 3


def stack_lan_ports(host, instances, lan: str) -> tuple[dict, int]:
    out = {}
    for inst in instances.values():
        status, headers, _ = stacks.http(host.urlopen, "GET", f"http://{lan}:{inst.port}/")
        challenge = {k.lower(): v for k, v in headers.items()}.get("www-authenticate", "")
        out[str(inst.port)] = {"status": status, "basic_challenge": challenge.startswith("Basic ")}
    out[str(defaults.PORT_DEEP_RESEARCH)] = {
        "connected": bool(host.connect(lan, defaults.PORT_DEEP_RESEARCH, 5.0))
    }
    ok = all(
        v.get("status") == 401 and v.get("basic_challenge")
        for k, v in out.items()
        if k != str(defaults.PORT_DEEP_RESEARCH)
    )
    ok = ok and not out[str(defaults.PORT_DEEP_RESEARCH)]["connected"]
    return out, 0 if ok else 3


def _stat_line(path: Path) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return f"{st.st_ino} {int(st.st_mtime)} {stat.S_IMODE(st.st_mode):o} {st.st_uid}:{st.st_gid}"


def stack_marks(host, runner, instances) -> dict:
    out: dict[str, Any] = {"stack": {}, "users_files": {}, "secrets": {}, "units": {}}
    for key, inst in instances.items():
        found = _containers(runner, inst)
        out["stack"][key] = {c["service"]: [c["created"], c["image"]] for c in found}
        res = _vm_run(
            runner, inst, f"sudo -n stat -c '%i %Y %a %U:%G' {stacks.stack_path(stacks.USERS)}"
        )
        out["users_files"][key] = res.stdout.strip()
    for name in defaults.STACK_SECRET_FILES.values():
        out["secrets"][name] = _stat_line(Path(defaults.SECRETS_DIR) / name)
    from symbiont_install.phases.p08_portforward import all_units

    for path in all_units():
        p = Path(path)
        out["units"][p.name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    out["kvm"] = kvm_marks(host, runner)
    return out


def stack_memory(host, runner, instances) -> dict:
    out: dict[str, Any] = {"vms": {}}
    for key, inst in instances.items():
        mem = _vm_run(runner, inst, "grep -E '^(MemTotal|MemAvailable):' /proc/meminfo")
        stats = _vm_run(
            runner, inst, "sudo -n docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}'"
        )
        containers = dict(line.split("\t", 1) for line in stats.stdout.splitlines() if "\t" in line)
        out["vms"][key] = {
            "MemTotal": _mem_kib(mem.stdout, "MemTotal"),
            "MemAvailable": _mem_kib(mem.stdout, "MemAvailable"),
            "containers": containers,
        }
    out["host"] = engine_memory(host, runner)
    return out


CONVERT = """
import base64, json, urllib.error, urllib.request

def main(data):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if data["mode"] == "start":
        pdf = base64.b64decode(data["pdf"])
        boundary = "symbiontconvert"
        body = (("--%s\\r\\nContent-Disposition: form-data; name=\\"files\\"; filename=\\"t.pdf\\"\\r\\n"
                 "Content-Type: application/pdf\\r\\n\\r\\n") % boundary).encode() + pdf + (
                 "\\r\\n--%s--\\r\\n" % boundary).encode()
        req = urllib.request.Request("http://127.0.0.1:5001/v1/convert/file/async", data=body,
            method="POST", headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    else:
        req = urllib.request.Request("http://127.0.0.1:5001/v1/status/poll/" + data["task"])
    try:
        with opener.open(req, timeout=60) as resp:
            answer = json.loads(resp.read().decode())
    except Exception as exc:
        answer = {"error": type(exc).__name__}
    print(json.dumps({"task_id": answer.get("task_id"), "status": answer.get("task_status"),
                      "error": answer.get("error")}))
    return 0
"""


def stack_convert_start(runner, inst, pages: int = 40) -> tuple[dict, int]:
    pdf = base64.b64encode(test_pdf(pages)).decode("ascii")
    answer = _in_container(runner, inst, "docling", CONVERT, {"mode": "start", "pdf": pdf})
    task = answer.get("task_id")
    if task:
        from symbiont_install.state import atomic_write_text

        atomic_write_text(
            Path(CONVERT_TASK), json.dumps({"task": task, "start": time.time()}), 0o600
        )
    return {
        "accepted": bool(task),
        "pages": pages,
        "status": answer.get("status"),
    }, 0 if task else 3


def stack_convert_wait(runner, inst, limit: float = 1800.0) -> tuple[dict, int]:
    try:
        saved = json.loads(Path(CONVERT_TASK).read_text())
    except (OSError, ValueError):
        return {"task": None}, 3
    begin = time.monotonic()
    samples: list[tuple[int | None, str | None]] = []
    status, first = None, None
    while time.monotonic() - begin < limit:
        answer = _in_container(
            runner, inst, "docling", CONVERT, {"mode": "poll", "task": saved["task"]}
        )
        status = answer.get("status")
        first = first or status
        mem = _vm_run(runner, inst, "grep -E '^MemAvailable:' /proc/meminfo")
        stats = _vm_run(
            runner, inst, "sudo -n docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}'"
        )
        docling = next(
            (line.split("\t", 1)[1] for line in stats.stdout.splitlines() if "docling" in line),
            None,
        )
        samples.append((_mem_kib(mem.stdout, "MemAvailable"), docling))
        if status in ("success", "failure", "partial_success"):
            break
        time.sleep(5)
    Path(CONVERT_TASK).unlink(missing_ok=True)
    avail = [a for a, _ in samples if a is not None]
    out = {
        "status": status,
        "running_at_the_first_poll": first not in ("success", "failure", "partial_success"),
        "seconds": round(time.time() - saved["start"], 1),
        "min_MemAvailable": min(avail) if avail else None,
        "max_docling": max((d for _, d in samples if d), default=None),
        "samples": len(samples),
    }
    return out, 0 if status == "success" else 3


def stack_wait_ready(runner, instances, limit: float = T06_READY_WAIT_S) -> tuple[dict, int]:
    begin = time.monotonic()
    while True:
        state = {}
        for key, inst in instances.items():
            found = _containers(runner, inst)
            state[key] = _container_verdicts(key, inst, found, stacks.STORE_CONTAINERD)
        if all(v["ok"] for v in state.values()):
            return {"seconds": round(time.monotonic() - begin, 1), "ready": True}, 0
        if time.monotonic() - begin > limit:
            return {
                "seconds": round(time.monotonic() - begin, 1),
                "ready": False,
                "state": state,
            }, 3
        time.sleep(10)


TOKENS = """
import json

def main(data):
    import tiktoken
    print(json.dumps({"cl100k_base": len(tiktoken.get_encoding("cl100k_base").encode(data["text"]))}))
    return 0
"""


def stack_chunk_tokens(runner, inst) -> tuple[dict, int]:
    answer = _in_container(runner, inst, "open-webui", TOKENS, {"text": CHUNK_TEXT})
    return {"chars": len(CHUNK_TEXT), **answer}, 0


# R16 C1: the engine's lines around a look in the browser. Only the matched part of a line is kept,
# so no prompt text and no address can pass; every other line is counted, never printed.
LOOK_KEEP = (
    (
        "load",
        re.compile(
            r"load_model: initializing, n_slots = \d+, n_ctx_slot = \d+, kv_unified = '\w+'"
        ),
    ),
    ("memory slot", re.compile(r"failed to find a memory slot for batch of size \d+")),
    (
        "free space",
        re.compile(
            r"failed to find free space in the KV cache, retrying with smaller batch size, "
            r"off = \d+, n_batch = \d+, ret = -?\d+"
        ),
    ),
    ("purge", re.compile(r"purging slot \d+ with \d+ tokens")),
    ("launch", re.compile(r"launch_slot_: id +\d+ \| task (-?\d+) \| processing task")),
    (
        "release",
        re.compile(
            r"release: id +\d+ \| task (-?\d+) \| stop processing: n_tokens = \d+, truncated = \d+"
        ),
    ),
    (
        "error",
        re.compile(
            r"(?:Context size has been exceeded\.|Invalid input batch\.|Compute error\.) "
            r"off = \d+, n_batch = \d+, ret = -?\d+"
        ),
    ),
    (
        "prompt",
        re.compile(
            r"print_timing: id +\d+ \| task -?\d+ \| prompt eval time = +[\d.]+ ms / +\d+ tokens"
        ),
    ),
    # R18: the tokens written (print_timings, tools/server/server-context.cpp lines 767 to 769) and
    # how a slot was chosen (get_available_slot, lines 1815, 1860 and 1878, at b1b770d).
    (
        "eval",
        re.compile(r"print_timing: id +\d+ \| task -?\d+ \| +eval time = +[\d.]+ ms / +\d+ tokens"),
    ),
    (
        "selected",
        re.compile(
            r"get_availabl: id +\d+ \| task -?\d+ \| selected slot by (?:LCP similarity, "
            r"f_sim_best = [\d.]+ \(> [\d.]+ thold\), f_keep = [\d.]+|LRU, n_tokens = \d+|id \(\d+\))"
        ),
    ),
)
LOOK_FAILURES = ("memory slot", "free space", "error")
LOOK_MODEL = re.compile(r"load_model: loading model '([^']*)'")
LOOK_LINE = re.compile(r"^(\S+) \S+ [^:\s]+: (?:\[(\d+)\] )?(.*)$")
LOOK_SLOT = re.compile(r"id +(\d+) \| task (-?\d+)")
LOOK_NUMBER = {
    "f_sim_best": re.compile(r"f_sim_best = ([\d.]+)"),
    "f_keep": re.compile(r"f_keep = ([\d.]+)"),
    "n_tokens": re.compile(r"n_tokens = (\d+)"),
    "ms": re.compile(r"time = +([\d.]+) ms"),
    "tokens": re.compile(r"/ +(\d+) tokens"),
}


def _look_numbers(line: str, *names: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for name in names:
        m = LOOK_NUMBER[name].search(line)
        if m:
            out[name] = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
    return out


def _look_task(tasks: dict, key: str, line: str, stamp: str) -> dict:
    slot, task = LOOK_SLOT.search(line).groups()
    entry = tasks.setdefault(key, {}).setdefault(task, {"task": int(task), "slot": int(slot)})
    entry.setdefault("times", []).append(stamp)
    return entry


def look_journal(text: str, since: str, files: dict[str, str], until: str | None = None) -> dict:
    """Per model child (the router's child port and its load, named by its model file): the kept
    lines from ``since`` to ``until`` with their times, its last load line, at each failure the
    count of tasks launched and not yet released, and (R18) per task its slot, its start, how the
    slot was chosen, the tokens it read anew and wrote, and n_tokens at its release."""
    children: dict[str, dict] = {}
    current: dict[str, str] = {}
    busy: dict[str, set[str]] = {}
    chosen: dict[str, dict[int, dict]] = {}
    tasks: dict[str, dict[str, dict]] = {}
    other = 0

    def inside(stamp: str) -> bool:
        return stamp >= since and (until is None or stamp < until)

    for raw in text.splitlines():
        m = LOOK_LINE.match(raw)
        if not m:
            continue
        stamp, port, rest = m.groups()
        port = port or "main"
        model = LOOK_MODEL.search(rest)
        if model:  # a new child on this port: its lines start afresh
            name = model.group(1).rsplit("/", 1)[-1]
            key = f"{port}#{sum(1 for k in children if k.split('#')[0] == port) + 1}"
            current[port] = key
            children[key] = {
                "model": files.get(name, name),
                "load": None,
                "lines": [],
                "failures": [],
            }
            busy[key] = set()
            continue
        key = current.setdefault(port, f"{port}#1")
        c = children.setdefault(key, {"model": None, "load": None, "lines": [], "failures": []})
        running = busy.setdefault(key, set())
        kind, found = None, None
        for k, pattern in LOOK_KEEP:
            found = pattern.search(rest)
            if found:
                kind = k
                break
        if kind is None:
            if inside(stamp):
                other += 1
            continue
        line = found.group(0)
        if kind == "load":
            c["load"] = {"time": stamp, "line": line}
        if inside(stamp):
            if kind in LOOK_FAILURES:
                c["failures"].append({"time": stamp, "kind": kind, "busy": len(running)})
            c["lines"].append({"time": stamp, "kind": kind, "line": line})
        if kind == "selected":  # logged before the launch on the same slot
            slot = int(LOOK_SLOT.search(line).group(1))
            how = line.split("selected slot by ", 1)[1].split(",", 1)[0].split(" (", 1)[0]
            chosen.setdefault(key, {})[slot] = {
                "time": stamp,
                "by": how,
                **_look_numbers(line, "f_sim_best", "f_keep", "n_tokens"),
            }
        elif kind == "launch":
            running.add(found.group(1))
            entry = _look_task(tasks, key, line, stamp)
            entry["start"] = stamp
            entry["selected"] = chosen.get(key, {}).pop(entry["slot"], None)
        elif kind == "release":
            running.discard(found.group(1))
            entry = _look_task(tasks, key, line, stamp)
            entry["released"] = stamp
            entry["n_tokens_at_release"] = _look_numbers(line, "n_tokens").get("n_tokens")
        elif kind in ("prompt", "eval"):
            entry = _look_task(tasks, key, line, stamp)
            numbers = _look_numbers(line, "ms", "tokens")
            name = "read_anew" if kind == "prompt" else "written"
            entry[name] = numbers.get("tokens")
            entry[f"{name}_ms"] = numbers.get("ms")
    for key, found_tasks in tasks.items():
        kept = []
        for entry in found_tasks.values():
            if any(inside(t) for t in entry.pop("times")):
                kept.append(entry)
        if kept and key in children:
            children[key]["tasks"] = sorted(kept, key=lambda e: (e.get("start") or "", e["task"]))
    active = {k: v for k, v in children.items() if v["lines"]}
    return {"since": since, "until": until, "children": active, "other_lines": other}


def stack_look_journal(
    runner, since: str | None, until: str | None = None, previous_boot: bool = False
) -> tuple[dict, int]:
    """R16 C1 and R18: the three units' journal of this boot, or of the boot before it, read
    whole (a child is named by its load) and reported from ``since`` to ``until``."""
    from symbiont_install import manifest

    if not since:
        return {"error": "--since is required"}, 2

    def iso(text: str | None) -> str | None:
        return text.replace(" UTC", "").replace(" ", "T") if text else None

    files = {e.file.rsplit("/", 1)[-1]: e.name for e in manifest.load()}
    boot = ["-b", "-1"] if previous_boot else ["-b"]
    out: dict[str, Any] = {}
    for unit in (defaults.ENGINE_UNIT, defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT):
        res = runner.run(
            ["journalctl", "-u", unit, *boot, "-o", "short-iso-precise", "--utc", "--no-pager"],
            timeout=120,
            ok_codes=(0, 1),
        )
        out[unit] = look_journal(res.stdout, iso(since), files, iso(until))
        out[unit]["boot"] = "the one before this" if previous_boot else "this"
        out[unit]["read"] = res.returncode == 0 and bool(res.stdout.strip())
        if not out[unit]["read"]:
            out[unit]["exit"] = res.returncode
    return out, 0


def stack_usage(runner, inst, cfg) -> tuple[dict, int]:
    answer = _webui(runner, inst, cfg, "usage")
    admin = bool((answer.get("signin") or {}).get("admin"))
    chats = answer.get("chats")
    out = {"signin_admin": admin, "status": answer.get("status"), "chats": chats}
    return out, 0 if admin and isinstance(chats, list) else 3


def engine_chunk(host, runner) -> tuple[dict, int]:
    """D90: the chunk on both small servers as they stand, each server's own count, their size."""
    key = _engine_key() or ""
    out: dict[str, Any] = {"chars": len(CHUNK_TEXT), "servers": {}}
    requests = {
        "embed": ("/v1/embeddings", {"model": "embed", "input": CHUNK_TEXT}),
        "rerank": (
            "/v1/rerank",
            {
                "model": "rerank",
                "query": TEST_QUERY,
                "documents": [CHUNK_TEXT, engine.RERANK_DOCUMENTS[2]],
            },
        ),
    }
    ok = True
    for role, (route, body) in requests.items():
        status, raw = engine.request(
            host.urlopen, "POST", engine.url(role, route), body, key=key, timeout=300
        )
        data = _json_or_none(raw.decode("utf-8", "replace")) or {}
        info: dict[str, Any] = {
            "status": status,
            "prompt_tokens": (data.get("usage") or {}).get("prompt_tokens"),
        }
        if status != 200:
            ok = False
            info["message"] = str((data.get("error") or {}).get("message") or raw[:200])[:200]
        main = engine.main_pid(runner, engine.ROLES[role].unit)
        if main:
            info.update(_proc_memory(host, main))
        out["servers"][role] = info
    return out, 0 if ok else 3


def _proc_memory(host, pid: int) -> dict[str, int]:
    """C12: the resident size and its parts, and the swap of one process."""
    text = host.read(host.proc_root / str(pid) / "status") or ""
    return engine._kib_fields(text, ("VmRSS", "VmHWM", "VmSwap", "RssAnon", "RssFile"))


STACK_COMMANDS = (
    "facts",
    "images",
    "containers",
    "model-dirs",
    "webui-port",
    "isolation",
    "login",
    "settings",
    "chat",
    "document",
    "lan-ports",
    "marks",
    "memory",
    "convert-start",
    "convert-wait",
    "wait-ready",
    "chunk-tokens",
    "look-journal",
    "usage",
    "final",
)
STACK_PER_VM = {
    "facts",
    "images",
    "containers",
    "model-dirs",
    "isolation",
    "login",
    "settings",
    "chat",
    "document",
    "convert-start",
    "convert-wait",
    "usage",
}


def box_stack(
    what: str,
    name: str | None = None,
    since: str | None = None,
    until: str | None = None,
    previous_boot: bool = False,
    *,
    runner=None,
    host=None,
    out=None,
) -> int:
    """``box stack <what> [vault|studio]``: verdicts and counts, masked like every output."""
    from symbiont_install import manifest, network

    out = out or sys.stdout
    redact = _box_redactor()
    host = host or _box_host(runner)
    runner = host.runner
    cfg = _config()
    instances = stacks.from_config(cfg)
    inst = instances.get(name) if name else None
    code = 0
    if what == "facts":
        data, code = stack_facts(runner, inst)
    elif what == "images":
        now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        data, code = stack_images(runner, name, inst, _docker_since(since), now)
    elif what == "containers":
        found = _containers(runner, inst)
        data = _container_verdicts(name, inst, found, _store(runner, inst))
        for service in data["services"].values():
            if service.get("error"):
                service["error"] = HEX_ID.sub("<id>", str(service["error"]))[:200]
        code = 0 if data["ok"] else 3
    elif what == "model-dirs":
        data, code = stack_model_dirs(runner, inst)
    elif what == "webui-port":
        data, code = stack_webui_port(host, runner, instances)
    elif what == "isolation":
        data, code = stack_isolation(runner, name, inst)
    elif what == "login":
        data, code = stack_login(host, runner, inst, cfg)
    elif what == "settings":
        entries = manifest.select(manifest.load(), cfg.models)
        data, code = stack_settings(runner, name, inst, cfg, entries)
    elif what == "chat":
        data, code = stack_chat(host, inst, cfg)
    elif what == "document":
        data, code = stack_document(host, runner, inst, cfg)
    elif what == "lan-ports":
        data, code = stack_lan_ports(host, instances, network.lan_plan(cfg.lan_subnet).address)
    elif what == "marks":
        data = stack_marks(host, runner, instances)
    elif what == "memory":
        data = stack_memory(host, runner, instances)
    elif what == "convert-start":
        data, code = stack_convert_start(runner, inst)
    elif what == "convert-wait":
        data, code = stack_convert_wait(runner, inst)
    elif what == "wait-ready":
        data, code = stack_wait_ready(runner, instances)
    elif what == "chunk-tokens":
        data, code = stack_chunk_tokens(runner, instances["studio"])
    elif what == "look-journal":
        data, code = stack_look_journal(runner, since, until, previous_boot)
    elif what == "usage":
        data, code = stack_usage(runner, inst, cfg)
    else:  # final
        data = {}
        for key, i in instances.items():
            images, _ = stack_images(runner, key, i, None, "")
            found = _containers(runner, i)
            settings, _ = stack_settings(
                runner, key, i, cfg, manifest.select(manifest.load(), cfg.models)
            )
            data[key] = {
                "images": images,
                "containers": _container_verdicts(key, i, found, images["store"]),
                "settings_ok": settings["ok"],
            }
        data["available_on_root"] = host.disk_usage("/").free
    out.write(redact(json.dumps(data, indent=1, sort_keys=True, default=str)) + "\n")
    return code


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


KEY_FILE = engine.key_path()


def _engine_key() -> str | None:
    """The engine's key, read as root on the box; it is masked, never printed (T04)."""
    try:
        return engine.read_key(Path(KEY_FILE).read_text(encoding="utf-8"))
    except OSError:
        return None


def _box_redactor() -> Callable[[str], str]:
    """The installer's Redactor with the values of config.json (and the kept network name) and,
    from T04 on, the engine's key."""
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
    key = _engine_key()
    if key:
        secrets_ = [*secrets_, key]
    return Redactor(secrets_, words=words)


def _lan_subnet() -> str:
    from symbiont_install.config import load_config

    with contextlib.suppress(Exception):
        return load_config(CONFIG).lan_subnet
    return defaults.LAN_SUBNET


def _box_host(runner=None, urlopen=None):
    from symbiont_install.hw import Host
    from symbiont_install.proc import Runner as InstallerRunner

    kwargs = {"runner": runner or InstallerRunner()}
    if urlopen is not None:
        kwargs["urlopen"] = urlopen
    return Host(**kwargs)


def _active_roles(runner) -> list[str]:
    roles = []
    for name, role in engine.ROLES.items():
        res = runner.run(["systemctl", "is-active", role.unit], timeout=30, ok_codes=(0, 3))
        if res.stdout.strip() == "active":
            roles.append(name)
    return roles


def engine_status(host, runner, key: str) -> tuple[dict[str, Any], bool]:
    """/health and the three status codes of /v1/models per active port; GET /models."""
    out: dict[str, Any] = {"ports": []}
    ok = True
    for name in _active_roles(runner):
        health = engine.request(host.urlopen, "GET", engine.url(name, "/health"))[0]
        codes = engine.key_codes(host.urlopen, name, key)
        good = health == 200 and codes == engine.KEY_CODES_OK
        ok = ok and good
        row = {"role": name, "port": engine.ROLES[name].port, "health": health, **codes}
        if name == "chat":
            status, body = engine.request(
                host.urlopen, "GET", engine.url("chat", "/models"), key=key
            )
            try:
                items = json.loads(body.decode()).get("data", [])
            except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                items = []
            row["models"] = [
                {
                    "id": m.get("id"),
                    "status": (m.get("status") or {}).get("value")
                    if isinstance(m.get("status"), dict)
                    else m.get("status"),
                    **({"memory": m["memory"]} if "memory" in m else {}),
                }
                for m in items
                if isinstance(m, dict)
            ]
            row["models_status"] = status
        out["ports"].append(row)
    out["ok"] = ok
    return out, ok


def engine_probe(host, runner) -> tuple[dict[str, Any], bool]:
    """The namespace probe of the plan's 3.4, plus one request inside the router's namespace to
    each instance's port without the key (expected 200: the reason the namespace exists)."""
    report = engine.probe(host, runner, _active_roles(runner), _lan_subnet())
    router = engine.main_pid(runner, engine.ROLES["chat"].unit)
    inside = []
    for port in engine.instance_ports(host, runner) if router else []:
        res = runner.run(
            [
                "nsenter",
                "--target",
                str(router),
                "--net",
                "--",
                defaults.PYTHON3,
                "-I",
                defaults.ENGINE_HELPER,
                "--status",
                f"http://{engine.LOOPBACK}:{port}/v1/models",
            ],
            timeout=30,
            ok_codes=(0, 1, 2),
        )
        inside.append({"port": port, "no_key_status": res.stdout.strip() or None})
    report["inside_router_namespace"] = inside
    return report, bool(report["ok"])


def engine_memory(host, runner) -> dict[str, Any]:
    meminfo = host.read(host.proc_root / "meminfo") or ""
    out: dict[str, Any] = {
        "MemAvailable": engine.mem_available(host),
        "SwapFree": engine._kib_fields(meminfo, ("SwapFree",)).get("SwapFree"),
        "units": [],
    }
    for role in engine.ROLES.values():
        main = engine.main_pid(runner, role.unit)
        procs = []
        for pid in engine.unit_pids(host, runner, role.unit):
            args = engine.cmdline(host, pid)
            alias = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == "--alias"), None)
            procs.append(
                {
                    "process": "main" if pid == main else f"instance {alias or '?'}",
                    **_proc_memory(host, pid),
                    "drm": engine.drm_keys(host, pid),
                }
            )
        out["units"].append({"unit": role.unit, "processes": procs})
    return out


JOURNAL_MARKS = (
    "(startup) loading model fast",
    "spawning server instance with name=fast",
    engine.MODEL_LOADED_LINE,
)


def first_answer(host, runner, key: str) -> dict[str, Any]:
    """The known-answer of fast after the boot, timed from the router's start (CLOCK_MONOTONIC,
    the base of systemd's monotonic timestamps), and the router's lines of this boot."""
    unit = engine.ROLES["chat"].unit
    raw = runner.run(
        ["systemctl", "show", "-p", "ExecMainStartTimestampMonotonic", "--value", unit], timeout=30
    ).stdout.strip()
    started = int(raw) / 1e6 if raw.isdigit() else None
    status, body = engine.request(
        host.urlopen,
        "POST",
        engine.url("chat", "/v1/chat/completions"),
        engine.chat_body("fast"),
        key=key,
        timeout=defaults.KNOWN_ANSWER_TIMEOUT_S,
    )
    replied = time.monotonic()
    content = engine.chat_content(body) if status == 200 else None
    ok, why = engine.judge(content) if status == 200 else (False, f"status {status}")
    journal = runner.run(
        ["journalctl", "-u", unit, "-b", "-o", "short-monotonic", "--no-pager"], timeout=60
    ).stdout
    marks = []
    for line in journal.splitlines():
        m = re.match(r"\[\s*(\d+\.\d+)\]", line)
        if m and any(mark in line for mark in JOURNAL_MARKS):
            at = float(m.group(1))
            marks.append(
                {
                    "since_router_start_s": round(at - started, 3) if started else None,
                    "line": line[m.end() :].strip()[:200],
                }
            )
    return {
        "status": status,
        "content": (content or "")[: engine.ANSWER_MAX_CHARS],
        "pass": ok,
        "why": why,
        "reply_since_router_start_s": round(replied - started, 3) if started else None,
        "router_lines": marks,
    }


def diag_sandbox(runner) -> dict[str, Any]:
    """The plan's 3.2: llama-server --list-devices as transient units with the engine's sandbox,
    then without one group at a time; PrivateNetwork=yes in every variant."""
    state = engine.read_state(Path(STATE)) or {}
    server = state.get("server") or engine.server_path(state.get("backend", "vulkan"))
    out = {}
    for name, directives in engine.diag_variants(state.get("render_nodes") or []).items():
        argv = [
            "systemd-run",
            "--wait",
            "--pipe",
            "--quiet",
            "--collect",
            f"--uid={defaults.ENGINE_USER}",
            f"--gid={defaults.ENGINE_USER}",
            *(f"--property={d.key}={d.value}" for d in directives),
            "--setenv=LC_ALL=C",
            f"--setenv=XDG_CACHE_HOME={defaults.ENGINE_CACHE_DIR}",
            server,
            "--list-devices",
        ]
        res = runner.run(argv, timeout=300, ok_codes=(0, 1))
        text = res.stdout + res.stderr
        out[name] = {
            "exit": res.returncode,
            "arc_device": "Arc" in text,
            "vulkan0": "Vulkan0" in text,
        }
    return out


def box_engine(what: str, *, runner=None, urlopen=None, out=None) -> int:
    """``box engine status|probe|memory|first-answer|diag-sandbox``: JSON, masked for the key."""
    out = out or sys.stdout
    redact = _box_redactor()
    host = _box_host(runner, urlopen)
    runner = host.runner
    key = _engine_key()
    if what in ("status", "first-answer", "known-answers") and key is None:
        print("the engine's key file holds no key", file=sys.stderr)
        return 1
    code = 0
    if what == "status":
        data, ok = engine_status(host, runner, key)
        code = 0 if ok else 1
    elif what == "probe":
        data, ok = engine_probe(host, runner)
        code = 0 if ok else 3
    elif what == "memory":
        data = engine_memory(host, runner)
    elif what == "first-answer":
        data = first_answer(host, runner, key)
        code = 0 if data["pass"] else 1
    elif what == "known-answers":
        data, code = known_answers(host, runner, key)
    elif what == "chunk":
        data, code = engine_chunk(host, runner)
    else:
        data = diag_sandbox(runner)
    out.write(redact(json.dumps(data, indent=1, sort_keys=True, default=str)) + "\n")
    return code


# --- T05: the box side of phase 06 (verdicts and counts, never an identifier) ------------------

# Run inside a VM over SSH: its routes, its IPv6, one resolution, the connections the box names
# by label (the addresses come in its argument and are never printed), its uptime.
VM_ISOLATION_PROBE = """
import json, socket, subprocess, sys

def connect(host, port):
    try:
        with socket.create_connection((host, int(port)), timeout=3):
            return "connected"
    except socket.timeout:
        return "no answer"
    except ConnectionRefusedError:
        return "refused"
    except OSError as exc:
        return "unreachable" if exc.errno in (101, 113) else "error"

def ip_json(*args):
    out = subprocess.run(["ip", "-j", *args], capture_output=True, text=True).stdout
    try:
        return json.loads(out or "[]")
    except ValueError:
        return []

def main(argv):
    spec = json.loads(argv[1])
    v4 = ip_json("-4", "route", "show", "default")
    v6 = ip_json("-6", "route", "show", "default")
    global6 = sum(len(i.get("addr_info", [])) for i in ip_json("-6", "addr", "show", "scope", "global"))
    try:
        socket.getaddrinfo(spec["name"], 443, proto=socket.IPPROTO_TCP)
        resolved = True
    except OSError:
        resolved = False
    conns = {label: connect(h, p) for label, (h, p) in spec["targets"].items()}
    with open("/proc/uptime") as f:
        uptime = float(f.read().split()[0])
    print(json.dumps({
        "default_routes_v4": len(v4),
        "default_via_gateway": any(r.get("gateway") == spec["gateway"] for r in v4),
        "default_routes_v6": len(v6),
        "global_v6_addresses": global6,
        "resolves_outside_name": resolved,
        "connections": conns,
        "uptime_s": uptime,
    }, sort_keys=True))
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
"""

OWN_ENGINE = "its gateway's engine port"


def _vm_ssh(runner, machine, command: str, timeout: float = 120.0):
    argv = kvm.ssh_argv(
        machine, command, key=vmimage.login_key(), known_hosts=str(vmimage.known_hosts(Path(STATE)))
    )
    return runner.run(argv, timeout=timeout, ok_codes=(0, 1, 2, 3, 255))


def _virsh(runner, *args: str):
    return runner.run([*kvm.VIRSH, *args], timeout=60, ok_codes=(0, 1))


def _qemu_memory(host, domain: str) -> dict[str, int] | None:
    pid_text = host.read(Path(f"/run/libvirt/qemu/{domain}.pid"))
    if not pid_text or not pid_text.strip().isdigit():
        return None
    text = host.read(host.proc_root / pid_text.strip() / "status") or ""
    return engine._kib_fields(text, ("VmRSS", "VmHWM", "VmLck"))


def _config():
    from symbiont_install.config import load_config

    return load_config(CONFIG)


def kvm_networks(runner) -> tuple[dict[str, Any], int]:
    out: dict[str, Any] = {}
    code = 0
    names = _virsh(runner, "net-list", "--all", "--name").stdout.split()
    out["default_network_absent"] = "default" not in names
    for key, machine in kvm.vms().items():
        info = kvm.parse_net_info(_virsh(runner, "net-info", machine.network).stdout)
        text = _virsh(runner, "net-dumpxml", machine.network).stdout
        try:
            verdicts = kvm.network_verdicts(text, machine)
        except kvm.GuardError:
            verdicts = {"readable": False}
        state = {k: info.get(k) for k in ("active", "persistent", "autostart")}
        out[key] = {"network": machine.network, **state, "verdicts": verdicts}
        if not all(verdicts.values()) or any(v != "yes" for v in state.values()):
            code = 3
    if not out["default_network_absent"]:
        code = 3
    return out, code


def kvm_domains(host, runner) -> tuple[dict[str, Any], int]:
    cfg = _config()
    out: dict[str, Any] = {}
    code = 0
    for key, machine in kvm.vms().items():
        info = kvm.parse_dominfo(_virsh(runner, "dominfo", machine.domain).stdout)
        text = _virsh(runner, "dumpxml", machine.domain).stdout
        try:
            kvm.refuse_other_networks(text, machine)
            verdicts = kvm.domain_verdicts(
                text, machine, cfg.vm_ram_gb, vmimage.disk_path(machine.domain)
            )
        except kvm.GuardError as exc:
            verdicts = {"guard": False, "reason": str(exc)}
        domid = _virsh(runner, "domid", machine.domain).stdout.strip()
        out[key] = {
            "domain": machine.domain,
            "state": info.get("state"),
            "autostart": info.get("autostart"),
            "id": domid,
            "verdicts": verdicts,
            "qemu": _qemu_memory(host, machine.domain),
        }
        if info.get("state") != "running" or not all(v is True for v in verdicts.values()):
            code = 3
    return out, code


def kvm_leases(runner) -> dict[str, Any]:
    out = {}
    for key, machine in kvm.vms().items():
        text = _virsh(runner, "net-dhcp-leases", machine.network).stdout
        rows = [line.split() for line in text.splitlines() if re.search(r"ipv4", line)]
        ours = [
            r
            for r in rows
            if machine.mac.lower() in (x.lower() for x in r)
            and f"{machine.address}/" in " ".join(r)
        ]
        out[key] = {
            "leases": len(rows),
            "the_reservations_address_at_its_hardware_address": len(ours) == 1,
        }
    return out


def kvm_images(host, runner) -> dict[str, Any]:
    files = {"cloud image": vmimage.cloud_path(), "base": vmimage.base_path()}
    for machine in kvm.vms().values():
        files[f"disk of {machine.key}"] = vmimage.disk_path(machine.domain)
    out: dict[str, Any] = {"files": {}}
    for name, path in files.items():
        info = (
            _json_or_none(runner.run(vmimage.info_argv(path), timeout=60, ok_codes=(0, 1)).stdout)
            or {}
        )
        out["files"][name] = {
            "virtual": info.get("virtual-size"),
            "allocated": info.get("actual-size"),
        }
    st = os.stat(defaults.VM_IMAGE_DIR)
    out["image_dir"] = {"mode": oct(st.st_mode & 0o777), "owner": f"{st.st_uid}:{st.st_gid}"}
    out["available_on_root"] = df_available(runner.run(["df", "-B1", "-T", "/"], timeout=30).stdout)
    return out


def kvm_image_packages() -> list[str]:
    base = vmimage.read_record(Path(STATE)).get("base") or {}
    packages = base.get("packages") or {}
    lines = [f"simulations: {json.dumps(base.get('simulations'), sort_keys=True)}"]
    lines += [f"named: {n} {packages.get(n)}" for n in vmimage.NAMED_IN_IMAGE]
    lines += [f"{name} {version} ii" for name, version in sorted(packages.items())]
    return lines


def kvm_ruleset(runner) -> tuple[list[str], int]:
    machines = kvm.vms()
    stateless = runner.run(
        ["nft", "-s", "list", "table", "inet", defaults.NFT_TABLE], timeout=30
    ).stdout
    stateful = runner.run(
        ["nft", "list", "chain", "inet", defaults.NFT_TABLE, "input"], timeout=30
    ).stdout
    tables = runner.run(["nft", "list", "tables"], timeout=30).stdout.split("\n")
    tables = [x.strip() for x in tables if x.strip()]
    ruleset = runner.run(["nft", "list", "ruleset"], timeout=30).stdout
    forward = runner.run(
        ["nft", "-s", "list", "chain", "inet", defaults.NFT_TABLE, "forward"], timeout=30
    ).stdout
    verdicts = {
        "guard_first": kvm.guard_first(stateful, machines),
        "vault_bridge_in_no_forward_rule": machines["vault"].bridge not in forward,
        "libvirt_tables_present": any(t != f"table inet {defaults.NFT_TABLE}" for t in tables),
        "libvirt_chains": len(re.findall(r"\bchain LIBVIRT_", ruleset)),
    }
    lines = [
        f"== nft -s list table inet {defaults.NFT_TABLE}",
        stateless.rstrip(),
        "== nft list tables",
        *tables,
    ]
    lines += ["== verdicts", json.dumps(verdicts, sort_keys=True)]
    ok = (
        verdicts["guard_first"]
        and verdicts["vault_bridge_in_no_forward_rule"]
        and verdicts["libvirt_tables_present"]
    )
    return lines, 0 if ok else 3


def kvm_guard(runner) -> dict[str, Any]:
    listing = runner.run(
        ["nft", "list", "chain", "inet", defaults.NFT_TABLE, "input"], timeout=30
    ).stdout
    count = kvm.guard_rule(listing, kvm.vms())
    return {"guard_first": count is not None, "packets": count}


_SS_LINE = re.compile(r"^\S+\s+\d+\s+\d+\s+(\S+):(\d+)\s+\S+\s*(.*)$")


def ss_rows(text: str, proto: str) -> list[dict[str, Any]]:
    """``ss -tlnpH`` or ``-ulnpH``: address, port and every process that holds the socket (a
    socket of systemd that started its proxy is held by both), names only, no pid."""
    rows = []
    for line in text.splitlines():
        m = _SS_LINE.match(line.strip())
        if not m:
            continue
        holders = sorted(set(re.findall(r'\("([^"]+)",pid=\d+', m.group(3))))
        rows.append(
            {
                "proto": proto,
                "address": m.group(1).strip("[]"),
                "port": int(m.group(2)),
                "holders": holders,
            }
        )
    return rows


def kvm_listeners(runner) -> dict[str, Any]:
    gateways = {m.gateway: m.key for m in kvm.vms().values()}
    rows = []
    for proto, flag in (("tcp", "-tlnpH"), ("udp", "-ulnpH")):
        for row in ss_rows(runner.run(["ss", flag], timeout=30).stdout, proto):
            if row["address"] in gateways or row["port"] in (53, 67, *kvm.ENGINE_PORTS):
                rows.append(row)
    held = {
        f"{key} {port}": any(
            r["address"] == m.gateway and r["port"] == port and "systemd" in r["holders"]
            for r in rows
        )
        for key, m in kvm.vms().items()
        for port in kvm.ENGINE_PORTS
    }
    return {"listeners": rows, "held_by_systemd": held}


def _targets(host, runner, machine) -> dict[str, list]:
    import socket as _socket
    import urllib.parse

    from symbiont_install import network

    machines = kvm.vms()
    other = machines["studio" if machine.key == "vault" else "vault"]
    name = urllib.parse.urlsplit(defaults.INTERNET_PROBE_URLS[0]).hostname
    targets: dict[str, list] = {}
    try:
        internet = _socket.getaddrinfo(name, 443, _socket.AF_INET, _socket.SOCK_STREAM)[0][4][0]
        targets["the internet address (resolved on the host)"] = [internet, 443]
    except OSError:
        pass
    cfg = _config()
    targets["the box's LAN address"] = [network.lan_plan(cfg.lan_subnet).address, 22]
    roles = network.read_roles(Path(STATE)) or {}
    wan = roles.get("wan")
    if wan:
        links = (
            _json_or_none(
                runner.run(["ip", "-j", "-4", "addr", "show", "dev", wan], timeout=30).stdout
            )
            or []
        )
        locals_ = [
            a.get("local") for link in links for a in link.get("addr_info", []) if a.get("local")
        ]
        if locals_:
            targets["the box's WAN address"] = [locals_[0], 22]
    targets["the other bridge's gateway"] = [other.gateway, 22]
    targets["the other VM"] = [other.address, 22]
    for port in kvm.ENGINE_PORTS:
        targets[f"{OWN_ENGINE} {port}"] = [machine.gateway, port]
    return targets


def kvm_probe(host, runner, key: str, with_route: bool) -> tuple[dict[str, Any], int]:
    """The VM over SSH by key with its known host key: versions, Docker, the isolation probe, the
    engine's codes without the key, the apt hosts. Labels only, never an address."""
    import shlex
    import urllib.parse

    machine = kvm.vm(key)
    out: dict[str, Any] = {"vm": key}
    first = _vm_ssh(runner, machine, "true", timeout=30)
    out["ssh_by_key_with_the_known_host_key"] = first.returncode == 0
    if first.returncode != 0:
        return out, 3
    facts = {}
    for name, command in kvm.VM_FACTS.items():
        if name == "machine_id":
            continue
        res = _vm_ssh(runner, machine, command)
        text = res.stdout.strip() if res.returncode == 0 else ""
        facts[name] = text.splitlines()[0] if text else None
    out["facts"] = facts
    roles = kvm.selected_roles(_config().models)
    res = _vm_ssh(runner, machine, kvm.vm_engine_probe_command(machine, roles))
    out["engine_without_the_key"] = _json_or_none(res.stdout) if res.returncode == 0 else None
    sources = _vm_ssh(runner, machine, "cat /etc/apt/sources.list.d/ubuntu.sources").stdout
    hosts = sorted(
        {urllib.parse.urlsplit(u).hostname for u in re.findall(r"https?://\S+", sources)}
    )
    out["apt_hosts_ubuntu_only"] = bool(hosts) and all(
        h == "ubuntu.com" or h.endswith(".ubuntu.com") for h in hosts
    )
    spec = {
        "name": urllib.parse.urlsplit(defaults.INTERNET_PROBE_URLS[0]).hostname,
        "gateway": machine.gateway,
        "targets": _targets(host, runner, machine),
    }
    probe = shlex.join(["python3", "-I", "-c", VM_ISOLATION_PROBE, json.dumps(spec)])
    added = None
    if with_route:
        add = _vm_ssh(runner, machine, f"sudo -n ip route add default via {machine.gateway}")
        added = add.returncode == 0
    try:
        res = _vm_ssh(runner, machine, probe)
        report = _json_or_none(res.stdout) if res.returncode == 0 else None
    finally:
        if with_route:
            _vm_ssh(runner, machine, f"sudo -n ip route del default via {machine.gateway}")
    out["isolation"] = report
    if with_route:
        after = _vm_ssh(runner, machine, "ip -j -4 route show default")
        out["route_added_for_the_probe"] = added
        out["default_routes_v4_after"] = len(_json_or_none(after.stdout) or [])
    want = {str(engine.ROLES[r].port): {"health": 200, "models": 401} for r in roles}
    code = 0
    if out["engine_without_the_key"] != want or not out["apt_hosts_ubuntu_only"] or report is None:
        code = 3
    if facts.get("docker_service") != "active" or not all(facts.values()):
        code = 3
    if report is not None:
        conns = report["connections"]
        beyond = {k: v for k, v in conns.items() if not k.startswith(OWN_ENGINE)}
        own = {k: v for k, v in conns.items() if k.startswith(OWN_ENGINE)}
        if any(v != "connected" for v in own.values()):
            code = 3
        if machine.isolated:
            routes_ok = report["default_routes_v4"] == (1 if with_route else 0)
            reach = (
                report["resolves_outside_name"]
                or any(v == "connected" for v in beyond.values())
                or report["default_routes_v6"] > 0
                or report["global_v6_addresses"] > 0
                or not routes_ok
            )
            out["verdict"] = "reaches beyond its bridge: " + ("yes" if reach else "no")
            if reach or (with_route and (not added or out["default_routes_v4_after"] != 0)):
                code = 3
        else:
            internet = conns.get("the internet address (resolved on the host)") == "connected"
            out["verdict"] = "reaches the internet: " + ("yes" if internet else "no")
            if not (internet and report["resolves_outside_name"] and report["default_via_gateway"]):
                code = 3
    return out, code


def kvm_identity(host, runner) -> tuple[dict[str, Any], int]:
    known = {}
    path = vmimage.known_hosts(Path(STATE))
    for line in (path.read_text(encoding="utf-8") if path.exists() else "").splitlines():
        fields = line.split()
        if len(fields) >= 3:
            known[fields[0]] = fields[2]
    ids, keys = {}, {}
    for key, machine in kvm.vms().items():
        ids[key] = _vm_ssh(runner, machine, "cat /etc/machine-id").stdout.strip()
        pub = _vm_ssh(runner, machine, f"cat {vmimage.HOST_KEY}.pub").stdout.split()
        keys[key] = pub[1] if len(pub) >= 2 else None
    own = (host.read(Path("/etc/machine-id")) or "").strip()
    out = {
        "machine_ids_differ": len(set(ids.values())) == len(ids) and all(ids.values()),
        "no_machine_id_is_the_hosts": own not in ids.values(),
        "host_keys_differ": len(set(keys.values())) == len(keys) and all(keys.values()),
        "each_host_key_equals_its_known_hosts_entry": all(
            keys[k] is not None and keys[k] == known.get(m.domain) for k, m in kvm.vms().items()
        ),
    }
    return out, 0 if all(out.values()) else 3


def kvm_memory(host, runner) -> dict[str, Any]:
    return {
        "MemAvailable": engine.mem_available(host),
        "qemu": {m.key: _qemu_memory(host, m.domain) for m in kvm.vms().values()},
        "engine": engine_memory(host, runner),
    }


def kvm_marks(host, runner) -> dict[str, Any]:
    import hashlib as _hashlib

    domains = {}
    for machine in kvm.vms().values():
        domid = _virsh(runner, "domid", machine.domain).stdout.strip()
        res = _vm_ssh(runner, machine, "cat /proc/uptime", timeout=30)
        uptime = (
            float(res.stdout.split()[0]) if res.returncode == 0 and res.stdout.split() else None
        )
        domains[machine.domain] = {"id": domid, "uptime_s": uptime}
    files = {}
    for name, path in (("cloud image", vmimage.cloud_path()), ("base", vmimage.base_path())):
        try:
            st = os.stat(path)
            files[name] = {"inode": st.st_ino, "mtime_ns": st.st_mtime_ns}
        except OSError:
            files[name] = None
    listing = runner.run(
        ["nft", "-s", "list", "table", "inet", defaults.NFT_TABLE], timeout=30
    ).stdout
    digest = _hashlib.sha256(listing.encode()).hexdigest()
    return {"domains": domains, "files": files, "ruleset_digest": digest}


def kvm_serial_tail(host) -> list[str]:
    lines = []
    for machine in kvm.vms().values():
        text = host.read(Path(vmimage.serial_log(machine.domain))) or ""
        lines.append(f"== {machine.domain}")
        lines += text.splitlines()[-200:]
    return lines


def known_answers(host, runner, key: str) -> tuple[dict[str, Any], int]:
    """T05: deep-moe, then fast, through 8081 with the key beside the two VMs (C12)."""
    out: dict[str, Any] = {"before": engine.mem_available(host), "answers": []}
    for name in ("deep-moe", "fast"):
        start = time.monotonic()
        status, body = engine.request(
            host.urlopen,
            "POST",
            engine.url("chat", "/v1/chat/completions"),
            engine.chat_body(name),
            key=key,
            timeout=defaults.KNOWN_ANSWER_TIMEOUT_S,
        )
        elapsed = round(time.monotonic() - start, 3)
        content = engine.chat_content(body) if status == 200 else None
        ok, why = engine.judge(content) if status == 200 else (False, f"status {status}")
        pid = engine.instance_pid(host, runner, name)
        out["answers"].append(
            {
                "entry": name,
                "status": status,
                "pass": ok,
                "why": why,
                "elapsed_s": elapsed,
                "content": (content or "")[: engine.ANSWER_MAX_CHARS],
                "MemAvailable_after": engine.mem_available(host),
                "instance": engine.process_memory(host, pid) if pid else None,
            }
        )
    out["qemu"] = {m.key: _qemu_memory(host, m.domain) for m in kvm.vms().values()}
    ok = all(a["pass"] for a in out["answers"])
    return out, 0 if ok else 1


def box_kvm(
    what: str, name: str | None = None, with_route: bool = False, *, runner=None, out=None
) -> int:
    """``box kvm <what>``: verdicts and counts, masked like every output of the box side."""
    out = out or sys.stdout
    redact = _box_redactor()
    host = _box_host(runner)
    runner = host.runner
    code = 0
    if what == "networks":
        data, code = kvm_networks(runner)
    elif what == "domains":
        data, code = kvm_domains(host, runner)
    elif what == "leases":
        data = kvm_leases(runner)
    elif what == "images":
        data = kvm_images(host, runner)
    elif what == "image-packages":
        out.write(redact("\n".join(kvm_image_packages())) + "\n")
        return 0
    elif what == "ruleset":
        lines, code = kvm_ruleset(runner)
        out.write(redact("\n".join(lines)) + "\n")
        return code
    elif what == "guard":
        data = kvm_guard(runner)
    elif what == "listeners":
        data = kvm_listeners(runner)
    elif what == "probe":
        data, code = kvm_probe(host, runner, name or "", with_route)
    elif what == "identity":
        data, code = kvm_identity(host, runner)
    elif what == "memory":
        data = kvm_memory(host, runner)
    elif what == "marks":
        data = kvm_marks(host, runner)
    else:
        out.write(redact("\n".join(kvm_serial_tail(host))) + "\n")
        return 0
    out.write(redact(json.dumps(data, indent=1, sort_keys=True, default=str)) + "\n")
    return code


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
    show.add_argument(
        "what", choices=("progress", "state", "network", "unlock", "engine", "kvm", "stack")
    )
    show.add_argument("--from", dest="start", type=int, default=0)
    show.add_argument("--count", action="store_true")
    run = sub.add_parser("run")
    run.add_argument("argv", nargs=argparse.REMAINDER)
    eng = sub.add_parser("engine")
    eng.add_argument(
        "what",
        choices=(
            "status",
            "probe",
            "memory",
            "first-answer",
            "diag-sandbox",
            "known-answers",
            "chunk",
        ),
    )
    kv = sub.add_parser("kvm")
    kv.add_argument(
        "what",
        choices=(
            "networks",
            "domains",
            "leases",
            "images",
            "image-packages",
            "ruleset",
            "guard",
            "listeners",
            "probe",
            "identity",
            "memory",
            "marks",
            "serial-tail",
        ),
    )
    kv.add_argument("name", nargs="?", choices=kvm.INSTANCES)
    kv.add_argument("--with-route", action="store_true")
    st = sub.add_parser("stack")
    st.add_argument("what", choices=STACK_COMMANDS)
    st.add_argument("name", nargs="?", choices=kvm.INSTANCES)
    st.add_argument("--since")
    st.add_argument("--until")
    st.add_argument("--previous-boot", action="store_true")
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
    if args.cmd == "engine":
        return box_engine(args.what)
    if args.cmd == "stack":
        if args.what in STACK_PER_VM and not args.name:
            print(f"stack {args.what} needs vault or studio", file=sys.stderr)
            return 2
        return box_stack(args.what, args.name, args.since, args.until, args.previous_boot)
    if args.cmd == "kvm":
        if args.what == "probe" and not args.name:
            print("kvm probe needs vault or studio", file=sys.stderr)
            return 2
        if args.with_route and not (args.what == "probe" and args.name == "vault"):
            print("--with-route is for the Vault's probe only", file=sys.stderr)
            return 2
        return box_kvm(args.what, args.name, args.with_route)
    redact = _box_redactor()
    if args.cmd == "show":
        name = {
            "progress": defaults.PROGRESS_FILE,
            "state": defaults.STATE_FILE,
            "network": defaults.NETWORK_FILE,
            "unlock": defaults.UNLOCK_FILE,
            "engine": defaults.ENGINE_FILE,
            "kvm": defaults.VM_FILE,
            "stack": defaults.STACK_FILE,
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
    return box_run(command, redact)


def box_run(command: list[str], redact: Callable[[str], str], run=subprocess.run) -> int:
    """``box run -- <argv>``: the command's output masked before it leaves the box."""
    env = dict(os.environ, LC_ALL="C")
    proc = run(command, capture_output=True, env=env, check=False)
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
    parser = argparse.ArgumentParser(description="The dev driver of T03 to T05 (see --list).")
    parser.add_argument("--list", action="store_true", help="print the committed step lists")
    parser.add_argument("--task", choices=tuple(TASKS), help="the task whose list runs")
    parser.add_argument("--host")
    parser.add_argument("--lan-host")
    parser.add_argument("--unlock-host")
    parser.add_argument("--unlock-key", type=Path)
    parser.add_argument("--wifi-file", type=Path)
    parser.add_argument("--max-file", type=Path, help="T06: Max's block A output and sentences")
    parser.add_argument("--fetched", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--through")
    parser.add_argument("--only", help="run this one step of the list again")
    parser.add_argument(
        "--redact-again", metavar="LABEL", help="rewrite a step's outputs from the originals"
    )
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(list_lines(args.task)))
        return 0
    if not args.task:
        parser.error("--task is required (no default)")
    if not (args.host and args.lan_host and args.unlock_host):
        parser.error("--host, --lan-host and --unlock-host are required (no defaults)")
    driver = Driver(
        task=args.task,
        host=args.host,
        lan_host=args.lan_host,
        unlock_host=args.unlock_host,
        runner=runner or SubprocessRunner(),
        unlock_key=args.unlock_key,
        wifi_file=args.wifi_file,
        max_file=args.max_file,
        fetched=args.fetched,
    )
    if args.redact_again:
        print("rewritten: " + ", ".join(driver.redact_again(args.redact_again)))
        return 0
    return driver.run(resume=args.resume, through=args.through, only=args.only)


if __name__ == "__main__":
    sys.exit(main())
