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
import math
import os
import platform
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tarfile
import threading
import time
import unicodedata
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
# The T04 to T06 lists' own requests to the engine, as they ran: T04's known-answer limit
# (twice 69.45 s, the slowest start to first token, plus 256 tokens at 2.58 tok/s, 337 s, rounded
# up). The installer has no such limit since T06a (D96 point 3, D104); these lists keep theirs.
T04_REQUEST_TIMEOUT_S = 360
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
    # T06a
    "writing:serve",
    "writing:kernel",  # A9: the i915 device's request timeout, in its copy in memory alone
    "writing:apt-cache",  # A26 R54 d: Ubuntu's own dry run may fetch package files into apt's cache
)
HOWS = ("router", "lan", "unlock", "local", "max", "ask")
SPLIT_MARKER = "split point"
NO_OUTPUT = {"probe/hostname", "probe/hostname-s2"}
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
CODES_T06A: dict[str, tuple[int, ...]] = {
    "probe/router-side": (0, 255),
    "probe/oom": (0, 1),
    "box/reboot": (0, 255),
    "wait/unlock": (255,),
    "probe/oom-s2": (0, 1),
    "box/reboot-s2": (0, 255),
    "wait/unlock-s2": (255,),
    "probe/fence-trial": (1,),  # journalctl's "-- No entries --"
    "dry/all-s2": (1,),  # phase 09 not implemented ends every --phase all
    "dry/all-a22": (1,),  # the same (A22, R42 b)
    "dry/all-a26": (1,),  # the same (A26, R54 b)
    "dry/all-r58": (1,),  # the same (R58 point 7)
    "probe/pending-r59": (0,),  # phase 01 alone: done or in place (R59)
    "probe/pending-again-r59": (0,),
}
CODES_BY_TASK = {
    "T03": CODES,
    "T04": CODES_T04,
    "T05": CODES_T05,
    "T06": CODES_T06,
    "T06a": CODES_T06A,
}


def codes_for(st: Step) -> tuple[int, ...]:
    return CODES_BY_TASK[st.task].get(st.label, (0,))


ALL_RUN = re.compile(r"^run/all")
STDIN_STEPS = {
    "upload/tree": "archive",
    "upload/tree-2": "archive",
    "upload/tree-d92": "archive",
    "upload/tree-r18": "archive",
    "upload/tree-s1": "archive",
    "upload/tree-s2": "archive",
    "upload/tree-p0": "archive",
    "serve/texts": "texts",
    "serve/texts-p0": "texts",
    "serve/texts-s2": "texts",
    "config/write": "unlock key",
    "config/merge-wifi": "wifi file",
    "probe/restart-window": "restart window",  # A24 part I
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

# --- T06a: the models at their own windows; stage 1 measures, stage 2 builds (the plan, 6 and 7) -

T06A_W = f"{STATE}/t06a-serve"
CHAT_UNITS = " ".join(
    [
        *(kvm.bridge_unit_names(k, "chat")[0] for k in kvm.INSTANCES),
        engine.ROLES["chat"].socket,
        *(kvm.bridge_unit_names(k, "chat")[1] for k in kvm.INSTANCES),
        engine.ROLES["chat"].proxy_service,
        engine.ROLES["chat"].unit,
    ]
)
CHAT_START = " ".join(
    [
        engine.ROLES["chat"].socket,
        *(kvm.bridge_unit_names(k, "chat")[0] for k in kvm.INSTANCES),
        engine.ROLES["chat"].unit,
    ]
)
PORT_SOCKETS = " ".join(f"{u}.socket" for u in defaults.PORT_PROXIES.values())
# The base of the task's texts (the trial's two documents and the set of 4.8).
T06A_BASE = "06fa265895559255605213173e83f4dedbc76eab"
PR18 = ("e37d7bf", "6986417")  # the last code pull request: its base and its squash on main

LIST_HEADER_T06A = """\
dev_install.py: the T06a step list (stage 1 measures and changes no file of the product; stage 2 builds with the revision's values and runs the trial). Every command reaches the box as
  ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <alias> '<command>'
aliases: router = --host (symbiont-box, probed once), lan = --lan-host (symbiont-box-lan, every other step), unlock = --unlock-host (symbiont-box-unlock)
--stage 1 or --stage 2 runs that stage's part of the list; the run folder is docs/runs/<UTC date of stage 1's first step>_T06a/ for both
placeholders: @T@, @C@, @S@, @B@, @COMMIT@, @UNITS@, @SOCKETS@, @PROXIES@, @BSOCKETS@, @BPROXIES@ as in T06; @W@ = @S@/t06a-serve (root 0700); @E@ = /srv/symbiont/t06a-engine
              (the engine's account's 0700: the measuring router's preset, the texts the perplexity tool reads, its base files, never fetched; A4); @CHAT@ = the chat role's sockets,
              proxies and the router on loopback and both bridges; @CHATSTART@ = the chat role's three sockets and the router; @PORTS@ = phase 08's two sockets;
              @SLOTSK@ = the most requests in flight at once of probe/journal-two (K); @SINCE@ = in stage 1 the box's clock on line 1 of Max's file
              of max/two-questions (his line of date -u, read just before he pressed Enter), in stage 2 the UTC time the last max step began;
              @STAGESTART@ = the UTC time of stage 1's first step; @RUNSTART@ = the UTC time run/all-s2 started; @TRIALSTART@ = the UTC time
              trial/body-vault started
long <step>: a step whose command is "@B@ measure <counts|small|bound|router|serve|depth|ppl|vm-convert|vm-chat|vm-attach> ..." runs on the box as
           sudo -n systemd-run --quiet --unit=symbiont-t06a-<slug>-<attempt> -p RemainAfterExit=yes -p IOAccounting=yes <box side> measure ... --run <slug>-<attempt>,
           its result in @W@/<slug>-<attempt>.json; the driver polls it every 15 s (POLL_S) with @B@ measure progress and fetches it with @B@ measure fetch;
           nothing of it is ended by the driver; it is unmeasured unless the step says otherwise: the driver follows the server's own progress
           lines (the projected end at each new line) and the work counters (CPU time, GPU engine time, bytes read of the step's units), and a step
           whose counters do not grow between two polls while it is unfinished hangs: the driver stops (exit 3) and reports; the step is left running
a measuring serve: a transient unit of the engine's account with the engine's sandbox (PrivateNetwork=yes), MemoryMax at MemAvailable of its start,
           MemorySwapMax=0, OOMScoreAdjust=1000; requests from inside its namespace (nsenter, as root), the key in a header only
start <p>: as in T06 (the unit symbiont-install-t06a-<slug>-<attempt>), its wait compared with the sum of its parts' measured durations (stage 2, R30 h);
           past it, a stop and a report naming the sum's parts, the unit left running, --resume re-attaches
a trial run: "@B@ measure trial <instance> --trial <kind> [--model <m>]" is a long step as above; its requests go through nginx and Open WebUI with the pair,
           the config's admin password read as root on the box; its result in @W@/trial-<run>-<attempt>.json
hows: router, lan, unlock (as in T03), local (dev qube), max (Max's block, exit 4, then --resume --max-file <file>), ask (exit 4)
marks: read-only; writing:upload (/opt/symbiont/tree only); writing:requests (requests through Open WebUI that write: Max's chats, a chat, an upload and its
       deletion, the trial's requests); writing:convert (one asynchronous conversion in a VM's Docling); writing:engine (systemctl stop and start of the
       chat role's units only); writing:serve (@W@, @E@ and the measuring serves' transient units); writing:install (stage 2); writing:reboot (stage 2);
       writing:repo (files in the clone)
the secrets: as in T06; every output after the upload comes through @B@; the probes print verdicts, counts and figures, never an address, a key or a token
"""

STEP_TABLE_T06A = """\

label                       mark             how     command
== stage 1, part 1: the starting state (read-only) ==
probe/connect               read-only        lan     true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id                    read-only        lan     id
    expect: uid=<n>(<login>) ... sudo among the groups; fills the login for redaction
probe/hostname              read-only        lan     hostname
    expect: one line; fills the host name for redaction; never written under the run folder
probe/router-side           read-only        router  true
    expect: exit 0 or 255; reported once
probe/stack                 read-only        lan     @B@ run -- sh -c "dpkg-query -W -f='\\${Package} \\${Version}\\n' systemd openssl nftables mesa-vulkan-drivers libvirt-daemon-system; uname -r"
    expect: as T06 left it (STATUS 1)
probe/df                    read-only        lan     df -B1 -T /
    expect: ext4, about 772472348672 available (row t06_disk)
probe/state                 read-only        lan     @B@ show state
    expect: 00 to 08 done, 09 not implemented
probe/units                 read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@; systemctl is-enabled @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@'
    expect: active and enabled fourteen times each; any other line stops (exit 3)
probe/engine-times-before   read-only        lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: the three units' timestamps
probe/status                read-only        lan     @B@ engine status
    expect: 8081, 8082, 8083: /health 200, /v1/models 401, 401, 200
probe/virsh-list            read-only        lan     @B@ run -- virsh --connect qemu:///system list
    expect: both domains running
probe/containers-vault      read-only        lan     @B@ stack containers vault
    expect: nginx, open-webui, docling running and healthy from their pins
probe/containers-studio     read-only        lan     @B@ stack containers studio
    expect: the five, the same verdicts
probe/memory-t06            read-only        lan     @B@ engine memory
    expect: T06's box side: MemAvailable, SwapFree, per engine process VmRSS, VmHWM, VmSwap, RssAnon, RssFile (beside T06's line 60 of measurements.txt)
probe/vm-memory-t06         read-only        lan     @B@ kvm memory
    expect: T05's box side: the QEMU processes' VmRSS and VmLck (beside row t05_vm_memory)
== stage 1, part 2: the tree, this task's box side, the texts ==
upload/tree-s1              writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py); no phase runs in this stage
probe/tree-s1               read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
probe/memory                read-only        lan     @B@ measure terms
    expect: in one probe: MemTotal, MemAvailable, SwapFree, Shmem; per engine process VmRSS, VmHWM, VmSwap, RssAnon, RssFile, RssShmem, drm keys; per QEMU process VmRSS, VmLck, start; libvirt's <memory>; H and Q per instance (D105)
probe/vm-shutdown           read-only        lan     @B@ measure vm-shutdown
    expect: from the boot before this one: libvirt-guests' lines and each domain's "shutting down" lines with their times; per domain the seconds, or "no such line" (4.7, step 2)
probe/help                  read-only        lan     @B@ measure help
    expect: the help's lines of the named options verbatim; each of 4.1's quotes contained in its option's text with its lines joined by single spaces (R8, R14; else exit 3)
probe/headers               read-only        lan     @B@ measure headers
    expect: per entry on the box, by gguf.py: architecture, context length, layers, KV heads, key and value lengths, sliding window, vocabulary; cache bytes per token at 16 and 8 bits; the windows of row model_own_context (else exit 3)
probe/settings-pins         read-only        lan     @B@ measure settings vault
    expect: file:line of every name of 4.9 in the pinned images' files, read in the Vault's running Open WebUI and Docling containers
serve/dir                   writing:serve    lan     @B@ measure dirs
    expect: A4 (D73): @W@ root 0700; @E@ the engine's account's 0700; as the account (runuser, no shell) @E@ writable and @W@ not reachable (any other verdict: exit 3)
serve/texts                 writing:serve    lan     @B@ measure put-texts
    expect: stdin: a tar of the texts of 4.8 at @BASE@ (CLAUDE.md, README.md, docs/**/*.md but the expectations files, PR #18's diff with and without its run folder); their count
measure/counts              read-only        lan     @B@ measure counts
    expect: long: every text in each chat model's own tokens by llama-tokenize of the pinned archive (stdin, the engine's account); characters and tokens per text and model
== stage 1, part 3: Max (item 2) ==
max/two-questions           read-only        max     block S1, run by Max in the dev qube's browser
    expect: exit 4; he writes into a file the UTC time he pressed Enter, whether both answered and what the page showed; then --resume --max-file <file>
local/max-report-1          writing:repo     local   max-report-t06a
    expect: max-step-1.txt with its sha256 in the record
probe/journal-two           read-only        lan     @B@ stack look-journal --since '@SINCE@'
    expect: per task its slot, its start and its release; the most tasks busy at once (K); every task that waited for a slot (R2)
== stage 1, part 4: what a VM uses (item 9; the installed engine) ==
measure/vm-idle             read-only        lan     @B@ stack memory
    expect: per VM MemTotal, MemAvailable, each container's memory, the stacks idle
convert/start-vault         writing:convert  lan     @B@ stack convert-start vault
    expect: the 40-page test document sent to the Vault's Docling asynchronously; its task accepted
measure/vm-convert-vault    read-only        lan     @B@ measure vm-convert vault
    expect: long, compared with T06's 189.9 s (row t06_convert): the samples back to back until the conversion ends; Docling's log lines; the lowest MemAvailable, SwapTotal, SwapFree, the largest Q
convert/start-studio        writing:convert  lan     @B@ stack convert-start studio
    expect: the same in the Studio
measure/vm-convert-studio   read-only        lan     @B@ measure vm-convert studio
    expect: the same in the Studio
measure/vm-chat-vault       writing:requests lan     @B@ measure vm-chat vault
    expect: long: a chat whose prompt is the decision log at @BASE@ through nginx and Open WebUI with the pair; the installed router (8192) refuses it; the samples while Open WebUI holds and forwards it
measure/vm-attach-vault     writing:requests lan     @B@ measure vm-attach vault
    expect: long: the decision log uploaded as a file, the samples until Open WebUI reports it processed; one retrieval query; the file deleted; the small servers' tasks as a reading of what was sent (R2)
measure/vm-chat-studio      writing:requests lan     @B@ measure vm-chat studio
    expect: the same in the Studio
measure/vm-attach-studio    writing:requests lan     @B@ measure vm-attach studio
    expect: the same in the Studio
== stage 1, part 5: the measuring serves (items 6, 5, 3, 4, 8, 7) ==
engine/stop-chat            writing:engine   lan     sudo -n systemctl stop @CHAT@
    expect: exit 0; the embedding and reranker servers keep running
probe/stopped               read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@; grep -E "^(MemAvailable|SwapFree):" /proc/meminfo'
    expect: the router inactive, the two servers active
serve/embed                 writing:serve    lan     @B@ measure small embed
    expect: long: item 6 and R2: the 8-bit cache at 1, 2 and 4 slots and the 16-bit cache at 1: memory, the time for the decision log in pieces of 4000 characters at once, T06's chunk, the vector against the installed server and the 16-bit serve
serve/rerank                writing:serve    lan     @B@ measure small rerank
    expect: long: the same for the reranker, one query against 20 pieces; the scores against the installed server and the 16-bit serve
serve/bound                 writing:serve    lan     @B@ measure bound embed
    expect: long: item 5: two slots under a MemoryMax of serve/embed's 1-slot peak: what the server prints, how the unit ends, the group's lines; the QEMU processes and the installed servers unchanged (else exit 3)
serve/router-fast           writing:serve    lan     @B@ measure router fast
    expect: long: a measuring router with the build's preset for fast alone: the instance's arguments (parallel, kv-unified-per-slot, the cache, flash attention, fit off), its load line, the known answer
serve/fast-q8-1             writing:serve    lan     @B@ measure serve fast --slots 1 --cache q8_0
    expect: long: items 3: started or "not started: needs N, available M" (exit 3 for one slot); the load line; the load's seconds; MemAvailable, SwapFree, Shmem before and with it; the instance's fields and drm keys; the device line; the known answer with its rates; the group's counters
serve/fast-q8-2             writing:serve    lan     @B@ measure serve fast --slots 2 --cache q8_0
    expect: long: the same with two slots
serve/fast-q8-k             writing:serve    lan     @B@ measure serve fast --slots @SLOTSK@ --cache q8_0
    expect: long: the same with K slots, or not started
serve/fast-f16-1            writing:serve    lan     @B@ measure serve fast --slots 1 --cache f16
    expect: long: item 4: the 16-bit cache, one slot
depth/fast-f16              writing:serve    lan     @B@ measure depth fast --cache f16
    expect: long: item 8: one slot at the own window; the decision log and the trial's question; the rates per stretch from the progress lines; the answer and its verdict; the top token per position
depth/fast-q8               writing:serve    lan     @B@ measure depth fast --cache q8_0
    expect: long: the same with the 8-bit cache
depth/fast-f16-wd0          writing:kernel   lan     @B@ measure depth fast --cache f16 --gpu-limit-off
    expect: long: A9, point 3: depth/fast-f16 as it ran with the kernel's request timeout off for the run: the device's value read (20000, else nothing written, exit 3), 0 written and read back, only then the serve, the request, the kernel's lines for the serve's pid since the step's start, the serve stopped, 20000 written back and read back; the driver writes 20000 back and reads it back whenever the step ends, a stop included, and stops first where it does not read 20000
depth/fast-f16-ub128        writing:serve    lan     @B@ measure depth fast --cache f16 --ubatch 128
    expect: long: A9, point 4, only where point 3 cannot run or showed a fence line, a hang or a reset for the serve's pid: depth/fast-f16 with --ubatch-size 128 on the serve's command line, the kernel untouched; the kernel's lines for the serve's pid; a kernel line for the pid is reported at the next poll and the run goes on
depth/fast-q8-wd0           writing:kernel   lan     @B@ measure depth fast --cache q8_0 --gpu-limit-off
    expect: long: A11: depth/fast-q8 as it ran (q8_0 for both caches, no --ubatch-size, the same request) in the form of depth/fast-f16-wd0: 20000 read, 0 written and read back before the serve, the kernel's lines for the serve's pid in the run's own window, the serve stopped, 20000 written back and read back at every ending, a stop included
ask/projection            read-only        ask     the session tells Max the measured rates and the projected durations (R10: Max's look as the page sends it), then --resume with his word
    expect: exit 4 (item 10)
serve/deep-q8-1             writing:serve    lan     @B@ measure serve deep --slots 1 --cache q8_0
    expect: long: as for fast; R23: the kernel's fence lines of the serve's pid in its window read at its end, a line marks the result as cut and stops (exit 3)
serve/deep-q8-2             writing:serve    lan     @B@ measure serve deep --slots 2 --cache q8_0
    expect: long: as for fast; R23: the kernel's fence lines of the serve's pid in its window read at its end, a line marks the result as cut and stops (exit 3)
serve/deep-q8-k             writing:serve    lan     @B@ measure serve deep --slots @SLOTSK@ --cache q8_0
    expect: long: as for fast; R23: the kernel's fence lines of the serve's pid in its window read at its end, a line marks the result as cut and stops (exit 3)
serve/deep-f16-1            writing:serve    lan     @B@ measure serve deep --slots 1 --cache f16
    expect: long: as for fast; R23: the kernel's fence lines of the serve's pid in its window read at its end, a line marks the result as cut and stops (exit 3)
depth/deep-f16              writing:kernel   lan     @B@ measure depth deep --cache f16 --gpu-limit-off
    expect: long: as for fast; A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; held until Max has depth-probe/deep's figures (A12 part II, point 3)
depth/deep-q8               writing:kernel   lan     @B@ measure depth deep --cache q8_0 --gpu-limit-off
    expect: long: as for fast; A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; held as depth/deep-f16
serve/fast-vision-q8-1      writing:serve    lan     @B@ measure serve fast-vision --slots 1 --cache q8_0
    expect: long: as for fast, on the CPU
serve/fast-vision-q8-2      writing:serve    lan     @B@ measure serve fast-vision --slots 2 --cache q8_0
    expect: long: as for fast, on the CPU
serve/fast-vision-q8-k      writing:serve    lan     @B@ measure serve fast-vision --slots @SLOTSK@ --cache q8_0
    expect: long: as for fast, on the CPU; R9 (a): inside the bound where its anonymous memory fits and its file's pages do not
serve/fast-vision-f16-1     writing:serve    lan     @B@ measure serve fast-vision --slots 1 --cache f16
    expect: long: as for fast, on the CPU
depth/fast-vision-f16       writing:serve    lan     @B@ measure depth fast-vision --cache f16
    expect: long: as for fast
depth/fast-vision-q8        writing:serve    lan     @B@ measure depth fast-vision --cache q8_0
    expect: long: as for fast
serve/deep-moe-q8-1         writing:serve    lan     @B@ measure serve deep-moe --slots 1 --cache q8_0
    expect: long: as for fast, on the CPU
serve/deep-moe-q8-2         writing:serve    lan     @B@ measure serve deep-moe --slots 2 --cache q8_0
    expect: long: as for fast, on the CPU
serve/deep-moe-q8-k         writing:serve    lan     @B@ measure serve deep-moe --slots @SLOTSK@ --cache q8_0
    expect: long: as for fast, on the CPU; R9 (a) as for fast-vision
serve/deep-moe-f16-1        writing:serve    lan     @B@ measure serve deep-moe --slots 1 --cache f16
    expect: long: as for fast, on the CPU
depth/deep-moe-f16          writing:serve    lan     @B@ measure depth deep-moe --cache f16
    expect: long: as for fast
depth/deep-moe-q8           writing:serve    lan     @B@ measure depth deep-moe --cache q8_0
    expect: long: as for fast
ppl/fast-512-base           writing:serve    lan     @B@ measure ppl fast --ctx 512 --chunks 16 --cache f16
    expect: long: item 7: llama-perplexity on the decision log at @BASE@, flash attention on, the base with the 16-bit cache; R23: the kernel's fence lines of the tool in its window read at its end, a line marks the result as cut and stops (exit 3); A13 point 3: the result decides (a base run: its final estimate and a base file larger than its 12-byte header; a comparing run: its Mean KLD line), else exit 3 with the tool's own error lines; the base stays until serve/clean; the group's four counters listed as absent with their cause (A14 point 2)
ppl/fast-512-q8             writing:serve    lan     @B@ measure ppl fast --ctx 512 --chunks 16 --cache q8_0 --compare
    expect: long: the 8-bit cache against the base: Mean KLD with its error, Same top p, Median, Maximum; R23 as ppl/fast-512-base
ppl/fast-max-base           writing:kernel   lan     @B@ measure ppl fast --ctx max --cache f16 --gpu-limit-off
    expect: long: the largest chunk (6.1 as A13 point 3 d and e have it): C a multiple of 512, at most half the text's tokens as the tool counts them, and 4 C V + 4 B V + need(C) at most MemAvailable read just before (need(C): the measured 1-slot f16 load with its cache scaled to C by the header); both bounds, which binds, the arithmetic, the group's counters listed as absent (A14 point 2); A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; the kernel's lines of the tool in its window
ppl/fast-max-q8             writing:kernel   lan     @B@ measure ppl fast --ctx max --cache q8_0 --compare --gpu-limit-off
    expect: long: the 8-bit cache against it, at the chunk the base file names in its header (A13 point 3 e: the base run decides); A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending
ppl/deep-512-base           writing:serve    lan     @B@ measure ppl deep --ctx 512 --chunks 16 --cache f16
    expect: long: as for fast; R23 as ppl/fast-512-base
ppl/deep-512-q8             writing:serve    lan     @B@ measure ppl deep --ctx 512 --chunks 16 --cache q8_0 --compare
    expect: long: as for fast; R23 as ppl/fast-512-base
ppl/deep-max-base           writing:kernel   lan     @B@ measure ppl deep --ctx max --cache f16 --gpu-limit-off
    expect: long: as for fast; A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; held until Max has depth-probe/deep's figures (A12 part II, point 3)
ppl/deep-max-q8             writing:kernel   lan     @B@ measure ppl deep --ctx max --cache q8_0 --compare --gpu-limit-off
    expect: long: as for fast; A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; held as ppl/deep-max-base
ppl/fast-vision-512-base    writing:serve    lan     @B@ measure ppl fast-vision --ctx 512 --chunks 16 --cache f16
    expect: long: as for fast
ppl/fast-vision-512-q8      writing:serve    lan     @B@ measure ppl fast-vision --ctx 512 --chunks 16 --cache q8_0 --compare
    expect: long: as for fast
ppl/fast-vision-512-fa-off  writing:serve    lan     @B@ measure ppl fast-vision --ctx 512 --chunks 16 --cache f16 --fa off --compare
    expect: long: flash attention off at 16 bits against the base (a CPU entry); A13 point 3 c: after ppl/<m>-512-base wrote the base again, which stays until serve/clean
ppl/fast-vision-max-base    writing:serve    lan     @B@ measure ppl fast-vision --ctx max --cache f16
    expect: long: as for fast
ppl/fast-vision-max-q8      writing:serve    lan     @B@ measure ppl fast-vision --ctx max --cache q8_0 --compare
    expect: long: as for fast
ppl/deep-moe-512-base       writing:serve    lan     @B@ measure ppl deep-moe --ctx 512 --chunks 16 --cache f16
    expect: long: as for fast
ppl/deep-moe-512-q8         writing:serve    lan     @B@ measure ppl deep-moe --ctx 512 --chunks 16 --cache q8_0 --compare
    expect: long: as for fast
ppl/deep-moe-512-fa-off     writing:serve    lan     @B@ measure ppl deep-moe --ctx 512 --chunks 16 --cache f16 --fa off --compare
    expect: long: flash attention off at 16 bits against the base (a CPU entry); A13 point 3 c: after ppl/<m>-512-base wrote the base again, which stays until serve/clean
ppl/deep-moe-max-base       writing:serve    lan     @B@ measure ppl deep-moe --ctx max --cache f16
    expect: long: as for fast
ppl/deep-moe-max-q8         writing:serve    lan     @B@ measure ppl deep-moe --ctx max --cache q8_0 --compare
    expect: long: as for fast
depth-probe/deep            writing:kernel   lan     @B@ measure depth deep --cache q8_0 --gpu-limit-off --first-tokens 16384
    expect: long: A12 part II, point 2 (D73): one slot at the own window with q8_0; the first 16384 tokens of the decision log at @BASE@ by the model's own tokenizer (the serve's /tokenize and /detokenize), then the question on D2's date; thinking off, temperature 0, seed 42; the answer and its verdict (2026-01-28), every progress line, the fit of the stretch times against depth with its misfit; unmeasured, followed as 6.2; A12 (D108, addendum h): with the kernel's request timeout off as depth/fast-f16-wd0 ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending
depth-probe/fast-vision     writing:serve    lan     @B@ measure depth fast-vision --cache q8_0 --first-tokens 16384
    expect: long: A12 part II, point 2 (D73): one slot at the own window with q8_0; the first 16384 tokens of the decision log at @BASE@ by the model's own tokenizer (the serve's /tokenize and /detokenize), then the question on D2's date; thinking off, temperature 0, seed 42; the answer and its verdict (2026-01-28), every progress line, the fit of the stretch times against depth with its misfit; unmeasured, followed as 6.2; on the CPU, the kernel untouched
depth-probe/deep-moe        writing:serve    lan     @B@ measure depth deep-moe --cache q8_0 --first-tokens 16384
    expect: long: A12 part II, point 2 (D73): one slot at the own window with q8_0; the first 16384 tokens of the decision log at @BASE@ by the model's own tokenizer (the serve's /tokenize and /detokenize), then the question on D2's date; thinking off, temperature 0, seed 42; the answer and its verdict (2026-01-28), every progress line, the fit of the stretch times against depth with its misfit; unmeasured, followed as 6.2; on the CPU, the kernel untouched
depth-probe/deep-f16        writing:kernel   lan     @B@ measure depth deep --cache f16 --gpu-limit-off --first-tokens 16384
    expect: long: A13 point 4 (D73): the request of depth-probe/deep with the 16-bit cache, one slot at the own window, everything else the same, for the third figure of D95 at depth; started by section 5's rule against the box's figures of serve/deep-f16-1; the record as the q8 probes' (every progress line, the fit with its misfit, the answer, the verdict by A13 point 2, the writing rate, the group's counters); unmeasured, followed as 6.2; the kernel's request timeout off as depth-probe/deep: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending
depth-probe/fast-vision-f16 writing:serve    lan     @B@ measure depth fast-vision --cache f16 --first-tokens 16384
    expect: long: A13 point 4 (D73): as depth-probe/deep-f16 for fast-vision, against serve/fast-vision-f16-1; on the CPU, the kernel untouched
depth-probe/deep-moe-f16    writing:serve    lan     @B@ measure depth deep-moe --cache f16 --first-tokens 16384
    expect: long: A13 point 4 (D73): as depth-probe/deep-f16 for deep-moe, against serve/deep-moe-f16-1; on the CPU, the kernel untouched
engine/start-chat           writing:engine   lan     sudo -n systemctl start @CHATSTART@
    expect: exit 0 (the proxies start with the first connection)
probe/status-after          read-only        lan     @B@ engine status
    expect: as probe/status
probe/engine-times-after    read-only        lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: the embedding's and the reranker's timestamps equal to probe/engine-times-before's
probe/terms-end             read-only        lan     @B@ measure terms
    expect: as probe/memory, the engine as installed again; the QEMU processes' start times equal to probe/memory's
probe/oom                   read-only        lan     @B@ run -- journalctl -k --since '@STAGESTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: at most the group's lines of serve/bound's unit (exit 0 or 1); any other line is reported to Max
serve/clean                 writing:serve    lan     @B@ measure clean
    expect: A4, point 6: @W@ and @E@ removed and both shown gone (every file fetched before; the base files are never fetched)
local/measurements-s1       writing:repo     local   measurements-t06a
    expect: measurements.txt: one table per item with its file and line, beside T04's to T06's values
local/record-s1             writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
== stage 2, part 0: the size of one checkpoint (R29, D111), before the build; stage 1's box side and rules ==
upload/tree-p0              writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with bootstrap.sh, installer, scripts/dev_install.py: the box side of the ckpt steps); no phase runs
probe/tree-p0               read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
engine/stop-chat-p0         writing:engine   lan     sudo -n systemctl stop @CHAT@
    expect: exit 0; the embedding and reranker servers keep running
probe/stopped-p0            read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@; grep -E "^(MemAvailable|SwapFree):" /proc/meminfo'
    expect: the router inactive, the two servers active
serve/dir-p0                writing:serve    lan     @B@ measure dirs
    expect: as serve/dir: @W@ root 0700; @E@ the engine's account's 0700 (any other verdict: exit 3)
serve/texts-p0              writing:serve    lan     @B@ measure put-texts
    expect: as serve/texts: the texts of 4.8 at @BASE@ by stdin; their count
ckpt/fast                   writing:serve    lan     @B@ measure depth fast --cache q8_0 --first-tokens 16384 --checkpoints
    expect: long: R29: depth-probe/<m>'s request on fast (the first 16384 tokens of the decision log by its own tokenizer, the D2 question), one slot at its own window, q8_0, flash attention on, the server at verbosity 4 (-lv 4: its checkpoint line is at trace level, tools/server/server-context.cpp lines 2791 to 2794 at b12359); every line "created context checkpoint k of N (... size = X MiB)" with its count, the largest X, its bytes and N times it; the instance's growth over the request; R23: the kernel's fence lines of the serve's pid in its window read at its end, a line marks the result as cut and stops (exit 3)
ckpt/deep                   writing:kernel   lan     @B@ measure depth deep --cache q8_0 --first-tokens 16384 --checkpoints --gpu-limit-off
    expect: long: as ckpt/fast; with the kernel's request timeout off as depth-probe/deep ran: 20000 read, 0 written and read back before the run, 20000 written back and read back at every ending; the kernel's lines of the serve in its window
ckpt/fast-vision            writing:serve    lan     @B@ measure depth fast-vision --cache q8_0 --first-tokens 16384 --checkpoints
    expect: long: as ckpt/fast, on the CPU
ckpt/deep-moe               writing:serve    lan     @B@ measure depth deep-moe --cache q8_0 --first-tokens 16384 --checkpoints
    expect: long: as ckpt/fast, on the CPU
engine/start-chat-p0        writing:engine   lan     sudo -n systemctl start @CHATSTART@
    expect: exit 0 (the proxies start with the first connection)
probe/status-p0             read-only        lan     @B@ engine status
    expect: as probe/status
serve/clean-p0              writing:serve    lan     @B@ measure clean
    expect: as serve/clean: @W@ and @E@ removed and both shown gone (every file fetched before)
local/record-p0             writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
== stage 2, part 1: the starting state (read-only; R30, the plan's 7) ==
probe/connect-s2            read-only        lan     true
    expect: exit 0; 255 = the box does not answer (exit 1)
probe/id-s2                 read-only        lan     id
    expect: fills the login for redaction
probe/hostname-s2           read-only        lan     hostname
    expect: fills the host name for redaction; never written under the run folder
probe/state-s2              read-only        lan     @B@ show state
    expect: 00 to 08 done, 09 not implemented
probe/units-s2              read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@; systemctl is-enabled @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@'
    expect: active and enabled fourteen times each; any other line stops (exit 3)
probe/status-s2             read-only        lan     @B@ engine status
    expect: 8081, 8082, 8083: /health 200, /v1/models 401, 401, 200
probe/virsh-list-s2         read-only        lan     @B@ run -- virsh --connect qemu:///system list
    expect: both domains running
probe/memory-s2             read-only        lan     @B@ measure terms
    expect: as probe/memory: H and Q per instance before the build; the small servers' VmSwap (R31's note)
probe/vm-memory-s2          read-only        lan     @B@ kvm memory
    expect: the QEMU processes' VmRSS and VmLck at 12 GiB
probe/marks-before-s2       read-only        lan     @B@ stack marks
    expect: per VM the containers' creation times and image ids; the secret files' stat lines; phase 08's units' digests; T05's kvm marks; the domains' inactive definitions' sha256; the engine units' start times
probe/engine-times-before-s2 read-only        lan     @B@ run -- systemctl show -p Id -p ActiveEnterTimestamp @UNITS@
    expect: the three units' timestamps
== stage 2, part 2: the tree and the runs (R30 a, b; A2, D106) ==
upload/tree-s2              writing:upload   lan     sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'
    expect: exit 0 (stdin: git archive of @COMMIT@ with commit 6: the values of D112, R27's code, addendum 1's code)
probe/tree-s2               read-only        lan     @B@ tree-digest
    expect: the digest the driver computes from the same archive
dry/all-s2                  read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase all --dry-run
    expect: 04 and 05 not in place (units, preset, the domains' memory reported by 05), 06 not in place (VM_RAM_GB 12 to 4), 07 a dry run; 01 as A16 point 1 has it; any other phase not in place stops for the thread (exit 3)
run/06-s2                   writing:install  lan     start 06_kvm
    expect: 06 done with both domains resized from 12 to 4 GiB (4.7), its two events of step 1 in the progress; R30 h's sum 53.2 s (A15 point 3) printed beside its elapsed time
probe/front-doors-s2        read-only        lan     @B@ stack front-doors
    expect: per instance through nginx on the VM's address: GET / without credentials 401, with a wrong pair 401, with the pair 200; every container's state; the stacks after the resize alone, before phase 07 made any container anew (acceptance 10; C13); a front door that does not answer is reported with its container's exit code and error kind (exit 3)
run/all-s2                  writing:install  lan     start all
    expect: 00 done; 01 in place or changed by its upgrade step alone (A16 point 1: the packages of its own simulation reported; a removal, a package of probe/stack, a kernel or mesa package, or a reboot pending stops for the thread); 02 and 03 in place; 04 done (units changed; i915-timeout writes its file and reports reboot_due); 05 done (2 slots for every chat entry, 1 for each small server, every window and slot count read back); 06 in place; 07 done (the containers whose environment changed made anew); 08 in place; 09 not implemented yet (exit 1, so no summary line); R30 h's sum 208.8 s printed beside its elapsed time
== stage 2, part 3: probes as built (read-only unless marked; R30 c) ==
probe/load-lines-s2         read-only        lan     @B@ engine load-lines
    expect: per selected model its last load line since the router's start beside what phase 05 named: n_slots, n_ctx_slot, kv_unified false; another value stops (exit 3, the row's stop)
probe/argv-s2               read-only        lan     @B@ engine argv
    expect: the preset, the router, its child and the small servers as verdicts: the window named, the slots, q8_0 for both, flash attention on, fit off, cache-ram 0, models-max 1, no excluded option (exit 3 on any false)
probe/status-built-s2       read-only        lan     @B@ engine status
    expect: as probe/status
probe/terms-s2              read-only        lan     @B@ measure terms --against-set
    expect: H and Q_k as built beside HOST_RAM_BYTES and VM_QEMU_RAM_BYTES; per selected chat entry its need after its known answer (anonymous, shared and device memory) beside min_ram less its file part plus n times window_ram; the slot counts recomputed with the readings; a reading that changes a slot count or the fit of one window stops (exit 3; A1, condition 5); libvirt's memory 4 GiB per domain; the small servers' VmSwap (R31's note: reported before the trial)
probe/help-s2               read-only        lan     @B@ measure help
    expect: as probe/help, with R30 c's quote of -ctxcp: max number of context checkpoints to create per slot (default: 32), contained in its text with the lines joined (exit 3 if not)
probe/login-vault-s2        writing:requests lan     @B@ stack login vault
    expect: 401, 401, 200 as in T06
probe/login-studio-s2       writing:requests lan     @B@ stack login studio
    expect: 401, 401, 200 as in T06
probe/settings-vault-s2     read-only        lan     @B@ stack settings vault
    expect: every setting true; JWT_EXPIRES_IN 24h read back; RAG_FULL_TEXT_CHAR_THRESHOLD 322579
probe/settings-studio-s2    read-only        lan     @B@ stack settings studio
    expect: the same
probe/containers-vault-s2   read-only        lan     @B@ stack containers vault
    expect: nginx, open-webui, docling running and healthy from their pins
probe/containers-studio-s2  read-only        lan     @B@ stack containers studio
    expect: the five, the same verdicts
probe/vm-vault-s2           read-only        lan     @B@ kvm probe vault
    expect: no default route, no resolution, nothing beyond its bridge (exit 3 on any reach)
probe/oom-s2                read-only        lan     @B@ run -- journalctl -k --since '@RUNSTART@' --grep 'Out of memory|oom-kill|Killed process' --no-pager
    expect: none since run/all-s2 (exit 1, "-- No entries --"); a line is reported to Max
== stage 2, part 3a: the further invocation before the reboot (acceptance 12; A16 point 3) ==
probe/marks-before2         read-only        lan     @B@ stack marks
    expect: as probe/marks-before-s2
run/all-again-s2            writing:install  lan     start all
    expect: 01 to 08 in place (01 may upgrade by A16 point 1, reported for the thread's reading of acceptance 12); 04 in place and still reporting reboot_due, writing nothing (addendum 1 d); 09 not implemented; R30 h's sum 20.9 s printed beside its elapsed time
probe/marks-after2          read-only        lan     @B@ stack marks
    expect: equal to probe/marks-before2's: no unit restarted (the engine's start times), no domain defined anew (the definitions' sha256), no container made anew (creation times)
== stage 2, part 3b: the one reboot (R24, D108; addendum 1, R25; A18: the box starts the kernel phase 01 installed, 7.0.0-44) ==
box/reboot-s2               writing:reboot   lan     sudo -n systemctl reboot
    expect: the connection drops (exit 255 accepted); GRUB untouched, nothing removed (A18); D108's value takes effect at this boot; acceptance 13 is read at it
wait/unlock-s2              read-only        unlock  true
    expect: the initramfs's host key equal to phase 03's; exit 4: Max unlocks (block U) and resumes once both stacks are up, as in T06; no prompt: a stop and a report of what it saw (A18 point 5), nothing tried again
wait/lan-s2                 read-only        lan     uname -r
    expect: exit 0 and 7.0.0-44-generic, compared with T06's wait/lan (0.4 s, docs/runs/2026-11-22_T06/commands.jsonl); another kernel or past the wait: a stop and a report (A18 point 4 a, D96)
wait/stacks-s2              read-only        lan     @B@ stack wait-ready --measured 1.7
    expect: both stacks ready, compared with T06's 1.7 s (docs/runs/2026-11-22_T06/wait-stacks.txt); the running kernel named; past it, a stop and a report (exit 3)
probe/i915-limit            read-only        lan     @B@ measure i915-limit
    expect: on 7.0.0-44 (A18 point 4 b): /sys/module/i915/parameters/request_timeout_ms reads 0, else exit 3 and no run of the trial starts on the GPU; the boot's notice "Setting dangerous option request_timeout_ms - tainting kernel" counted; /proc/sys/kernel/tainted printed (64 among its bits); where debugfs reads, the device's copy beside it; the option file's sha256
probe/after-boot-units      read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@; systemctl is-enabled @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@; uname -r'
    expect: active and enabled fourteen times each, then the running kernel (acceptance 13)
probe/after-boot-load-lines read-only        lan     @B@ engine load-lines
    expect: fast loaded at its window and slots since the boot; the small servers as named; the running kernel (acceptance 13)
probe/after-boot-terms      read-only        lan     @B@ measure terms --against-set
    expect: A18 point 4 c: H, Q and each loaded instance's need read now, beside probe/terms-s2's reading from before the reboot; A1's condition 5 (exit 3)
serve/dir-s2                writing:serve    lan     @B@ measure dirs
    expect: as serve/dir: @W@ root 0700 for the trial's results; @E@ the engine's account's 0700 (any other verdict: exit 3)
serve/texts-s2              writing:serve    lan     @B@ measure put-texts
    expect: the texts of 4.8 at @BASE@ by stdin into @W@/texts; their count
measure/known-answers-s2    writing:requests lan     @B@ measure known-answers
    expect: long: A18 point 4 d (D73, named by the thread), C10's check on 7.0.0-44 before the trial: each chat entry's known answer through the product's router with the key, ending with fast, each with its load line and its instance's own reading (2 slots, its own window) and q8_0 on its command line; a wrong or empty answer, a load line other than named or a fence line of the engine stops (exit 3); each answer's seconds beside KNOWN_ANSWER_MEASURED_S, a report
probe/after-boot-login-vault writing:requests lan     @B@ stack login vault
    expect: 401, 401, 200
probe/after-boot-login-studio writing:requests lan     @B@ stack login studio
    expect: 401, 401, 200
probe/after-boot-chat-vault writing:requests lan     @B@ stack chat vault
    expect: a chat through nginx and Open WebUI with the pair answers (acceptance 13)
probe/after-boot-chat-studio writing:requests lan     @B@ stack chat studio
    expect: the same
== stage 2, part 4: the trial (R30 e, R31, R34; addendum 1 f; D113) ==
trial/body-vault            writing:requests lan     @B@ measure trial vault --trial body
    expect: long: a file of 60 MiB uploaded to /api/v1/files/?process=false: not 413; the file deleted after; through nginx and Open WebUI with the pair; both VMs sampled back to back and the host read throughout (R12 b, R31); at every poll the kernel's fence lines since the run's start, a line naming an engine process stops (addendum 1 f), the host's MemAvailable under the entry's file part plus the box's swap in use (A19 point 2) or a VM above the need 3709300736 that set VM_RAM_GB stops (exit 3, the request left running); swap of an engine process alone stops nothing and is reported at the run's start, extreme and end (A19 point 3); unmeasured, followed as 6.2 by the router's own lines
probe/swap-s2               read-only        lan     @B@ measure swap
    expect: A19 point 7 (D73, named by the thread), once before the trial goes on: /proc/swaps and what each swap lies on down to the disk; inside the encrypted volume, else exit 3: a stop, and the trial does not go on (the engine's memory holds the Vault's text); the running kernel named
trial/body-studio           writing:requests lan     @B@ measure trial studio --trial body
    expect: long: the same in the Studio
trial/silence-vault         writing:requests lan     @B@ measure trial vault --trial silence --model fast
    expect: long: R1, acceptance 7: docs/reference.md at @BASE@ with its question of section 8 on fast, stream false: the seconds to the first byte (above 600), the status, the answer's verdict (usb id, tag); silent on both nginx servers of its way
== stage 2, part 4a: after trial/silence-vault (A20 part II, D73, named by the thread); the trial stays stopped ==
probe/slots-fast            read-only        lan     @B@ measure slots fast
    expect: A20 II.1: the router's status of fast and, where it is loaded, its slots through /slots?model=fast&autoload=false (nothing loads): per slot its id, whether it is processing, its window; a busy slot stops (exit 3) and nothing is ended
probe/silence-journal       read-only        lan     @B@ measure engine-journal --since '2026-11-25 03:01:07 UTC' --until '2026-11-25 04:02:00 UTC'
    expect: A20 II.2: the router's journal in trial/silence-vault's window: every batch line with its time, the client error line, every cancel line with its time, every task of an instance with its slot and its first and last line, and whether two were in flight at once; every other line counted by its form; no key line
probe/fast-loads            read-only        lan     @B@ measure fast-loads fast --since '2026-11-25 02:18:43 UTC' --until '2026-11-25 02:23:38 UTC'
    expect: A20 II.3: fast's instance at its load in run/all-s2's window (the boot before, 7.0.0-43) and at its last load of this boot (7.0.0-44), from the router's journal: the lines that name the device, the offloaded layers, the window, the slots, kv_unified, the cache types and flash attention, and every line with "enabled", "not supported" or "is assigned to device" (src/llama-context.cpp lines 659 to 716 at b12359), each with its time; no key line; depth/fast-q8's serve of stage 1 beside them from the run folder
probe/box-state             read-only        lan     @B@ measure box-state
    expect: A20 II.5: the i915 card's frequency files (each file named), every CPU's governor and the frequency driver's state, the thermal zones and cooling devices, the CPUs' throttle counts, and the kernel's lines since the boot that name i915, drm, thermal or throttling
== stage 2, part 4b: the rate of fast (A20 part III, D73, named by the thread); no wait is set ==
probe/rate-product          writing:requests lan     @B@ measure rate fast --via product
    expect: long: A20 III a: depth-probe/<m>'s request on fast (the first 16384 tokens of the decision log by fast's own tokenizer through the router, the D2 question; thinking off, temperature 0, seed 42) to the product's instance through the router with the key, as the known answers go, fast as the product loaded it: every batch line with its journal time, the seconds per batch beside 7.2311 + 0.001832799 D (ckpt/fast's line, D the batch's middle depth), a line fitted to them; sampled every 15 s (POLL_S) while it is read: the card's gt_cur_freq_mhz and gt_act_freq_mhz, each GT's rps_cur_freq_mhz, rps_act_freq_mhz and throttle_reason_status (the card's own files are no one GT's, probe/box-state), and the CPU time of each thread of the instance; the answer and its verdict (2026-01-28); the router's tasks in its window; the kernel's fence lines of the engine in its window (a line cuts the result, exit 3); unmeasured, followed as 6.2; 193 s by the line and 817 s by the trial's readings printed as reports
engine/stop-chat-rate       writing:engine   lan     sudo -n systemctl stop @CHAT@
    expect: A20 III b: the chat role stopped as stage 1 stopped it; exit 0; the embedding and reranker servers keep running
probe/stopped-rate          read-only        lan     @B@ run -- sh -c 'systemctl is-active @UNITS@; grep -E "^(MemAvailable|SwapFree):" /proc/meminfo'
    expect: as probe/stopped: the router inactive, the two servers active
probe/rate-serve-1          writing:serve    lan     @B@ measure rate fast --via serve --slots 1
    expect: long: A20 III b: the same request to the measuring serve as ckpt/fast ran (1 slot at the own window, q8_0, flash attention on, fit off, verbosity 4, the tokens by the serve's own /tokenize), the same record, its load lines as II.3 names them (no key line); the fence lines of the serve's pid in its window (a line cuts the result, exit 3); unmeasured, followed as 6.2
probe/rate-serve-2          writing:serve    lan     @B@ measure rate fast --via serve --slots 2
    expect: long: A20 III c: the same at 2 slots (serve/fast-q8-2's settings)
engine/start-chat-rate      writing:engine   lan     sudo -n systemctl start @CHATSTART@
    expect: A20 III, after c: exit 0 (the proxies start with the first connection); fast loads at the router's start (load-on-startup)
probe/rate-load-line        read-only        lan     @B@ measure load-line fast
    expect: long: A20 III, after c: fast's load line since the router's start, read every 0.5 s (the start helper's interval) until it stands, beside phase 05's 2 slots and 262144, kv_unified false (another value: exit 3), with its load block as II.3 names it; followed as 6.2
== stage 2, part 4b, A21 part I: the router's unit and the render node (D73, named by the thread); read-only ==
probe/boot-order            read-only        lan     @B@ run -- sh -c 'journalctl --list-boots --no-pager | awk "{\\$2=\\"\\"; print}"; for b in $(journalctl --list-boots --no-pager | awk "\\$1 ~ /^-?[0-9]+\\$/ {print \\$1}"); do echo "== boot $b"; echo "-- kernel"; journalctl -k -b "$b" --grep "Linux version" -o short-iso-precise --no-pager -q | head -n 1; echo "-- couldnt-stat"; journalctl -b "$b" --grep "Couldn.t stat device" -o short-iso-precise --no-pager -q; echo "-- renderD"; journalctl -b "$b" --grep "renderD" -o short-iso-precise --no-pager -q | head -n 8; echo "-- i915"; journalctl -k -b "$b" --grep "i915" -o short-iso-precise --no-pager -q | sed "/Initialized i915/q"; echo "-- router-unit"; journalctl -b "$b" -u symbiont-llm.service --grep "Starting|Started|Stopping|Stopped|Deactivated" -o short-iso-precise --no-pager -q | head -n 6; echo "-- first-loads"; journalctl -b "$b" -u symbiont-llm.service --grep "loading model|n_ctx_slot" -o short-iso-precise --no-pager -q | head -n 4; done'
    expect: A21 I.1: per boot the journal still holds: its kernel's version line; every line "Couldn't stat device" with its time and what it names (src/core/bpf-devices.c line 374 at v255.4, logged by PID 1); the lines that name renderD; the kernel's lines of i915 from its first to "Initialized i915" (the GuC firmware lines among them); systemd's lines of the router's unit (its start); the router's first loads (fast's first load and its load line); the order of node and unit read from them
probe/router-devices        read-only        lan     @B@ run -- sh -c 'cat /etc/systemd/system/symbiont-llm.service; systemctl show -p DeviceAllow -p DevicePolicy -p After -p ExecMainStartTimestamp symbiont-llm.service; for n in /dev/dri/*; do stat -c "%n %F %t:%T hex, %Hr:%Lr" "$n"; done; ls -l /dev/char/ | grep "dri/"; grep -o "\\"render_nodes\\": *\\[[^]]*\\]" @S@/engine.json; for p in $(pgrep -f -- "[-]-alias fast"); do echo "fast instance: fds on /dev/dri: $(ls -l /proc/$p/fd 2>/dev/null | grep -c /dev/dri/)"; ls -l /proc/$p/fd 2>/dev/null | grep -o "/dev/dri/[a-zA-Z0-9]*" | sort | uniq -c; done'
    expect: A21 I.2: the router's unit as installed (its device lines and its ordering), systemd's DeviceAllow, DevicePolicy, After and the main process's start; the render nodes as they are now with major and minor, their /dev/char links, the nodes detection recorded (engine.json); whether fast's instance holds the render node open now
probe/instance-memory       read-only        lan     @B@ engine memory
    expect: A21 I.3: now, per engine process its resident size and parts (RssAnon apart) and the drm keys of its render-node descriptors (the device memory apart); fast's instance beside the records' readings of probe/terms-s2 and probe/after-boot-terms and of phase 05's known answers in run/all-s2
probe/fast-options          read-only        lan     @B@ run -- sh -c 'sed -n "/^\\[\\*\\]/,/^\\[/p" /etc/symbiont/engine/presets.ini; sed -n "/^\\[fast\\]/,/^\\[/p" /etc/symbiont/engine/presets.ini; for p in $(pgrep -f -- "[-]-alias fast"); do echo "-- fast instance argv"; tr "\\0" "\\n" < /proc/$p/cmdline | sed -E "/api-key/{n;s/.*/<masked>/}"; echo "-- fast instance environment (LLAMA_, GGML_, VK_, MESA, XDG_, HOME, LC_ALL)"; tr "\\0" "\\n" < /proc/$p/environ | grep -E "^(LLAMA_|GGML_|VK_|MESA|XDG_|HOME=|LC_ALL=)" | sed -E "s/^(LLAMA_API_KEY[^=]*)=.*/\\1=<masked>/"; done'
    expect: A21 I.4: fast's options as the preset on the box has them, and the instance's command line and engine environment as the router started it, beside probe/rate-serve-2's command line and unit (serve_argv and transient_argv at tree be9b0a5 with its parameters): every difference; no key (the router unsets the key's options for its instances, tools/server/server-models.cpp line 288 at b12359; a value after an api-key option is masked)
== stage 2, part 4d: A22, addendum 3 built with R36 to R45 (D115 to D117; R42's order, D73, named by the thread) ==
dry/all-a22                 read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase all --dry-run
    expect: R42 b: 04 not in place (the rule, the drop-in, the router's unit with Requires=, After= and --timeout 2147483) and 05 not in place (its verified marker gains D116's guard); 02, 03, 06 and 08 in place; 07 in place or named; 01 as A16 point 1 has it; 09 not implemented (exit 1); anything else stops (exit 3)
run/all-a22                 writing:install  lan     start all
    expect: R42 b: 00 done; 01 in place or by its upgrade step alone (A16, A18); 02, 03, 06 and 08 in place; 04 done: step render-node writes the rule and the drop-in, reloads and triggers udev (its first measured seconds), reads each device unit active with JobRunningTimeoutUSec infinity; the router's unit with the two lines and --timeout 2147483, restarted; 05 done: 2 slots per chat entry and 1 per small server, D116's guard passed for fast and deep with their anonymous and device readings; 07 in place or what changed it named; 09 not implemented
probe/router-unit-a22       read-only        lan     @B@ run -- sh -c 'uname -r; systemctl show -p Requires -p After -p ExecStart -p DeviceAllow -p DevicePolicy symbiont-llm.service; for u in $(systemctl show -p Requires --value symbiont-llm.service); do case "$u" in *.device) systemctl show -p Id -p ActiveState -p SubState -p JobRunningTimeoutUSec -p DropInPaths "$u";; esac; done'
    expect: R42 c: the router's Requires= and After= name each render node's device unit, its command line holds --timeout 2147483 and no key; each device unit active, JobRunningTimeoutUSec=infinity, its drop-in named; else a stop
run/all-again-a22           writing:install  lan     start all
    expect: R42 d, acceptance 12: 01 to 08 in place (01 as A18 point 2), 09 not implemented; no reboot due (D108's value runs since boot 0); between probe/marks-before2 and probe/marks-after2 nothing changes
probe/node-order            read-only        lan     @B@ run -- sh -c 'echo "running $(uname -r)"; echo "newest $(ls /boot | sed -n "s/^vmlinuz-//p" | sort -V | tail -n 1)"; echo "-- couldnt-stat"; journalctl -b 0 --grep "Couldn.t stat device" -o short-iso-precise --no-pager -q | grep -v "sudo\\["; echo "-- i915"; journalctl -k -b 0 --grep "Initialized i915" -o short-iso-precise --no-pager -q; journalctl -k -b 0 --grep "Initialized i915" -o short-monotonic --no-pager -q; echo "-- router-unit"; journalctl -b 0 -u symbiont-llm.service --grep "Starting|Started" -o short-iso-precise --no-pager -q | head -n 2; journalctl -b 0 -u symbiont-llm.service --grep "Starting" -o short-monotonic --no-pager -q | head -n 1; for u in $(systemctl show -p Requires --value symbiont-llm.service); do case "$u" in *.device) echo "-- device $u"; journalctl -b 0 -u "$u" -o short-iso-precise --no-pager -q | head -n 4; journalctl -b 0 -u "$u" -o short-monotonic --no-pager -q | head -n 4;; esac; done'
    expect: R42 f 1, section 6's reading 1: the running kernel and the newest installed (a difference stops); no line "Couldn't stat device" at this boot (a line stops); the kernel's "Initialized i915", the router's "Starting" and each device unit's "Found device" with their times, realtime and the kernel's monotonic stamps
probe/device-timeout        read-only        lan     @B@ run -- sh -c 'uname -r; systemctl show -p DefaultDeviceTimeoutUSec; for u in $(systemctl show -p Requires --value symbiont-llm.service); do case "$u" in *.device) systemctl show -p Id -p JobRunningTimeoutUSec -p ActiveState -p DropInPaths "$u";; esac; done'
    expect: R42 f 1, section 6's reading 2: systemd's DefaultDeviceTimeoutUSec on the box and each device unit's own JobRunningTimeoutUSec (infinity, else a stop)
local/void-boot0            writing:repo     local   void-boot0
    expect: R42 g: void-boot0.txt names the readings of boot 0 before the router's start at 05:12:36 that addendum 3's section 7 names, with their labels and attempts, as void; the readings after this boot replace them
== stage 2, part 4e: A23 point 1, C11's reading (D73, named to Max); read-only ==
probe/c11-journal           read-only        lan     @B@ stack look-journal --since '2026-11-25 07:40:24 UTC' --until '2026-11-25 08:10:30 UTC'
    expect: A23 point 1: the router's journal from trial/silence-vault attempt 2's start to trial/silence-studio attempt 1's end: fast's two tasks, each with its slot, how the slot was chosen (LCP similarity with f_sim_best and f_keep, or LRU), the tokens read anew and written, its end and status; no other task of fast in the window; only the matched part of a line is kept
== stage 2, part 4c: the rest of the trial in R30 e's order (R30 e, R31, R34; addendum 1 f; D113), after A20 ==
trial/silence-studio        writing:requests lan     @B@ measure trial studio --trial silence --model fast
    expect: long: the same in the Studio; R46 (A23): the prompt begins with the line trial/silence-studio and an empty line; R47: the engine's counts for its request (the prompt's tokens, the reused, the read) reported, no stop; attempt 1 (no line) stays in the record as C11's reading (A23 point 5)
trial/doc-under             writing:requests lan     @B@ measure trial vault --trial doc-under --model fast
    expect: long: acceptance 9: docs/reference.md (136963 characters, under 322579) attached in a new chat on fast with its question: the request's prompt tokens hold the whole text (at least fast's 49326); the file deleted after
trial/doc-above             writing:requests lan     @B@ measure trial vault --trial doc-above --model fast
    expect: long: docs/decision_log.md (348504 characters, above 322579) attached on fast with the trial's question: the prompt tokens fewer than the whole text's 106453 (retrieval's pieces); the file deleted after
trial/refuse-idle           writing:requests lan     @B@ measure trial vault --trial refuse-idle --model deep-moe
    expect: long: R6 a, acceptance 6: on deep-moe with no request busy, the review's material (PR #18's diff without the run folder, 132412 tokens of text, above 131072): the engine's refusal as Open WebUI passes it on, and the seconds from the request to it
trial/refuse-busy           writing:requests lan     @B@ measure trial vault --trial refuse-busy --model fast
    expect: long: R6 b, acceptance 6: fast busy with docs/reference.md and its question, then the review's material with the run folder (362148 tokens, above every window): its refusal and the seconds to it; the busy request ends with its answer; the journal shows no request ended by another; R46 (A23): the busy request's prompt begins with the line trial/refuse-busy and an empty line, the refused one as before; R47: the engine's counts for each request, reported
trial/two                   writing:requests lan     @B@ measure trial vault --trial two --model fast
    expect: long: acceptance 5: at once, the decision log in the Vault and docs/reference.md in the Studio, each with its question, on fast: both answers; the journal: a slot each, no failure, no purge of a busy slot; R31 and R34: the instance's growth beside n times checkpoint_ram and part 0's growth, the host's lowest MemAvailable and SwapFree beside the sum's margin; R46 (A23): each half's prompt begins with its line (trial/two vault, trial/two studio) and an empty line; R47: the engine's counts for each half, reported
trial/log-fast              writing:requests lan     @B@ measure trial vault --trial log --model fast
    expect: long: the decision log and the trial's question on fast in the Vault: the request's tokens as the engine counts them, the time to the first token and to the end, the rates, the answer's verdict (2026-01-28, 63); R31 and R34 as trial/two; R46 (A23): the prompt begins with the line trial/log-fast and an empty line; R47: the prompt's tokens, the reused and the read, reported
trial/log-deep              writing:requests lan     @B@ measure trial vault --trial log --model deep
    expect: long: the decision log and the trial's question on deep in the Vault: the request's tokens as the engine counts them, the time to the first token and to the end, the rates, the answer's verdict (2026-01-28, 63); R31 and R34 as trial/two; R46 (A23): the prompt begins with the line trial/log-deep and an empty line; R47: the prompt's tokens, the reused and the read, reported
trial/log-fast-vision       writing:requests lan     @B@ measure trial vault --trial log --model fast-vision
    expect: long: the decision log and the trial's question on fast-vision in the Vault: the request's tokens as the engine counts them, the time to the first token and to the end, the rates, the answer's verdict (2026-01-28, 63); R31 and R34 as trial/two; R46 (A23): the prompt begins with the line trial/log-fast-vision and an empty line; R47: the prompt's tokens, the reused and the read, reported
trial/log-deep-moe          writing:requests lan     @B@ measure trial vault --trial log --model deep-moe
    expect: long: the decision log and the trial's question on deep-moe in the Vault: the request's tokens as the engine counts them, the time to the first token and to the end, the rates, the answer's verdict (2026-01-28, 63); R31 and R34 as trial/two; R46 (A23): the prompt begins with the line trial/log-deep-moe and an empty line; R47: the prompt's tokens, the reused and the read, reported
== stage 2, part 4f: A24 part I, the reading of the restart at 06:56 UTC (D73, named by the thread); read-only ==
probe/restart-window        read-only        lan     @B@ run -- sh -s
    expect: stdin: restart_window_script() (A24 part I, points 1 to 6): 1 the journal from 06:40 to 07:00 UTC of our units and Ubuntu's apt services (lines naming api_keys dropped on the box), systemd's own lines from 06:56:00 to 06:58:00, libvirt's daemons; 2 apt's history and dpkg's log since stage 1's probe/stack with both versions, unattended-upgrades' logs with needrestart's words; 3 needrestart's restart mode, 20auto-upgrades and 50unattended-upgrades, the two apt timers, a pending reboot, the kernels; 4 probe/stack's list now and its packages' actions; 5 each domain's state and start, each guest's uptime (inside the VMs not read: no such reading in the tree on the box); 6 the units, fast's instance with R40's split, the two front doors without a login; exit 0, each reading's code printed; nothing written on the box
== stage 2, part 4g: A25 points 1 and 2 (D73, named by the thread): after upload/tree-s2 attempt 10 (scripts/dev_install.py and its test file alone); read-only ==
probe/vm-updates            read-only        lan     @B@ stack vm-updates
    expect: A25 point 1 (A24 part I.5), in each VM, read-only through its account: whether needrestart is installed, its configured restart mode and apt's hook; the two apt timers with their last and next run; the upgrade records of the last three days (apt's history, unattended-upgrades' log, its dpkg log with needrestart's words); the start of docker.service, of containerd.service and of each container; for each start the upgrade run whose span holds it, or the nearest run before it with the seconds after its end; exit 0
probe/refuse-idle-journal   read-only        lan     @B@ run -- sh -c "journalctl -u symbiont-llm.service --since '2026-11-25 14:06:22 UTC' --until '2026-11-25 14:07:36 UTC' -o short-iso-precise --no-pager -q | grep -v api_keys"
    expect: A25 point 2: the router's journal in trial/refuse-idle's window (its record's since to its fence's until), the lines naming api_keys dropped on the box: the request's arrival, fast's unload, deep-moe's load from its line "loading model" to "model loaded", its task's launch and its release with the refusal, each with its time; exit 0
== stage 2, part 4h: A26, addendum 4 built with R48 to R56 (D118, D119; R54's order, D73, named by the thread): after upload/tree-s2 attempt 11 ==
dry/all-a26                 read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase all --dry-run
    expect: R54 b: 01 not in place, naming the needrestart file, the apt file and the two drop-ins to write (its upgrades as A16 point 1); 00 done; 02 to 08 in place; 09 not implemented (exit 1); anything else stops (exit 3)
run/all-a26                 writing:install  lan     start all
    expect: R54 b: 00 done; 01 done: the needrestart file before its first apt call, then the apt file with D119's entries and the two drop-ins with one daemon-reload, and restart_due (needrestart -b through the wait reports, its first measured seconds); its upgrades as A16 point 1 and A18 have them; 02 to 08 in place; 09 not implemented
probe/upgrades-a26          read-only        lan     @B@ measure upgrades
    expect: R54 c: section 8's readings (the file, needrestart.conf's conf.d lines, /usr/sbin/needrestart lines 210 to 285, needrestart -m u -b naming Ubuntu's mode off), the box's versions of needrestart and unattended-upgrades, the blacklist as apt-config dump reads it beside the file's, the installed packages each entry takes, both timers Persistent=no with their drop-ins and next run; R51: /boot's size and free space and the bytes of each installed kernel there; a difference stops (exit 3)
probe/uu-dry-run-a26        writing:apt-cache lan    @B@ measure uu-dry-run
    expect: R54 d: unattended-upgrade --dry-run --debug: its line "Initial blacklist:" with the entries as apt reads them, dpkg's status unchanged, no service's main process started anew; else exit 3
probe/marks-before-a26      read-only        lan     @B@ stack marks
    expect: R54 e: the marks before the further invocation
run/all-again-a26           writing:install  lan     start all
    expect: R54 e, acceptance 12: 01 to 08 in place, 09 not implemented; between probe/marks-before-a26 and probe/marks-after-a26 nothing changes
probe/marks-after-a26       read-only        lan     @B@ stack marks
    expect: equal to probe/marks-before-a26's (acceptance 12)
measure/vm-trial           read-only        lan     @B@ measure vm-trial
    expect: R12 b: every trial run's samples of both VMs, the highest need of each against 3709300736, the need that set VM_RAM_GB; one above it is a stop (exit 3)
probe/fence-trial           read-only        lan     @B@ run -- journalctl -k --since '@TRIALSTART@' --grep 'Fence expiration time out' --no-pager
    expect: after the last trial run: "-- No entries --" (exit 1), no kernel line; a line is a stop
probe/terms-after-trial     read-only        lan     @B@ measure terms --against-set
    expect: A19 point 8 (named by the thread): H, Q and the instances' needs after the trial, beside probe/terms-s2's (before the reboot) and probe/after-boot-terms' (after the boot); A1's condition 5 (exit 3)
probe/upgrade-run-a26       read-only        lan     @B@ measure upgrade-run --since '2026-11-27 06:00:00 UTC'
    expect: R55: at the step after Ubuntu's run of 2026-11-27 (its timer's calendar time 06:00; no step is timed around it): that run's log, needrestart's own words in its dpkg log, and the start of each unit of the product beside the run's span; a unit of the product restarted by it stops (exit 3)
== stage 2, part 5: Max's look (R30 f) ==
max/look                    read-only        max     the thread's block L, run by Max in the Vault alone on fast
    expect: exit 4; his report in a file; --resume --max-file <file>
local/max-report-2          writing:repo     local   max-report-t06a
    expect: max-step-2.txt with its sha256 in the record
probe/look-journal-s2       read-only        lan     @B@ stack look-journal --since '@SINCE@'
    expect: his chats: a slot each, no failure; the most tasks busy at once beside K = 2, a count above 2 named, not a stop
== stage 2, part 5a: A27 (read-only, D73, named by the thread) ==
probe/deep-moe-journal      read-only        lan     @B@ measure engine-journal --since '2026-11-26 03:54:15 UTC' --until '2026-11-27 00:02:47 UTC'
    expect: A27 point 3 a: the router's journal over both attempts of trial/log-deep-moe (attempt 1 from its start to its cancel at 06:56:33.8 UTC, attempt 2 to its end), the key's line dropped on the box: each batch line with its time, its tokens and the engine's seconds since the task's start
== stage 2, part 5b: A29 point 3 (read-only, D73, named to Max): the window from line 1 of Max's report (2026-11-28 05:22:20 UTC) to the reading; beside probe/look-journal-s2 (a, b), probe/upgrade-run-a26 (d) and, again with a note, probe/vm-updates (d), probe/instance-memory and probe/terms-after-trial (e) ==
probe/apt-run-a29           read-only        lan     @B@ run -- systemctl show --timestamp=utc -p Id -p ActiveState -p Result -p LastTriggerUSec -p NextElapseUSecRealtime -p ExecMainStartTimestamp -p ExecMainExitTimestamp -p InactiveEnterTimestamp apt-daily-upgrade.timer apt-daily.timer apt-daily-upgrade.service apt-daily.service
    expect: A27 point 2 b, from the box and not from the clock: each apt timer's last trigger and next elapse, each apt service's state, result, last start and exit; probe/upgrade-run-a26 runs only after a start of apt-daily-upgrade.service at or after 2026-11-27 06:00 UTC that has ended; exit 0
probe/starts-a29            read-only        lan     @B@ run -- sh -c 'systemctl show --timestamp=utc -p Id -p ExecMainStartTimestamp -p ActiveEnterTimestamp -p NRestarts @UNITS@; for p in $(pgrep -f -- "[-]-alias "); do echo "instance $(tr "\\0" "\\n" < /proc/$p/cmdline | sed -n "/^--alias$/{n;p;}"): since $(TZ=UTC ps -o lstart= -p "$p")"; done; for d in $(virsh --connect qemu:///system list --all --name); do pid=$(cat "/run/libvirt/qemu/$d.pid" 2>/dev/null); start=""; [ -n "$pid" ] && start=$(TZ=UTC ps -o lstart= -p "$pid"); echo "$d: $(virsh --connect qemu:///system domstate "$d"); QEMU since ${start:-none}"; done'
    expect: A29 point 3 d: each engine unit's main process start, its activation and its restarts; each process with an alias (the router's instances) by its alias with its start; each domain's state and its QEMU process's start; exit 0
== stage 2, part 5c: R58 point 6 (R57 point 3; read-only, D73, named to Max): the Vault nginx's lines from 2026-11-28 08:50 to 21:50 UTC, by the host's usual way into the Vault; @VAULTSSH@ and @COMPOSE@ are filled on the qube's side ==
probe/file-streams-r57      read-only        lan     @B@ run -- ssh @VAULTSSH@ '@COMPOSE@ logs --no-color --no-log-prefix --timestamps --since 2026-11-28T08:50:00Z --until 2026-11-28T21:50:00Z nginx | awk -F\\" '\\''{split($1,h," "); split($2,q," "); split($3,s," "); p=q[2]; sub(/[?].*/,"",p); if (q[1]=="POST" && (p=="/api/v1/files/" || p=="/api/v1/files")) print h[1], q[1], "upload", s[1], s[2]; else if (q[1]=="GET" && p ~ /^[/]api[/]v1[/]files[/][^/]+[/]process[/]status$/) print h[1], q[1], "status", s[1], s[2]; else if (p=="/v1/embeddings" || p=="/v1/rerank") n[p " " s[1]]++} END {for (k in n) print "count", k, n[k]; print "lines", NR}'\\'''
    expect: a: per line of the front door for the files' upload (POST /api/v1/files/) and a file's process status (GET /api/v1/files/<id>/process/status): the time Docker gave the line (the request's end), the method, the kind of path, the status code and the bytes sent; b: one line "count <route> <code> <n>" per route of the engine's embeddings and rerank servers and code; "lines <n>", every line read; no user name, no file id, no address; a code other than 200 in b stops (exit 3); no line at all is reported, not a stop; exit 0
== stage 2, part 5d: R58 point 7 (R57 point 4): D120's values built, after upload/tree-s2 attempt 12 (defaults.py and models.json) ==
dry/all-r58                 read-only        lan     sudo -n @T@/bootstrap.sh --config @C@ --phase all --dry-run
    expect: 00 done (the preflight against MIN_RAM_BYTES as D120 sets it); 01 to 06 and 08 in place; 07 in place or its dry run named (R42 b); 09 not implemented (exit 1); anything else stops (exit 3)
probe/marks-before-r58      read-only        lan     @B@ stack marks
    expect: the marks before the two runs; R59 point 2: the three engine units' start times those of probe/marks-after-a26 (2026-11-26 06:56:53 UTC by probe/starts-a29), else a stop (exit 3)
== stage 2, part 5e: R59 (the thread's answer to the stop at dry/all-r58; dry/all-r58's record stands and is not repeated): before each run, phase 01's pending set (read-only, D73, named to Max) ==
probe/pending-r59           read-only        lan     apt-config dump | grep -F 'Unattended-Upgrade::Package-Blacklist::'; sudo -n @T@/bootstrap.sh --config @C@ --phase 01_base --dry-run
    expect: R59 points 1 and 3, before run/all-r58: D119's blacklist as apt reads it, then phase 01's own dry run alone (its simulation over the lists as the box last refreshed them; the run refreshes them first): in place, or not in place with every pending package named; a kernel's package, firmware or a package the blacklist names in the pending set (matched from the start of the name, as unattended-upgrade matches it) stops before the run (exit 3), and so does whatever run/all-r58's own verdict would stop on; exit 0
run/all-r58                 writing:install  lan     start all
    expect: R59 point 2: 00 done; 01 done with every package it upgrades named, or in place; addendum 4's four files in place (none written); restart_due as it reads; the kernel's state unchanged (no package of linux-, no reboot pending); 02 to 08 in place: the slot counts and the preset as before (R58 point 4); 09 not implemented; apt's lock held past phase 01's wait is a stop (R59 point 5, D96)
probe/pending-again-r59     read-only        lan     apt-config dump | grep -F 'Unattended-Upgrade::Package-Blacklist::'; sudo -n @T@/bootstrap.sh --config @C@ --phase 01_base --dry-run
    expect: as probe/pending-r59, before run/all-again-r58 (R59 point 4: point 3's cases stop before the run)
run/all-again-r58           writing:install  lan     start all
    expect: acceptance 12, R59 point 4: 01 to 08 in place, or 01 with a newly published package named (reported, no stop; point 3's cases apart); 09 not implemented
probe/marks-after-r58       read-only        lan     @B@ stack marks
    expect: equal to probe/marks-before-r58's: neither run changed a unit, a domain or a container (acceptance 12)
== stage 2, part 8: the state for T06b ==
probe/final-state           read-only        lan     @B@ stack final
    expect: per VM the images, the containers and the settings; the free bytes of /
serve/clean-s2              writing:serve    lan     @B@ measure clean
    expect: as serve/clean: @W@ and @E@ removed and both shown gone (every file fetched before)
local/measurements-s2       writing:repo     local   measurements-t06a-s2
    expect: measurements-s2.txt: stage 2's tables, every figure from a file of the run folder
local/record-s2             writing:repo     local   record
    expect: commands.jsonl (label, mark, how, command as sent with placeholders, exit code, duration, UTC time, sha256 of each output)
"""

STEPS_T06A = parse_table(STEP_TABLE_T06A, "T06a")
# R30 h with A15 point 3, A16 point 2: R30 h's sums of each run's parts' measured durations,
# printed part by part beside the run's elapsed time as a report; they end nothing and stop
# nothing. Each sum lacks parts nobody measured; the elapsed times are the paths' first.
T06A_RUN_SUMS: dict[str, tuple[list[tuple[str, float, str]], str]] = {
    "run/06-s2": (
        [
            ("a second invocation's phase 06", 0.8, "row t05_phase06_times"),
            ("the Vault's shutdown", 5.163, "probe/vm-shutdown 1"),
            ("the Studio's shutdown", 5.179, "probe/vm-shutdown 1"),
            ("domains", 3.5, "row t05_phase06_times"),
            ("the boot step of both VMs", 38.0, "row t05_phase06_times"),
            ("sockets", 0.6, "row t05_phase06_times"),
        ],
        "A15 point 3; this path's two shutdowns and starts one after another were never "
        "measured as a whole",
    ),
    "run/all-s2": (
        [
            ("a second invocation", 20.9, "row t06_phase_times"),
            ("the router's start", 0.6, "serve/router-fast 1"),
            ("embed at 1 slot q8_0", 1.7, "serve/embed 1"),
            ("rerank at 1 slot q8_0", 1.7, "serve/rerank 1"),
            ("the router's restart", 0.6, "serve/router-fast 1"),
            ("deep's 2-slot load", 13.9, "serve/deep-q8-2 1"),
            ("deep's known answer", 3.586, "serve/deep-q8-2 1"),
            ("fast-vision's 2-slot load", 11.3, "serve/fast-vision-q8-2 1"),
            ("fast-vision's known answer", 0.622, "serve/fast-vision-q8-2 1"),
            ("deep-moe's 2-slot load", 70.9, "serve/deep-moe-q8-2 1"),
            ("deep-moe's known answer", 3.708, "serve/deep-moe-q8-2 1"),
            ("fast's 2-slot load", 8.0, "serve/fast-q8-2 1"),
            ("fast's known answer", 1.237, "serve/fast-q8-2 1"),
            ("phase 07's files", 0.8, "row t06_phase_times"),
            ("phase 07's up", 66.0, "row t06_phase_times"),
            ("phase 07's admin", 1.5, "row t06_phase_times"),
            ("phase 07's settings", 1.7, "row t06_phase_times"),
        ],
        "not inside: phase 05's header and memory reads, phase 04's new step, phase 07's down "
        "before its up, phase 01's upgrade (A16 point 2)",
    ),
    "run/all-again-s2": (
        [("a second invocation of all phases", 20.9, "row t06_phase_times")],
        "",
    ),
}
T06A_RUN_WAITS = {
    label: (round(sum(s for _w, s, _l in parts), 1), "; ".join(f"{w} {s:g} ({loc})" for w, s, loc in parts) + (f"; {note}" if note else ""))
    for label, (parts, note) in T06A_RUN_SUMS.items()
}  # fmt: skip
# A17 point 2: the steps whose work is inside a guest; no counter on the host rests when it rests,
# so 6.2's stop is not applied there.
GUEST_STEPS = {("06_kvm", "domains"), ("06_kvm", "boot")}


def guest_side(phase: str | None, step: str | None) -> bool:
    """Phase 06's shutdown and boot, and phase 07's steps over SSH (its check() included); the
    secrets are the host's."""
    if phase == "07_vm_stacks":
        return step != "secrets"
    return (phase, step) in GUEST_STEPS


def wait_report(event: dict[str, Any]) -> bool:
    """A wait of the installer's own past its measured duration (4.6; waits.watch's report)."""
    data = event.get("data") or {}
    return (
        event.get("status") == "running"
        and "waiting_for" in data
        and data.get("measured_s") is not None
        and data.get("report") is not None
    )


def report_end(report: dict[str, Any], later: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The event that ends the reported step: one of another step or phase, or its own done or
    failed; a further report of the same step leaves it open."""
    key = (report.get("phase"), report.get("step"))
    for event in later:
        if (event.get("phase"), event.get("step")) != key or event.get("status") in (
            "done",
            "failed",
        ):
            return event
    return None


def _ts(event: dict[str, Any] | None) -> dt.datetime | None:
    with contextlib.suppress(TypeError, ValueError, AttributeError):
        return dt.datetime.fromisoformat(event["ts"].replace("Z", "+00:00"))
    return None


def late_completion(report: dict[str, Any], end: dict[str, Any] | None) -> str:
    """A17 point 3 a: both times of a wait that passed its measured duration and then ended."""
    data = report.get("data") or {}
    began, stop = _ts(report), _ts(end)
    took = None
    if began and stop:
        took = round((stop - began).total_seconds() + float(data.get("elapsed_s") or 0), 1)
    return (
        f"{report.get('phase')} {report.get('step')}: {data.get('waiting_for')} ended late, "
        f"after {took if took is not None else 'an unread number of'} s against its measured "
        f"{data.get('measured_s')} s"
    )


def run_elapsed(events: list[dict[str, Any]]) -> tuple[float | None, dict[str, float]]:
    """The run's elapsed time and each phase's, from the progress events' own stamps."""
    stamps = [(e.get("phase"), _ts(e), e) for e in events if _ts(e)]
    if not stamps:
        return None, {}
    total = round((stamps[-1][1] - stamps[0][1]).total_seconds(), 1)
    phases: dict[str, float] = {}
    first: dict[str, dt.datetime] = {}
    for phase, when, event in stamps:
        first.setdefault(phase, when)
        if event.get("step") is None and event.get("status") in ("done", "failed"):
            phases[phase] = round((when - first[phase]).total_seconds(), 1)
    return total, phases


def sums_beside(label: str, events: list[dict[str, Any]]) -> list[str]:
    """A16 point 2 b: R30 h's sum part by part beside the run's elapsed time, as a report."""
    parts, note = T06A_RUN_SUMS[label]
    total, phases = run_elapsed(events)
    lines = [
        f"{label}: elapsed {total} s by its events; R30 h's sum {T06A_RUN_WAITS[label][0]} s, a report that ends nothing"
    ]
    lines += [f"  part: {w} {s:g} s ({loc})" for w, s, loc in parts]
    if note:
        lines.append(f"  {note}")
    lines += [f"  phase {p}: {s} s" for p, s in phases.items()]
    return lines  # fmt: skip


T06A_LAN_WAIT = (0.4, "T06's wait/lan, docs/runs/2026-11-22_T06/commands.jsonl")
T06A_FIRST_TRIAL = "trial/body-vault"
# A18: after the reboot the box runs the HWE kernel phase 01 installed in run/all-s2
# (linux-image-7.0.0-44-generic 7.0.0-44.44~24.04.1); every output after the boot names it.
T06A_KERNEL = "7.0.0-44-generic"
# R42 g: the readings of boot 0 that addendum 3's section 7 names, void where they ran before the
# router's start at 05:12:36 (local/void-boot0).
T06A_VOID_BOOT0 = (
    "measure/known-answers-s2",
    "probe/after-boot-load-lines",
    "probe/after-boot-terms",
    "probe/after-boot-chat-vault",
    "probe/after-boot-chat-studio",
    "trial/silence-vault",
    "probe/rate-product",
)
# A20 (D73, named by the thread): the readings after trial/silence-vault and the rate probes, each
# of whose outputs names the running kernel.
T06A_A20 = (
    "probe/slots-fast",
    "probe/silence-journal",
    "probe/fast-loads",
    "probe/box-state",
    "probe/rate-product",
    "probe/rate-serve-1",
    "probe/rate-serve-2",
    "probe/rate-load-line",
)
T06A_AFTER_BOOT = (
    "wait/stacks-s2",
    "probe/i915-limit",
    "probe/after-boot-load-lines",
    "probe/after-boot-terms",
    "measure/known-answers-s2",
)
# D113: runs of the plan's section 7 not made by Max's word; the ledger names them "not tried"
T06A_NOT_MADE = ("trial/review-", "trial/fill-", "trial/doc-whole")
LONG_MEASURES = re.compile(
    r"^@B@ measure (counts|small|bound|router|serve|depth|ppl|vm-convert|vm-chat|vm-attach|trial|known-answers|rate|load-line)\b"
)
# A long step compared with a measured duration of the records (the plan's 6.2); every other is
# unmeasured and judged by its work counters.
T06A_MEASURED = {
    "measure/vm-convert-vault": (
        189.9,
        "row t06_convert (docs/runs/2026-11-22_T06/convert-wait.txt)",
    ),
    "measure/vm-convert-studio": (
        189.9,
        "row t06_convert (the Vault's conversion of the same document)",
    ),
}
# Printed beside a load, never a limit (R5): the known answers at 8192 of the records.
T06A_AT_8192 = {
    "fast": "15.941 s (T06, measure-known-answers.txt)",
    "deep-moe": "73.436 s (T06, measure-known-answers.txt)",
    "deep": "T04, known-answers.txt line 5",
    "fast-vision": "T04, known-answers.txt line 6",
}


def stage_of(st: Step) -> int | None:
    m = re.match(r"stage (\d)", st.section)
    return int(m.group(1)) if m else None


def long_kind(st: Step) -> str | None:
    m = LONG_MEASURES.match(st.command)
    return m.group(1) if m else None


def long_command(st: Step, attempt: int, filled: str) -> tuple[str, str]:
    """(the transient unit's command, the run's name) of a long step."""
    name = f"{st.slug}-{attempt}"
    unit = f"symbiont-t06a-{name}"
    box = f"python3 -I {TREE}/scripts/dev_install.py box"
    inner = filled.replace(BOX, box, 1)
    command = (
        f"sudo -n systemd-run --quiet --unit={unit} -p RemainAfterExit=yes -p IOAccounting=yes "
        f"-p StandardOutput=file:{T06A_W}/{name}.out -p StandardError=file:{T06A_W}/{name}.err "
        f"{inner} --run {name}"
    )
    return command, name


WORK_COUNTERS = ("cpu_usec", "gpu_engine", "read_bytes")


def counters_grew(before: dict | None, after: dict | None, idle: int | None = None) -> bool:
    """A step is being worked on while any of its counters grows between two polls (6.2); the
    CPU time and the bytes read are its units' cgroups' own, which count ended processes too
    (A5); a counter that is not accounted is no part of the verdict; the container's CPU time
    counts only where it grows by more than its idle growth (R16)."""
    if not before or not after:
        return True
    a, b = before.get("counters") or {}, after.get("counters") or {}
    if set(a) != set(b):
        return True  # a unit came or went: the step moved on to its next part
    for unit, now in b.items():
        was = a.get(unit) or {}
        for k in WORK_COUNTERS:
            x, y = was.get(k), now.get(k)
            if isinstance(x, int) and isinstance(y, int) and y > x:
                return True
    ca, cb = before.get("container_cpu_usec"), after.get("container_cpu_usec")
    return ca is not None and cb is not None and cb - ca > (idle or 0)


DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
DATE_U_RE = re.compile(
    rf"^({'|'.join(DAYS)}) ({'|'.join(MONTHS)}) +(\d{{1,2}}) (\d\d):(\d\d):(\d\d) UTC (\d{{4}})$"
)


def date_line_utc(line: str) -> str | None:
    """A line of ``LC_ALL=C date -u`` as the driver's time placeholders write it, or None; read
    without the locale, the weekday checked against the date."""
    m = DATE_U_RE.match(line.strip())
    if not m:
        return None
    day, month, d, hh, mm, ss, year = m.groups()
    try:
        when = dt.datetime(int(year), MONTHS.index(month) + 1, int(d), int(hh), int(mm), int(ss))
    except ValueError:
        return None
    if DAYS[when.weekday()] != day:
        return None
    return when.strftime("%Y-%m-%d %H:%M:%S UTC")


def unit_run_note(unit: dict) -> str | None:
    """The unit's own run, from systemd's monotonic stamps of its main process (the driver's
    duration is its own polling, which is short where it re-attached to an ended unit)."""
    start = unit.get("ExecMainStartTimestampMonotonic") or ""
    end = unit.get("ExecMainExitTimestampMonotonic") or ""
    if not (start.isdigit() and end.isdigit()) or int(end) < int(start) or not int(start):
        return None
    return f"the unit's main process ran {(int(end) - int(start)) / 1e6:.1f} s (systemd's monotonic stamps)"


def unreadable_cpu(prog: dict) -> list[str]:
    """The units with processes whose cgroup's cpu.stat could not be read (A5: neither a hang
    nor a pass)."""
    return sorted(
        u for u, c in (prog.get("counters") or {}).items() if c.get("running") and c.get("cpu_usec") is None
    )  # fmt: skip


def not_accounted(prog: dict) -> list[str]:
    return sorted(
        u for u, c in (prog.get("counters") or {}).items() if c.get("read_bytes") == "not accounted"
    )  # fmt: skip


def projected_end(line: Any, elapsed: float) -> str | None:
    """From the server's last progress line: the tokens done, the share, and the end projected at
    the rate so far (a lower bound: the rate falls with depth)."""
    if not line:
        return None
    m = re.search(r"n_tokens = +(\d+).*?progress = ([\d.]+)", str(line))
    if not m:
        return None
    share = float(m.group(2))
    if share <= 0:
        return None
    total = elapsed / share
    return f"{m.group(1)} tokens, {share:.1%} after {elapsed:.0f} s; at this rate about {total - elapsed:.0f} s more"


def t06a_texts(repo: Path, runner: Callable[[list[str]], Result]) -> list[tuple[str, bytes]]:
    """The texts of 4.8 at the base: CLAUDE.md, README.md and docs/**/*.md but every
    docs/handoffs/expectations_* file (never opened, CLAUDE.md), and PR #18's diff with and
    without its run folder; the trial's question as a text of its own. Flat names."""
    listing = runner(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", T06A_BASE])
    names = [
        n
        for n in listing.stdout.decode().splitlines()
        if n.endswith(".md")
        and (n in ("CLAUDE.md", "README.md") or n.startswith("docs/"))
        and not n.startswith("docs/handoffs/expectations_")
    ]
    out = []
    for n in names:
        res = runner(["git", "-C", str(repo), "show", f"{T06A_BASE}:{n}"])
        out.append((n.replace("/", "__"), res.stdout))
    excluded = ":(exclude)docs/handoffs/expectations_*"
    whole = runner(["git", "-C", str(repo), "diff", *PR18, "--", ".", excluded])
    without = runner(
        ["git", "-C", str(repo), "diff", *PR18, "--", ".", excluded, ":(exclude)docs/runs"]
    )
    out += [
        ("pr18__diff-whole.txt", whole.stdout),
        ("pr18__diff-without-run-folder.txt", without.stdout),
    ]
    return out


def tar_of(texts: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, data in texts:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o600
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def busy_at_once(journal: dict) -> tuple[int, list[str]]:
    """From stack look-journal, whose output holds per unit its children (an instance each):
    the most tasks in flight at once over every child, and the tasks launched right after a
    release that came while every slot of their child was busy (R2). Such a task waited for a
    slot or arrived after that release: the server's lines at its default verbosity name no
    arrival, and a release and the next launch stand on lines with stamps of their own."""
    most, waited = 0, []
    for unit in journal.values():
        if not isinstance(unit, dict):
            continue
        for child in (unit.get("children") or {}).values():
            found = re.search(r"n_slots = (\d+)", (child.get("load") or {}).get("line") or "")
            slots = int(found.group(1)) if found else None
            events = []
            for t in child.get("tasks") or []:
                if t.get("start"):
                    events.append((t["start"], 1, t))
                if t.get("released"):
                    events.append((t["released"], -1, t))
            busy, before = 0, None  # before: (the last event's kind, the tasks busy before it)
            for _stamp, delta, t in sorted(events, key=lambda e: (e[0], e[1])):
                if delta == 1 and before == (-1, slots) and slots is not None:
                    waited.append(f"task {t.get('task')} in slot {t.get('slot')}")
                before = (delta, busy)
                busy += delta
                most = max(most, busy)
    return most, waited


def journal_summary(text: str) -> tuple[int, list[str], str]:
    most, waited = busy_at_once(_json_or_none(text) or {})
    return (
        most,
        waited,
        (
            f"{most} tasks busy at once; launched right after a release while every slot was busy "
            f"(waited, or arrived after it): {', '.join(waited) or 'none'}"
        ),
    )


def _load(text: str) -> Any:
    return _json_or_none(text) or {}


def measurements_report_t06a_s2(
    fetched: Callable[..., str], records: list[dict[str, Any]]
) -> list[str]:
    """measurements-s2.txt: stage 2's runs, probes and trial, from the fetched outputs and the
    record's lines (the plan's 7; R30, R31, R34)."""
    lines = [
        "T06a stage 2: the measurements (the plan's 7; every figure from a file of this folder)",
        "",
    ]
    lines.append("== the runs' waits against R30 h's sums ==")
    for rec in records:
        if rec.get("label") in T06A_RUN_WAITS and rec.get("note"):
            lines.append(
                f"  {rec['label']} attempt {rec.get('attempt')}: {rec['note']}, exit {rec.get('exit')}"
            )
    lines.append("")
    for label in ("probe/load-lines-s2", "probe/after-boot-load-lines"):
        data = _load(fetched(label, "stdout"))
        lines.append(f"== {label} ==")
        for name, row in (data.get("entries") or {}).items():
            lines.append(
                f"  {name}: line {row.get('line')}, named {row.get('named')}, ok {row.get('ok')}"
            )
        lines.append("")
    for label in ("probe/terms-s2", "probe/after-boot-terms"):
        data = _load(fetched(label, "stdout"))
        lines += [f"== {label} ==", f"  H {data.get('H')}; Q {data.get('Q')}; room with the readings {data.get('room_with_the_readings')}",
                  f"  engine swap {data.get('engine_swap')}"]  # fmt: skip
        for name, row in (data.get("entries") or {}).items():
            lines.append(f"  {name}: {row}")
        lines.append("")
    lines.append("== the trial (R30 e; R31, R34) ==")
    for rec in records:
        label = rec.get("label") or ""
        if not label.startswith("trial/") or rec.get("status") not in ("done", "failed"):
            continue
        data = _load(fetched(label, "stdout", rec.get("attempt")))
        if not data:
            continue
        counts = counts_text(trial_counts(data.get("kind") or "", data.get("result") or {}))
        lines.append(f"  {label} attempt {rec.get('attempt')}: pass {data.get('pass')}, "
                     f"{data.get('why')}; {counts}")  # fmt: skip
        lines.append(f"    timings {data.get('timings')}")
        result = data.get("result") or {}
        for k in (
            "status",
            "seconds_to_first_byte",
            "seconds_to_first_token",
            "seconds",
            "refusal",
            "error",
        ):
            if result.get(k) is not None:
                lines.append(f"    {k}: {str(result[k])[:200]}")
        if data.get("growth"):
            lines.append(f"    growth (R31, R34): {data['growth']}")
        if data.get("margin"):
            lines.append(f"    margin (R31): {data['margin']}")
        if data.get("busy_at_once"):
            lines.append(f"    journal: {data['busy_at_once'].get('summary')}")
        samples = data.get("samples") or {}
        lines.append(f"    samples: {samples.get('vm')}; host lowest {samples.get('host_lowest')}")
        # A19 point 3: the host and the engine's swap at the run's start, at their extreme, at its end
        lines.append(
            f"    host at start {samples.get('host_at_start')}; at end {samples.get('host_at_end')}"
        )
        lines.append(
            f"    engine swap at its most {samples.get('engine_swap_most')}; lowest MemAvailable beyond the file part and the swap {samples.get('lowest_beyond_file_part_and_swap')}"
        )
        if samples.get("instance_swap_most"):
            lines.append(
                f"    the run's chat instance in swap: up to {samples['instance_swap_most']} bytes (A19 point 3 c)"
            )
        if data.get("small_requests"):
            lines.append(
                f"    the small servers' swap before {data.get('small_swap_before')}, after {data.get('small_swap_after')} (A19 point 4)"
            )
            for unit, row in data["small_requests"].items():
                lines.append(
                    f"    {unit}: {len(row.get('requests') or [])} requests {row.get('why') or ''}"
                )
                lines += [
                    f"      {r['time']} task {r['task']}: {r['tokens']} tokens"
                    for r in row.get("requests") or []
                ]
        lines.append(
            f"    fence: {(data.get('fence') or {}).get('lines')} line(s), {(data.get('fence') or {}).get('own')} of the engine"
        )
    lines.append("")
    vmt = _load(fetched("measure/vm-trial", "stdout"))
    lines += ["== measure/vm-trial (R12 b) ==", f"  highest need {vmt.get('highest_need')} against {vmt.get('vm_need_that_set_vm_ram_gb')}; above {vmt.get('above')}", ""]  # fmt: skip
    lines += [
        f"== not made, by Max's word (D113): {', '.join(T06A_NOT_MADE)}; the ledger names them not tried ==",
        "",
    ]
    return lines


def measurements_report_t06a(
    fetched: Callable[[str, str], str], values: dict[str, str], repo: Path
) -> list[str]:
    """measurements.txt of stage 1: one table per item, from the fetched outputs (6.3)."""
    lines = [
        "T06a stage 1: the measurements (the plan's 6; every figure from a file of this folder)",
        "",
    ]
    terms = _load(fetched("probe/memory", "stdout"))
    end = _load(fetched("probe/terms-end", "stdout"))
    lines += ["== item 1: the starting state and D105's terms (probe/memory, probe/terms-end) ==",
              f"  H (host as phases 00 to 08 leave it): {terms.get('H')} and at the end {end.get('H')} bytes",
              f"  Q per instance: {terms.get('Q')} and at the end {end.get('Q')}",
              f"  meminfo: {terms.get('meminfo')}",
              f"  RssShmem beside drm-resident (R12 a): {terms.get('shmem_beside_drm')}", ""]  # fmt: skip
    shut = _load(fetched("probe/vm-shutdown", "stdout"))
    lines += ["== the guests' shutdown at T06's reboot (probe/vm-shutdown) ==",
              *(f"  {k}: {v.get('seconds')} s ({v.get('start')} to {v.get('end')})" for k, v in (shut.get("domains") or {}).items()), ""]  # fmt: skip
    journal = _load(fetched("probe/journal-two", "stdout"))
    most, waited = busy_at_once(journal)
    lines += ["== item 2: requests in flight at once (probe/journal-two) ==",
              f"  most tasks busy at once: {most}; launched right after a release while every slot was busy "
              f"(waited, or arrived after it; no line names an arrival): {waited or 'none'}", ""]  # fmt: skip
    lines.append("== item 9: what a VM uses (measure/vm-*) ==")
    for label in ("measure/vm-convert-vault", "measure/vm-convert-studio", "measure/vm-chat-vault",
                  "measure/vm-attach-vault", "measure/vm-chat-studio", "measure/vm-attach-studio"):  # fmt: skip
        d = _load(fetched(label, "stdout"))
        lines.append(f"  {label}: need {d.get('need')}, lowest MemAvailable {d.get('lowest_MemAvailable')} of {d.get('MemTotal')}, "
                     f"SwapTotal {d.get('SwapTotal')}, lowest SwapFree {d.get('lowest_SwapFree')}, largest Q {d.get('largest_Q')}, samples {d.get('samples')}")  # fmt: skip
    lines.append("")
    lines.append("== items 3 and 4: the loads (serve/*) ==")
    for st in STEPS_T06A:
        if not st.label.startswith("serve/") or st.label in (
            "serve/dir",
            "serve/texts",
            "serve/clean",
        ):
            continue
        d = _load(fetched(st.label, "stdout"))
        if not d:
            lines.append(f"  {st.label}: not run")
            continue
        if st.label in ("serve/embed", "serve/rerank"):
            for s in d.get("serves") or []:
                lines.append(f"  {st.label} {s.get('slots')} slot(s) {s.get('cache')}: load {s.get('load_line')}, need {s.get('need')}, "
                             f"peak {(s.get('group') or {}).get('memory.peak')}, work {s.get('work_seconds')} s, against installed {s.get('against_installed')}")  # fmt: skip
            continue
        lines.append(f"  {st.label}: started {d.get('started')}, loaded {d.get('loaded')}, load {d.get('load_line')}, "
                     f"{d.get('load_seconds')} s, need {d.get('need')}, MemAvailable {(d.get('before') or {}).get('MemAvailable')} to "
                     f"{(d.get('with_it') or {}).get('MemAvailable')}, known answer {d.get('known_answer')}, group {d.get('group')}")  # fmt: skip
    lines.append("")
    lines.append("== item 8: the depth (depth/*, depth-probe/*) ==")
    for st in STEPS_T06A:
        if st.label.startswith(("depth/", "depth-probe/")):
            d = (_load(fetched(st.label, "stdout")).get("depth")) or {}
            if not d:
                lines.append(f"  {st.label}: not run")
                continue
            fit = f", fit {d['fit']}" if d.get("fit") else ""
            lines.append(
                f"  {st.label}: status {d.get('status')}, {d.get('seconds')} s, timings {d.get('timings')}{fit}, verdict {d.get('why')}"
            )
    lines.append("")
    lines.append("== item 7: the deviation (ppl/*) ==")
    for st in STEPS_T06A:
        if st.label.startswith("ppl/"):
            d = _load(fetched(st.label, "stdout"))
            if not d:
                lines.append(f"  {st.label}: not run")
                continue
            lines.append(f"  {st.label}: chunk {d.get('chunk')}, result {d.get('result')}, "
                         f"{d.get('final') or d.get('lines')}, group {d.get('group')}")  # fmt: skip
    lines.append("")
    counts = _load(fetched("measure/counts", "stdout"))
    lines += [
        "== the counts of 4.8 (measure/counts): the five texts with the fewest characters per token, per model ==",
        *whole_text_rows(counts),
        "",
    ]
    return lines


def whole_text_rows(counts: dict) -> list[str]:
    rows = []
    texts = counts.get("texts") or {}
    for model in counts.get("models") or []:
        pairs = sorted(
            ((t["characters"] / t[model], name, t["characters"], t[model]) for name, t in texts.items() if t.get(model)),
        )[:5]  # fmt: skip
        rows.append(
            f"  {model}: " + "; ".join(f"{name} {c}/{n} = {r:.4f}" for r, name, c, n in pairs)
        )
    return rows


TASKS: dict[str, tuple[str, str, tuple[Step, ...]]] = {
    "T03": (LIST_HEADER, STEP_TABLE, STEPS),
    "T04": (LIST_HEADER_T04, STEP_TABLE_T04, STEPS_T04),
    "T05": (LIST_HEADER_T05, STEP_TABLE_T05, STEPS_T05),
    "T06": (LIST_HEADER_T06, STEP_TABLE_T06, STEPS_T06),
    "T06a": (LIST_HEADER_T06A, STEP_TABLE_T06A, STEPS_T06A),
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


# A28 point 1: the pull request body holds one line per record; the run folder's file holds every
# record with its command as sent and its expected output, because GitHub refuses a body above
# 65536 characters ("body is too long (maximum is 65536 characters)").
COMMAND_FILE = "onbox-commands.md"
BODY_LIMIT_CHARS = 65536


def command_record_line(number: int, record: dict[str, Any]) -> str:
    """One record as PR #18 had it: number, UTC time, label, attempt, mark, path, exit, status."""
    when = (record.get("time") or "-").replace("T", " ").rstrip("Z")
    exit_ = "-" if record.get("exit") is None else record["exit"]
    path = record.get("path") or record.get("how")
    return (
        f"{number:3} {when} {record['label']} a{record.get('attempt')} {record['mark']} {path} "
        f"exit={exit_} {record.get('status')}"
    )


def command_counts(records: list[dict[str, Any]]) -> str:
    times = sorted(r["time"].replace("T", " ").rstrip("Z") for r in records if r.get("time"))
    reading = sum(1 for r in records if r["mark"] == "read-only")
    span = f"{times[0]} to {times[-1]}" if times else "no time"
    return (
        f"{len(records)} records, {span} UTC; {reading} read-only, {len(records) - reading} writing"
    )


def command_file_text(
    records: list[dict[str, Any]], steps: tuple[Step, ...], task: str, record_sha: str
) -> str:
    """The run folder's file of every on-box command (A28 1 b): for each record in its order the
    body's line, the command as sent with its placeholders, its note, and the expected output from
    the expect line of its step in the task's list. Nothing of the moment enters it, so a second
    generation from the same record gives the same bytes."""
    expects = {s.label: s.expect for s in steps}
    lines = [
        f"# Every on-box command of {task}",
        "",
        f"Generated by `python3 scripts/dev_install.py --task {task} --command-file <run folder>` "
        f"from the run folder's `commands.jsonl` (sha256 {record_sha}). Per record: the line the "
        "pull request body has (number, UTC time, label, attempt, mark, path, exit code with `-` "
        "for a step that asks Max, status), the command as sent with its placeholders, the note "
        "of a repeated step, and the expected output: the expect line of the step of that label "
        f"in the {task} list of `scripts/dev_install.py` (`--list --task {task}`).",
        "",
        command_counts(records) + ".",
        "",
        "```",
    ]
    for number, record in enumerate(records, 1):
        lines.append(command_record_line(number, record))
        lines.append(f"      $ {record['command']}")
        if record.get("note"):
            lines.append(f"      note: {record['note']}")
        expect = expects.get(record["label"])
        lines.append(
            f"      expect: {expect}"
            if expect
            else f"      expect: none, no step of this label in the {task} list"
        )
    lines += ["```", ""]
    return "\n".join(lines)


def write_command_file(run_dir: Path, task: str) -> str:
    """Write the file into ``run_dir`` and return the body's section: the counts, one line per
    record, and the sentence that names the file by path, sha256, size and record count."""
    raw = (run_dir / "commands.jsonl").read_bytes()
    records = [json.loads(x) for x in raw.decode().splitlines() if x.strip()]
    text = command_file_text(records, TASKS[task][2], task, hashlib.sha256(raw).hexdigest())
    data = text.encode()
    target = run_dir / COMMAND_FILE
    target.write_bytes(data)
    body = [command_counts(records) + ".", "", "```"]
    body += [command_record_line(n, r) for n, r in enumerate(records, 1)]
    body += [
        "```",
        "",
        f"Each command as sent and its expected output stand in `{target.as_posix()}` (sha256 "
        f"{hashlib.sha256(data).hexdigest()}, {len(data)} bytes, {len(records)} records): with "
        f"them the list is {len(text)} characters long, and GitHub refuses a body above "
        f"{BODY_LIMIT_CHARS} characters.",
    ]
    return "\n".join(body)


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


def _vault_ssh() -> str:
    """R58 point 6: the host's usual way into the Vault (``kvm.ssh_argv``: its options, its login
    key and its known-hosts file, the VM's login and address), without the command; filled on the
    qube's side from defaults.py, so that no address stands in the list. The record keeps the
    command as sent, with the Vault's address from the default VM subnet."""
    argv = kvm.ssh_argv(
        kvm.vm("vault"),
        "",
        key=vmimage.login_key(),
        known_hosts=str(vmimage.known_hosts(Path(STATE))),
    )
    return shlex.join(argv[1:-1])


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
    # T06a
    "@W@": T06A_W,
    "@CHAT@": CHAT_UNITS,
    "@CHATSTART@": CHAT_START,
    "@PORTS@": PORT_SOCKETS,
    # R58 point 6: the host's usual way into the Vault and the stack's compose prefix
    "@VAULTSSH@": _vault_ssh(),
    "@COMPOSE@": stacks.compose_command(),
}


def fill(command: str, values: dict[str, str]) -> str:
    # The longer names first, so that @BSOCKETS@ is not read as @B@ followed by "SOCKETS@".
    for key, value in sorted(PLACEHOLDERS.items(), key=lambda kv: -len(kv[0])):
        command = command.replace(key, value)
    for key in (
        "LAN",
        "WAN",
        "UNIT",
        "SINCE",
        "L",
        "CORES",
        "RUNSTART",
        "RUN2START",
        "KASTART",
        "SLOTSK",
        "STAGESTART",
        "TRIALSTART",
    ):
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
    if task in ("T04", "T05", "T06", "T06a"):
        commands["engine"] = f"{BOX} show engine"
    if task in ("T05", "T06", "T06a"):
        commands["kvm"] = f"{BOX} show kvm"
    if task in ("T06", "T06a"):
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
        note: str | None = None,
        out_root: Path = RUNS,
        fetched: Path | None = None,
        clock: Callable[[], dt.datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        say: Callable[[str], None] = print,
        home: str | None = None,
        repo: Path = REPO,
        stage: int | None = None,
    ) -> None:
        if task not in TASKS:
            raise ValueError(f"unknown task {task!r}")
        self.task = task
        self.steps = TASKS[task][2]
        self.by_label = {s.label: s for s in self.steps}
        if task == "T06a":
            if stage not in (1, 2):
                raise ValueError("T06a runs with --stage 1 or --stage 2")
            self.steps = tuple(s for s in self.steps if stage_of(s) == stage)
        self.stage = stage
        self.aliases = {"router": host, "lan": lan_host, "unlock": unlock_host}
        self.runner = runner
        self.unlock_key = unlock_key
        self.wifi_file = wifi_file
        self.max_file = max_file
        self.note = note  # with --only: why the step runs again, on its record line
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
        notes = [n for n in (self.note if self.only_mode else None, note) if n]
        if notes:
            entry["note"] = "; ".join(notes)
        with (self.out / "commands.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")

    def names(self) -> dict[str, Any]:
        names: dict[str, Any] = {
            "login": self.values.get("USER"),
            "host": self.values.get("HOST"),
            "home": self.home,
        }
        if self.task in ("T05", "T06", "T06a"):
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
                if st.how in ("ask", "max") or st.label in ("wait/unlock", "wait/unlock-s2"):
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
        if st.task == "T06a" and self.stage == 1 and "STAGESTART" not in self.values:
            self.values["STAGESTART"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
        if st.task == "T06a" and st.label == T06A_FIRST_TRIAL and "TRIALSTART" not in self.values:
            self.values["TRIALSTART"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
        if st.task == "T06a" and st.label == "run/all-s2":
            self.values["RUNSTART"] = self.clock().strftime("%Y-%m-%d %H:%M:%S UTC")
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
            elif st.task == "T06a" and st.label == "max/look":
                self.say(
                    "Max: block L from the thread, in the Vault alone on fast; write your report "
                    "into a file, then --resume --max-file <file>"
                )
            elif st.task == "T06a":
                self.say(
                    f"Max: {st.command} (the session gives the block in the chat); write what the "
                    "step asks into a file, then --resume --max-file <file>"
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
        if st.label == "wait/lan-s2":
            self.wait_lan_measured(st, attempt)
            return
        if st.phase is not None:
            self.run_phase(st, attempt)
            return
        if st.cell is not None:
            self.run_cell(st, attempt)
            return
        if st.task == "T06a" and long_kind(st) is not None:
            self.run_long(st, attempt)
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
        summary = self.summary_of(st, result)
        self.record(
            st, attempt, command, result.returncode, result.duration, outputs, status, summary
        )
        if result.returncode == 255 and 255 not in codes:
            if st.label == "probe/connect":
                raise Stop("the box does not answer over " + self.aliases[self.how(st)], 1)
            raise Stop(f"{st.label}: the connection was lost; run --resume", 5)
        if status != "done":
            raise Stop(f"{st.label} exited {result.returncode}; expected {codes}")
        self.after(st, result)

    def summary_of(self, st: Step, result: Result) -> str | None:
        """What the driver prints of a step's output and acts on, kept on its record line too."""
        if st.task == "T06a" and st.label == "probe/journal-two" and result.returncode == 0:
            return journal_summary(result.stdout.decode("utf-8", "replace"))[2]
        return None

    def stdin_for(self, st: Step) -> bytes | IO[bytes] | None:
        kind = STDIN_STEPS.get(st.label)
        if kind == "archive":
            return self.archive()[0]
        if kind == "unlock key":
            if self.unlock_key is None:
                raise Stop("config/write needs --unlock-key", 2)
            return self.key_line().encode() + b"\n"
        if kind == "texts":
            return tar_of(t06a_texts(self.repo, self.local))
        if kind == "restart window":
            return fill(restart_window_script(), self.values).encode()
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
        if st.label in ("probe/id", "probe/id-s2"):
            m = re.search(r"uid=\d+\(([^)]+)\)", text)
            if m:
                self.values["USER"] = m.group(1)
        elif st.label in ("probe/hostname", "probe/hostname-s2") and text.strip():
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
        elif st.label in (
            "probe/tree",
            "probe/tree-d92",
            "probe/tree-r18",
            "probe/tree-s1",
            "probe/tree-s2",
            "probe/tree-p0",
        ):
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
        elif st.task == "T06a":
            self.after_t06a(st, text)

    def after_t06a(self, st: Step, text: str) -> None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if st.label in (
            *T06A_AFTER_BOOT,
            *T06A_A20,
            "probe/swap-s2",
            "probe/terms-after-trial",
        ) or st.label.startswith("trial/"):
            data = _json_or_none(text) or {}
            kernel = data.get("kernel")
            self.say(f"{st.label}: on {kernel}")
            if st.label.startswith("trial/"):
                self.say(
                    f"  {counts_text(trial_counts(data.get('kind') or '', data.get('result') or {}))}"
                )
            if kernel != T06A_KERNEL:
                raise Stop(
                    f"{st.label}: the output names the kernel {kernel}, not {T06A_KERNEL} (A18)"
                )
        if st.label in T06A_A20:
            for line in a20_summary(st.label, _json_or_none(text) or {}):
                self.say(line)
        if st.label == "probe/rate-product":
            why = rate_stop(_json_or_none(text) or {})
            if why:
                raise Stop(f"probe/rate-product: {why} (R42 f 6)")
        if st.label in A22_READINGS:
            for line in a22_reading(st.label, text):
                self.say(line)
            why = a22_stop(st.label, text)
            if why:
                raise Stop(f"{st.label}: {why}")
        if st.label in ("probe/terms-s2", "probe/after-boot-terms"):
            for name, row in ((_json_or_none(text) or {}).get("entries") or {}).items():
                self.say(f"  {name}: anonymous {row.get('anonymous')}, device {row.get('device')}"
                         f" ({row.get('read')}){'; ' + row['stop'] if row.get('stop') else ''}")  # fmt: skip
        if st.label == "probe/terms-after-trial":
            readings = {
                k: _load(self.fetched_text(k, "stdout"))
                for k in ("probe/terms-s2", "probe/after-boot-terms")
            }
            now = _json_or_none(text) or {}
            self.say(
                f"{st.label}: H {now.get('H')}; before the reboot {readings['probe/terms-s2'].get('H')}, after the boot {readings['probe/after-boot-terms'].get('H')}"
            )
            self.say(
                f"  Q {now.get('Q')}; before {readings['probe/terms-s2'].get('Q')}, after the boot {readings['probe/after-boot-terms'].get('Q')}"
            )
            for name, row in (now.get("entries") or {}).items():
                was = [
                    (r.get("entries") or {}).get(name, {}).get("need_as_built")
                    for r in readings.values()
                ]
                self.say(
                    f"  {name}: need {row.get('need_as_built')}; before {was[0]}, after the boot {was[1]}; n again {row.get('n_again')}"
                )
        if st.label == "probe/after-boot-terms":
            before = _load(self.fetched_text("probe/terms-s2", "stdout"))
            now = _json_or_none(text) or {}
            self.say(f"{st.label}: H {now.get('H')} beside {before.get('H')} before the reboot; "
                     f"Q {now.get('Q')} beside {before.get('Q')}")  # fmt: skip
            for name, row in (now.get("entries") or {}).items():
                was = (before.get("entries") or {}).get(name) or {}
                self.say(f"  {name}: need {row.get('need_as_built')} beside {was.get('need_as_built')}; "
                         f"n {row.get('n')}, again {row.get('n_again')} ({'now' if name in (now.get('loaded_now') or []) else 'phase 05'})")  # fmt: skip
        if st.label == "probe/after-boot-units":
            kernel = lines[-1] if lines else None
            self.say(f"{st.label}: on {kernel}")
            if kernel != T06A_KERNEL:
                raise Stop(f"{st.label}: the running kernel is {kernel}, not {T06A_KERNEL} (A18)")
            lines = lines[:-1]
        if st.label in ("probe/units", "probe/units-s2", "probe/after-boot-units"):
            odd = [line for line in lines if line not in ("active", "enabled")]
            if odd:
                raise Stop(f"{st.label}: not every unit is active and enabled: {odd}")
        elif st.label == "dry/all-s2":
            why = dry_verdict_t06a(text)
            if why:
                raise Stop(f"dry/all-s2: {why}; run/06-s2 waits for the thread")
        elif st.label == "dry/all-a22":
            why, named = dry_verdict_a22(text)
            for line in named:
                self.say(f"dry/all-a22: {line}")
            if why:
                raise Stop(f"dry/all-a22: {why}; run/all-a22 waits for the thread")
        elif st.label == "dry/all-a26":
            why, named = dry_verdict_a26(text)
            for line in named:
                self.say(f"dry/all-a26: {line}")
            if why:
                raise Stop(f"dry/all-a26: {why}; run/all-a26 waits for the thread")
        elif st.label == "dry/all-r58":
            why, named = dry_verdict_r58(text)
            for line in named:
                self.say(f"dry/all-r58: {line}")
            if why:
                raise Stop(f"dry/all-r58: {why}; run/all-r58 waits for the thread")
        elif st.label in ("probe/pending-r59", "probe/pending-again-r59"):
            why, named = pending_verdict_r59(text)
            for line in named:
                self.say(f"{st.label}: {line}")
            if why:
                nxt = "run/all-r58" if st.label == "probe/pending-r59" else "run/all-again-r58"
                raise Stop(f"{st.label}: {why}; {nxt} waits for the thread (R59 point 3)")
        elif st.label == "probe/file-streams-r57":
            why, summary = file_streams_verdict(text)
            for line in summary:
                self.say(f"{st.label}: {line}")
            if why:
                raise Stop(f"{st.label}: {why} (R58 point 6)")
        elif st.label in ("probe/marks-before-s2", "probe/marks-before2", "probe/marks-before-a26",
                          "probe/marks-before-r58"):  # fmt: skip
            self.values["STACK_MARKS_S2"] = text
            if st.label == "probe/marks-before-r58":
                was = _json_or_none(self.fetched_text("probe/marks-after-a26")) or {}
                why = engine_times_verdict_r59(was, _json_or_none(text) or {})
                if why:
                    raise Stop(f"{st.label}: {why} (R59 point 2)")
        elif st.label in ("probe/marks-after2", "probe/marks-after-a26", "probe/marks-after-r58"):
            before = _json_or_none(self.values.get("STACK_MARKS_S2", "")) or {}
            after = _json_or_none(text) or {}
            for part in ("stack", "users_files", "secrets", "units", "definitions", "engine_times"):
                if before.get(part) != after.get(part):
                    raise Stop(
                        f"{st.label}: the further invocation changed the {part} (acceptance 12)"
                    )
            why = marks_differ(json.dumps(before.get("kvm")), json.dumps(after.get("kvm")))
            if why:
                raise Stop(f"{st.label}: {why}")
        elif st.label == "probe/look-journal-s2":
            most, _waited, summary = journal_summary(text)
            named = f"; above K = {engine.SLOTS}, named, not a stop" if most > engine.SLOTS else ""
            self.say(f"{st.label}: {summary}; K = {engine.SLOTS}{named}")
        elif st.label == "probe/engine-times-before":
            self.values["ENGINE_TIMES"] = text.strip()
        elif st.label == "probe/engine-times-after":

            def small(block: str) -> list[str]:
                parts = block.split("\n\n")
                return [p for p in parts if "embed" in p or "rerank" in p]

            if small(text.strip()) != small(self.values.get("ENGINE_TIMES", "")):
                raise Stop(f"{st.label}: an embedding or reranker server was restarted in stage 1")
        elif st.label in ("probe/stopped", "probe/stopped-p0"):
            if lines[:1] != ["inactive"] or lines[1:3] != ["active", "active"]:
                raise Stop(f"{st.label}: the router is not stopped or a small server is not active")
        elif st.label == "probe/journal-two":
            most, _waited, summary = journal_summary(text)
            self.values["SLOTSK"] = str(max(1, most))
            self.say(f"probe/journal-two: {summary}; @SLOTSK@ = {self.values['SLOTSK']}")

    def run_long(self, st: Step, attempt: int) -> None:
        """A long step; one that turns the kernel's request timeout off (A9, point 3) has it
        written back and read back whenever it ends, a stop included."""
        if GPU_LIMIT_OFF not in st.command:
            self._run_long(st, attempt)
            return
        try:
            self._run_long(st, attempt)
        except BaseException as exc:
            self.gpu_limit_back(st, attempt, exc)
            raise
        self.gpu_limit_back(st, attempt, None)

    def gpu_limit_back(self, st: Step, attempt: int, before: BaseException | None) -> None:
        """A9, point 3: the device's request timeout written back and read back; a read-back
        other than the device's value stops the driver, and that is said before anything else."""
        command = f"{BOX} measure gpu-limit --set {T06A_GPU_LIMIT_MS}"
        res = self.ssh("lan", command)
        outputs = self.write(st, attempt, "limit-back", res.stdout)
        data = _json_or_none(res.stdout.decode("utf-8", "replace")) or {}
        back = data.get("read_back")
        self.record(st, attempt, command, res.returncode, res.duration, outputs,
                    f"the device's request timeout written back; read back {back}")  # fmt: skip
        if res.returncode != 0 or data.get("pass") is not True:
            then = f"; before it: {before}" if before is not None else ""
            raise Stop(
                f"{st.label}: the device's request timeout reads {back} after the write-back, "
                f"not {T06A_GPU_LIMIT_MS} (exit {res.returncode}){then}"
            )
        self.say(
            f"{st.label}: the device's request timeout written back and read back: {T06A_GPU_LIMIT_MS}"
        )

    def _run_long(self, st: Step, attempt: int) -> None:
        """A long step of T06a (the plan's 6.2): a transient unit on the box, polled; nothing of
        it is ended by the driver. Unmeasured steps stop only when their work counters do not
        grow between two polls; a step with a measured duration stops past it. Either stop
        leaves the step running, and --resume re-attaches."""
        kind = long_kind(st)
        try:
            filled = fill(st.command, self.values)
        except KeyError as exc:
            raise Stop(f"{st.label}: {exc.args[0]}") from None
        prior = self.state.setdefault("units", {}).get(st.label)
        fields = (
            self.unit_fields("lan", f"symbiont-t06a-{prior['name']}")
            if prior and not prior.get("taken")
            else None
        )
        if prior and self.still_running(fields):
            name, attempt = prior["name"], prior["attempt"]
            self.state["attempts"][st.label] = attempt
            self.say(f"re-attached to {name}, which still runs")
        elif prior and self.ended(fields):
            # A5, point 3: a step left running that has ended since is not run again; its
            # result is that of the unit that ran, under the same label and attempt.
            name, attempt = prior["name"], prior["attempt"]
            self.state["attempts"][st.label] = attempt
            self.say(f"re-attached to {name}, which has ended; its result is taken")
        elif prior and not prior.get("taken"):
            state = f"{(fields or {}).get('ActiveState')}/{(fields or {}).get('SubState')}"
            raise Stop(
                f"{st.label}: the unit of attempt {prior['attempt']} ({prior['name']}) reads {state}: "
                "neither running nor ended, its result not taken; not started again (D96)"
            )
        else:
            command, name = long_command(st, attempt, filled)
            started = self.ssh("lan", command)
            self.record(st, attempt, command, started.returncode, started.duration, {},
                        "started" if started.returncode == 0 else "failed")  # fmt: skip
            if started.returncode != 0:
                raise Stop(f"{st.label}: its unit did not start (exit {started.returncode})")
            self.state["units"][st.label] = {"name": name, "attempt": attempt}
            self.save()
        model = st.command.split()[3] if len(st.command.split()) > 3 else ""
        if st.label.startswith(("serve/", "depth/")) and model in T06A_AT_8192:
            self.say(
                f"{st.label}: the known answer of {model} at 8192 took {T06A_AT_8192[model]} (printed, no limit; R5)"
            )
        if st.label in T06A_RATE_REPORTS:
            self.say(f"{st.label}: {T06A_RATE_REPORTS[st.label]} (reports; no wait is set, A20)")
        measured = T06A_MEASURED.get(st.label)
        target = f" {st.command.split()[3]}" if kind.startswith("vm-") else ""
        began = self.monotonic()
        last: dict | None = None
        last_line = None
        unaccounted: set[str] = set()
        kernel_seen = 0
        polled = f"{BOX} measure progress{target} --run {name} --kind {kind}"
        while True:
            res = self.ssh("lan", polled, timeout=120)
            prog = _json_or_none(res.stdout.decode("utf-8", "replace")) or {}
            unit = prog.get("unit") or {}
            elapsed = self.monotonic() - began
            kernel = prog.get("kernel_for_the_pid")
            if isinstance(kernel, int) and kernel > kernel_seen:
                self.say(
                    f"{st.label}: {kernel} kernel line(s) name the serve's pid after {elapsed:.0f} s "
                    "(reported at the poll; the run goes on, A9)"
                )
                kernel_seen = kernel
            if not self.still_running(unit) and unit:
                break
            trial = prog.get("trial") or {}
            if trial.get("fence_own"):
                self.left_running(
                    st, attempt, polled, elapsed, last, prog, "a fence line of the engine"
                )
                raise Stop(
                    f"{st.label}: {trial['fence_own']} kernel fence line(s) name an engine process "
                    f"after {elapsed:.0f} s (addendum 1 f): {trial.get('fence_own_lines')}; the "
                    "request is left running (D96), --resume re-attaches"
                )
            if trial.get("stops"):
                self.left_running(
                    st, attempt, polled, elapsed, last, prog, "; ".join(trial["stops"])
                )
                raise Stop(
                    f"{st.label}: {'; '.join(trial['stops'])}, after {elapsed:.0f} s; the request is "
                    "left running (D96), --resume re-attaches"
                )
            if measured and elapsed > measured[0]:
                self.left_running(
                    st, attempt, polled, elapsed, last, prog, "past its measured duration"
                )
                raise Stop(
                    f"{st.label}: runs {elapsed:.0f} s, longer than its measured {measured[0]} s "
                    f"({measured[1]}); seen: {prog.get('latest')}; left running, --resume re-attaches"
                )
            line = prog.get("progress_line")
            if line and line != last_line:
                self.say(f"{st.label}: {projected_end(line, elapsed) or line}")
                last_line = line
            for u in not_accounted(prog):
                if u not in unaccounted:
                    self.say(
                        f"{st.label}: {u}: bytes read: not accounted (its cgroup has no io.stat); "
                        "no part of the verdict"
                    )
                    unaccounted.add(u)
            blind = unreadable_cpu(prog)
            if blind:
                self.left_running(st, attempt, polled, elapsed, last, prog, "cpu.stat not readable")
                raise Stop(
                    f"{st.label}: the CPU counter of {', '.join(blind)} (its cgroup's cpu.stat) cannot "
                    f"be read while it runs, after {elapsed:.0f} s: neither a hang nor a pass; the step "
                    "is left running (D96), --resume re-attaches"
                )
            if (
                not measured
                and last is not None
                and not counters_grew(last, prog, prog.get("idle_growth_usec"))
            ):
                self.left_running(st, attempt, polled, elapsed, last, prog, "no work counter grew")
                raise Stop(
                    f"{st.label}: no work counter grew between two polls after {elapsed:.0f} s "
                    f"(counters {prog.get('counters')}); the step is left running (D96), --resume re-attaches"
                )
            last = prog if prog else last
            self.sleep(POLL_S)
        fetched = self.ssh("lan", f"{BOX} measure fetch --run {name}")
        errors = self.ssh("lan", f"{BOX} run -- cat {T06A_W}/{name}.err")
        outputs = self.write(st, attempt, "stdout", fetched.stdout, extension="json")
        outputs |= self.write(st, attempt, "stderr", errors.stdout)
        code = int(unit.get("ExecMainStatus", "-1") or -1)
        self.record(st, attempt, poll_command(f"symbiont-t06a-{name}"), code, round(self.monotonic() - began, 1),
                    outputs, "done" if code == 0 else "failed", unit_run_note(unit))  # fmt: skip
        # Taken after its record line: a fetch that is lost on the way is taken again at --resume.
        self.state["units"][st.label]["taken"] = True
        self.save()
        if code != 0:
            raise Stop(f"{st.label}: exit {code}; its result is in the run folder")
        self.after_t06a(st, fetched.stdout.decode("utf-8", "replace"))

    def left_running(
        self,
        st: Step,
        attempt: int,
        polled: str,
        elapsed: float,
        last: dict | None,
        prog: dict,
        why: str,
    ) -> None:
        """A long step stopped and left running: the record keeps the stop with the command it
        polled and the two polls it stands on (A5, point 3)."""
        polls = json.dumps({"before": last, "after": prog}, indent=1, sort_keys=True).encode()
        outputs = self.write(st, attempt, "polls", polls)
        self.record(st, attempt, polled, 3, elapsed, outputs, f"stopped: {why}; left running")

    @staticmethod
    def ended(fields: dict[str, str] | None) -> bool:
        """A unit of a long step that ran and ended: active and exited (RemainAfterExit) or
        failed; a unit that is gone is neither."""
        return bool(fields) and (
            (fields.get("ActiveState") == "active" and fields.get("SubState") == "exited")
            or fields.get("ActiveState") == "failed"
        )

    def local_max_report_t06a(self, st: Step, attempt: int) -> None:
        """Max's report of his step (block S1), from --max-file, with its sha256."""
        if self.max_file is None or not self.max_file.exists():
            raise Stop(f"{st.label} needs --max-file with Max's report", 2)
        raw = self.max_file.read_text(encoding="utf-8")
        text = redact_text(raw, **self.names())
        name = "max-step-1.txt" if st.label.endswith("-1") else "max-step-2.txt"
        note = None
        if self.stage == 1:
            # Stage 1's window of the journal starts at the box's clock that Max read just before
            # he pressed Enter (line 1 of his file), not at the moment the step was reached.
            since = date_line_utc((raw.splitlines() or [""])[0])
            if since is None:
                raise Stop(f"{st.label}: line 1 of Max's file is not a line of date -u; @SINCE@ needs it", 2)  # fmt: skip
            self.values["SINCE"] = since
            start = self.values.get("STAGESTART")
            note = f"@SINCE@ = {since}, line 1 of Max's file (the box's clock as he pressed Enter)"
            if start and since < start:
                note += f"; his chats precede the stage's first step ({start})"
        outputs = self.write_local(st, attempt, name, text.splitlines())
        self.record(st, attempt, "max-report-t06a", 0, 0.0, outputs, "done", note)

    def local_void_boot0(self, st: Step, attempt: int) -> None:
        """R42 g: the readings of boot 0 before the router's start at 05:12:36 (addendum 3,
        section 7) named void, with their labels and attempts; the readings after A22's boot
        replace them."""
        path = self.out / "commands.jsonl"
        records = [json.loads(line) for line in (path.read_text(encoding="utf-8").splitlines()
                   if path.exists() else []) if line.strip()]  # fmt: skip
        lines = ["Void (R42 g): boot 0's readings before the router's start at 2026-11-25 05:12:36 "
                 "UTC, while the router's device filter left out /dev/dri/renderD128 "
                 "(probe-boot-order.txt, addendum 3 section 1); replaced by the readings after A22's boot."]  # fmt: skip
        for r in records:
            if (
                r.get("label") in T06A_VOID_BOOT0
                and "2026-11-25T02:40:36Z" <= r.get("time", "") <= "2026-11-25T05:12:36Z"
            ):
                lines.append(f"void: {r['label']} attempt {r.get('attempt')} at {r['time']}, exit {r.get('exit')}, "
                             f"outputs {sorted(r.get('outputs') or {})}")  # fmt: skip
        lines.append(
            "void: A20 II.4's 7.0.0-44 column (measure/known-answers-s2 attempt 2's seconds)"
        )
        outputs = self.write_local(st, attempt, "void-boot0.txt", lines)
        self.record(st, attempt, "void-boot0", 0, 0.0, outputs, "done")

    def local_measurements_t06a_s2(self, st: Step, attempt: int) -> None:
        def fetched(label: str, part: str = "stdout", attempt: int | None = None) -> str:
            return self.fetched_text(label, part, attempt)

        path = self.out / "commands.jsonl"
        records = [
            json.loads(line)
            for line in (path.read_text(encoding="utf-8").splitlines() if path.exists() else [])
            if line.strip()
        ]
        lines = measurements_report_t06a_s2(fetched, records)
        outputs = self.write_local(st, attempt, "measurements-s2.txt", lines)
        self.record(st, attempt, "measurements-s2", 0, 0.0, outputs, "done")

    def local_measurements_t06a(self, st: Step, attempt: int) -> None:
        def fetched(label: str, part: str = "stdout") -> str:
            return self.fetched_text(label, part)

        lines = measurements_report_t06a(fetched, self.values, REPO)
        outputs = self.write_local(st, attempt, "measurements.txt", lines)
        self.record(st, attempt, "measurements", 0, 0.0, outputs, "done")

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
        fields = self.unit_fields(how, prior["unit"]) if prior and "unit" in prior else None
        if prior and "unit" in prior and self.still_running(fields):
            # --resume after a lost connection: the run goes on on the box; poll it again.
            unit, since, attempt = prior["unit"], prior["since"], prior["attempt"]
            self.state["attempts"][st.label] = attempt
            self.values["UNIT"] = unit
            self.say(f"re-attached to {unit}, which still runs")
        elif (
            st.task == "T06a"
            and prior
            and "unit" in prior
            and not prior.get("taken")
            and self.ended(fields)
        ):
            # a run left running at a stop that has ended since: its result is taken, it is not
            # run again (as a long step's, A5 point 3)
            unit, since, attempt = prior["unit"], prior["since"], prior["attempt"]
            self.state["attempts"][st.label] = attempt
            self.values["UNIT"] = unit
            self.say(f"re-attached to {unit}, which has ended; its result is taken")
        else:
            prefix = {"T04": "t04-", "T05": "t05-", "T06": "t06-", "T06a": "t06a-"}.get(st.task, "")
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
            if st.task in ("T04", "T05", "T06", "T06a"):
                self.state["units"][st.label] = {"unit": unit, "since": since, "attempt": attempt}
                self.save()
        limit = {"T04": LONG_RUN_LIMIT_S, "T05": T05_RUN_LIMIT_S, "T06": T06_RUN_LIMIT_S}.get(
            st.task
        )
        measured = T06A_RUN_WAITS.get(st.label) if st.task == "T06a" else None
        polled_from = self.monotonic()
        late: list[str] = []
        if measured:
            status, late = self.follow_run(st, attempt, unit, how, since)
        else:
            status = self.poll(st, unit, how, limit=limit)
        waited = round(self.monotonic() - polled_from, 1)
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
        note = None
        if measured:
            beside = sums_beside(st.label, events)
            for line in beside:
                self.say(line)
            note = "; ".join([beside[0], *late])
        self.record(
            st,
            attempt,
            poll_command(unit),
            code,
            waited if measured else 0.0,
            outputs,
            "done" if verdict is None else "failed",
            note,
        )
        self.take_values(st, fetched, events)
        if st.task == "T06a" and st.label in self.state["units"]:
            self.state["units"][st.label]["taken"] = True
            self.save()
        if st.task == "T06a" and (st.label in T06A_RUN_WAITS or st.label in R59_RUNS):
            finals = {e["phase"]: e for e in events
                      if e.get("step") is None and e.get("status") in ("done", "failed")}  # fmt: skip
            if "01_base" in finals:
                again = st.label == "run/all-again-s2"
                self.say(
                    f"{st.label}: {phase01_upgrades(finals['01_base'], again)[1]} (A16 point 1)"
                )
        if verdict is not None:
            raise Stop(f"{st.label}: {verdict}")

    def follow_run(
        self, st: Step, attempt: int, unit: str, how: str, since: int
    ) -> tuple[dict[str, str], list[str]]:
        """A16 point 2, A17: an installer run followed by its unit's and the engine's three
        units' work counters and by its progress events, polled every POLL_S. Each wait the
        installer reports past its measured duration is printed; at the poll that sees it, a
        step that has ended is a late completion (recorded, and the following goes on), a step
        still open is a wait that ran out (D96: the driver stops following, the unit runs on).
        6.2's stop (no new event, no counter moved over two polls) applies outside the steps
        whose work is in a guest, where no counter is read."""
        polled = f"{BOX} measure progress --run {unit} --kind install"
        known = set((self.state["units"].get(st.label) or {}).get("reported") or [])
        self.say(
            f"{st.label}: followed by the work counters of {unit} and the engine's three units and "
            f"by its progress events, polled every {POLL_S:.0f} s (POLL_S; A17)"
        )
        began = self.monotonic()
        line, events, late = since, [], []
        open_reports: list[tuple[int, int, dict[str, Any]]] = []  # (line, place in events, report)
        last: dict | None = None
        said_guest: set = set()
        silent_since: float | None = None
        while True:
            res = self.ssh(how, poll_command(unit), timeout=60)
            if res.returncode != 0:
                now = self.monotonic()
                silent_since = silent_since if silent_since is not None else now
                if now - silent_since >= LOST_AFTER_S:
                    raise Stop(
                        f"{st.label}: the box answered no poll for {LOST_AFTER_S:.0f} s; {unit} is left running"
                    )
                self.sleep(POLL_S)
                continue
            silent_since = None
            fields = dict(x.split("=", 1) for x in res.stdout.decode().splitlines() if "=" in x)
            ended = fields.get("SubState") not in ("running", "start") and fields.get(
                "ActiveState"
            ) not in ("activating", "reloading")
            got = self.ssh(how, f"{BOX} show progress --from {line}", timeout=120)
            new = [
                e
                for e in (
                    _json_or_none(x) for x in got.stdout.decode("utf-8", "replace").splitlines()
                )
                if isinstance(e, dict)
            ]
            for event in new:
                index = line
                line += 1
                events.append(event)
                if wait_report(event):
                    self.say(
                        f"{st.label}: the installer reports: {event.get('phase')} {event.get('step')}: {event.get('msg')}"
                    )
                    open_reports.append((index, len(events) - 1, event))
            elapsed = self.monotonic() - began
            for entry in list(open_reports):
                index, place, report = entry
                end = report_end(report, events[place + 1 :])
                if end is not None or ended:
                    late.append(late_completion(report, end or (events[-1] if events else None)))
                    self.say(
                        f"{st.label}: {late[-1]} (A17 point 3 a: recorded, the following goes on)"
                    )
                    open_reports.remove(entry)
                elif index not in known:
                    data = report.get("data") or {}
                    prog = (
                        _json_or_none(
                            self.ssh(how, polled, timeout=120).stdout.decode("utf-8", "replace")
                        )
                        or {}
                    )
                    self.state["units"].setdefault(st.label, {})["reported"] = sorted(
                        known | {index}
                    )
                    self.save()
                    self.left_running(
                        st, attempt, polled, elapsed, last, prog, "a wait of the installer ran out"
                    )
                    raise Stop(
                        f"{st.label}: a wait of the installer ran out (D96): {data.get('waiting_for')}, past its "
                        f"measured {data.get('measured_s')} s, still open at the poll after {elapsed:.0f} s of "
                        f"following; the last events: {[(e.get('phase'), e.get('step'), e.get('status'), (e.get('msg') or '')[:80]) for e in events[-3:]]}; "
                        f"the counters: {prog.get('counters')}; {unit} runs on, --resume re-attaches on the thread's word"
                    )  # fmt: skip
            if ended:
                return fields, late
            prog = (
                _json_or_none(self.ssh(how, polled, timeout=120).stdout.decode("utf-8", "replace"))
                or {}
            )
            current = (events[-1].get("phase"), events[-1].get("step")) if events else (None, None)
            if guest_side(*current):
                if current not in said_guest:
                    self.say(
                        f"{st.label}: {current[0]} {current[1]}: the work is in the guest: no counter is read (A17 point 2)"
                    )
                    said_guest.add(current)
                last = None
            else:
                if last is not None and not new and not counters_grew(last, prog):
                    self.left_running(
                        st,
                        attempt,
                        polled,
                        elapsed,
                        last,
                        prog,
                        "no new event and no counter moved",
                    )
                    raise Stop(
                        f"{st.label}: no new event and no work counter of {unit} or the engine's units moved over "
                        f"two polls ({POLL_S:.0f} s) after {elapsed:.0f} s, at {current[0]} {current[1]} (6.2); "
                        f"{unit} is left running, --resume re-attaches"
                    )  # fmt: skip
                last = prog
            self.sleep(POLL_S)

    def poll(
        self,
        st: Step,
        unit: str,
        how: str,
        limit: float | None = None,
        measured: tuple[float, str] | None = None,
    ) -> dict[str, str]:
        cmd = poll_command(unit)
        silent_since: float | None = None
        began = self.monotonic()
        deadline = began + limit if limit is not None else None
        seen: dict[str, str] = {}
        while True:
            if deadline is not None and self.monotonic() >= deadline:
                if measured is not None:
                    # D96: reported, not handled; R30 h's sum with its locator
                    raise Stop(
                        f"{st.label}: waited for {unit} {self.monotonic() - began:.1f} s, past the "
                        f"sum of its parts' measured durations, {measured[0]} s ({measured[1]}); "
                        f"seen: {seen or 'no answer'}; it is left running, --resume re-attaches to it"
                    )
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
            seen = fields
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

    def wait_lan_measured(self, st: Step, attempt: int) -> None:
        """Stage 2 (the plan's 7): the LAN after the unlock compared with T06's record; past it,
        a stop and a report of what was seen (D96)."""
        measured, where = T06A_LAN_WAIT
        began = self.monotonic()
        while True:
            res = self.ssh("lan", st.command, timeout=30)
            elapsed = self.monotonic() - began
            if res.returncode == 0:
                kernel = res.stdout.decode("utf-8", "replace").strip()
                outputs = self.write(st, attempt, "stdout", res.stdout)
                self.record(st, attempt, st.command, 0, res.duration, outputs, "done",
                            f"answered after {elapsed:.1f} s; T06's record {measured} s ({where}); "
                            f"the running kernel {kernel}")  # fmt: skip
                self.say(f"{st.label}: the box runs {kernel}")
                if kernel != T06A_KERNEL:
                    raise Stop(
                        f"{st.label}: the running kernel is {kernel}, not {T06A_KERNEL} (A18 point 4 a); no entry of the boot loader is chosen by hand"
                    )
                return
            if elapsed > measured:
                self.record(st, attempt, st.command, res.returncode, round(elapsed, 1), {}, "failed",
                            f"no answer after {elapsed:.1f} s; T06's record {measured} s ({where})")  # fmt: skip
                raise Stop(
                    f"{st.label}: waited for the box on the LAN after the unlock for {elapsed:.1f} s, "
                    f"past T06's {measured} s ({where}); seen: exit {res.returncode} (D96)"
                )
            self.sleep(UNLOCK_POLL_S)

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
    if st.task == "T06a":
        return phase_verdict_t06a(st, code, finals)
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


# A16 point 1 (C10): in stage 2 phase 01 may be not in place where it changes only what its own
# upgrade step's simulation in that run names: nothing removed, nothing installed beside it, none
# of probe/stack's packages (T06a stage 1's list), no kernel package and no mesa package (the
# Vulkan driver's own libraries stand with mesa-vulkan-drivers), and no reboot pending. Then its
# packages are reported with their versions; anything else is a stop for the thread.
T06A_STACK_PACKAGES = (
    "systemd",
    "openssl",
    "nftables",
    "mesa-vulkan-drivers",
    "libvirt-daemon-system",
)


def phase01_upgrades(
    final: dict[str, Any] | None, kernel_reported: bool = False
) -> tuple[str | None, str]:
    """(the stop for the thread, or None; the report) of phase 01's final event. With
    ``kernel_reported`` (A18 point 2, run/all-again before the reboot), a kernel package, its
    install and the reboot it makes pending are reported and stop nothing; a package of
    probe/stack's list or of the mesa family still stops."""
    final = final or {}
    if final.get("msg") == IN_PLACE:
        return None, "01_base in place"
    if final.get("status") != "done":
        return f"01_base: {final.get('status')} {final.get('msg') or 'no final event'}", ""
    data = final.get("data") or {}
    packages = data.get("packages") or {}
    upgraded = [p for p in packages.get("upgraded") or [] if isinstance(p, list) and p]
    report = "01_base upgraded by its own simulation: " + (
        ", ".join(f"{p[0]} {p[1]} to {p[2]}" if len(p) == 3 else " ".join(p) for p in upgraded)
        or "nothing"
    )
    stops = []
    if packages.get("removed"):
        stops.append(f"it removes {packages['removed']}")
    installed = [p for p in packages.get("installed") or [] if isinstance(p, list) and p]
    if kernel_reported:
        report += "; installed: " + (", ".join(" ".join(p) for p in installed) or "nothing")
        installed = [p for p in installed if not p[0].startswith("linux-")]
    if installed:
        stops.append(f"it installs {installed} beside its upgrade step")
    stack = [
        p[0]
        for p in upgraded
        if p[0] in T06A_STACK_PACKAGES
        or "mesa" in p[0]
        or (p[0].startswith("linux-") and not kernel_reported)
    ]
    if stack:
        stops.append(f"it upgrades {', '.join(stack)}: probe/stack's list, a kernel or mesa (C10)")
    if data.get("reboot_required") and not kernel_reported:
        stops.append("a reboot becomes pending")
    files = data.get("written") or data.get("to_write") or []
    if files:  # A26 R54 b: addendum 4's files, written (or to write, in a dry run)
        report += "; files: " + ", ".join(files)
    if "restart_due" in data:
        report += f"; restart_due {data['restart_due']}"
    if not upgraded and not files:
        stops.append("it is not in place and upgrades nothing")
    return ("01_base: " + "; ".join(stops) if stops else None), report


def phase_verdict_t06a(st: Step, code: int, finals: dict[str, dict[str, Any]]) -> str | None:
    """T06a stage 2 (R30 b): run/06 alone resizes both domains; run/all changes 04, 05 and 07 with
    every chat entry at 2 slots and each small server at 1, 04 reporting a reboot due; a further
    run changes nothing."""

    def status(phase: str) -> str | None:
        return finals.get(phase, {}).get("status")

    def msg(phase: str) -> str:
        return finals.get(phase, {}).get("msg", "") or ""

    def data(phase: str) -> dict[str, Any]:
        return finals.get(phase, {}).get("data") or {}

    if st.label == "run/06-s2":
        if code != 0 or status("06_kvm") != "done" or msg("06_kvm") == IN_PLACE:
            return f"exit {code}; phase 06: {msg('06_kvm') or 'no final event'}"
        resized = {r.get("instance"): (r.get("memory_before_gib"), r.get("memory_after_gib"))
                   for r in data("06_kvm").get("domains_resized") or []}  # fmt: skip
        if set(resized) != set(kvm.INSTANCES) or any(
            after != defaults.VM_RAM_GB for _b, after in resized.values()
        ):
            return f"phase 06 resized {resized}, not both domains to {defaults.VM_RAM_GB} GiB"
        return None
    bad = [p for p in PHASES_T06 if status(p) != "done"]
    later = msg("09_security")
    if code != 1 or bad or "not implemented yet" not in later:
        detail = "; ".join(f"{p}: {msg(p)}" for p in bad) or "none"
        return f"exit {code}; not done: {detail}; phase 09: {later}"
    stop01, _report = phase01_upgrades(
        finals.get("01_base"),
        st.label in ("run/all-again-s2", "run/all-again-a22", "run/all-again-a26"),
    )
    if stop01:
        return stop01  # A16 point 1, A18 point 2: a stop for the thread
    if st.label == "run/all-s2":
        for phase in ("02_network", "03_encryption", "06_kvm", "08_portforward"):
            if msg(phase) != IN_PLACE:
                return f"{phase} ran: {msg(phase) or 'done'}; R30 b names it in place"
        for phase in ("04_engine", "05_models", "07_vm_stacks"):
            if msg(phase) == IN_PLACE:
                return f"{phase} was in place before it ran"
        slots = {k: v.get("n") for k, v in (data("05_models").get("slots") or {}).items()}
        want = {k: (1 if k in ("embed", "rerank") else engine.SLOTS) for k in slots}
        if not slots or slots != want:
            return f"phase 05 named the slots {slots}, R30 b expects {want}"
        if data("04_engine").get("reboot_due") is not True:
            return f"phase 04 reports no reboot due: {data('04_engine').get('i915')}"
    if st.label == "run/all-a22":
        return run_verdict_a22(finals)
    if st.label == "run/all-a26":
        return run_verdict_a26(finals)
    if st.label in R59_RUNS:
        why = run_verdict_r59(finals.get("01_base"))
        if why:
            return why
    if st.label in ("run/all-again-a22", "run/all-again-a26", "run/all-r58", "run/all-again-r58"):
        for phase in PHASES_T06[2:]:
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        if data("04_engine").get("reboot_due"):
            return f"phase 04 reports a reboot due: {data('04_engine').get('i915')}"
        return None
    if st.label == "run/all-again-s2":
        for phase in PHASES_T06[2:]:
            if msg(phase) != IN_PLACE:
                return f"{phase} ran again: {msg(phase) or 'done'}"
        # A16 point 3, addendum 1 d: before the reboot 04 still reports it due and writes nothing
        if data("04_engine").get("reboot_due") is not True:
            return (
                f"phase 04 reports no reboot due before the reboot: {data('04_engine').get('i915')}"
            )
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


def _finals(text: str) -> dict[str, dict[str, Any]]:
    finals: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        event = _json_or_none(line)
        final = isinstance(event, dict) and event.get("step") is None and event.get("phase")
        if final and event.get("status") in ("done", "failed"):
            finals[event["phase"]] = event
    return finals


def dry_verdict_a22(text: str) -> tuple[str | None, list[str]]:
    """R42 b's dry run: 04 and 05 not in place; 02, 03, 06 and 08 in place; 07 in place or
    named; 01 as A16 point 1; 00 done; 09 not implemented. (the stop or None, the named)"""
    finals = _finals(text)
    odd, named = [], []
    stop01, report = phase01_upgrades(finals.get("01_base"))
    named.append(report)
    if stop01:
        odd.append(stop01)
    for phase in ("02_network", "03_encryption", "06_kvm", "08_portforward"):
        if (finals.get(phase) or {}).get("msg") != IN_PLACE:
            odd.append(
                f"{phase} not in place: {(finals.get(phase) or {}).get('msg') or 'no final event'}"
            )
    for phase in ("04_engine", "05_models"):
        event = finals.get(phase) or {}
        if event.get("status") != "done" or event.get("msg") == IN_PLACE:
            odd.append(f"{phase}: {event.get('status')} {event.get('msg') or 'no final event'}")
    seven = finals.get("07_vm_stacks") or {}
    if seven.get("status") != "done":
        odd.append(f"07_vm_stacks: {seven.get('status')} {seven.get('msg') or 'no final event'}")
    elif seven.get("msg") != IN_PLACE:
        named.append(f"07_vm_stacks not in place: {seven.get('msg')}")
    if (finals.get("00_preflight") or {}).get("status") != "done":
        odd.append(f"00_preflight: {(finals.get('00_preflight') or {}).get('msg')}")
    if "not implemented yet" not in (finals.get("09_security") or {}).get("msg", ""):
        odd.append(f"09_security: {(finals.get('09_security') or {}).get('msg')}")
    return ("; ".join(odd) or None), named


def run_verdict_a22(finals: dict[str, dict[str, Any]]) -> str | None:
    """R42 b: 02, 03, 06 and 08 in place; 04 ran with the render nodes' device units active and
    without a limit on their wait, the router's unit changed; 05 ran with 2 slots per chat entry,
    1 per small server, and D116's guard passed for every GPU entry; 07 in place or named."""

    def final(phase: str) -> dict[str, Any]:
        return finals.get(phase) or {}

    for phase in ("02_network", "03_encryption", "06_kvm", "08_portforward"):
        if final(phase).get("msg") != IN_PLACE:
            return f"{phase} ran: {final(phase).get('msg') or 'done'}; R42 b names it in place"
    for phase in ("04_engine", "05_models"):
        if final(phase).get("msg") == IN_PLACE:
            return f"{phase} was in place before it ran"
    four = final("04_engine").get("data") or {}
    node = four.get("render_node") or {}
    states = node.get("states") or {}
    if not node.get("device_units") or set(states) != set(node.get("device_units") or []):
        return f"phase 04 read no device unit of a render node: {node}"
    for unit, state in states.items():
        if state.get("ActiveState") != "active" or state.get("JobRunningTimeoutUSec") != "infinity":
            return f"phase 04: {unit} reads {state}"
    if not any(Path(u).name == engine.ROLES["chat"].unit for u in four.get("units_changed") or []):
        return "phase 04 did not change the router's unit (R35, D115)"
    five = final("05_models").get("data") or {}
    slots = {k: v.get("n") for k, v in (five.get("slots") or {}).items()}
    want = {k: (1 if k in ("embed", "rerank") else engine.SLOTS) for k in slots}
    if not slots or slots != want:
        return f"phase 05 named the slots {slots}, R42 b expects {want}"
    for answer in five.get("known_answers") or []:
        if answer.get("place") == "gpu" and not (answer.get("guard") or {}).get("pass"):
            return f"phase 05: {answer.get('entry')}'s guard {answer.get('guard')} (D116)"
    return None


A26_FILES = (
    defaults.NEEDRESTART_CONF,
    defaults.UNATTENDED_CONF,
    *(f"/etc/systemd/system/{t}.d/{defaults.APT_TIMER_DROPIN}" for t in defaults.APT_TIMERS),
)


def _others_in_place(finals: dict[str, dict[str, Any]], phases: tuple[str, ...]) -> list[str]:
    out = []
    for p in phases:
        event = finals.get(p)
        if event is None:
            out.append(f"{p}: no final event")
        elif event.get("msg") != IN_PLACE:
            out.append(f"{p} not in place: {event.get('status')} {event.get('msg')!r}")
    return out


A26_IN_PLACE = ("02_network", "03_encryption", "04_engine", "05_models", "06_kvm", "07_vm_stacks",
                "08_portforward")  # fmt: skip


def dry_verdict_a26(text: str) -> tuple[str | None, list[str]]:
    """R54 b's dry run: 01 names addendum 4's four files to write (its upgrades as A16 point 1);
    02 to 06 and 08 in place; 07 in place or named, as R42 b had it (its dry run touches no VM,
    so it reports done, not in place); 00 done; 09 not implemented. (the stop or None, named)"""
    finals = _finals(text)
    odd = _others_in_place(finals, tuple(p for p in A26_IN_PLACE if p != "07_vm_stacks"))
    named = []
    seven = finals.get("07_vm_stacks") or {}
    if seven.get("status") != "done":
        odd.append(f"07_vm_stacks: {seven.get('status')} {seven.get('msg') or 'no final event'}")
    elif seven.get("msg") != IN_PLACE:
        named.append(f"07_vm_stacks a dry run: {seven.get('msg')!r} (R42 b)")
    stop01, report = phase01_upgrades(finals.get("01_base"))
    if stop01:
        odd.append(stop01)
    data = (finals.get("01_base") or {}).get("data") or {}
    if sorted(data.get("to_write") or []) != sorted(A26_FILES):
        odd.append(
            f"01_base names {data.get('to_write')} to write, addendum 4 names {list(A26_FILES)}"
        )
    if (finals.get("00_preflight") or {}).get("status") != "done":
        odd.append(f"00_preflight: {(finals.get('00_preflight') or {}).get('msg')}")
    if "not implemented yet" not in (finals.get("09_security") or {}).get("msg", ""):
        odd.append(f"09_security: {(finals.get('09_security') or {}).get('msg')}")
    return ("; ".join(odd) or None), [report, *named]


def dry_verdict_r58(text: str) -> tuple[str | None, list[str]]:
    """R58 point 7's dry run with D120's values: 01 to 06 and 08 in place; 07 in place or named, as
    R42 b had it (its dry run touches no VM); 00 done; 09 not implemented. (the stop or None, named)"""
    finals = _finals(text)
    odd = _others_in_place(finals, ("01_base", *(p for p in A26_IN_PLACE if p != "07_vm_stacks")))
    named = []
    seven = finals.get("07_vm_stacks") or {}
    if seven.get("status") != "done":
        odd.append(f"07_vm_stacks: {seven.get('status')} {seven.get('msg') or 'no final event'}")
    elif seven.get("msg") != IN_PLACE:
        named.append(f"07_vm_stacks a dry run: {seven.get('msg')!r} (R42 b)")
    if (finals.get("00_preflight") or {}).get("status") != "done":
        odd.append(f"00_preflight: {(finals.get('00_preflight') or {}).get('msg')}")
    if "not implemented yet" not in (finals.get("09_security") or {}).get("msg", ""):
        odd.append(f"09_security: {(finals.get('09_security') or {}).get('msg')}")
    return ("; ".join(odd) or None), named


def file_streams_verdict(text: str) -> tuple[str | None, list[str]]:
    """probe/file-streams-r57 (R58 point 6): the front door's lines for the files' upload and a
    file's process status, by kind and code; the engine's embeddings and rerank routes by code; a
    code other than 200 on those routes is the stop; no line at all is named, not a stop."""
    kinds: dict[str, dict[str, int]] = {}
    counts: dict[str, dict[str, int]] = {}
    read = None
    for line in text.splitlines():
        f = line.split()
        if len(f) == 4 and f[0] == "count":
            counts.setdefault(f[1], {})[f[2]] = int(f[3])
        elif len(f) == 2 and f[0] == "lines" and f[1].isdigit():
            read = int(f[1])
        elif len(f) == 5 and f[2] in ("upload", "status"):
            kinds.setdefault(f[2], {})
            kinds[f[2]][f[3]] = kinds[f[2]].get(f[3], 0) + 1
    summary = [
        f"lines read: {read if read is not None else 'no count printed'}",
        *(f"{k}: {dict(sorted(v.items()))}" for k, v in sorted(kinds.items())),
        *(f"{r}: {dict(sorted(v.items()))}" for r, v in sorted(counts.items())),
    ]
    if not read:
        summary.append("no access line in the window: the image writes none to its output, or none")
    other = {r: {c: n for c, n in v.items() if c != "200"} for r, v in counts.items()}
    other = {r: v for r, v in other.items() if v}
    if other:
        return f"a code other than 200 on the engine's routes: {other}", summary
    return None, summary


R59_RUNS = ("run/all-r58", "run/all-again-r58")
R59_FIRMWARE = re.compile(r"firmware|microcode")


def r59_cases(names: list[str], entries: list[str]) -> list[str]:
    """R59 point 3: the packages among ``names`` that are a kernel's (linux-), firmware (a name
    with firmware or microcode) or that an entry of D119's blacklist takes, matched from the start
    of the name as unattended-upgrade matches it; each with why."""
    out = []
    for name in names:
        why = []
        if name.startswith("linux-"):
            why.append("a kernel's package")
        if R59_FIRMWARE.search(name):
            why.append("firmware")
        took = []
        for entry in entries:
            try:
                if re.match(entry, name):
                    took.append(entry)
            except re.error:
                took.append(f"{entry} (not a regular expression)")
        if took:
            why.append("the blacklist's " + ", ".join(took))
        if why:
            out.append(f"{name} ({'; '.join(why)})")
    return out


def _package_names(packages: dict[str, Any], kinds: tuple[str, ...]) -> list[str]:
    return [p[0] for k in kinds for p in packages.get(k) or [] if isinstance(p, list) and p]


def pending_verdict_r59(text: str) -> tuple[str | None, list[str]]:
    """probe/pending-r59 (R59 points 1 and 3): D119's blacklist as apt reads it (apt-config dump)
    and phase 01's own dry run alone. In place, or not in place with every pending package named;
    R59 point 3's cases in the pending set, addendum 4's files to write, a blacklist apt reads
    otherwise than phase 01 names it, and whatever the run's own verdict would stop on (A16 point
    1, C10) stop before the run. (the stop or None, the named)"""
    entries = blacklist_entries(text)
    one = _finals(text).get("01_base") or {}
    data = one.get("data") or {}
    named = [f"the blacklist as apt reads it: {', '.join(entries) or 'no entry'}"]
    if one.get("status") != "done":
        return f"01_base: {one.get('status')} {one.get('msg') or 'no final event'}", named
    odd = [] if entries else ["apt reads no entry of D119's blacklist"]
    if one.get("msg") == IN_PLACE:
        named.append("01_base in place: nothing pending")
        return ("; ".join(odd) or None), named
    phase_list = (data.get("automatic_upgrades") or {}).get("blacklist")
    if entries and entries != phase_list:
        odd.append(f"apt reads the blacklist {entries}, phase 01 names {phase_list}")
    packages = data.get("packages") or {}
    stop01, report = phase01_upgrades(one)
    named.append(report.replace("upgraded by its own simulation", "pending by its own simulation"))
    for kind in ("installed", "removed", "held"):
        if packages.get(kind):
            named.append(f"{kind}: {packages[kind]}")
    cases = r59_cases(_package_names(packages, ("upgraded", "installed", "removed")), entries)
    if cases:
        odd.append("the pending set holds " + ", ".join(cases))
    if data.get("to_write"):
        odd.append(f"01_base would write {data['to_write']}: addendum 4's files are not in place")
    if stop01:
        odd.append(f"{stop01} (the run's own verdict)")
    return ("; ".join(odd) or None), named


def run_verdict_r59(one: dict[str, Any] | None) -> str | None:
    """R59 points 2 and 4: phase 01 wrote none of addendum 4's files and changed no package of
    point 3's cases (by the blacklist phase 01 names, which probe/pending-r59 found equal to apt's
    reading). Its upgrades are named by the run's report, not stopped on."""
    data = (one or {}).get("data") or {}
    if data.get("written"):
        return (
            f"01_base wrote {data['written']}: R59 point 2 names addendum 4's four files in place"
        )
    entries = (data.get("automatic_upgrades") or {}).get("blacklist") or []
    names = _package_names(data.get("packages") or {}, ("upgraded", "installed", "removed"))
    cases = r59_cases(names, entries)
    if cases:
        return f"01_base changed {', '.join(cases)}: R59 point 3's cases"
    return None


def engine_times_verdict_r59(was: dict[str, Any], now: dict[str, Any]) -> str | None:
    """R59 point 2: the three engine units' start stamps as probe/marks-after-a26 read them, after
    their start of 2026-11-26 06:56:53 UTC (probe/starts-a29)."""
    before, after = was.get("engine_times"), now.get("engine_times")
    if not before:
        return "probe/marks-after-a26's record holds no engine times"
    if before != after:
        moved = sorted(
            u for u in set(before) | set(after or {}) if before.get(u) != (after or {}).get(u)
        )
        return f"engine units started since probe/marks-after-a26: {moved}"
    return None


def run_verdict_a26(finals: dict[str, dict[str, Any]]) -> str | None:
    """R54 b: 01 wrote addendum 4's four files with one daemon-reload and reported restart_due;
    02 to 08 in place."""
    odd = _others_in_place(finals, A26_IN_PLACE)
    one = finals.get("01_base") or {}
    data = one.get("data") or {}
    if one.get("msg") == IN_PLACE:
        odd.append("01_base was in place: addendum 4's files were there before it ran")
    if sorted(data.get("written") or []) != sorted(A26_FILES):
        odd.append(f"01_base wrote {data.get('written')}, addendum 4 names {list(A26_FILES)}")
    if not (data.get("automatic_upgrades") or {}).get("daemon_reload"):
        odd.append("01_base reloaded no systemd after the drop-ins")
    if "restart_due" not in data:
        odd.append("01_base's final event holds no restart_due (R49)")
    return "; ".join(odd) or None


def dry_verdict_t06a(text: str) -> str | None:
    """Stage 2's dry run (the plan's 7): 04, 05 and 06 not in place, 07 a dry run, 09 not
    implemented; 00 done; any other phase not in place is a question to the thread."""
    finals: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        event = _json_or_none(line)
        final = isinstance(event, dict) and event.get("step") is None and event.get("phase")
        if final and event.get("status") in ("done", "failed"):
            finals[event["phase"]] = event
    odd = []
    stop01, _report = phase01_upgrades(finals.get("01_base"))
    if stop01:
        odd.append(stop01)  # A16 point 1
    for phase in ("02_network", "03_encryption", "08_portforward"):
        if (finals.get(phase) or {}).get("msg") != IN_PLACE:
            odd.append(
                f"{phase} not in place: {(finals.get(phase) or {}).get('msg') or 'no final event'}"
            )
    for phase in ("04_engine", "05_models", "06_kvm", "07_vm_stacks"):
        event = finals.get(phase) or {}
        if event.get("status") != "done" or event.get("msg") == IN_PLACE:
            odd.append(f"{phase}: {event.get('status')} {event.get('msg') or 'no final event'}")
    if (finals.get("00_preflight") or {}).get("status") != "done":
        odd.append(f"00_preflight: {(finals.get('00_preflight') or {}).get('msg')}")
    if "not implemented yet" not in (finals.get("09_security") or {}).get("msg", ""):
        odd.append(f"09_security: {(finals.get('09_security') or {}).get('msg')}")
    return "; ".join(odd) or None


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
        timeout=T04_REQUEST_TIMEOUT_S,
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
    # T06a stage 2, part 6: no domain defined anew, no engine unit restarted
    out["definitions"] = {
        m.domain: hashlib.sha256(_virsh(runner, "dumpxml", "--inactive", m.domain).stdout.encode()).hexdigest()
        for m in kvm.vms().values()
    }  # fmt: skip
    out["engine_times"] = {
        role.unit: _unit_show(runner, role.unit, "ExecMainStartTimestampMonotonic").get(
            "ExecMainStartTimestampMonotonic"
        )
        for role in engine.ROLES.values()
    }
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
            kernel = platform.release()
            return {
                "seconds": round(time.monotonic() - begin, 1),
                "ready": True,
                "kernel": kernel,
            }, 0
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
    # R43: a task the instance cancels (its connection closed) and the router's client error
    ("cancel", re.compile(r"cancel task, id_task = (\d+)")),
    ("client error", re.compile(r"http client error: .*")),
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


def _stamp_s(stamp: str | None) -> float | None:
    try:
        return dt.datetime.fromisoformat(stamp).timestamp() if stamp else None
    except ValueError:
        return None


def task_end(entry: dict[str, Any], errors: list[str]) -> None:
    """R43: a task's end (its release, or its cancel), its seconds from its start, and its status
    as the journal shows it: released, cancelled, or ended at the router's client error that
    fell inside it (the 500 of tools/server/server-models.cpp line 2805 at b12359)."""
    start = entry.get("start")
    end = entry.get("released") or entry.get("cancelled")
    entry["end"] = end
    a, b = _stamp_s(start), _stamp_s(end)
    entry["seconds"] = round(b - a, 3) if a is not None and b is not None else None
    inside = [e for e in errors if start and e >= start and (end is None or e <= end)]
    if inside:
        entry["status"] = f"ended by the router's client error at {inside[0]} (status 500)"
    elif entry.get("released"):
        entry["status"] = "released (answered)"
    elif entry.get("cancelled"):
        entry["status"] = "cancelled by the instance"
    else:
        entry["status"] = "no end in the window"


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
        elif kind == "cancel":
            task = found.group(1)
            entry = tasks.setdefault(key, {}).setdefault(task, {"task": int(task), "slot": None})
            entry.setdefault("times", []).append(stamp)
            entry["cancelled"] = stamp
        elif kind in ("prompt", "eval"):
            entry = _look_task(tasks, key, line, stamp)
            numbers = _look_numbers(line, "ms", "tokens")
            name = "read_anew" if kind == "prompt" else "written"
            entry[name] = numbers.get("tokens")
            entry[f"{name}_ms"] = numbers.get("ms")
    errors = sorted(
        ln["time"] for k, c in children.items() if k.startswith("main")
        for ln in c["lines"] if ln["kind"] == "client error"
    )  # fmt: skip
    for key, found_tasks in tasks.items():
        kept = []
        for entry in found_tasks.values():
            if any(inside(t) for t in entry.pop("times")):
                task_end(entry, errors)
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


# A25 point 1 (A24 part I.5): in each VM, read-only, what Ubuntu's own upgrades did there. The
# three days are the thread's; every command runs through the VM's account, its logs by sudo -n.
VM_UPDATES_DAYS = 3
VM_UPDATE_UNITS = ("docker.service", "containerd.service")
VM_TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer")
VM_UPDATE_COMMANDS = {
    "timezone": "timedatectl show -p Timezone --value",
    "uptime": "cat /proc/uptime",
    "needrestart": "dpkg-query -W -f='${db:Status-Abbrev} ${Version}' needrestart",
    "unattended": "dpkg-query -W -f='${db:Status-Abbrev} ${Version}' unattended-upgrades",
    "configured": "sudo -n sh -c \"grep -hE '^[[:space:]]*[$]nrconf[{]restart[}]' "
    '/etc/needrestart/needrestart.conf /etc/needrestart/conf.d/*.conf 2>/dev/null"',
    "hook": "grep -h apt-pinvoke /etc/apt/apt.conf.d/*needrestart* 2>/dev/null",
    "periodic": "apt-config dump | grep -E '^APT::Periodic::(Update-Package-Lists|Unattended-Upgrade) '",
    "timers": "systemctl show --timestamp=utc -p Id -p LastTriggerUSec -p NextElapseUSecRealtime "
    "-p Persistent -p ActiveState -p UnitFileState " + " ".join(VM_TIMERS),
    "units": "systemctl show --timestamp=utc -p Id -p ActiveEnterTimestamp "
    "-p ExecMainStartTimestamp -p NRestarts " + " ".join(VM_UPDATE_UNITS),
    "history": "sudo -n sh -c 'for f in $(ls -tr /var/log/apt/history.log* 2>/dev/null); do "
    'zcat -f "$f"; done\'',
    "uu_log": "sudo -n sh -c 'for f in $(ls -tr /var/log/unattended-upgrades/"
    'unattended-upgrades.log* 2>/dev/null); do zcat -f "$f"; done\'',
    "uu_dpkg": "sudo -n sh -c 'for f in $(ls -tr /var/log/unattended-upgrades/"
    'unattended-upgrades-dpkg.log* 2>/dev/null); do zcat -f "$f"; done\'',
}
_HIST_STAMP = re.compile(r"^(Start|End)-Date: (\d{4}-\d\d-\d\d) +(\d\d:\d\d:\d\d)")
_DPKG_RUN = re.compile(r"^Log (started|ended): (\d{4}-\d\d-\d\d) +(\d\d:\d\d:\d\d)")
_UU_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ (\w+) (.*)$")
_SYSTEMD_UTC = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC")


def _utc(day: str, clock: str) -> dt.datetime:
    return dt.datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=dt.UTC)


def _iso(when: dt.datetime | None) -> str | None:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else None


def vm_history_runs(text: str, since: dt.datetime) -> list[dict[str, Any]]:
    """apt's history: each run from ``since`` on, its start and end, its command line and its
    packages per action with both versions as apt wrote them (no Requested-By)."""
    runs: list[dict[str, Any]] = []
    run: dict[str, Any] | None = None
    for line in text.splitlines():
        m = _HIST_STAMP.match(line)
        if m and m.group(1) == "Start":
            run = {"start": _utc(m.group(2), m.group(3)), "end": None}
            runs.append(run)
        elif m and run is not None:
            run["end"] = _utc(m.group(2), m.group(3))
        elif run is not None and ": " in line:
            key, value = line.split(": ", 1)
            if key == "Commandline":
                run["commandline"] = value
            elif key in ("Install", "Upgrade", "Remove", "Purge", "Downgrade"):
                run[key.lower()] = re.findall(r"(\S+) \(([^)]*)\)", value)
    return [{**r, "start": _iso(r["start"]), "end": _iso(r["end"])} for r in runs
            if r["start"] >= since]  # fmt: skip


def vm_dpkg_runs(text: str, since: dt.datetime) -> list[dict[str, Any]]:
    """unattended-upgrades' dpkg log: each run from ``since`` on, its start and end, the packages
    it set up, and needrestart's own words: what it restarted and what it deferred."""
    runs: list[dict[str, Any]] = []
    run: dict[str, Any] | None = None
    section = None
    for line in text.splitlines():
        m = _DPKG_RUN.match(line)
        if m and m.group(1) == "started":
            run = {"start": _utc(m.group(2), m.group(3)), "end": None, "set_up": [],
                   "restarted": [], "deferred": []}  # fmt: skip
            runs.append(run)
            section = None
            continue
        if run is None:
            continue
        if m:
            run["end"] = _utc(m.group(2), m.group(3))
            section = None
        elif line.startswith("Setting up "):
            run["set_up"].append(line[len("Setting up ") :].rstrip(" ."))
        elif line.startswith("Restarting services"):
            section = "restarted"
        elif line.startswith("Service restarts being deferred"):
            section = "deferred"
        elif section and line.startswith(" "):
            run[section].append(line.strip())
        elif not line.strip():
            section = None
    return [{**r, "start": _iso(r["start"]), "end": _iso(r["end"])} for r in runs
            if r["start"] >= since]  # fmt: skip


def vm_uu_lines(text: str, since: dt.datetime) -> list[str]:
    """unattended-upgrades' own log from ``since`` on, its lines as written."""
    out = []
    for line in text.splitlines():
        m = _UU_LINE.match(line)
        if m and dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=dt.UTC) >= since:
            out.append(line)
    return out


def _vm_show_blocks(text: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    block: dict[str, str] = {}
    for line in [*text.splitlines(), ""]:
        if not line.strip():
            if block.get("Id"):
                out[block["Id"]] = block
            block = {}
        elif "=" in line:
            k, v = line.split("=", 1)
            block[k] = v
    return out


def _systemd_utc(value: str | None) -> dt.datetime | None:
    m = _SYSTEMD_UTC.search(value or "")
    return (
        dt.datetime.fromisoformat(m.group(1).replace(" ", "T")).replace(tzinfo=dt.UTC)
        if m
        else None
    )


def vm_container_starts(text: str) -> list[dict[str, Any]]:
    """Each container of the project from ``docker inspect``: its service, its start, its restart
    count and its creation."""
    data = _json_or_none(text) or []
    rows = []
    for c in data if isinstance(data, list) else []:
        labels = (c.get("Config") or {}).get("Labels") or {}
        rows.append({"service": labels.get("com.docker.compose.service"),
                     "started": (c.get("State") or {}).get("StartedAt"),
                     "restart_count": c.get("RestartCount"), "created": c.get("Created")})  # fmt: skip
    return sorted(rows, key=lambda r: str(r["service"]))


def _docker_utc(value: str | None) -> dt.datetime | None:
    m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", value or "")
    return dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=dt.UTC) if m else None


def starts_on_runs(starts: dict[str, dt.datetime | None], runs: list[dict[str, Any]]) -> dict:
    """For each start: the upgrade run whose span (its start to its end, as its record has them)
    holds it, else the nearest run before it with the seconds between that run's end and the
    start; no margin of ours."""
    spans = []
    for r in runs:
        a = dt.datetime.fromisoformat(r["start"].replace("Z", "+00:00"))
        b = dt.datetime.fromisoformat(r["end"].replace("Z", "+00:00")) if r.get("end") else a
        spans.append((a, b, r))
    out: dict[str, Any] = {}
    for what, when in starts.items():
        if when is None:
            out[what] = {"start": None}
            continue
        inside = [r for a, b, r in spans if a <= when <= b]
        before = [(when - b, r) for a, b, r in spans if b < when]
        row: dict[str, Any] = {
            "start": _iso(when),
            "inside": [(r["kind"], r["start"]) for r in inside],
        }
        if not inside and before:
            gap, r = min(before, key=lambda x: x[0])
            row["nearest_before"] = {"run": (r["kind"], r["start"], r["end"]),
                                     "seconds_after_its_end": round(gap.total_seconds(), 1)}  # fmt: skip
        out[what] = row
    return out


def vm_update_commands() -> dict[str, str]:
    """VM_UPDATE_COMMANDS and the project's containers by ``docker inspect``, as ``_containers``
    reads them."""
    script = (
        f"ids=$({stacks.compose_command('ps', '-a', '-q')}); "
        '[ -z "$ids" ] || sudo -n docker inspect $ids'
    )
    return {**VM_UPDATE_COMMANDS, "containers": f"sh -c {shlex.quote(script)}"}


def vm_updates_reading(got: dict[str, tuple[int, str]], now: dt.datetime) -> dict[str, Any]:
    """One VM's reading from the outputs of vm_update_commands() (each name with its exit code
    and its output): needrestart, the timers, the upgrade records since ``now`` less
    VM_UPDATES_DAYS, the starts of Docker's units and of each container, and which start falls
    on an upgrade run."""
    text = {name: out for name, (_code, out) in got.items()}
    since = now - dt.timedelta(days=VM_UPDATES_DAYS)
    zone = text["timezone"].strip()
    out: dict[str, Any] = {"now": _iso(now), "since": _iso(since), "timezone": zone}
    with contextlib.suppress(ValueError, IndexError):
        out["booted"] = _iso(now - dt.timedelta(seconds=float(text["uptime"].split()[0])))
    configured = [x.strip() for x in text["configured"].splitlines() if x.strip()]
    out["needrestart"] = {
        "installed": text["needrestart"].strip() or f"not installed (exit {got['needrestart'][0]})",
        "configured_restart_mode": configured or "none configured",
        "apt_hook": text["hook"].strip() or None,
    }
    out["unattended_upgrades"] = (
        text["unattended"].strip() or f"not installed (exit {got['unattended'][0]})"
    )
    out["periodic"] = [x for x in text["periodic"].splitlines() if x.strip()]
    timers = _vm_show_blocks(text["timers"])
    out["timers"] = {
        t: {k: timers.get(t, {}).get(k) for k in ("LastTriggerUSec", "NextElapseUSecRealtime",
                                                  "Persistent", "ActiveState", "UnitFileState")}
        for t in VM_TIMERS
    }  # fmt: skip
    units = _vm_show_blocks(text["units"])
    out["units"] = {u: units.get(u) for u in VM_UPDATE_UNITS}
    out["containers"] = vm_container_starts(text.get("containers", ""))
    if zone not in ("Etc/UTC", "UTC"):
        out["why"] = f"the VM's zone is {zone or 'not read'}: its records are not compared"
        return out
    history = vm_history_runs(text["history"], since)
    dpkg = vm_dpkg_runs(text["uu_dpkg"], since)
    out["history"] = history
    out["unattended_log"] = vm_uu_lines(text["uu_log"], since)
    out["dpkg_runs"] = dpkg
    runs = [{**r, "kind": "apt history"} for r in history] + [
        {**r, "kind": "unattended-upgrades dpkg"} for r in dpkg
    ]
    starts: dict[str, dt.datetime | None] = {
        u: _systemd_utc((units.get(u) or {}).get("ActiveEnterTimestamp")) for u in VM_UPDATE_UNITS
    }
    for c in out["containers"]:
        starts[f"container {c['service']}"] = _docker_utc(c["started"])
    out["starts_on_runs"] = starts_on_runs(starts, runs)
    out["needrestart_named_docker"] = [
        (r["start"], line) for r in dpkg for line in r["restarted"]
        if re.search(r"docker|containerd", line)
    ]  # fmt: skip
    return out


def stack_vm_updates(runner, instances, now: dt.datetime | None = None) -> tuple[dict, int]:
    """probe/vm-updates (A25 point 1): each VM's reading, read-only."""
    now = now or dt.datetime.now(dt.UTC)
    out: dict[str, Any] = {}
    for key, inst in instances.items():
        got = {}
        for name, command in vm_update_commands().items():
            res = _vm_run(runner, inst, command)
            got[name] = (res.returncode, res.stdout)
        out[key] = vm_updates_reading(got, now)
    return out, 0


# --- A26 (addendum 4 built with R48 to R56; D118, D119): the readings on the box ----------------

A26_BLACKLIST_KEY = "Unattended-Upgrade::Package-Blacklist"
A26_UU_LOGS = "/var/log/unattended-upgrades"
A26_PACKAGES = ("needrestart", "unattended-upgrades")


def start_mark(
    name: str, directory: str | None = None, now: dt.datetime | None = None
) -> str | None:
    """R53: the box side of a measuring or trial unit marks its start before it sends anything.
    A unit that finds its own mark was started anew by another than the driver (systemd's
    restart of a transient unit runs the same command line): it sends nothing. None where the
    mark is new."""
    path = Path(directory or T06A_DIR) / f"{name}.started"
    stamp = _iso(now or dt.datetime.now(dt.UTC))
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        with contextlib.suppress(OSError):
            stamp = path.read_text().strip() or "an unread time"
        return f"started again by another than the driver: its start of {stamp} stands (R53); nothing sent"
    with os.fdopen(fd, "w") as f:
        f.write(f"{stamp}\n")
    return None


def blacklist_entries(dump: str) -> list[str]:
    """``apt-config dump``'s entries of the blacklist, as apt read them."""
    out = []
    for line in dump.splitlines():
        m = re.match(rf'^{re.escape(A26_BLACKLIST_KEY)}:: "(.*)";$', line)
        if m:
            out.append(m.group(1))
    return out


def file_entries(text: str) -> list[str]:
    return re.findall(r'^\s*"([^"]*)";\s*$', text, re.M)


def entry_matches(entries: list[str], names: list[str]) -> dict[str, list[str]]:
    """R54 c: per entry the installed packages it takes, matched from the start of the name as
    unattended-upgrade matches them, so that an entry that takes more than it should shows."""
    out: dict[str, list[str]] = {}
    for e in entries:
        try:
            rx = re.compile(e)
        except re.error as exc:
            out[e] = [f"not a regular expression: {exc}"]
            continue
        out[e] = sorted(n for n in names if rx.match(n))
    return out


def boot_kernels(boot: Path) -> dict[str, Any]:
    """R51: the size and the free space of /boot and the bytes each installed kernel holds there
    (its files named "<kind>-<version>"; the symlinks not counted)."""
    out: dict[str, Any] = {}
    with contextlib.suppress(OSError):
        usage = shutil.disk_usage(boot)
        out.update(size=usage.total, free=usage.free)
    entries = []
    with contextlib.suppress(OSError):
        entries = [p for p in boot.iterdir() if not p.is_symlink() and p.is_file()]
    versions = sorted(p.name[len("vmlinuz-") :] for p in entries if p.name.startswith("vmlinuz-"))
    out["kernels"] = {
        v: {"bytes": sum(p.stat().st_size for p in entries if p.name.endswith(f"-{v}")),
            "files": sorted(p.name for p in entries if p.name.endswith(f"-{v}"))}
        for v in versions
    }  # fmt: skip
    return out


def _read_rotated(directory: Path, stem: str) -> str:
    """The text of ``stem`` and its rotations, oldest first (gzip where it is)."""
    import gzip

    parts = sorted(directory.glob(f"{stem}*"), key=lambda p: p.stat().st_mtime)
    texts = []
    for p in parts:
        with contextlib.suppress(OSError):
            data = p.read_bytes()
            texts.append(
                (gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data).decode(
                    "utf-8", "replace"
                )
            )
    return "".join(t if t.endswith("\n") else t + "\n" for t in texts)


def _run_all(runner, argv: list[str]) -> tuple[int, str, str]:
    res = runner.run(argv, timeout=None, ok_codes=tuple(range(256)))
    return res.returncode, res.stdout, res.stderr


def measure_upgrades(runner, root: Path = Path("/")) -> tuple[dict[str, Any], int]:
    """probe/upgrades-a26 (R54 c): addendum 4's section 8 readings, the box's versions of both
    packages, what each entry takes, and R51's /boot."""

    def text(path: str) -> str | None:
        with contextlib.suppress(OSError):
            return (root / path.lstrip("/")).read_text()
        return None

    out: dict[str, Any] = {"kernel": platform.release()}
    _c, versions, _e = _run_all(
        runner, ["dpkg-query", "-W", "-f=${Package} ${Version}\\n", *A26_PACKAGES]
    )
    out["versions"] = versions.splitlines()
    conf = text(defaults.NEEDRESTART_CONF)
    out["needrestart_file"] = conf
    main = text("/etc/needrestart/needrestart.conf") or ""
    out["needrestart_conf_d_lines"] = [
        f"{i}: {x}" for i, x in enumerate(main.splitlines(), 1) if "conf.d" in x
    ]
    script = (text("/usr/sbin/needrestart") or "").splitlines()
    out["needrestart_mode_lines_210_to_285"] = [
        f"{i}: {x}" for i, x in enumerate(script, 1) if 210 <= i <= 285
    ]
    code, batch, err = _run_all(runner, ["needrestart", "-m", "u", "-b"])
    out["needrestart_hook_batch"] = {
        "exit": code,
        "stdout": batch.splitlines(),
        "stderr": err.splitlines(),
    }
    _c, dump, _e = _run_all(runner, ["apt-config", "dump"])
    entries = blacklist_entries(dump)
    out["apt_config_blacklist"] = entries
    written = file_entries(text(defaults.UNATTENDED_CONF) or "")
    out["file_blacklist"] = written
    _c, listed, _e = _run_all(
        runner, ["dpkg-query", "-W", "-f=${db:Status-Abbrev}\\t${Package}\\n"]
    )
    names = [
        n.split("\t", 1)[1].strip() for n in listed.splitlines() if n.startswith("ii") and "\t" in n
    ]
    out["matches"] = entry_matches(entries, names)
    _c, timers, _e = _run_all(runner, ["systemctl", "show", "--timestamp=utc", "-p", "Id", "-p", "Persistent",
                                       "-p", "DropInPaths", "-p", "LastTriggerUSec", "-p", "NextElapseUSecRealtime",
                                       *defaults.APT_TIMERS])  # fmt: skip
    out["timers"] = _vm_show_blocks(timers)
    out["boot"] = boot_kernels(root / "boot")
    odd = []
    if not conf or "$nrconf{restart} = 'l';" not in conf:
        odd.append("the needrestart file is not in place")
    if not entries or entries != written:
        odd.append(f"apt reads the blacklist {entries}, the file holds {written}")
    for t in defaults.APT_TIMERS:
        if (out["timers"].get(t) or {}).get("Persistent") != "no":
            odd.append(f"{t} reads Persistent={(out['timers'].get(t) or {}).get('Persistent')}")
    out["odd"] = odd
    return out, 3 if odd else 0


def _service_starts(runner) -> dict[str, str | None]:
    """Every loaded service's main process start, by systemd's monotonic stamp."""
    _c, listed, _e = _run_all(runner, ["systemctl", "list-units", "--type=service", "--all", "--plain",
                                       "--no-legend"])  # fmt: skip
    units = [x.split()[0] for x in listed.splitlines() if x.split()]
    if not units:
        return {}
    _c, shown, _e = _run_all(
        runner, ["systemctl", "show", "-p", "Id", "-p", "ExecMainStartTimestampMonotonic", *units]
    )
    return {u: b.get("ExecMainStartTimestampMonotonic") for u, b in _vm_show_blocks(shown).items()}


def measure_uu_dry_run(
    runner, status: Path = Path("/var/lib/dpkg/status")
) -> tuple[dict[str, Any], int]:
    """probe/uu-dry-run-a26 (R54 d): Ubuntu's own dry run, a writing step (it may fetch package
    files into apt's cache): its line "Initial blacklist:" with the entries, no package changed,
    no unit restarted."""

    def digest() -> str | None:
        with contextlib.suppress(OSError):
            return hashlib.sha256(status.read_bytes()).hexdigest()
        return None

    before, starts = digest(), _service_starts(runner)
    _c, dump, _e = _run_all(runner, ["apt-config", "dump"])
    entries = blacklist_entries(dump)
    t0 = time.monotonic()
    code, stdout, stderr = _run_all(runner, ["unattended-upgrade", "--dry-run", "--debug"])
    seconds = round(time.monotonic() - t0, 1)
    after, starts_after = digest(), _service_starts(runner)
    lines = (stdout + stderr).splitlines()
    keep = re.compile(
        r"blacklist|Initial|Packages that|No packages|kept back|auto-removable|Removing|dry-run",
        re.I,
    )
    initial = next((x for x in lines if "Initial blacklist:" in x), None)
    named = (initial or "").split("Initial blacklist:", 1)[-1].split()
    restarted = sorted(u for u, s in starts_after.items() if u in starts and s != starts[u])
    out = {"exit": code, "seconds": seconds, "entries": entries, "initial_blacklist": initial,
           "lines_kept": [x for x in lines if keep.search(x)], "lines": len(lines),
           "dpkg_status_unchanged": before is not None and before == after,
           "units_restarted": restarted}  # fmt: skip
    ok = (
        code == 0
        and initial is not None
        and named == entries
        and out["dpkg_status_unchanged"]
        and not restarted
    )
    return out, 0 if ok else 3


def measure_upgrade_run(runner, since: str, root: Path = Path("/")) -> tuple[dict[str, Any], int]:
    """probe/upgrade-run-a26 (R55): Ubuntu's own run after ``since``: its log, needrestart's own
    words in its dpkg log, and the start of every unit of the product (symbiont-*, the driver's
    transient units apart) beside its runs; a unit of the product restarted by it is a stop."""
    when = dt.datetime.fromisoformat(since.replace(" UTC", "").replace(" ", "T")).replace(
        tzinfo=dt.UTC
    )
    logs = root / A26_UU_LOGS.lstrip("/")
    dpkg = vm_dpkg_runs(_read_rotated(logs, "unattended-upgrades-dpkg.log"), when)
    history = vm_history_runs(_read_rotated(root / "var/log/apt", "history.log"), when)
    out: dict[str, Any] = {"since": since, "unattended_log": vm_uu_lines(_read_rotated(logs, "unattended-upgrades.log"), when),
                           "dpkg_runs": dpkg, "history": history}  # fmt: skip
    _c, listed, _e = _run_all(runner, ["systemctl", "list-units", "--type=service", "--all", "--plain",
                                       "--no-legend", "symbiont-*"])  # fmt: skip
    units = [
        x.split()[0]
        for x in listed.splitlines()
        if x.split() and not x.split()[0].startswith("symbiont-t06a-")
    ]
    shown = {}
    if units:
        _c, text, _e = _run_all(runner, ["systemctl", "show", "--timestamp=utc", "-p", "Id", "-p",
                                         "ExecMainStartTimestamp", *units])  # fmt: skip
        shown = _vm_show_blocks(text)
    starts = {u: _systemd_utc((shown.get(u) or {}).get("ExecMainStartTimestamp")) for u in units}
    runs = [{**r, "kind": "apt history"} for r in history] + [
        {**r, "kind": "unattended-upgrades dpkg"} for r in dpkg
    ]
    out["starts_on_runs"] = starts_on_runs(starts, runs)
    named = [(r["start"], line) for r in dpkg for line in r["restarted"] if "symbiont-" in line]
    out["needrestart_named_the_product"] = named
    inside = sorted(u for u, row in out["starts_on_runs"].items() if row.get("inside"))
    out["restarted_by_the_run"] = inside
    return out, 3 if (inside or named) else 0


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
    "front-doors",
    "vm-updates",  # A25 point 1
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
    measured: float | None = None,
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
        data, code = stack_wait_ready(runner, instances, measured or T06_READY_WAIT_S)
    elif what == "front-doors":
        data, code = stack_front_doors(host, runner, instances, cfg)
    elif what == "chunk-tokens":
        data, code = stack_chunk_tokens(runner, instances["studio"])
    elif what == "look-journal":
        data, code = stack_look_journal(runner, since, until, previous_boot)
    elif what == "usage":
        data, code = stack_usage(runner, inst, cfg)
    elif what == "vm-updates":
        data, code = stack_vm_updates(runner, instances)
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
        timeout=T04_REQUEST_TIMEOUT_S,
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
    elif what == "load-lines":
        data, code = engine_load_lines(host, runner)
    elif what == "argv":
        data, code = engine_argv(host, runner)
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
            timeout=T04_REQUEST_TIMEOUT_S,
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


# --- T06a, stage 1: the measuring box side (the plan's sections 5 and 6) -----------------------
#
# Every measuring serve is a transient unit of the engine's account with the engine's sandbox
# (PrivateNetwork=yes) under a memory bound (MemoryMax at the box's MemAvailable of its start,
# MemorySwapMax=0, OOMScoreAdjust=1000); the box side makes its requests from inside the serve's
# own namespace (nsenter, as root), with the key read as root and sent in a header only. A long
# step runs as a transient unit of its own (the driver's run_long), writes its result to
# @W@/<name>.json and its progress beside it; nothing of it is ended by a clock of ours.

T06A_DIR = f"{STATE}/t06a-serve"
T06A_TEXTS = f"{T06A_DIR}/texts"
# A4 of the thread (D73): the engine's account cannot search /var/lib/symbiont (root 0700), so the
# measuring tools' own files (the router's preset, the texts the perplexity tool reads, its base
# files) lie in a folder of the account's own beside its models; nothing of the state there.
T06A_ENGINE_DIR = str(Path(defaults.MODELS_DIR).parent / "t06a-engine")
T06A_LOG = "trial-question.txt"
# The trial's question (the plan's section 8, R7), appended to the decision log at the base.
T06A_QUESTION_LOG = (
    "Answer two questions from the document above alone, each in one short line. (1) According "
    "to decision D2, on which date did Intel archive IPEX-LLM? (2) According to part 2 of the "
    "T06 companion thread's closing packet, how many minutes passed from the creation of the "
    "docs pull request of part 1 to Max's merge?"
)
T06A_QUESTION_REFERENCE = (
    "Answer two questions from the document above alone, each in one short line. (1) What USB ID "
    "does the USB Wi-Fi adapter of the reference setup have? (2) What local tag does a loaded "
    "image get in the Vault?"
)
# The pinned server's help as the binary prints it, for probe/help (R8, R14, R15): each must stand
# in its option's text with the text's lines joined by single spaces.
HELP_QUOTES = {
    "-c,": "size of the prompt context (default: 0, 0 = loaded from model)",
    "-np,": "number of server slots (default: -1, -1 = auto)",
    "-kvu,": (
        "use single unified KV buffer shared across all sequences (default: enabled if number "
        "of slots is auto)"
    ),
    "--kv-unified-per-slot": (
        "context limit per parallel slot (default: unset, behavior unchanged). when set without "
        "-c/--ctx-size, the shared KV pool is sized to n_parallel*N"
    ),
    "-fit,": "whether to adjust unset arguments to fit in device memory ('on' or 'off', default: 'on')",
    "-cms,": "minimum spacing between context checkpoints in tokens (default: 8192, 0 = no minimum)",
    # R30 c (D111): the constant of the sum, the pinned server's own count per slot
    "-ctxcp,": "max number of context checkpoints to create per slot (default: 32)",
}
HELP_OPTIONS = (
    "-c,",
    "-np,",
    "-kvu,",
    "--kv-unified-per-slot",
    "-ctk,",
    "-ctv,",
    "-fa,",
    "-fit,",
    "--fit-target",
    "--fit-ctx",
    "-cram,",
    "-ctxcp,",
    "-cms,",
    "-to,",
    "--sse-ping-interval",
    "--models-max",
)
# The windows the thread read in the files' headers at the manifest's revisions (row
# model_own_context): probe/headers stops when the box's files say otherwise.
THREAD_WINDOWS = {
    "fast": 262144,
    "fast-vision": 262144,
    "deep": 262144,
    "deep-moe": 131072,
    "embed": 32768,
    "rerank": 40960,
    "qwen3-32b": 40960,
}
# Where the header names no full-attention layers (gpt-oss): the cache per token the thread took
# from T02's buffer at 8192 tokens (row model_cache_bytes_per_token), for the start check only.
KV_PER_TOKEN_F16_FALLBACK = {"deep-moe": 36864}
# Q8_0 holds 32 values in 34 bytes (ggml-common.h lines 251 to 256 at the pin).
Q8_FACTOR = (17, 32)
# The settings of the pinned images that the ledger cites, read in the Vault's containers.
SETTINGS_NAMES = (
    "AIOHTTP_CLIENT_TIMEOUT",
    "AIOHTTP_CLIENT_STREAM_IDLE_TIMEOUT",
    "AIOHTTP_CLIENT_TIMEOUT_MODEL_LIST",
    "CHAT_STREAM_RESPONSE_CHUNK_MAX_BUFFER_SIZE",
    "CHAT_RESPONSE_STREAM_DELTA_CHUNK_SIZE",
    "CONTEXT_COMPACTION_TOKEN_THRESHOLD",
    "WEBSOCKET_SERVER_PING_TIMEOUT",
    "JWT_EXPIRES_IN",
    "SESSION_EXPIRES_IN",
    "AUTOCOMPLETE_GENERATION_INPUT_MAX_LENGTH",
    "ENABLE_TITLE_GENERATION",
    "ENABLE_TAGS_GENERATION",
    "ENABLE_FOLLOW_UP_GENERATION",
    "ENABLE_RETRIEVAL_QUERY_GENERATION",
    "RAG_FULL_TEXT_CHAR_THRESHOLD",
    "RAG_FILE_MAX_SIZE",
    "RAG_FILE_MAX_COUNT",
    "KNOWLEDGE_MAX_FILE_SIZE",
    "KNOWLEDGE_MAX_FILE_COUNT",
    "KNOWLEDGE_MAX_UPLOAD_COUNT",
    "RAG_FILE_CONTENT_SEARCH_MAX_CHARS",
    "RAG_METADATA_MAX_VALUE_CHARS",
    "RAG_EMBEDDING_TIMEOUT",
    "RAG_EMBEDDING_BATCH_SIZE",
    "RAG_EMBEDDING_CONCURRENT_REQUESTS",
    "ENABLE_ASYNC_EMBEDDING",
    "RAG_EMBEDDING_BUFFER_SIZE",
    "RAG_RERANKING_BATCH_SIZE",
    "RAG_EXTERNAL_RERANKER_TIMEOUT",
    "RAG_TOP_K",
    "RAG_TOP_K_RERANKER",
    "CHUNK_SIZE",
    "CHUNK_OVERLAP",
    "CHUNK_MIN_SIZE_TARGET",
    "RAG_RELEVANCE_THRESHOLD",
    "WEB_SEARCH_RESULT_COUNT",
    "WEB_SEARCH_CONCURRENT_REQUESTS",
    "WEB_LOADER_TIMEOUT",
    "WEB_LOADER_CONCURRENT_REQUESTS",
    "WEB_FETCH_MAX_CONTENT_LENGTH",
    "SESSION_POOL_TIMEOUT",
    "get_client_timeout",
    "process_in_background",
    "max_tokens",
)
SETTINGS_FILES = (
    "env.py",
    "config.py",
    "utils/session_pool.py",
    "retrieval/loaders/main.py",
    "retrieval/utils.py",
    "routers/retrieval.py",
    "routers/files.py",
    "routers/tasks.py",
    "socket/main.py",
)
DOCLING_SETTINGS = (
    "max_document_timeout",
    "max_num_pages",
    "max_file_size",
    "max_sync_wait",
    "max_sources_per_request",
    "queue_max_size",
    "eng_loc_num_workers",
    "result_removal_delay",
    "timeout_keep_alive",
)

# The requests a measuring client sends from inside a serve's namespace: run as
# ``nsenter --net=/proc/<pid>/ns/net python3 -I -c REQUESTS`` with a JSON list on standard input;
# every request at once in a thread of its own, none with a timeout of ours.
REQUESTS = r"""
import json, sys, threading, time, urllib.error, urllib.request
data = json.load(sys.stdin)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
out = [None] * len(data["requests"])
def one(i, r):
    body = json.dumps(r["body"]).encode() if r.get("body") is not None else None
    h = {"Content-Type": "application/json"} if body is not None else {}
    if data.get("key"):
        h["Authorization"] = "Bearer " + data["key"]
    req = urllib.request.Request(r["url"], data=body, method=r.get("method", "POST" if body else "GET"), headers=h)
    t0 = time.time()
    try:
        with opener.open(req, timeout=None) as resp:
            out[i] = {"status": resp.status, "body": resp.read().decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        out[i] = {"status": e.code, "body": e.read().decode("utf-8", "replace")}
    except Exception as e:
        out[i] = {"status": None, "body": type(e).__name__}
    out[i]["seconds"] = round(time.time() - t0, 3)
    out[i]["started"] = round(t0, 3)
ts = [threading.Thread(target=one, args=(i, r)) for i, r in enumerate(data["requests"])]
for t in ts: t.start()
for t in ts: t.join()
print(json.dumps(out))
"""

T06A_PORT = 18200  # inside a serve's own namespace only; the namespace holds nothing else
# A9: the i915 device's own request timeout. The kernel cancels a GPU request that has not
# completed this long after its submission (drivers/gpu/drm/i915/gt/intel_gt_requests.c lines 239
# to 268 at v7.0, the message 259, the cancel 264; A10, point 3); probe/gpu-device-limit read it on
# the box as 20000, the Kconfig's default. The
# run with it off writes 0 into the device's copy in memory (debugfs) and this value back.
DEBUG_DRI = "/sys/kernel/debug/dri"
T06A_GPU_LIMIT_MS = 20000
GPU_LIMIT_OFF = "--gpu-limit-off"
KERNEL_GPU_GREP = r"i915|\bxe\b|drm|hang|reset|timeout|timed out"  # probe/kernel-gpu's (A8)
FENCE_GREP = "Fence expiration time out"  # the kernel's line of a cancelled request (A8, A12 R23)
# A12 part II, point 2: depth-probe/<m>'s question after the first tokens of the decision log.
T06A_QUESTION_PROBE = (
    "Answer from the document above alone, in one short line: according to decision D2, on which "
    "date did Intel archive IPEX-LLM?"
)
PPL_COMM = "llama-perplexit"  # the tool's name as the kernel prints it (15 characters of its comm)


def _t06a_paths(name: str) -> dict[str, str]:
    return {
        "result": f"{T06A_DIR}/{name}.json",
        "latest": f"{T06A_DIR}/{name}.latest.json",
        "log": f"{T06A_DIR}/{name}.serve.log",
    }


def _write_latest(name: str, data: dict) -> None:
    from symbiont_install.state import atomic_write_text

    atomic_write_text(Path(_t06a_paths(name)["latest"]), json.dumps(data, default=str), 0o600)


def _meminfo(host) -> dict[str, int]:
    text = host.read(host.proc_root / "meminfo") or ""
    return engine._kib_fields(text, ("MemTotal", "MemAvailable", "SwapFree", "SwapTotal", "Shmem"))


def _drm_sums(keys: list[dict[str, str]]) -> dict[str, int]:
    """The sums of a process's drm-resident-* and drm-total-* keys, in bytes."""
    sums = {"drm_resident": 0, "drm_total": 0}
    for fd in keys:
        for k, v in fd.items():
            parts = v.split()
            if not parts or not parts[0].isdigit():
                continue
            factor = {"KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}.get(
                parts[1] if len(parts) > 1 else "", 1
            )
            if k.startswith("drm-resident-"):
                sums["drm_resident"] += int(parts[0]) * factor
            elif k.startswith("drm-total-"):
                sums["drm_total"] += int(parts[0]) * factor
    return sums


def _process_fields(host, pid: int) -> dict[str, int]:
    text = host.read(host.proc_root / str(pid) / "status") or ""
    out = engine._kib_fields(
        text, ("VmRSS", "VmHWM", "VmSwap", "RssAnon", "RssFile", "RssShmem", "VmLck")
    )
    out.update(_drm_sums(engine.drm_keys(host, pid)))
    return out


def _cpu_ticks(host, pid: int) -> int | None:
    """utime + stime of /proc/<pid>/stat, in clock ticks."""
    text = host.read(host.proc_root / str(pid) / "stat") or ""
    rest = text.rsplit(")", 1)[-1].split()
    try:
        return int(rest[11]) + int(rest[12])
    except (IndexError, ValueError):
        return None


def _start_ticks(host, pid: int) -> int | None:
    text = host.read(host.proc_root / str(pid) / "stat") or ""
    rest = text.rsplit(")", 1)[-1].split()
    try:
        return int(rest[19])
    except (IndexError, ValueError):
        return None


def _drm_engine_ns(host, pid: int) -> int:
    total = 0
    for keys in engine.drm_keys(host, pid):
        for k, v in keys.items():
            if k.startswith(("drm-engine-", "drm-cycles-")):
                parts = v.split()
                if parts and parts[0].isdigit():
                    total += int(parts[0])
    return total


def _unit_pids(host, runner, unit: str) -> list[int]:
    return engine.unit_pids(host, runner, unit)


NOT_ACCOUNTED = "not accounted"


def _unit_group(host, runner, unit: str) -> tuple[bool, Path | None]:
    """Whether the unit has processes now (active and not exited), and its cgroup's folder."""
    show = _unit_show(runner, unit, "ActiveState", "SubState", "ControlGroup")
    running = (
        show.get("ActiveState") in ("active", "activating", "deactivating", "reloading")
        and show.get("SubState") != "exited"
    )
    group = (show.get("ControlGroup") or "").lstrip("/")
    return running, (host.sys("fs/cgroup") / group) if group else None


def _group_cpu_usec(host, root: Path | None) -> int | None:
    """usage_usec of the cgroup's cpu.stat: every process that ever ran in the group, ended
    ones too (A5)."""
    text = host.read(root / "cpu.stat") if root else None
    for line in (text or "").splitlines():
        k, _, v = line.partition(" ")
        if k == "usage_usec" and v.strip().isdigit():
            return int(v.strip())
    return None


def _group_read_bytes(host, root: Path | None) -> int | str:
    """The sum of rbytes over the devices of the cgroup's io.stat; a group without io.stat (no
    IO accounting) is not accounted (A5)."""
    text = host.read(root / "io.stat") if root else None
    if text is None:
        return NOT_ACCOUNTED
    return sum(int(f[7:]) for f in text.split() if f.startswith("rbytes=") and f[7:].isdigit())


def work_counters(host, runner, units: list[str]) -> dict[str, dict[str, Any]]:
    """What grows while a step is being worked on, per unit (the plan's 6.2; A5): the CPU time
    and the bytes read of the unit's cgroup, which count every process that ran in it, and the
    GPU engines' time of its live processes. One definition for the transient units and the
    installed ones."""
    out = {}
    for unit in units:
        running, root = _unit_group(host, runner, unit)
        cpu = _group_cpu_usec(host, root)
        if cpu is None and running:
            running, root = _unit_group(host, runner, unit)  # it may have ended between the two
            cpu = _group_cpu_usec(host, root)
        gpu = sum(_drm_engine_ns(host, pid) for pid in _unit_pids(host, runner, unit))
        out[unit] = {
            "running": running,
            "cpu_usec": cpu,
            "gpu_engine": gpu,
            "read_bytes": _group_read_bytes(host, root),
        }
    return out


def _qemu_processes(host) -> dict[str, int]:
    """The QEMU process of each domain, found by its guest name in its command line."""
    found: dict[str, int] = {}
    names = {m.domain: k for k, m in kvm.vms().items()}
    for entry in sorted(host.proc_root.iterdir(), key=lambda p: p.name):
        if not entry.name.isdigit():
            continue
        args = engine.cmdline(host, int(entry.name))
        if not args or "qemu-system" not in args[0]:
            continue
        joined = " ".join(args)
        for domain, key in names.items():
            if f"guest={domain}," in joined or f"guest={domain} " in joined + " ":
                found[key] = int(entry.name)
    return found


def _domain_memory(runner) -> dict[str, float | None]:
    out = {}
    for key, machine in kvm.vms().items():
        res = runner.run(
            [*kvm.VIRSH, "dumpxml", "--inactive", machine.domain], timeout=60, ok_codes=(0, 1)
        )
        out[key] = kvm.memory_gib(res.stdout) if res.returncode == 0 else None
    return out


def measure_terms(host, runner) -> dict[str, Any]:
    """probe/memory and probe/terms-end: the fields of D105's two terms in one probe."""
    from symbiont_install import memory

    mem = _meminfo(host)
    engine_procs = []
    for name, role in engine.ROLES.items():
        main = engine.main_pid(runner, role.unit)
        for pid in _unit_pids(host, runner, role.unit):
            fields = _process_fields(host, pid)
            engine_procs.append(
                {"role": name, "process": "main" if pid == main else "instance", **fields}
            )
    qemu = {}
    for key, pid in _qemu_processes(host).items():
        qemu[key] = {**_process_fields(host, pid), "start_ticks": _start_ticks(host, pid)}
    guests = _domain_memory(runner)
    q_terms = {
        key: memory.qemu_term(qemu[key].get("VmRSS", 0), int(guests[key] * 1024**3))
        for key in qemu
        if guests.get(key) is not None
    }
    h = None
    if "MemTotal" in mem and "MemAvailable" in mem:
        h = memory.host_term(
            mem["MemTotal"],
            mem["MemAvailable"],
            [q.get("VmRSS", 0) for q in qemu.values()],
            engine_procs,
        )
    return {
        "meminfo": mem,
        "engine": engine_procs,
        "qemu": qemu,
        "guest_memory_gib": guests,
        "Q": q_terms,
        "H": h,
        "shmem_beside_drm": [
            {"role": p["role"], "RssShmem": p.get("RssShmem"), "drm_resident": p["drm_resident"]}
            for p in engine_procs
            if p.get("drm_resident")
        ],
    }


VM_SHUTDOWN_LINES = re.compile(
    r"(Starting shutdown on guest|Shutdown of guest|Waiting for guest|Shutting down guests|"
    r"Running guests|Suspending guests|Starting suspend|Suspend of guest|shutting down, reason=)"
)


def measure_vm_shutdown(runner) -> dict[str, Any]:
    """The guests' stop at the reboot before this boot: libvirt-guests' lines of the previous
    boot's journal and the "shutting down" line of each domain's own log, with their times."""
    res = runner.run(
        [
            "journalctl",
            "-b",
            "-1",
            "-u",
            "libvirt-guests.service",
            "-o",
            "short-iso-precise",
            "--no-pager",
        ],
        timeout=120,
        ok_codes=(0, 1),
    )
    lines = [line for line in res.stdout.splitlines() if VM_SHUTDOWN_LINES.search(line)]
    kept = [re.sub(r"^(\S+) \S+ ", r"\1 ", line) for line in lines]  # the host's name dropped
    per_domain: dict[str, Any] = {}
    for key, machine in kvm.vms().items():
        start = next(
            (ln.split()[0] for ln in kept if f"Starting shutdown on guest: {machine.domain}" in ln),
            None,
        )
        end = next(
            (ln.split()[0] for ln in kept if f"Shutdown of guest {machine.domain} complete" in ln),
            None,
        )
        seconds = None
        if start and end:
            with contextlib.suppress(ValueError):
                seconds = round(
                    (
                        dt.datetime.fromisoformat(end) - dt.datetime.fromisoformat(start)
                    ).total_seconds(),
                    3,
                )
        log = runner.run(
            [
                "sh",
                "-c",
                f"grep -E 'shutting down, reason=' {defaults.VM_LOG_DIR}/{machine.domain}.log | tail -3",
            ],
            timeout=60,
            ok_codes=(0, 1),
        )
        per_domain[key] = {
            "start": start,
            "end": end,
            "seconds": seconds,
            "qemu_log_lines": log.stdout.strip().splitlines(),
        }
    return {"journal_lines": kept or ["no such line"], "domains": per_domain}


def _help_blocks(text: str) -> dict[str, str]:
    """The pinned help's text per option: its line and the continuation lines after it."""
    blocks: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("-") and not line.startswith(" " * 10):
            current = None
            names = set(re.split(r"[,\s]+", re.split(r"\s{2,}", stripped)[0]))
            for opt in HELP_OPTIONS:
                if opt.rstrip(",") in names:
                    current = opt
                    blocks[opt] = [line]
                    break
            continue
        if current is not None:
            if not stripped:
                current = None
                continue
            blocks[current].append(line)
    return {k: "\n".join(v) for k, v in blocks.items()}


def measure_help(runner) -> tuple[dict[str, Any], int]:
    state = engine.read_state(Path(STATE)) or {}
    server = state.get("server") or engine.server_path(state.get("backend", "vulkan"))
    res = runner.run(
        ["runuser", "-u", defaults.ENGINE_USER, "--", server, "--help"],
        timeout=120,
        ok_codes=(0, 1),
    )
    blocks = _help_blocks(res.stdout + "\n" + res.stderr)
    verdicts = {}
    for opt, quote in HELP_QUOTES.items():
        joined = re.sub(r"\s+", " ", blocks.get(opt, "")).strip()
        verdicts[opt] = quote in joined
    ok = all(verdicts.values())
    return {"lines": blocks, "contained": verdicts, "ok": ok}, 0 if ok else 3


def measure_headers() -> tuple[dict[str, Any], int]:
    from symbiont_install import gguf, manifest

    out: dict[str, Any] = {}
    ok = True
    for entry in manifest.load():
        path = Path(engine.model_path(entry))
        if not path.is_file():
            out[entry.name] = {"on_the_box": False}
            continue
        try:
            summary = gguf.attention_summary(gguf.read(path))
        except gguf.HeaderError as exc:
            out[entry.name] = {"error": str(exc)}
            ok = False
            continue
        b16 = summary.get("bytes_per_token_f16")
        summary["bytes_per_token_q8_0"] = b16 * Q8_FACTOR[0] // Q8_FACTOR[1] if b16 else None
        summary["file_size"] = path.stat().st_size
        summary["window_as_the_thread_read_it"] = summary["context_length"] == THREAD_WINDOWS.get(
            entry.name
        )
        ok = ok and summary["window_as_the_thread_read_it"]
        out[entry.name] = summary
    return out, 0 if ok else 3


def measure_settings(runner, inst) -> dict[str, Any]:
    """file:line of every name the ledger cites, in the pinned images of the Vault (read only)."""
    pattern = "|".join(re.escape(n) for n in SETTINGS_NAMES)
    files = " ".join(f"/app/backend/open_webui/{f}" for f in SETTINGS_FILES)
    webui = _vm_run(
        runner,
        inst,
        stacks.compose_command(
            "exec", "-T", "open-webui", "sh", "-c", f"grep -n -E '{pattern}' {files}"
        ),
        timeout=120,
    )
    dpattern = "|".join(DOCLING_SETTINGS)
    docling = _vm_run(
        runner,
        inst,
        stacks.compose_command(
            "exec",
            "-T",
            "docling",
            "sh",
            "-c",
            'f=$(python3 -c "import docling_serve, os; print(os.path.dirname(docling_serve.__file__))")/settings.py; '
            f"grep -n -E '{dpattern}' \"$f\"",
        ),
        timeout=120,
    )
    return {
        "open_webui": webui.stdout.strip().splitlines(),
        "docling_serve": docling.stdout.strip().splitlines(),
    }


def measure_put_texts() -> tuple[dict[str, Any], int]:
    """stdin: a tar of the texts; into @W@/texts (root 0700), nothing else."""
    raw = sys.stdin.buffer.read()
    target = Path(T06A_TEXTS)
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    count = 0
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar.getmembers():
            if not member.isfile() or "/" in member.name or member.name.startswith("."):
                raise ValueError("a text of the tar is not a plain file of a flat name")
            data = tar.extractfile(member).read()
            (target / member.name).write_bytes(data)
            count += 1
    return {"texts": count, "bytes": len(raw)}, 0


def _as_engine(runner, *argv: str) -> int:
    """A test as the engine's account, without a shell (A4, point 2)."""
    return runner.run(
        ["runuser", "-u", defaults.ENGINE_USER, "--", *argv], timeout=60, ok_codes=(0, 1)
    ).returncode


def measure_dirs(runner) -> tuple[dict[str, Any], int]:
    """serve/dir (A4): @W@ root 0700, @E@ the engine's account's 0700; then, read-only and as the
    account, @E@ writable for it and @W@ not reachable for it."""
    w, e = Path(T06A_DIR), Path(T06A_ENGINE_DIR)
    w.mkdir(mode=0o700, exist_ok=True)
    os.chmod(w, 0o700)
    e.mkdir(mode=0o700, exist_ok=True)
    shutil.chown(e, defaults.ENGINE_USER, defaults.ENGINE_USER)
    os.chmod(e, 0o700)
    verdicts = {
        "engine_folder_writable_for_the_account": _as_engine(runner, "test", "-w", T06A_ENGINE_DIR)
        == 0,
        "scratch_folder_reachable_for_the_account": _as_engine(runner, "test", "-e", T06A_DIR) == 0,
        "scratch_mode": oct(w.stat().st_mode & 0o777),
        "engine_folder_mode": oct(e.stat().st_mode & 0o777),
    }
    ok = (
        verdicts["engine_folder_writable_for_the_account"]
        and not verdicts["scratch_folder_reachable_for_the_account"]
    )
    return verdicts, 0 if ok else 3


def measure_clean(runner) -> tuple[dict[str, Any], int]:
    """serve/clean (A4, point 6): @W@ and @E@ removed, and both shown gone."""
    for path in (T06A_DIR, T06A_ENGINE_DIR):
        shutil.rmtree(path, ignore_errors=True)
    gone = {path: not Path(path).exists() for path in (T06A_DIR, T06A_ENGINE_DIR)}
    return {"gone": gone}, 0 if all(gone.values()) else 3


def _texts() -> dict[str, str]:
    root = Path(T06A_TEXTS)
    return {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted(root.iterdir())}


TOKEN_COUNT_RE = re.compile(r"Total number of tokens: (\d+)")


def measure_counts(runner, name: str) -> tuple[dict[str, Any], int]:
    """Every text in each chat model's own tokens, by the pinned llama-tokenize."""
    from symbiont_install import manifest

    state = engine.read_state(Path(STATE)) or {}
    tool = f"{engine.server_dir(state.get('backend', 'vulkan'))}/llama-tokenize"
    texts = _texts()
    out: dict[str, Any] = {"texts": {}, "models": []}
    for entry in manifest.load():
        if entry.role != "chat" or not Path(engine.model_path(entry)).is_file():
            continue
        out["models"].append(entry.name)
        for i, (text_name, text) in enumerate(texts.items()):
            res = runner.run(
                [
                    "runuser",
                    "-u",
                    defaults.ENGINE_USER,
                    "--",
                    tool,
                    "-m",
                    engine.model_path(entry),
                    "--stdin",
                    "--ids",
                    "--show-count",
                    "--log-disable",
                ],
                timeout=None,
                ok_codes=(0, 1),
                input_text=text,
            )
            m = TOKEN_COUNT_RE.search(res.stdout)
            row = out["texts"].setdefault(text_name, {"characters": len(text)})
            row[entry.name] = int(m.group(1)) if m and res.returncode == 0 else None
            _write_latest(name, {"model": entry.name, "text": i + 1, "of": len(texts)})
    return out, 0


# --- the measuring serves ----------------------------------------------------------------------


def _entry(name: str):
    from symbiont_install import manifest

    for e in manifest.load():
        if e.name == name:
            return e
    raise ValueError(f"no manifest entry {name!r}")


def _place(entry) -> str:
    from symbiont_install import manifest

    state = engine.read_state(Path(STATE)) or {}
    return manifest.place(entry, state.get("backend", "vulkan"))


def _cores(host) -> int:
    from symbiont_install import hw

    return hw.detect_cpu(host)["physical_cores"]


def credential_path(unit: str) -> str:
    """Where systemd puts a system service's credential (LoadCredential=): the fixed path, so that
    no specifier of a transient unit's command line has to be expanded."""
    return f"/run/credentials/{unit}.service/{engine.CREDENTIAL}"


def serve_argv(
    entry,
    place: str,
    *,
    slots: int,
    cache: str,
    fa: str,
    window: int,
    threads: int,
    unit: str,
    ubatch: int | None = None,
    verbosity: int | None = None,
) -> list[str]:
    state = engine.read_state(Path(STATE)) or {}
    argv = [
        engine.server_path(state.get("backend", "vulkan")),
        "--host",
        "127.0.0.1",
        "--port",
        str(T06A_PORT),
        "--api-key-file",
        credential_path(unit),
        "-m",
        engine.model_path(entry),
    ]
    if entry.role in engine.SERVER_FLAGS:
        argv.append(engine.SERVER_FLAGS[entry.role])
    if place == "gpu":
        argv += ["-ngl", str(engine.GPU_LAYERS)]
    else:
        argv += ["--device", "none", "-t", str(threads)]
    argv += [
        "--parallel", str(slots),
        "--kv-unified-per-slot", str(window),
        "--cache-type-k", cache,
        "--cache-type-v", cache,
        "--flash-attn", fa,
        "--fit", "off",
        "--cache-ram", str(engine.CACHE_RAM_MIB),
        "--no-webui",
    ]  # fmt: skip
    if ubatch:
        argv += ["--ubatch-size", str(ubatch)]  # A9, point 4: a condition of the measurement
    if verbosity is not None:
        argv += ["-lv", str(verbosity)]  # R29 a: the checkpoint line is at trace level (4)
    return argv


def transient_argv(unit: str, argv: list[str], *, bound: int, gpu: bool, log: str) -> list[str]:
    """A measuring serve: the engine's account and sandbox, its own namespace, its bound."""
    state = engine.read_state(Path(STATE)) or {}
    nodes = state.get("render_nodes") if gpu else None
    return [
        "systemd-run",
        "--quiet",
        f"--unit={unit}",
        "-p", "Type=exec",
        f"--uid={defaults.ENGINE_USER}",
        f"--gid={defaults.ENGINE_USER}",
        "-p", "SupplementaryGroups=render",
        "-p", "SupplementaryGroups=video",
        "-p", f"LoadCredential={engine.CREDENTIAL}:{engine.key_path()}",
        "-p", f"MemoryMax={bound}",
        "-p", "MemorySwapMax=0",
        "-p", "OOMScoreAdjust=1000",
        "-p", "IOAccounting=yes",
        "-p", f"CacheDirectory={engine.cache_name()}",
        "-p", f"StandardOutput=append:{log}",
        "-p", f"StandardError=append:{log}",
        "--setenv=LC_ALL=C",
        f"--setenv=XDG_CACHE_HOME={defaults.ENGINE_CACHE_DIR}",
        f"--setenv=HOME={defaults.ENGINE_CACHE_DIR}",
        *(f"--property={d.key}={d.value}" for d in engine.sandbox(nodes or None)),
        *argv,
    ]  # fmt: skip


def _unit_show(runner, unit: str, *props: str) -> dict[str, str]:
    res = runner.run(
        ["systemctl", "show", *(f"-p{p}" for p in props), unit], timeout=30, ok_codes=(0, 1)
    )
    return dict(line.split("=", 1) for line in res.stdout.splitlines() if "=" in line)


GROUP_COUNTERS = ("memory.peak", "memory.current", "memory.events", "memory.stat")
# A14 point 2: a perplexity run's group exists only while the tool runs. systemd removes a
# service's group when it enters "exited" (src/core/service.c lines 1262 to 1265 at v255.4)
# and keeps no memory counter of it then (src/core/cgroup.c line 3134, lines 4046 to 4100).
PPL_GROUP_ABSENT = {
    "absent": list(GROUP_COUNTERS),
    "why": 'not read: systemd removes the tool\'s group when its service enters "exited" '
    "(src/core/service.c lines 1262 to 1265 at v255.4) and keeps no memory counter of it "
    "(src/core/cgroup.c line 3134, lines 4046 to 4100)",
}


def _group_counters(unit: str, root: str = "/sys/fs/cgroup/system.slice") -> dict[str, Any]:
    """The group's memory counters while it exists; a counter that could not be read is named
    under "absent", never recorded as a figure (A13 point 3 g)."""
    folder = Path(root) / unit
    out: dict[str, Any] = {}
    for name in ("memory.peak", "memory.current"):
        with contextlib.suppress(OSError, ValueError):
            out[name] = int((folder / name).read_text().strip())
    with contextlib.suppress(OSError):
        out["memory.events"] = dict(
            line.split() for line in (folder / "memory.events").read_text().splitlines() if line
        )
    with contextlib.suppress(OSError):
        stat = dict(
            line.split() for line in (folder / "memory.stat").read_text().splitlines() if line
        )
        out["memory.stat"] = {k: int(stat[k]) for k in ("anon", "file") if k in stat}
    absent = [name for name in GROUP_COUNTERS if name not in out]
    if absent:
        out["absent"] = absent
    return out


def _requests(pid: int, key: str | None, requests: list[dict], runner) -> list[dict]:
    payload = json.dumps({"key": key, "requests": requests})
    res = runner.run(
        ["nsenter", f"--net=/proc/{pid}/ns/net", "python3", "-I", "-c", REQUESTS],
        timeout=None,
        ok_codes=(0, 1),
        input_text=payload,
    )
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return [{"status": None, "body": f"exit {res.returncode}"} for _ in requests]


def _wait_health(host, runner, unit: str) -> tuple[int | None, float]:
    """Until the serve's own /health answers 200 from inside its namespace, or its unit ends;
    no clock of ours (the driver watches the work counters)."""
    begin = time.monotonic()
    while True:
        show = _unit_show(runner, unit, "MainPID", "ActiveState")
        pid = int(show.get("MainPID", "0") or 0)
        if show.get("ActiveState") in ("failed", "inactive") and pid == 0:
            return None, time.monotonic() - begin
        if pid:
            answer = _requests(
                pid,
                None,
                [{"url": f"http://127.0.0.1:{T06A_PORT}/health", "method": "GET"}],
                runner,
            )[0]
            if answer.get("status") == 200:
                return pid, time.monotonic() - begin
        time.sleep(0.5)  # the start helper's reading interval (T04, wait-health.py.tmpl)


DEVICE_LINE_RE = re.compile(r"using device \S+ \((.*)\) .*?- (\d+) MiB free")
PROGRESS_RE = re.compile(r"prompt processing[^\n]*?n_tokens = +(\d+)[^\n]*?progress = ([\d.]+)")
PROGRESS_T_RE = re.compile(
    r"prompt processing[^\n]*?n_tokens = +(\d+)[^\n]*?progress = ([\d.]+)[^\n]*?t = +([\d.]+) s"
)
PROGRESS_LINE_RE = re.compile(r"^.*prompt processing.*$", re.M)


def _serve_log(name: str) -> str:
    with contextlib.suppress(OSError):
        return Path(_t06a_paths(name)["log"]).read_text(encoding="utf-8", errors="replace")
    return ""


def _predicted_need(
    entry, place: str, slots: int, cache: str, window: int, earlier: dict | None
) -> int:
    """What the load needs by the header's arithmetic or by the loads before it: on the GPU the
    file and the cache (device memory is the system's on the K9), on the CPU the cache alone
    (the anonymous memory; the file's pages are the page cache, R9 a)."""
    if earlier and slots == 1 and earlier.get("one") is not None:
        return earlier["one"]  # the box's figure of the 1-slot load itself (A13 point 4)
    if earlier and earlier.get("base") is not None and earlier.get("per_window"):
        anon = earlier["base"] + slots * earlier["per_window"]
        return anon
    from symbiont_install import gguf

    summary = gguf.attention_summary(gguf.read(engine.model_path(entry)))
    per = summary.get("bytes_per_token_f16") or KV_PER_TOKEN_F16_FALLBACK.get(entry.name)
    if per is None:
        raise ValueError(f"{entry.name}: no cache per token from the header or the records")
    if cache == "q8_0":
        per = per * Q8_FACTOR[0] // Q8_FACTOR[1]
    kv = per * window * slots
    return kv + (entry.size if place == "gpu" else 0)


def _earlier(model: str, cache: str) -> dict | None:
    """The 1-slot load, and the base and the cost per window from this stage's 1-slot and 2-slot
    loads of the model with this cache type."""
    one = two = None
    part = {"q8_0": "q8", "f16": "f16"}.get(cache, cache)
    for path in sorted(Path(T06A_DIR).glob(f"serve-{model}-{part}-*.json")):
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(path.read_text())
            if not data.get("started"):
                continue
            if data.get("slots") == 1:
                one = data.get("need")
            elif data.get("slots") == 2:
                two = data.get("need")
    if one is None:
        return None
    if two is None:
        return {"one": one, "base": None, "per_window": None}
    return {"one": one, "base": one - (two - one), "per_window": two - one}


def _need_of(instance: dict, place: str, entry) -> int:
    """B + nR as 4.4 counts it: anonymous and shared memory and device memory."""
    return (
        int(instance.get("RssAnon", 0))
        + int(instance.get("RssShmem", 0))
        + int(instance.get("drm_resident", 0))
    )


def _run_serve(
    host,
    runner,
    name: str,
    entry,
    *,
    slots: int,
    cache: str,
    fa: str = "on",
    known_answer: bool = True,
    bound: int | None = None,
    window: int | None = None,
    start_check: bool = True,
    suffix: str = "",
    ubatch: int | None = None,
    verbosity: int | None = None,
) -> dict[str, Any]:
    from symbiont_install import gguf

    place = _place(entry)
    window = window or gguf.read(engine.model_path(entry)).context_length
    key = _engine_key()
    before = _meminfo(host)
    out: dict[str, Any] = {
        "model": entry.name, "place": place, "slots": slots, "cache": cache, "flash_attn": fa,
        "window": window, "before": before,
    }  # fmt: skip
    need = _predicted_need(entry, place, slots, cache, window, _earlier(entry.name, cache))
    out["predicted_need"] = need
    available = before.get("MemAvailable", 0)
    if start_check and need > available:
        out.update(started=False, why=f"not started: needs {need}, available {available}")
        return out
    unit = f"symbiont-t06a-serve-{name}{suffix}"
    log = _t06a_paths(name + suffix)["log"]
    argv = serve_argv(
        entry,
        place,
        slots=slots,
        cache=cache,
        fa=fa,
        window=window,
        threads=_cores(host),
        unit=unit,
        ubatch=ubatch,
        verbosity=verbosity,
    )
    bound = bound if bound is not None else available
    res = runner.run(
        transient_argv(unit, argv, bound=bound, gpu=place == "gpu", log=log),
        timeout=120,
        ok_codes=(0, 1),
    )
    out.update(started=res.returncode == 0, bound=bound, unit_started_exit=res.returncode)
    if res.returncode != 0:
        out["why"] = (res.stderr or res.stdout)[-300:]
        return out
    pid, seconds = _wait_health(host, runner, unit)
    text = _serve_log(name + suffix)
    load = engine.server_load_line(text)
    out["load_seconds"] = round(seconds, 1)
    out["load_line"] = (
        None
        if load is None
        else {"slots": load.slots, "window": load.window, "unified": load.unified}
    )
    dev = DEVICE_LINE_RE.search(text)
    out["device_line"] = {"device": dev.group(1), "free_mib": int(dev.group(2))} if dev else None
    if pid is None:
        show = _unit_show(runner, unit, "Result", "ExecMainCode", "ExecMainStatus")
        out.update(
            loaded=False,
            unit=show,
            last_lines=text.splitlines()[-8:],
            group=_group_counters(f"{unit}.service"),
        )
        runner.run(["systemctl", "reset-failed", unit], timeout=30, ok_codes=(0, 1, 5))
        return out
    out["loaded"] = True
    out["unit_pid"] = pid
    out["key_check"] = key_check(pid, key, runner)
    if not out["key_check"]["pass"]:
        return out
    if known_answer:
        body = engine.chat_body(entry.name)
        answer = _requests(
            pid,
            key,
            [{"url": f"http://127.0.0.1:{T06A_PORT}/v1/chat/completions", "body": body}],
            runner,
        )[0]
        content = (
            engine.chat_content(answer.get("body", "").encode())
            if answer.get("status") == 200
            else None
        )
        ok, why = (
            engine.judge(content)
            if answer.get("status") == 200
            else (False, f"status {answer.get('status')}")
        )
        timings = (_json_or_none(answer.get("body", "")) or {}).get("timings") or {}
        out["known_answer"] = {
            "status": answer.get("status"), "pass": ok, "why": why, "seconds": answer.get("seconds"),
            "prompt_per_second": timings.get("prompt_per_second"),
            "predicted_per_second": timings.get("predicted_per_second"),
        }  # fmt: skip
    out["with_it"] = _meminfo(host)
    out["instance"] = _process_fields(host, pid)
    out["need"] = _need_of(out["instance"], place, entry)
    out["file_size"] = entry.size
    out["group"] = _group_counters(f"{unit}.service")
    return out


def key_check(pid: int, key: str | None, runner) -> dict[str, Any]:
    """A5, point 5: a serve answers 401 without the key and 200 with it (the key file at the
    credential's fixed path); only the statuses are kept."""
    url = f"http://127.0.0.1:{T06A_PORT}/v1/models"
    without = _requests(pid, None, [{"url": url, "method": "GET"}], runner)[0].get("status")
    with_it = _requests(pid, key, [{"url": url, "method": "GET"}], runner)[0].get("status")
    return {
        "without_the_key": without,
        "with_the_key": with_it,
        "pass": (without, with_it) == (401, 200),
    }


def _key_failed(data: dict) -> bool:
    return (data.get("key_check") or {}).get("pass") is False


def _stop_serve(runner, unit: str) -> None:
    runner.run(["systemctl", "stop", unit], timeout=None, ok_codes=(0, 1, 5))
    runner.run(["systemctl", "reset-failed", unit], timeout=30, ok_codes=(0, 1, 5))


def measure_serve(
    host,
    runner,
    name: str,
    model: str,
    slots: int,
    cache: str,
    *,
    now: Callable[[], dt.datetime] | None = None,
) -> tuple[dict, int]:
    since = _stamp(now)
    entry = _entry(model)
    data = _run_serve(host, runner, name, entry, slots=slots, cache=cache)
    _stop_serve(runner, f"symbiont-t06a-serve-{name}")
    if data.get("place") == "gpu" and data.get("unit_pid"):
        data["fence"] = fence_lines(runner, since, _stamp(now), f"[{data['unit_pid']}]")
        if data["fence"]["own"]:
            data["cut"] = CUT
            return data, 3
    if not data.get("started") and slots == 1:
        return data, 3  # the row's stop: one window does not fit
    if data.get("started") and not data.get("loaded"):
        return data, 3
    if _key_failed(data):
        return data, 3
    if (data.get("known_answer") or {}).get("pass") is False:
        return data, 3  # D95 point 4: a model that does not answer is reported before anything else
    load = data.get("load_line")
    if (
        data.get("loaded")
        and load
        and (load["slots"], load["window"], load["unified"]) != (slots, data["window"], False)
    ):
        data["mismatch"] = True
        return data, 3
    return data, 0


def as_hyphens(text: str) -> str:
    """A13 point 2: every character of Unicode's category Pd (dash punctuation) and U+2212 (the
    minus sign) counts as U+002D before the comparison of section 8."""
    return "".join("-" if ch == "\u2212" or unicodedata.category(ch) == "Pd" else ch for ch in text)


def judge_trial(content: str | None, kind: str = "log") -> tuple[bool, str]:
    """Section 8's verdicts (the trial's and the probes'); the verdict is on the date and the
    figures, not on the characters (A13 point 2). The known answers' judge is engine.judge."""
    text = as_hyphens(engine.normalise_answer(as_hyphens(content or "")))
    if kind in ("log", "date"):
        date = bool(re.search(r"2026-01-28|28 january,? 2026|january 28,? 2026", text))
        if kind == "date":
            return date, f"date {date}"  # depth-probe/<m> (A12 part II, point 2)
        minutes = bool(re.search(r"\b63\b", text))
        return date and minutes, f"date {date}, minutes {minutes}"
    usb = "0e8d:7961" in text
    tag = "symbiont-pin" in text
    return usb and tag, f"usb id {usb}, tag {tag}"


def trial_body(text: str, question: str) -> dict[str, Any]:
    body = engine.chat_body("x")
    body["messages"] = [{"role": "user", "content": text + "\n\n" + question}]
    body["logprobs"] = True
    body["top_logprobs"] = 1
    return body


def gpu_limit_dirs(root: str = DEBUG_DRI) -> list[Path]:
    """The i915 device's directories under debugfs (one device stands under several names)."""
    found = []
    with contextlib.suppress(OSError):
        for d in sorted(Path(root).iterdir()):
            with contextlib.suppress(OSError):
                if (d / "name").read_text(encoding="utf-8").startswith("i915 ") and (
                    d / "i915_params" / "request_timeout_ms"
                ).exists():
                    found.append(d)
    return found


def read_gpu_limit(dirs: list[Path]) -> dict[str, str]:
    values = {}
    for d in dirs:
        try:
            values[d.name] = (d / "i915_params" / "request_timeout_ms").read_text().strip()
        except OSError as exc:
            values[d.name] = f"not read: {exc.strerror or exc}"
    return values


def set_gpu_limit(value: int, dirs: list[Path]) -> dict[str, Any]:
    """A9: the value written into the device's copy in memory through its card's directory, then
    read back under every name of the device; nothing on disk, nothing under /etc."""
    card = next(
        (d for d in dirs if d.name.isdigit() and int(d.name) < 64), dirs[0] if dirs else None
    )
    out: dict[str, Any] = {"written": value, "through": card.name if card else None}
    if card is None:
        return {**out, "read_back": {}, "pass": False, "why": "no i915 directory under debugfs"}
    try:
        (card / "i915_params" / "request_timeout_ms").write_text(f"{value}\n")
    except OSError as exc:
        out["why"] = f"not written: {exc.strerror or exc}"
    back = read_gpu_limit(dirs)
    return {
        **out,
        "read_back": back,
        "pass": bool(back) and all(v == str(value) for v in back.values()),
    }


def measure_gpu_limit(value: int | None, root: str = DEBUG_DRI) -> tuple[dict, int]:
    """``box measure gpu-limit [--set 20000]``: the device's request timeout read, or written back
    and read back (the driver's write-back of A9, point 3)."""
    dirs = gpu_limit_dirs(root)
    if value is None:
        values = read_gpu_limit(dirs)
        return {"read": values}, 0 if values else 3
    data = set_gpu_limit(value, dirs)
    return data, 0 if data["pass"] else 3


def journal_entries(text: str) -> list[str]:
    """The journal's entries in journalctl's output, never a line of journalctl's own: "-- No
    entries --" where nothing matched (exit 1), "-- Boot <id> --" between two boots (A10, point 2)."""
    return [x for x in text.splitlines() if x.strip() and not re.fullmatch(r"-- .* --", x)]


def kernel_gpu_lines(runner, since: str, pid: int | None, own: str | None = None) -> dict[str, Any]:
    """probe/kernel-gpu's command since ``since``: the lines that name the process (``[pid]``, or
    ``own`` where no id is kept), and every line of a hang or a reset."""
    text = runner.run(
        ["journalctl", "-k", "--since", since, "--grep", KERNEL_GPU_GREP, "--no-pager"],
        timeout=60, ok_codes=(0, 1),
    ).stdout  # fmt: skip
    lines = journal_entries(text)
    marker = own or (f"[{pid}]" if pid is not None else None)
    mine = [ln for ln in lines if marker and marker in ln]
    hang = [ln for ln in lines if re.search(r"hang|reset", ln, re.IGNORECASE)]
    return {
        "since": since,
        "lines": len(lines),
        "for_the_pid": len(mine),
        "hang_or_reset": len(hang),
        "pid_lines": mine,
        "hang_or_reset_lines": hang,
    }


def fence_lines(runner, since: str, until: str, own: str) -> dict[str, Any]:
    """A12, R23: the kernel's fence lines in a step's own window, and those that name its own
    process (a serve's ``[pid]``, the perplexity tool's name); journalctl's own lines are none."""
    text = runner.run(
        ["journalctl", "-k", "--since", since, "--until", until, "--grep", FENCE_GREP, "--no-pager"],
        timeout=60, ok_codes=(0, 1),
    ).stdout  # fmt: skip
    lines = journal_entries(text)
    mine = [ln for ln in lines if own in ln]
    return {
        "since": since,
        "until": until,
        "lines": len(lines),
        "own": len(mine),
        "own_lines": mine,
    }


CUT = "the kernel cancelled requests of this step's own process (R23): its result is cut"


def _stamp(clock: Callable[[], dt.datetime] | None) -> str:
    return (clock or (lambda: dt.datetime.now(dt.UTC)))().strftime("%Y-%m-%d %H:%M:%S UTC")


def with_gpu_limit_off(
    dri: str, label: dict[str, Any], run: Callable[[], tuple[dict, int]]
) -> tuple[dict, int]:
    """A9 point 3, A11, A12: the device's value read (20000, else nothing written), 0 written and
    read back before ``run``, and 20000 written back and read back whatever ends it."""
    dirs = gpu_limit_dirs(dri)
    limit: dict[str, Any] = {"before": read_gpu_limit(dirs)}
    if not dirs or any(v != str(T06A_GPU_LIMIT_MS) for v in limit["before"].values()):
        limit["why"] = f"the device's value is not {T06A_GPU_LIMIT_MS}: nothing written"
        return {**label, "gpu_limit": limit}, 3
    limit["off"] = set_gpu_limit(0, dirs)
    if not limit["off"]["pass"]:
        limit["back"] = set_gpu_limit(T06A_GPU_LIMIT_MS, dirs)
        return {**label, "gpu_limit": limit}, 3
    data: dict[str, Any] = dict(label)
    code = 3
    try:
        data, code = run()
    finally:
        limit["back"] = set_gpu_limit(T06A_GPU_LIMIT_MS, dirs)
        data["gpu_limit"] = limit
    return data, code if limit["back"]["pass"] else 3


def measure_depth(
    host,
    runner,
    name: str,
    model: str,
    cache: str,
    *,
    gpu_limit_off: bool = False,
    ubatch: int | None = None,
    first_tokens: int | None = None,
    checkpoints: bool = False,
    now: Callable[[], dt.datetime] | None = None,
    dri: str = DEBUG_DRI,
) -> tuple[dict, int]:
    """Item 8, A9's two runs and A11: with the kernel's request timeout off for the run (written
    back whatever ends the run) or with a physical batch of ``ubatch`` tokens (A9, point 4); with
    ``first_tokens``, depth-probe/<m> (A12 part II, point 2); with ``checkpoints``, ckpt/<m>
    (R29): the server at verbosity 4, its checkpoint lines read, and on the GPU without the limit
    off R23's fence reading at its end."""
    since = _stamp(now)
    extra: dict[str, Any] = {"first_tokens": first_tokens} if first_tokens else {}
    if checkpoints:
        extra["checkpoints"] = True
    if not gpu_limit_off:
        data, code = _depth(
            host, runner, name, model, cache, ubatch=ubatch, since=since if ubatch else None,
            **extra,
        )  # fmt: skip
        if checkpoints and data.get("place") == "gpu" and data.get("unit_pid"):
            data["fence"] = fence_lines(runner, since, _stamp(now), f"[{data['unit_pid']}]")
            if data["fence"]["own"]:
                data["cut"] = CUT
                return data, 3
        return data, code
    return with_gpu_limit_off(
        dri,
        {"model": model},
        lambda: _depth(host, runner, name, model, cache, ubatch=ubatch, since=since, **extra),
    )


def _first_tokens(pid: int, text: str, n: int, runner) -> tuple[str | None, dict[str, Any]]:
    """A12 part II, point 2: the first ``n`` tokens of ``text`` by the model's own tokenizer, the
    serve's /tokenize (no special tokens) and /detokenize."""
    url, key = f"http://127.0.0.1:{T06A_PORT}", _engine_key()
    tok = _requests(pid, key, [{"url": f"{url}/tokenize", "body": {"content": text}}], runner)[0]
    tokens = (
        (_json_or_none(tok.get("body", "")) or {}).get("tokens")
        if tok.get("status") == 200
        else None
    )
    if not tokens:
        return None, {"asked": n, "why": f"tokenize: status {tok.get('status')}"}
    back = _requests(
        pid, key, [{"url": f"{url}/detokenize", "body": {"tokens": tokens[:n]}}], runner
    )[0]
    content = (
        (_json_or_none(back.get("body", "")) or {}).get("content")
        if back.get("status") == 200
        else None
    )
    if content is None:
        return None, {
            "asked": n,
            "of": len(tokens),
            "why": f"detokenize: status {back.get('status')}",
        }
    return content, {"asked": n, "of": len(tokens), "characters": len(content)}  # fmt: skip


def stretch_fit(points: list[tuple[int, float]]) -> dict[str, Any] | None:
    """A12 part II, point 2: each stretch's seconds against its middle depth by least squares, over
    the stretches of the server's batch (the most common size), with the misfit beside it."""
    pts = [(0, 0.0), *points]
    stretches = [
        (b - a, (a + b) / 2, tb - ta)
        for (a, ta), (b, tb) in zip(pts, pts[1:], strict=False)
        if b > a
    ]
    if not stretches:
        return None
    sizes = [s for s, _, _ in stretches]
    size = max(set(sizes), key=lambda v: (sizes.count(v), v))
    xs = [m for s, m, _ in stretches if s == size]
    ys = [t for s, _, t in stretches if s == size]
    if len(xs) < 2:
        return {"size": size, "stretches": len(xs)}
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    c1 = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / sum(
        (x - mx) ** 2 for x in xs
    )
    c0 = my - c1 * mx
    res = [y - (c0 + c1 * x) for x, y in zip(xs, ys, strict=True)]
    return {
        "size": size, "stretches": len(xs), "seconds_at_0": round(c0, 4), "seconds_per_token_of_depth": c1,
        "misfit_max_s": round(max(abs(r) for r in res), 3),
        "misfit_rms_s": round((sum(r * r for r in res) / len(res)) ** 0.5, 3),
    }  # fmt: skip


def _depth(
    host,
    runner,
    name: str,
    model: str,
    cache: str,
    *,
    ubatch: int | None,
    since: str | None,
    first_tokens: int | None = None,
    checkpoints: bool = False,
) -> tuple[dict, int]:
    entry = _entry(model)
    data = _run_serve(
        host, runner, name, entry, slots=1, cache=cache, known_answer=False, ubatch=ubatch,
        verbosity=CKPT_VERBOSITY if checkpoints else None,
    )  # fmt: skip
    unit = f"symbiont-t06a-serve-{name}"
    if not data.get("loaded") or _key_failed(data):
        _stop_serve(runner, unit)
        return data, 3
    if since:
        _write_latest(name, {"unit_pid": data["unit_pid"], "kernel_since": since})
    texts = _texts()
    log_text = texts.get("docs__decision_log.md", "")
    question, cut = T06A_QUESTION_LOG, None
    if first_tokens:
        log_text, cut = _first_tokens(data["unit_pid"], log_text, first_tokens, runner)
        question = T06A_QUESTION_PROBE
        if log_text is None:
            data["depth"] = {"first_tokens": cut}
            _stop_serve(runner, unit)
            return data, 3
    before = _process_fields(host, data["unit_pid"])
    answer = _requests(
        data["unit_pid"], _engine_key(),
        [{"url": f"http://127.0.0.1:{T06A_PORT}/v1/chat/completions", "body": trial_body(log_text, question)}],
        runner,
    )[0]  # fmt: skip
    parsed = _json_or_none(answer.get("body", "")) or {}
    content = (
        engine.chat_content(answer.get("body", "").encode())
        if answer.get("status") == 200
        else None
    )
    ok, why = judge_trial(content, "date" if first_tokens else "log")
    logprobs = (((parsed.get("choices") or [{}])[0]).get("logprobs") or {}).get("content") or []
    data["depth"] = {
        "status": answer.get("status"), "seconds": answer.get("seconds"),
        "timings": parsed.get("timings"), "usage": parsed.get("usage"),
        "finish_reason": ((parsed.get("choices") or [{}])[0]).get("finish_reason"),
        "answer": (content or "")[:600], "pass": ok, "why": why,
        "positions": [
            {"token": p.get("token"), "logprob": p.get("logprob"),
             "top": [(t.get("token"), t.get("logprob")) for t in (p.get("top_logprobs") or [])]}
            for p in logprobs
        ],
        "progress": [m.groups() for m in PROGRESS_RE.finditer(_serve_log(name))],
        "instance_before": before,
        "instance_after": _process_fields(host, data["unit_pid"]),
    }  # fmt: skip
    if first_tokens:
        log = _serve_log(name)
        data["depth"]["first_tokens"] = cut
        data["depth"]["progress_lines"] = PROGRESS_LINE_RE.findall(log)
        data["depth"]["fit"] = stretch_fit(
            [(int(m.group(1)), float(m.group(3))) for m in PROGRESS_T_RE.finditer(log)]
        )
    if checkpoints:
        data["checkpoints"] = checkpoint_reading(_serve_log(name))
        data["depth"]["growth"] = instance_growth(before, data["depth"]["instance_after"])
    if since:
        data["depth"]["kernel"] = kernel_gpu_lines(runner, since, data["unit_pid"])
    _stop_serve(runner, unit)
    return data, 0 if answer.get("status") == 200 else 3


# R29: the server's line of a checkpoint (tools/server/server-context.cpp lines 2791 to 2794 at
# b12359), printed at trace level, verbosity 4 (common/log.h lines 25 and 123).
CKPT_VERBOSITY = 4
CKPT_LINE_RE = re.compile(
    r"created context checkpoint (\d+) of (\d+) \(pos_min = (-?\d+), pos_max = (-?\d+), "
    r"n_tokens = (\d+), size = ([\d.]+) MiB\)"
)
MIB = 1024 * 1024


def checkpoint_reading(log_text: str) -> dict[str, Any]:
    """R29 c: every checkpoint line of a request with its count; one checkpoint's size is the
    largest printed (three decimals of a MiB, so a resolution of 1048.576 bytes), and N times it
    is checkpoint_ram, N the list's length as the line names it. With no line, or lines that name
    different lengths, nothing is derived."""
    found = list(CKPT_LINE_RE.finditer(log_text))
    lists = sorted({int(m.group(2)) for m in found})
    out: dict[str, Any] = {
        "lines": [m.group(0) for m in found],
        "count": len(found),
        "of": lists,
        "largest_mib": None,
        "size_bytes": None,
        "checkpoint_ram": None,
    }
    if not found:
        out["why"] = "no checkpoint line in the server's log: nothing derived"
        return out
    largest = max((m.group(6) for m in found), key=float)
    out["largest_mib"] = largest
    out["size_bytes"] = round(float(largest) * MIB)
    if len(lists) == 1:
        out["checkpoint_ram"] = lists[0] * out["size_bytes"]
    else:
        out["why"] = "the lines name different list lengths: nothing derived"
    return out


def instance_growth(before: dict | None, after: dict | None) -> dict[str, int | None]:
    """The instance's growth over a request: anonymous memory, and the device memory on the GPU."""
    out: dict[str, int | None] = {}
    for key in ("RssAnon", "drm_resident"):
        a, b = (before or {}).get(key), (after or {}).get(key)
        out[key] = b - a if isinstance(a, int) and isinstance(b, int) else None
    return out


def measure_small(host, runner, name: str, role: str) -> tuple[dict, int]:
    """Item 6 and R2: a small server at 1, 2 and 4 slots with the 8-bit cache and at 1 with the
    16-bit cache: its memory, the time for the decision log in pieces of 4000 characters sent at
    once (the reranker: one query against 20 such pieces), T06's chunk, and its outputs against
    the installed server and the 16-bit serve."""
    model = "embed" if role == "embed" else "rerank"
    entry = _entry(model)
    log_text = _texts().get("docs__decision_log.md", "")
    pieces = [log_text[i : i + 4000] for i in range(0, len(log_text), 4000)]
    key = _engine_key()
    route = "/v1/embeddings" if role == "embed" else "/v1/rerank"
    if role == "embed":
        work = [
            {"url": f"http://127.0.0.1:{T06A_PORT}{route}", "body": {"input": p, "model": model}}
            for p in pieces
        ]
        probe = {"input": CHUNK_TEXT, "model": model}
    else:
        work = [
            {
                "url": f"http://127.0.0.1:{T06A_PORT}{route}",
                "body": {"model": model, "query": TEST_QUERY, "documents": pieces[:20]},
            }
        ]
        probe = {
            "model": model,
            "query": TEST_QUERY,
            "documents": [CHUNK_TEXT, *engine.RERANK_DOCUMENTS],
        }
    installed = engine.request(
        host.urlopen, "POST", engine.url(role, route), probe, key=key, timeout=None
    )
    out: dict[str, Any] = {
        "pieces": len(pieces),
        "installed": {"status": installed[0]},
        "serves": [],
    }
    reference = _json_or_none(installed[1].decode("utf-8", "replace"))
    code = 0
    for i, (slots, cache) in enumerate(((1, "q8_0"), (2, "q8_0"), (4, "q8_0"), (1, "f16"))):
        suffix = f"-{i + 1}"
        data = _run_serve(
            host,
            runner,
            name,
            entry,
            slots=slots,
            cache=cache,
            known_answer=False,
            suffix=suffix,
            start_check=False,
        )
        unit = f"symbiont-t06a-serve-{name}{suffix}"
        if data.get("loaded") and not _key_failed(data):
            began = time.time()
            done = _requests(data["unit_pid"], key, work, runner)
            data["work_seconds"] = round(time.time() - began, 1)
            data["work_status"] = sorted({d.get("status") for d in done}, key=str)
            answer = _requests(
                data["unit_pid"],
                key,
                [{"url": f"http://127.0.0.1:{T06A_PORT}{route}", "body": probe}],
                runner,
            )[0]
            mine = _json_or_none(answer.get("body", ""))
            data["probe_status"] = answer.get("status")
            data["against_installed"] = _compare_small(role, mine, reference)
            data["probe_output"] = mine if role == "rerank" else None
            data["instance_after"] = _process_fields(host, data["unit_pid"])
        else:
            code = 3
        _stop_serve(runner, unit)
        out["serves"].append(data)
    f16 = out["serves"][-1].get("probe_output")
    out["q8_against_f16"] = (
        _compare_small(role, out["serves"][0].get("probe_output"), f16)
        if role == "rerank"
        else None
    )
    return out, code


def _compare_small(role: str, mine: Any, reference: Any) -> Any:
    if not isinstance(mine, dict) or not isinstance(reference, dict):
        return None
    if role == "embed":
        a = ((mine.get("data") or [{}])[0]).get("embedding") or []
        b = ((reference.get("data") or [{}])[0]).get("embedding") or []
        if not a or len(a) != len(b):
            return None
        dot = sum(x * y for x, y in zip(a, b, strict=True))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return {"cosine": round(dot / (na * nb), 6) if na and nb else None}
    sa = {r["index"]: round(r["relevance_score"], 5) for r in mine.get("results", [])}
    sb = {r["index"]: round(r["relevance_score"], 5) for r in reference.get("results", [])}
    return {"scores": sa, "reference": sb}


def measure_bound(host, runner, name: str, role: str) -> tuple[dict, int]:
    """Item 5: the embedding model with two slots under a MemoryMax of serve/embed's 1-slot
    figure; nothing but the serve can be ended (CPU only, where the group bounds it)."""
    entry = _entry("embed" if role == "embed" else "rerank")
    one = None
    for path in sorted(Path(T06A_DIR).glob("serve-embed-*.json")):
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(path.read_text())
            first = (data.get("serves") or [{}])[0]
            if first.get("loaded"):
                one = (first.get("group") or {}).get("memory.peak")
    if not one:
        return {"why": "no 1-slot figure of serve/embed in the scratch folder"}, 3
    qemu_before = {k: _start_ticks(host, p) for k, p in _qemu_processes(host).items()}
    installed_before = {
        r: engine.main_pid(runner, engine.ROLES[r].unit) for r in ("embed", "rerank")
    }
    data = _run_serve(
        host,
        runner,
        name,
        entry,
        slots=2,
        cache="q8_0",
        known_answer=False,
        bound=one,
        start_check=False,
    )
    unit = f"symbiont-t06a-serve-{name}"
    if data.get("loaded"):
        data["group_after"] = _group_counters(f"{unit}.service")
    data["unit_result"] = _unit_show(runner, unit, "Result", "ExecMainCode", "ExecMainStatus")
    _stop_serve(runner, unit)
    data["kernel_lines"] = runner.run(
        ["journalctl", "-k", "--since", "-15min", "--grep", "Memory cgroup out of memory|oom-kill|Killed process", "--no-pager", "-o", "cat"],
        timeout=60, ok_codes=(0, 1),
    ).stdout.strip().splitlines()[-6:]  # fmt: skip
    data["qemu_unchanged"] = qemu_before == {
        k: _start_ticks(host, p) for k, p in _qemu_processes(host).items()
    }
    data["installed_servers_unchanged"] = installed_before == {
        r: engine.main_pid(runner, engine.ROLES[r].unit) for r in ("embed", "rerank")
    }
    data["bound"] = one
    ok = data["qemu_unchanged"] and data["installed_servers_unchanged"] and not _key_failed(data)
    return data, 0 if ok else 3


def measure_router(host, runner, name: str, model: str) -> tuple[dict, int]:
    """A measuring router with the preset as the build writes it for one model (one slot): the
    instance's command line (every preset key there) and its load line."""
    from symbiont_install import gguf

    entry = _entry(model)
    place = _place(entry)
    window = gguf.read(engine.model_path(entry)).context_length
    settings = {
        entry.name: engine.ChatSettings(
            window=window, slots=1, cache_type="q8_0", flash_attn="on", fit="off"
        )
    }
    preset = engine.preset_for(
        [entry],
        (engine.read_state(Path(STATE)) or {}).get("backend", "vulkan"),
        _cores(host),
        "on",
        settings,
        ctx=None,
    )
    preset_path = f"{T06A_ENGINE_DIR}/{name}.preset.ini"
    Path(preset_path).write_text(preset, encoding="utf-8")
    shutil.chown(preset_path, defaults.ENGINE_USER, defaults.ENGINE_USER)
    state = engine.read_state(Path(STATE)) or {}
    unit = f"symbiont-t06a-serve-{name}"
    argv = [engine.server_path(state.get("backend", "vulkan")), "--host", "127.0.0.1", "--port", str(T06A_PORT),
            "--api-key-file", credential_path(unit), "--models-preset", preset_path,
            "--models-max", str(engine.MODELS_MAX), "--no-webui"]  # fmt: skip
    log = _t06a_paths(name)["log"]
    before = _meminfo(host)
    res = runner.run(
        transient_argv(
            unit, argv, bound=before.get("MemAvailable", 0), gpu=place == "gpu", log=log
        ),
        timeout=120,
        ok_codes=(0, 1),
    )
    out: dict[str, Any] = {"model": model, "started": res.returncode == 0}
    if res.returncode != 0:
        return out, 3
    pid, seconds = _wait_health(host, runner, unit)
    out["router_health_seconds"] = round(seconds, 1)
    if pid is None:
        out["last_lines"] = _serve_log(name).splitlines()[-8:]
        out["unit"] = _unit_show(runner, unit, "Result", "ExecMainCode", "ExecMainStatus")
        runner.run(["systemctl", "reset-failed", unit], timeout=30, ok_codes=(0, 1, 5))
        return out, 3
    out["key_check"] = key_check(pid, _engine_key(), runner)
    if not out["key_check"]["pass"]:
        _stop_serve(runner, unit)
        return out, 3
    answer = (
        _requests(
            pid,
            _engine_key(),
            [
                {
                    "url": f"http://127.0.0.1:{T06A_PORT}/v1/chat/completions",
                    "body": engine.chat_body(model),
                }
            ],
            runner,
        )[0]
        if pid
        else {}
    )
    content = (
        engine.chat_content(answer.get("body", "").encode())
        if answer.get("status") == 200
        else None
    )
    out["known_answer"] = {
        "status": answer.get("status"),
        "pass": engine.judge(content)[0] if content else False,
        "seconds": answer.get("seconds"),
    }
    text = _serve_log(name)
    line = engine.router_load_line(text, engine.model_path(entry))
    out["load_line"] = (
        None
        if line is None
        else {"slots": line.slots, "window": line.window, "unified": line.unified}
    )
    child = None
    for p in _unit_pids(host, runner, unit):
        args = engine.cmdline(host, p)
        if "--alias" in args and args[args.index("--alias") + 1] == model:
            child = args
    wanted = [
        "--parallel",
        "--kv-unified-per-slot",
        "--cache-type-k",
        "--cache-type-v",
        "--flash-attn",
        "--fit",
    ]
    out["instance_arguments"] = {
        w: (child[child.index(w) + 1] if child and w in child else None) for w in wanted
    }
    _stop_serve(runner, unit)
    ok = out["known_answer"]["pass"] and out["instance_arguments"].get("--fit") == "off"
    return out, 0 if ok else 3


PPL_LINES = re.compile(
    r"^(Mean    KLD|Maximum KLD|99\.9%   KLD|Median  KLD|Mean PPL\(Q\)|Mean PPL\(base\)|Same top p|RMS Δp).*$",
    re.M,
)
# A base run's result is printed at level info (perplexity.cpp line 647 at b12359), with the pinned
# log's time and level before it (common/log.cpp line 125): on the box both streams share the
# serve's log and the line begins after that prefix (probe/ppl-log-fast-512-base, A13 point 1);
# where stderr stands alone it follows the ETA's text without a line end (A13 point 1, the lead).
PPL_FINAL_RE = re.compile(r"Final estimate: PPL = [\d.]+ \+/- [\d.]+")
# The tool's own error lines: level E after the log's time (probe/ppl-log-fast-max-base).
PPL_ERROR_RE = re.compile(r"^[\d.]+ E .*$", re.M)
# A base file begins with "_logits_" and the chunk as a 32-bit integer (perplexity.cpp lines 466
# to 467 at b12359): a file of these 12 bytes holds no result.
PPL_BASE_MAGIC = b"_logits_"
PPL_BASE_HEADER = len(PPL_BASE_MAGIC) + 4
# The tool's batch where the command names none: the pinned default of -b (common/common.h line
# 472 at b12359, n_batch 2048); the tool takes the smaller of it and the chunk (perplexity.cpp main).
PPL_BATCH = 2048
# 6.1: a chunk is a multiple of D49's 512.
PPL_STEP = 512


def as_the_tool_reads(text: str) -> str:
    """The text as llama-perplexity's -f reads it: one trailing newline stripped (common/arg.cpp
    lines 1779 to 1781 at b12359); llama-tokenize --stdin keeps every byte (tools/tokenize/
    tokenize.cpp lines 163 to 171), so the count of the tool's text is taken of this."""
    return text[:-1] if text.endswith("\n") else text


def tool_tokens(runner, entry, text: str) -> int | None:
    """A13 point 3 d: the text's tokens as the tool counts them for this model, by the pinned
    llama-tokenize with the model's own rule for its first token (the tool's common_tokenize with
    add_special, perplexity.cpp line 474)."""
    state = engine.read_state(Path(STATE)) or {}
    tool = f"{engine.server_dir(state.get('backend', 'vulkan'))}/llama-tokenize"
    res = runner.run(
        ["runuser", "-u", defaults.ENGINE_USER, "--", tool, "-m", engine.model_path(entry),
         "--stdin", "--ids", "--show-count", "--log-disable"],
        timeout=None,
        ok_codes=(0, 1),
        input_text=as_the_tool_reads(text),
    )  # fmt: skip
    m = TOKEN_COUNT_RE.search(res.stdout)
    return int(m.group(1)) if m and res.returncode == 0 else None


def one_slot_load(model: str, cache: str, folder: str | None = None) -> dict | None:
    """The measured 1-slot load of the model with this cache type (serve/<m>-<q8|f16>-1): its
    need (4.4's B + R) and its window, from the latest attempt that started."""
    part = {"q8_0": "q8", "f16": "f16"}.get(cache, cache)
    shape = re.compile(rf"serve-{re.escape(model)}-{part}-1-(\d+)\.json")
    found: tuple[int, dict] | None = None
    for path in Path(folder or T06A_DIR).glob(f"serve-{model}-{part}-1-*.json"):
        m = shape.fullmatch(path.name)
        if not m:
            continue
        with contextlib.suppress(OSError, ValueError):
            data = json.loads(path.read_text())
            fits = data.get("started") and data.get("slots") == 1 and data.get("need")
            if fits and (found is None or int(m.group(1)) > found[0]):
                found = (int(m.group(1)), data)
    if found is None:
        return None
    return {"need": int(found[1]["need"]), "window": int(found[1]["window"]), "attempt": found[0]}


def cache_per_token(entry, cache: str) -> int | None:
    """The cache's bytes per token of the window by the header (the thread's fallback where the
    header names no full-attention layers), at the run's cache type."""
    from symbiont_install import gguf

    summary = gguf.attention_summary(gguf.read(engine.model_path(entry)))
    per = summary.get("bytes_per_token_f16") or KV_PER_TOKEN_F16_FALLBACK.get(entry.name)
    if per is None:
        return None
    return per * Q8_FACTOR[0] // Q8_FACTOR[1] if cache == "q8_0" else per


def chunk_bounds(
    *,
    tokens: int,
    window: int,
    vocab: int,
    batch: int,
    need_one: int,
    load_window: int,
    per_token: int,
    available: int,
) -> dict[str, Any]:
    """6.1 as A13 point 3 d and e have it: the largest C, a multiple of 512, at most half the text's
    tokens (perplexity.cpp lines 478 to 482) and at most the window, for which
    4 C V + 4 B V + need(C) is at most MemAvailable; need(C) is the measured 1-slot load with its
    cache scaled to C by the header. Both bounds, which binds, and the arithmetic at C."""

    def need_at(c: int) -> int:
        return need_one - per_token * load_window + per_token * c

    def total(c: int) -> int:
        return 4 * c * vocab + 4 * min(batch, c) * vocab + need_at(c)

    tool = min(tokens // 2, window) // PPL_STEP * PPL_STEP
    memory = 0
    while memory + PPL_STEP <= window and total(memory + PPL_STEP) <= available:
        memory += PPL_STEP
    c = min(tool, memory)
    binds = (
        "both" if tool == memory else ("the tool's half of the text" if tool < memory else "memory")
    )
    return {
        "chunk": c, "text_tokens": tokens, "bound_tool": tool, "bound_memory": memory, "binds": binds,
        "vocabulary": vocab, "batch": min(batch, c) if c else batch, "available": available,
        "need_one_slot": need_one, "window_of_that_load": load_window, "cache_per_token": per_token,
        "arithmetic": {"chunk_values_4CV": 4 * c * vocab, "batch_outputs_4BV": 4 * min(batch, c) * vocab,
                       "need_at_C": need_at(c), "total": total(c)} if c else None,
    }  # fmt: skip


def base_chunk(path: str) -> int | None:
    """The chunk a base file was written with, from its header; None where it has none."""
    with contextlib.suppress(OSError):
        with open(path, "rb") as fh:
            head = fh.read(PPL_BASE_HEADER)
        if len(head) == PPL_BASE_HEADER and head.startswith(PPL_BASE_MAGIC):
            return int.from_bytes(head[len(PPL_BASE_MAGIC) :], "little", signed=True)
    return None


def ppl_verdict(log_text: str, *, compare: bool, base_size: int | None) -> dict[str, Any]:
    """D3 (A13 point 3 b): the result decides, never the tool's exit code (the tool returns 0
    after every refusal, perplexity.cpp line 2074): a base run needs its final estimate and a
    base file larger than its header, a comparing run its Mean KLD line; else the tool's own
    error lines."""
    lines = [m.group(0) for m in PPL_LINES.finditer(log_text)]
    final = [m.group(0) for m in PPL_FINAL_RE.finditer(log_text)]
    if compare:
        ok = any(line.startswith("Mean    KLD") for line in lines)
        missing = "no Mean KLD line"
    else:
        ok = bool(final) and (base_size or 0) > PPL_BASE_HEADER
        missing = (
            "no final estimate"
            if not final
            else f"the base file holds {base_size} bytes, its header {PPL_BASE_HEADER}"
        )
    out: dict[str, Any] = {"lines": lines, "final": final, "result": ok}
    if not ok:
        out["why"] = f"no result: {missing}"
        out["error_lines"] = PPL_ERROR_RE.findall(log_text)
    return out


def run_tool_unit(
    runner, props: list[str], unit: str, *, sleep: Callable[[float], None] = time.sleep
) -> dict[str, Any]:
    """A measuring tool's unit (section 5's bound), started without --wait and kept after its main
    process ends (RemainAfterExit), so that systemd's result and the main process's exit status
    are read; then stopped. Its group's counters are not read (PPL_GROUP_ABSENT). No clock of
    ours: the driver follows the work counters."""
    res = runner.run(props, timeout=120, ok_codes=(0, 1))
    if res.returncode != 0:
        return {"started": False, "exit": None, "why": (res.stderr or "").strip()[-300:]}
    while True:
        show = _unit_show(runner, unit, "ActiveState", "SubState")
        if (
            not show
            or show.get("ActiveState") in ("inactive", "failed")
            or show.get("SubState") in ("exited", "dead", "failed")
        ):
            break
        sleep(0.5)  # the start helper's reading interval (T04, wait-health.py.tmpl)
    end = _unit_show(runner, unit, "Result", "ExecMainCode", "ExecMainStatus")
    _stop_serve(runner, unit)
    status = end.get("ExecMainStatus", "")
    return {
        "started": True,
        "exit": int(status) if status.lstrip("-").isdigit() else None,
        "unit": end,
    }


def measure_ppl(
    host,
    runner,
    name: str,
    model: str,
    ctx: str,
    chunks: int | None,
    cache: str,
    fa: str,
    compare: bool,
    *,
    gpu_limit_off: bool = False,
    now: Callable[[], dt.datetime] | None = None,
    dri: str = DEBUG_DRI,
) -> tuple[dict, int]:
    """Item 7: llama-perplexity; on the GPU either with the kernel's request timeout off for the run
    (A12 part II, point 1) or with the fence lines of its window read at its end (R23)."""
    since = _stamp(now)
    run = lambda: _ppl(host, runner, name, model, ctx, chunks, cache, fa, compare, since=since, gpu_limit_off=gpu_limit_off, now=now)  # noqa: E731  # fmt: skip
    return with_gpu_limit_off(dri, {"model": model}, run) if gpu_limit_off else run()


def ppl_props(unit: str, argv: list[str], *, bound: int, gpu: bool, log: str) -> list[str]:
    """The tool's unit: a measuring unit by section 5 (MemoryMax at MemAvailable read just before,
    MemorySwapMax 0, OOMScoreAdjust 1000; A13 point 3 f), the engine's folder of the scratch
    writable for its base file (ProtectSystem), kept after its end for its result (RemainAfterExit)."""
    props = transient_argv(unit, argv, bound=bound, gpu=gpu, log=log)
    at = props.index("--quiet") + 1
    props[at:at] = ["-p", "RemainAfterExit=yes", "-p", f"ReadWritePaths={T06A_ENGINE_DIR}"]
    return props


def _ppl(
    host,
    runner,
    name: str,
    model: str,
    ctx: str,
    chunks: int | None,
    cache: str,
    fa: str,
    compare: bool,
    *,
    since: str,
    gpu_limit_off: bool,
    now: Callable[[], dt.datetime] | None,
) -> tuple[dict, int]:
    from symbiont_install import gguf

    entry = _entry(model)
    place = _place(entry)
    state = engine.read_state(Path(STATE)) or {}
    tool = f"{engine.server_dir(state.get('backend', 'vulkan'))}/llama-perplexity"
    text = f"{T06A_ENGINE_DIR}/decision_log.md"
    if not Path(text).exists():
        shutil.copyfile(f"{T06A_TEXTS}/docs__decision_log.md", text)
        shutil.chown(text, defaults.ENGINE_USER, defaults.ENGINE_USER)
    out: dict[str, Any] = {"model": model, "cache": cache, "flash_attn": fa, "compare": compare}
    header = gguf.read(engine.model_path(entry))
    vocab = header.vocabulary or 0
    # D1 (A13 point 3 c): the base stays until the last step that reads it has ended; serve/clean
    # removes the engine's folder of the scratch with every base in it.
    base = f"{T06A_ENGINE_DIR}/ppl-{model}-{ctx}.base"
    tokens: int | None = None
    extra: list[str] = []
    if ctx == "max" and compare:
        # both runs of a pair use one chunk, and the base run decides (A13 point 3 e)
        size = base_chunk(base) or 0
        out["chunk_from_base"] = size or None
        if not size:
            out.update(started=False, result=False, why=f"no base with a chunk at {base}")
            return out, 3
    elif ctx == "max":
        tokens = tool_tokens(runner, entry, Path(text).read_text(encoding="utf-8"))
        one = one_slot_load(model, cache)
        per = cache_per_token(entry, cache)
        if tokens is None or one is None or per is None:
            missing = [n for n, v in (("the text's tokens", tokens), ("the 1-slot load", one),
                                      ("the cache per token", per)) if v is None]  # fmt: skip
            out.update(started=False, result=False, why="not started: no " + ", no ".join(missing))
            return out, 3
        out["largest_chunk"] = chunk_bounds(
            tokens=tokens, window=header.context_length, vocab=vocab, batch=PPL_BATCH,
            need_one=one["need"], load_window=one["window"], per_token=per,
            available=_meminfo(host).get("MemAvailable", 0),
        )  # fmt: skip
        out["largest_chunk"]["load_attempt"] = one["attempt"]
        size = out["largest_chunk"]["chunk"]
    else:
        size = int(ctx)
        extra = ["-b", str(size)]
    if not compare:
        # A4, point 4: what the base file needs (the tool keeps 2 bytes per entry of the
        # vocabulary for each scored token, the second half of every chunk) against the free
        # bytes of its filesystem; a run that does not fit is not started and leaves no result.
        if chunks is None and tokens is None:
            tokens = tool_tokens(runner, entry, Path(text).read_text(encoding="utf-8"))
        n_chunks = chunks or ((tokens // size) if tokens and size else 0)
        needs = n_chunks * (size - size // 2) * vocab * 2
        free = shutil.disk_usage(T06A_ENGINE_DIR).free
        out["base_file"] = {"needs": needs, "free": free, "chunks": n_chunks}
        if needs > free or size < PPL_STEP:
            out.update(
                started=False,
                result=False,
                why=f"not started: needs {needs}, available {free}, chunk {size}",
            )
            return out, 3
    argv = [tool, "-m", engine.model_path(entry), "-f", text, "-c", str(size), *extra]
    if chunks:
        argv += ["--chunks", str(chunks)]
    argv += ["-fa", fa, "-ctk", cache, "-ctv", cache]
    argv += (
        ["-ngl", str(engine.GPU_LAYERS)]
        if place == "gpu"
        else ["--device", "none", "-t", str(_cores(host))]
    )
    argv += (
        ["--kl-divergence", "--kl-divergence-base", base]
        if compare
        else ["--kl-divergence-base", base]
    )
    unit = f"symbiont-t06a-serve-{name}"
    log = _t06a_paths(name)["log"]
    available = _meminfo(host).get("MemAvailable", 0)
    props = ppl_props(unit, argv, bound=available, gpu=place == "gpu", log=log)
    ran = run_tool_unit(runner, props, unit)
    out.update(exit=ran.get("exit"), chunk=size, bound=available, unit_end=ran.get("unit"))
    out["group"] = dict(PPL_GROUP_ABSENT)
    base_size = None
    with contextlib.suppress(OSError):
        base_size = Path(base).stat().st_size  # never fetched
    out.setdefault("base_file", {})["size"] = base_size
    if not ran["started"]:
        out.update(started=False, result=False, why=f"not started: {ran.get('why')}")
        return out, 3
    verdict = ppl_verdict(_serve_log(name), compare=compare, base_size=base_size)
    out.update(verdict)
    if ppl_kernel(out, runner, place, since=since, now=now, gpu_limit_off=gpu_limit_off):
        return out, 3
    return out, 0 if verdict["result"] else 3


def ppl_kernel(
    out: dict[str, Any],
    runner,
    place: str,
    *,
    since: str,
    now: Callable[[], dt.datetime] | None,
    gpu_limit_off: bool,
) -> bool:
    """A perplexity run on the GPU: with the limit off its kernel lines are kept (A9's form); else
    its fence lines are read (R23), and True where one names the tool: the result is cut."""
    if place != "gpu":
        return False
    own = f":{PPL_COMM}["
    if gpu_limit_off:
        out["kernel"] = kernel_gpu_lines(runner, since, None, own=own)
        return False
    out["fence"] = fence_lines(runner, since, _stamp(now), own)
    if out["fence"]["own"]:
        out["cut"] = CUT
        return True
    return False


# --- what a VM uses (item 9) --------------------------------------------------------------------


def _vm_sample(host, runner, inst, key: str) -> dict[str, Any]:
    mem = _vm_run(
        runner, inst, "grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo"
    )
    stats = _vm_run(
        runner, inst, "sudo -n docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}'"
    )
    cpu = _vm_run(
        runner,
        inst,
        "sh -c "
        + shlex.quote(
            f"id=$({stacks.compose_command('ps', '-q', 'open-webui')}); "
            "sudo -n cat /sys/fs/cgroup/system.slice/docker-$id.scope/cpu.stat 2>/dev/null | grep usage_usec"
        ),
    )
    qemu = _qemu_processes(host).get(key)
    return {
        "time": round(time.time(), 1),
        "vm": {
            k: _mem_kib(mem.stdout, k)
            for k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")
        },
        "containers": dict(
            line.split("\t", 1) for line in stats.stdout.splitlines() if "\t" in line
        ),
        "webui_cpu_usec": int(cpu.stdout.split()[-1])
        if cpu.stdout.split() and cpu.stdout.split()[-1].isdigit()
        else None,
        "qemu_rss": _process_fields(host, qemu).get("VmRSS") if qemu else None,
        "qemu_cpu_ticks": _cpu_ticks(host, qemu) if qemu else None,
    }


def _sample_until(host, runner, inst, key: str, name: str, done: threading.Event) -> list[dict]:
    samples = []
    while not done.is_set():
        s = _vm_sample(host, runner, inst, key)
        samples.append(s)
        _write_latest(name, s)
    samples.append(_vm_sample(host, runner, inst, key))
    return samples


def _vm_summary(samples: list[dict], guest_bytes: int | None) -> dict[str, Any]:
    avail = [s["vm"]["MemAvailable"] for s in samples if s["vm"].get("MemAvailable") is not None]
    total = next((s["vm"]["MemTotal"] for s in samples if s["vm"].get("MemTotal")), None)
    rss = [s["qemu_rss"] for s in samples if s.get("qemu_rss")]
    swap = [s["vm"].get("SwapFree") for s in samples if s["vm"].get("SwapFree") is not None]
    return {
        "samples": len(samples),
        "MemTotal": total,
        "lowest_MemAvailable": min(avail) if avail else None,
        "need": (total - min(avail)) if total and avail else None,
        "SwapTotal": next((s["vm"].get("SwapTotal") for s in samples), None),
        "lowest_SwapFree": min(swap) if swap else None,
        "largest_Q": (max(rss) - guest_bytes) if rss and guest_bytes else None,
        "containers_last": samples[-1]["containers"] if samples else None,
    }


def measure_vm_convert(host, runner, inst, key: str, name: str) -> tuple[dict, int]:
    try:
        saved = json.loads(Path(CONVERT_TASK).read_text())
    except (OSError, ValueError):
        return {"task": None}, 3
    done = threading.Event()
    result: dict[str, Any] = {}

    def poll() -> None:
        while True:
            answer = _in_container(
                runner, inst, "docling", CONVERT, {"mode": "poll", "task": saved["task"]}
            )
            result["status"] = answer.get("status")
            if result["status"] in ("success", "failure", "partial_success"):
                break
            time.sleep(2)  # docling-serve's own sync_poll_interval (settings.py)
        done.set()

    t = threading.Thread(target=poll, daemon=True)
    t.start()
    samples = _sample_until(host, runner, inst, key, name, done)
    t.join()
    Path(CONVERT_TASK).unlink(missing_ok=True)
    since = dt.datetime.fromtimestamp(saved["start"] - 5, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    logs = _vm_run(
        runner,
        inst,
        stacks.compose_command("logs", "--no-color", "--timestamps", "--since", since, "docling"),
    )
    lines = [
        line
        for line in logs.stdout.splitlines()
        if re.search(r"(?i)convert|processing|finished", line)
    ]
    guests = _domain_memory(runner)
    out = {
        "status": result.get("status"),
        "seconds_from_the_start": round(time.time() - saved["start"], 1),
        "docling_log_first": lines[0][:200] if lines else None,
        "docling_log_last": lines[-1][:200] if lines else None,
        **_vm_summary(samples, int(guests[key] * 1024**3) if guests.get(key) else None),
    }
    return out, 0 if result.get("status") == "success" else 3


def measure_vm_chat(host, runner, inst, key: str, name: str, cfg) -> tuple[dict, int]:
    token = _signed_in(host, inst, cfg)
    if token is None:
        return {"signin": False}, 3
    text = _texts().get("docs__decision_log.md", "")
    done = threading.Event()
    result: dict[str, Any] = {}

    def chat() -> None:
        body = {"model": "fast", "messages": [{"role": "user", "content": text}], "stream": False}
        status, _h, raw = stacks.http(host.urlopen, "POST", stacks.published_url(inst, "/api/chat/completions"),
                                      body=body, headers={"Authorization": "Bearer " + token}, timeout=None)  # fmt: skip
        result["status"] = status
        data = _json_or_none(raw.decode("utf-8", "replace")) or {}
        result["error"] = str(data.get("detail") or data.get("error") or "")[:300]
        done.set()

    began = time.time()
    t = threading.Thread(target=chat, daemon=True)
    t.start()
    samples = _sample_until(host, runner, inst, key, name, done)
    t.join()
    guests = _domain_memory(runner)
    return {
        "status": result.get("status"),
        "engine_answer": result.get("error"),
        "seconds": round(time.time() - began, 1),
        "characters": len(text),
        **_vm_summary(samples, int(guests[key] * 1024**3) if guests.get(key) else None),
    }, 0


def measure_vm_attach(host, runner, inst, key: str, name: str, cfg) -> tuple[dict, int]:
    token = _signed_in(host, inst, cfg)
    if token is None:
        return {"signin": False}, 3
    auth = {"Authorization": "Bearer " + token}
    text = _texts().get("docs__decision_log.md", "")
    idle = [_vm_sample(host, runner, inst, key)]
    time.sleep(POLL_S)  # the driver's poll interval: the container's idle growth over one poll
    idle.append(_vm_sample(host, runner, inst, key))
    a, b = idle[0].get("webui_cpu_usec"), idle[1].get("webui_cpu_usec")
    idle_growth = (b - a) if a is not None and b is not None else None
    _write_latest(name, {**idle[-1], "idle_growth_usec": idle_growth})
    since = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    done = threading.Event()
    result: dict[str, Any] = {}

    def intake() -> None:
        body, ctype = multipart("file", "decision_log.md", text.encode("utf-8"), "text/markdown")
        import urllib.request

        req = urllib.request.Request(stacks.published_url(inst, "/api/v1/files/?process=true"), data=body,  # noqa: S310
                                     method="POST", headers={**auth, "Content-Type": ctype})  # fmt: skip
        try:
            with host.urlopen(req, timeout=None) as resp:
                uploaded = _json_or_none(resp.read().decode("utf-8", "replace")) or {}
        except Exception:  # noqa: BLE001 - the status is the verdict
            uploaded = {}
        file_id = uploaded.get("id")
        result["uploaded"] = bool(file_id)
        state = None
        while file_id:
            _s, _h, raw = stacks.http(
                host.urlopen,
                "GET",
                stacks.published_url(inst, f"/api/v1/files/{file_id}/process/status"),
                headers=auth,
            )
            state = (_json_or_none(raw.decode("utf-8", "replace")) or {}).get("status")
            if state in ("completed", "failed"):
                break
            time.sleep(2)
        result["processing"] = state
        result["file_id"] = file_id
        done.set()

    began = time.time()
    t = threading.Thread(target=intake, daemon=True)
    t.start()
    samples = _sample_until(host, runner, inst, key, name, done)
    t.join()
    intake_s = round(time.time() - began, 1)
    file_id = result.get("file_id")
    query = None
    if file_id:
        status, _h, raw = stacks.http(host.urlopen, "POST", stacks.published_url(inst, "/api/v1/retrieval/query/doc"),
                                      body={"collection_name": f"file-{file_id}", "query": TEST_QUERY}, headers=auth, timeout=None)  # fmt: skip
        query = status
        stacks.http(
            host.urlopen,
            "DELETE",
            stacks.published_url(inst, f"/api/v1/files/{file_id}"),
            headers=auth,
        )
    guests = _domain_memory(runner)
    embed = _journal_count(runner, defaults.ENGINE_EMBED_UNIT, since, "processing task")
    rerank = _journal_count(runner, defaults.ENGINE_RERANK_UNIT, since, "processing task")
    return {
        "uploaded": result.get("uploaded"),
        "processing": result.get("processing"),
        "intake_seconds": intake_s,
        "query_status": query,
        "deleted": bool(file_id),
        "idle_growth_usec": idle_growth,
        "embedding_tasks": embed,
        "reranker_tasks": rerank,
        **_vm_summary(samples, int(guests[key] * 1024**3) if guests.get(key) else None),
    }, 0 if result.get("processing") == "completed" else 3


# --- the driver's readings of a long step --------------------------------------------------------


def measure_progress(host, runner, name: str, kind: str, key: str | None) -> dict[str, Any]:
    """The state of a long step's units, its last progress line and the work counters."""
    if kind == "install":
        # A17 point 1: an installer run's own unit and the engine's three units
        unit = name if name.endswith(".service") else f"{name}.service"
        return {
            "counters": work_counters(
                host, runner, [unit, *(r.unit for r in engine.ROLES.values())]
            )
        }
    client = f"symbiont-t06a-{name}"
    show = _unit_show(
        runner,
        client,
        "ActiveState",
        "SubState",
        "ExecMainStatus",
        "ExecMainStartTimestampMonotonic",
        "ExecMainExitTimestampMonotonic",
    )
    serves = sorted(
        u for u in runner.run(["systemctl", "list-units", "--plain", "--no-legend", "--all", f"symbiont-t06a-serve-{name}*"],
                              timeout=30, ok_codes=(0, 1)).stdout.split() if u.endswith(".service")
    )  # fmt: skip
    units = [*serves]
    if kind in ("vm-attach", "vm-chat"):
        units += [defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT]
        if kind == "vm-chat":
            units.append(defaults.ENGINE_UNIT)
    if kind == "counts":
        units.append(f"{client}.service")
    if kind in ("trial", "known-answers", "rate", "load-line"):
        units += [role.unit for role in engine.ROLES.values()]
    counters = work_counters(host, runner, units)
    latest = None
    with contextlib.suppress(OSError, ValueError):
        latest = json.loads(Path(_t06a_paths(name)["latest"]).read_text())
    log = "".join(_serve_log(f"{name}{s}") for s in ("", "-1", "-2", "-3", "-4"))
    trial: dict[str, Any] = {}
    if kind in ("trial", "known-answers") and latest and latest.get("since"):
        # the router's own lines of the trial's window (6.2), addendum 1 f's fence lines of the
        # engine's processes and R31's and R12 b's stops, read at every poll
        log = engine.journal_since(runner, defaults.ENGINE_UNIT, latest["since"])
        fence = fence_lines(runner, latest["since"], _stamp(None), ENGINE_COMM)
        trial = {"fence_own": fence["own"], "fence_own_lines": fence["own_lines"][:3],
                 "stops": trial_stops(latest)}  # fmt: skip
    if (
        kind in ("rate", "load-line")
        and latest
        and latest.get("since")
        and latest.get("via") != "serve"
    ):
        # A20 III a and the load after c: the router's own lines since the probe's start
        log = engine.journal_since(runner, defaults.ENGINE_UNIT, latest["since"])
    lines = [m.group(0) for m in PROGRESS_RE.finditer(log)]
    qemu = {k: _cpu_ticks(host, p) for k, p in _qemu_processes(host).items()}
    kernel = None
    if kind == "depth" and (latest or {}).get("kernel_since") and (latest or {}).get("unit_pid"):
        kernel = kernel_gpu_lines(runner, latest["kernel_since"], latest["unit_pid"])["for_the_pid"]
    return {
        "kernel_for_the_pid": kernel,
        "unit": show,
        "serves": serves,
        "counters": counters,
        "container_cpu_usec": (latest or {}).get("webui_cpu_usec"),
        "idle_growth_usec": (latest or {}).get("idle_growth_usec"),
        "latest": latest,
        "progress_line": lines[-1] if lines else None,
        "qemu_cpu_ticks_printed_only": qemu.get(key) if key else qemu,
        **({"trial": trial} if kind in ("trial", "known-answers") else {}),
    }


def measure_fetch(name: str) -> str:
    path = Path(_t06a_paths(name)["result"])
    return path.read_text(encoding="utf-8") if path.exists() else ""


# --- T06a stage 2: the probes as built and the trial (R30, R31, R34; addendum 1 e and f) --------

# R31 (A15 point 5): an entry's file part, the least file memory at which the box showed the rate
# (addendum 2, R28): fast-vision its whole file (probe/headers 1), deep-moe the RssFile of its
# 2-slot load at its bound (serve/deep-moe-q8-2 1), the small servers their files; none on the GPU.
T06A_FILE_PART = {
    "fast-vision": 14618145824,
    "deep-moe": 5775151104,
    "embed": 639150592,
    "rerank": 639153184,
}
# R34 a: part 0's growth of each model over its request of 16384 tokens of the decision log and
# the question, with the request's own count (ckpt-<m>.json: depth.growth, depth.usage).
T06A_PART0_GROWTH = {
    "fast": {"RssAnon": 170622976, "drm_resident": 46489600, "prompt_tokens": 16427},
    "deep": {"RssAnon": 365166592, "drm_resident": 96194560, "prompt_tokens": 16427},
    "fast-vision": {"RssAnon": 354893824, "drm_resident": 0, "prompt_tokens": 16428},
    "deep-moe": {"RssAnon": 126562304, "drm_resident": 0, "prompt_tokens": 16482},
}
# R12 b: the need in a guest that set VM_RAM_GB (measure/vm-convert-studio 1, measurements.txt
# line 18); a sample of either VM above it during the trial is a stop.
T06A_VM_NEED = 3709300736
# Each document's tokens by fast's own vocabulary (measure-counts.json of stage 1): the request
# that carries a document whole holds at least these (acceptance 9).
T06A_FAST_TOKENS = {"docs__reference.md": 49326, "docs__decision_log.md": 106453}
# The trial's texts by their flat names in @W@/texts (serve/texts-s2).
T06A_TEXT = {
    "log": "docs__decision_log.md",
    "reference": "docs__reference.md",
    "review": "pr18__diff-without-run-folder.txt",
    "review-whole": "pr18__diff-whole.txt",
}
# The body above the former limit of 50 MB, as the thread measured it (row
# nginx_body_check_workspace: 50m gave 413 for 60 MiB).
T06A_BODY_BYTES = 60 * 1024**2
# R46 (A23): the runs whose text gets a line of its own before it (the busy request of
# trial/refuse-busy alone; the refused one and trial/refuse-idle are not named, and the runs that
# attach a file stay as they are: the page builds their prompt).
T06A_LINE_KINDS = ("silence", "refuse-busy", "two", "log")


def trial_line(kind: str, target: str | None, model: str | None, half: str | None = None) -> str:
    """R46 (A23): the run's own step name, put before its text; the two halves of trial/two have a
    line each. A user's texts differ from each other; the sameness of the trial's texts is the
    list's own (C11: the engine gives a request the slot whose retained prompt shares the longest
    prefix with it)."""
    if kind == "silence":
        return f"trial/silence-{target or 'vault'}"
    if kind == "two":
        return f"trial/two {half}"
    if kind == "log":
        return f"trial/log-{model}"
    if kind == "refuse-busy":
        return "trial/refuse-busy"
    raise ValueError(f"R46 names no line for trial/{kind}")


def trial_prompt(line: str, text: str, question: str) -> str:
    """R46: the line, an empty line, then the text and its question as section 8 has them."""
    return f"{line}\n\n{text}\n\n{question}"


def request_counts(req: dict[str, Any] | None) -> dict[str, Any]:
    """R47 (A23): the engine's own counts for one request, from its response: the prompt's tokens
    and the reused ones (usage, prompt_tokens_details.cached_tokens) and the ones read (the
    response's timings, prompt_n; where it carries none, the prompt less the reused, so named)."""
    req = req or {}
    usage = req.get("usage") or {}
    timings = req.get("engine_timings") or {}
    prompt = usage.get("prompt_tokens")
    reused = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
    if reused is None:
        reused = timings.get("cache_n")
    read, how = timings.get("prompt_n"), "the response's timings"
    if read is None and prompt is not None and reused is not None:
        read, how = prompt - reused, "the prompt less the reused"
    out: dict[str, Any] = {"prompt": prompt, "reused": reused, "read": read}
    if read is not None:
        out["read_from"] = how
    if req.get("line"):
        out["line"] = req["line"]
    return out


def trial_requests(kind: str, result: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Each request of a trial run that carries a prompt, by its name in the run."""
    if kind == "body":
        return []
    if kind == "refuse-busy":
        return [("busy", result.get("busy") or {}), ("refused", result.get("refused") or {})]
    if kind == "two":
        return [("vault", result.get("vault") or {}), ("studio", result.get("studio") or {})]
    return [("request", result)]


def trial_counts(kind: str, result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {name: request_counts(req) for name, req in trial_requests(kind, result)}


def counts_text(counts: dict[str, dict[str, Any]]) -> str:
    """R47's words on a run's line in the report; reported, no stop."""
    parts = []
    for name, c in counts.items():
        head = "" if name == "request" else f"{name}: "
        if c.get("prompt") is None and c.get("reused") is None and c.get("read") is None:
            parts.append(f"{head}the response carries no counts")
            continue
        read = f"read {c.get('read')}" + (
            " (the prompt less the reused)"
            if c.get("read_from") == "the prompt less the reused"
            else ""
        )
        parts.append(f"{head}prompt {c.get('prompt')}, reused {c.get('reused')}, {read}")
    return "the engine's counts (R47): " + ("; ".join(parts) or "no request with a prompt")


# A24 part I (the thread's, D73): probe/restart-window, the reading of the restart that ended
# trial/log-deep-moe's request. The windows are the thread's: the journal from 06:40 to 07:00 UTC,
# systemd's own lines from 06:56:00 to 06:58:00; stage 1's probe/stack ran on 2026-11-24
# (commands.jsonl, 04:08:01Z); the upgrade logs are those of the day of the restart.
T06A_RESTART_WINDOW = ("2026-11-26 06:40:00 UTC", "2026-11-26 07:00:00 UTC")
T06A_RESTART_SYSTEMD = ("2026-11-26 06:56:00 UTC", "2026-11-26 06:58:00 UTC")
T06A_RESTART_DAY = "2026-11-26"
T06A_STAGE1_STACK_DAY = "2026-11-24"
T06A_STACK_PACKAGES = (
    "systemd",
    "openssl",
    "nftables",
    "mesa-vulkan-drivers",
    "libvirt-daemon-system",
)
# the box side's readings that the tree on the box (upload attempt 9, 471f25f) already has
T06A_RESTART_BOX_CALLS = ("stack facts vault", "stack facts studio", "measure terms --against-set",
                          "stack lan-ports")  # fmt: skip
_RESTART_WINDOW_BODY = r"""
echo "== 1a. the journal from $W0 to $W1: our units (symbiont-*) and Ubuntu's apt services; the engine's lines naming api_keys dropped on the box"
journalctl --since "$W0" --until "$W1" -o short-iso-precise --no-pager -q -u 'symbiont-*' -u apt-daily.service -u apt-daily-upgrade.service -u unattended-upgrades.service | grep -v 'api_keys'
echo "== 1b. systemd's own lines from $S0 to $S1: every unit stopped or started, ours or not"
journalctl _PID=1 --since "$S0" --until "$S1" -o short-iso-precise --no-pager -q
echo "== 1c. libvirt's daemons from $W0 to $W1"
journalctl --since "$W0" --until "$W1" -o short-iso-precise --no-pager -q -u libvirtd.service -u virtqemud.service -u virtlogd.service
echo "== 2a. apt's history, every rotation, oldest first"
for f in $(ls -tr /var/log/apt/history.log* 2>/dev/null); do echo "-- $f"; zcat -f "$f"; done
echo "== 2b. dpkg's log since $STAGE1: each run's start and every package's action with its versions"
for f in $(ls -tr /var/log/dpkg.log* 2>/dev/null); do zcat -f "$f"; done | awk -v d="$STAGE1" '$1 >= d' | grep -E '^[0-9-]+ [0-9:]+ (startup|upgrade|install|remove|purge|configure) '
echo "== 2c. unattended-upgrades.log, every rotation, oldest first"
for f in $(ls -tr /var/log/unattended-upgrades/unattended-upgrades.log* 2>/dev/null); do echo "-- $f"; zcat -f "$f"; done
echo "== 2d. its dpkg log: the runs of $DAY in full"
awk -v d="Log started: $DAY" 'index($0, d) == 1 {p = 1} p' /var/log/unattended-upgrades/unattended-upgrades-dpkg.log
echo "== 2e. its dpkg log, every rotation: each run's start and end and needrestart's words"
for f in $(ls -tr /var/log/unattended-upgrades/unattended-upgrades-dpkg.log* 2>/dev/null); do echo "-- $f"; zcat -f "$f" | grep -nE '^Log (started|ended)|needrestart|Restarting|systemctl restart|deferred|outdated|need(s)? to be restarted|Scanning'; done
echo "== 3a. the versions of needrestart, unattended-upgrades and apt"
dpkg-query -W -f='${Package} ${Version}\n' needrestart unattended-upgrades apt
echo "== 3b. needrestart's restart mode: its setting with its comment in needrestart.conf, and conf.d"
grep -n -B8 -A1 'nrconf{restart}' /etc/needrestart/needrestart.conf
ls -la /etc/needrestart/conf.d/
for f in /etc/needrestart/conf.d/*; do [ -f "$f" ] || continue; echo "-- $f"; grep -nvE '^[[:space:]]*(#|$)' "$f"; done
echo "== 3c. how apt calls needrestart (its hook, apt-pinvoke) and where needrestart reads its mode"
for f in /etc/apt/apt.conf.d/*needrestart*; do echo "-- $f"; grep -nvE '^[[:space:]]*(#|//|$)' "$f"; done
echo "-- /usr/lib/needrestart/apt-pinvoke"; grep -nvE '^[[:space:]]*(#|$)' /usr/lib/needrestart/apt-pinvoke
echo "-- /usr/sbin/needrestart"; grep -nE 'NEEDRESTART_MODE|NEEDRESTART_SUSPEND|nrconf\{restart\}|-t STDIN' /usr/sbin/needrestart
echo "== 3d. apt's automatic upgrades: 20auto-upgrades and 50unattended-upgrades (the lines in force), apt-config"
echo "-- 20auto-upgrades"; grep -nvE '^[[:space:]]*(//|$)' /etc/apt/apt.conf.d/20auto-upgrades
echo "-- 50unattended-upgrades"; grep -nvE '^[[:space:]]*(//|$)' /etc/apt/apt.conf.d/50unattended-upgrades
echo "-- apt-config"; apt-config dump | grep -E '^(APT::Periodic|Unattended-Upgrade)'
echo "== 3e. the two apt timers"
systemctl show apt-daily.timer apt-daily-upgrade.timer -p Id -p TimersCalendar -p RandomizedDelayUSec -p Persistent -p LastTriggerUSec -p NextElapseUSecRealtime -p DropInPaths
systemctl list-timers --all --no-pager apt-daily.timer apt-daily-upgrade.timer
timedatectl show -p Timezone
echo "== 3f. a reboot pending, and for which packages"
ls -la /run/reboot-required /run/reboot-required.pkgs
cat /run/reboot-required.pkgs
echo "== 3g. the running kernel and the kernels installed"
uname -r
dpkg-query -W -f='${db:Status-Abbrev} ${Package} ${Version}\n' 'linux-image-*' 'linux-headers-*' 'linux-modules-*' | grep '^ii'
ls /boot | grep '^vmlinuz-'
echo "== 4. probe/stack's list now (stage 1's: probe-stack.txt) and its packages' actions in dpkg's log, every rotation"
dpkg-query -W -f='${Package} ${Version}\n' $PKGS
uname -r
for f in $(ls -tr /var/log/dpkg.log* 2>/dev/null); do zcat -f "$f"; done | grep -E "^[0-9-]+ [0-9:]+ (upgrade|install|remove) ($PKGRE):"
echo "== 5a. the domains: their state and their QEMU process's start (UTC); the host's boot"
virsh --connect qemu:///system list --all
for d in $(virsh --connect qemu:///system list --all --name); do
  pid=$(cat "/run/libvirt/qemu/$d.pid" 2>/dev/null)
  start=""
  [ -n "$pid" ] && start=$(TZ=UTC ps -o lstart= -p "$pid")
  echo "$d: $(virsh --connect qemu:///system domstate "$d"); QEMU since ${start:-none}"
done
echo "-- the host since $(TZ=UTC uptime -s)"
echo "== 5b. each guest's uptime with its stack's facts"
python3 -I @T@/scripts/dev_install.py box stack facts vault; echo "exit $?"
python3 -I @T@/scripts/dev_install.py box stack facts studio; echo "exit $?"
echo "== 5c. inside each VM (its apt timers, its upgrade log, needrestart's mode, each container's start): not read; the tree on the box holds no such reading (A24 part I, point 5)"
echo "== 6a. the units"
systemctl is-active @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@
systemctl is-enabled @UNITS@ @SOCKETS@ @BSOCKETS@ @PORTS@
systemctl show -p Id -p ActiveEnterTimestamp -p ExecMainStartTimestamp -p NRestarts @UNITS@
echo "== 6b. fast's instance with R40's split (measure terms --against-set)"
python3 -I @T@/scripts/dev_install.py box measure terms --against-set; echo "exit $?"
echo "== 6c. the two front doors without a login (stack lan-ports)"
python3 -I @T@/scripts/dev_install.py box stack lan-ports; echo "exit $?"
"""


def restart_window_script() -> str:
    """A24 part I's readings as one script for ``box run -- sh -s`` (read-only). Everything runs
    inside ``main`` with its input from /dev/null, so that no command reads the rest of the
    script from the step's input; each reading's exit code is printed, and the script exits 0."""
    head = [
        f"W0='{T06A_RESTART_WINDOW[0]}'",
        f"W1='{T06A_RESTART_WINDOW[1]}'",
        f"S0='{T06A_RESTART_SYSTEMD[0]}'",
        f"S1='{T06A_RESTART_SYSTEMD[1]}'",
        f"DAY='{T06A_RESTART_DAY}'",
        f"STAGE1='{T06A_STAGE1_STACK_DAY}'",
        f"PKGS='{' '.join(T06A_STACK_PACKAGES)}'",
        f"PKGRE='{'|'.join(T06A_STACK_PACKAGES)}'",
    ]
    return "\n".join(head) + "\nmain() {" + _RESTART_WINDOW_BODY + "}\nmain </dev/null\nexit 0\n"


TIMING_RE = re.compile(r"prompt eval time = +([\d.]+) ms / +(\d+) tokens")
EVAL_RE = re.compile(r"(?<!prompt )eval time = +([\d.]+) ms / +(\d+) tokens")
I915_NOTICE = "Setting dangerous option request_timeout_ms - tainting kernel"
ENGINE_COMM = ":llama-server["  # the engine's processes as the kernel's fence lines name them


def _phase05_final(runner=None) -> dict[str, Any]:
    """Phase 05's last final event that answered its known answers (run/all's), from the
    progress file: what it named per entry."""
    found: dict[str, Any] = {}
    with contextlib.suppress(OSError):
        for line in (Path(STATE) / defaults.PROGRESS_FILE).read_text().splitlines():
            event = _json_or_none(line)
            if (
                isinstance(event, dict)
                and event.get("phase") == "05_models"
                and event.get("step") is None
                and event.get("status") == "done"
                and (event.get("data") or {}).get("known_answers")
            ):
                found = event["data"]
    return found


def engine_load_lines(host, runner) -> tuple[dict[str, Any], int]:
    """probe/load-lines: per selected model its last load line beside what phase 05 named."""
    from symbiont_install import manifest

    named = _phase05_final()
    slots = {k: v.get("n") for k, v in (named.get("slots") or {}).items()}
    windows = named.get("windows") or {}
    cfg = _config()
    out: dict[str, Any] = {
        "kernel": platform.release(),
        "named": {"slots": slots, "windows": windows},
        "entries": {},
    }
    ok = bool(slots)
    unit = defaults.ENGINE_UNIT
    since = engine.start_epoch(runner, unit)
    journal = engine.journal_since(runner, unit, since) if since else ""
    for entry in manifest.select(manifest.load(), cfg.models):
        if entry.role == "chat":
            line = engine.router_load_line(journal, engine.model_path(entry))
        else:
            role_unit = engine.ROLES[entry.role].unit
            start = engine.start_epoch(runner, role_unit)
            line = engine.server_load_line(engine.journal_since(runner, role_unit, start or "@0"))
        n, w = slots.get(entry.name), windows.get(entry.name)
        verdict = line is not None and (line.slots, line.window, line.unified) == (n, w, False)
        out["entries"][entry.name] = {
            "line": None if line is None else {"slots": line.slots, "window": line.window, "unified": line.unified},
            "named": {"slots": n, "window": w},
            "since_the_router_start": entry.role == "chat",
            "ok": verdict,
        }  # fmt: skip
        # a chat model not loaded since the router's start (a boot loads fast alone) is reported
        if entry.role == "chat" and line is None:
            out["entries"][entry.name]["ok"] = None
            continue
        ok = ok and verdict
    out["ok"] = ok
    return out, 0 if ok else 3


def engine_argv(host, runner) -> tuple[dict[str, Any], int]:
    """probe/argv: the units' and the router child's command lines and the preset, as verdicts."""
    from symbiont_install import manifest

    out: dict[str, Any] = {}
    excluded = set(engine.EXCLUDED_OPTIONS)
    named = _phase05_final()
    windows = named.get("windows") or {}
    slots = {k: v.get("n") for k, v in (named.get("slots") or {}).items()}
    text = (host.read(Path(engine.preset_path())) or "") + "\n"
    sections: dict[str, dict[str, str]] = {}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], {})
        elif current is not None and " = " in line:
            k, _, v = line.partition(" = ")
            current[k] = v
    preset = {"shared": sections.get("*", {})}
    ok = preset["shared"] == {"cache-ram": "0"}
    for name, s in sections.items():
        if name in ("*", ""):
            continue
        want = {
            "parallel": str(slots.get(name)),
            "kv-unified-per-slot": str(windows.get(name)),
            "cache-type-k": engine.CACHE_TYPE,
            "cache-type-v": engine.CACHE_TYPE,
            "flash-attn": "on",
            "fit": engine.FIT,
        }
        verdicts = {k: s.get(k) == v for k, v in want.items()}
        preset[name] = verdicts
        ok = ok and all(verdicts.values())
    out["preset"] = preset
    router = engine.cmdline(host, engine.main_pid(runner, defaults.ENGINE_UNIT) or 0)
    out["router"] = {
        "models_max_1": "--models-max" in router and router[router.index("--models-max") + 1] == "1",
        "no_model_option": not ({"-m", "--model", "-c", "--ctx-size"} & set(router)),
        "no_excluded_option": not (excluded & set(router)),
    }  # fmt: skip
    ok = ok and all(out["router"].values())
    children = {}
    for pid in engine.unit_pids(host, runner, defaults.ENGINE_UNIT):
        args = engine.cmdline(host, pid)
        if "--alias" not in args:
            continue
        alias = args[args.index("--alias") + 1]

        def value(opt: str, a=args) -> str | None:
            return a[a.index(opt) + 1] if opt in a and a.index(opt) + 1 < len(a) else None

        verdicts = {
            "parallel": value("--parallel") == str(slots.get(alias)),
            "kv-unified-per-slot": value("--kv-unified-per-slot") == str(windows.get(alias)),
            "cache-type": value("--cache-type-k") == engine.CACHE_TYPE == value("--cache-type-v"),
            "flash-attn": value("--flash-attn") == "on",
            "fit": value("--fit") == engine.FIT,
            "cache-ram": value("--cache-ram") == "0",
            "no_excluded_option": not (excluded & set(args)),
        }
        children[alias] = verdicts
        ok = ok and all(verdicts.values())
    out["router_children"] = children
    cfg = _config()
    servers = {}
    for entry in manifest.select(manifest.load(), cfg.models):
        if entry.role == "chat":
            continue
        unit = engine.ROLES[entry.role].unit
        expected = engine.server_argv(
            (engine.read_state(Path(STATE)) or {}).get("backend", "vulkan"),
            entry.role,
            entry,
            windows.get(entry.name, 0),
            slots.get(entry.name, 0),
        )
        running = engine.cmdline(host, engine.main_pid(runner, unit) or 0)
        servers[entry.name] = {
            "as_its_unit_and_file_give_it": engine.argv_matches(expected, running),
            "no_excluded_option": not (excluded & set(running)),
        }
        ok = ok and all(servers[entry.name].values())
    out["servers"] = servers
    out["ok"] = ok
    return out, 0 if ok else 3


def terms_against_set(host, runner) -> tuple[dict[str, Any], int]:
    """probe/terms as built (R30 c, D105 condition 5): H and Q_k read again beside the set values;
    per selected entry the instance's need after its known answer (anonymous, shared and device
    memory) beside min_ram less its file part plus n times window_ram; the slot counts and the fit
    of one window recomputed with the readings; a reading that would change either is a stop."""
    from symbiont_install import hw, manifest, memory

    data = measure_terms(host, runner)
    cfg = _config()
    named = _phase05_final()
    slots = {k: v.get("n") for k, v in (named.get("slots") or {}).items()}
    answers = {a.get("entry"): a for a in named.get("known_answers") or []}
    total = hw.parse_free_bytes(runner.run(["free", "-b"], timeout=10).stdout)["total_bytes"]
    q_read = data.get("Q") or {}
    h_read = data.get("H")
    out: dict[str, Any] = {
        "kernel": platform.release(),
        "H": {"read": h_read, "set": defaults.HOST_RAM_BYTES},
        "Q": {"read": q_read, "set": defaults.VM_QEMU_RAM_BYTES},
        "guest_memory_gib": data.get("guest_memory_gib"),
        "vm_ram_gb": cfg.vm_ram_gb,
        "engine_swap": {p["role"]: p.get("VmSwap") for p in data.get("engine") or []},
        "meminfo": data.get("meminfo"),
        "entries": {},
    }
    ok = all(v == cfg.vm_ram_gb for v in (data.get("guest_memory_gib") or {}).values())
    entries = manifest.select(manifest.load(), cfg.models)
    read_q = {k: max(q_read.get(k, 0), 0) for k in kvm.INSTANCES}
    vms = memory.vms_term(cfg.vm_ram_gb, read_q, kvm.INSTANCES)
    needs = {e.name: memory.need_of(e, 1) for e in entries}
    built: dict[str, int | None] = {}
    now: dict[str, int] = {}
    split: dict[str, dict[str, Any]] = {}  # R40: anonymous and device memory apart
    for e in entries:
        pid = engine.instance_pid(host, runner, e.name) if e.role == "chat" else None
        if pid is not None:
            fields = _process_fields(host, pid)
            now[e.name] = (
                fields.get("RssAnon", 0) + fields.get("RssShmem", 0) + fields.get("drm_resident", 0)
            )
            split[e.name] = {"anonymous": fields.get("RssAnon", 0) + fields.get("RssShmem", 0),
                             "device": fields.get("drm_resident", 0),
                             "drm_client": bool(engine.drm_keys(host, pid)), "read": "now"}  # fmt: skip
    for e in entries:
        inst = (answers.get(e.name) or {}).get("instance") or {}
        if e.role == "chat" and inst:
            drm = _drm_sums(inst.get("drm") or [])["drm_resident"]
            built[e.name] = inst.get("RssAnon", 0) + inst.get("RssShmem", 0) + drm
            split.setdefault(e.name, {"anonymous": inst.get("RssAnon", 0) + inst.get("RssShmem", 0),
                                      "device": drm, "drm_client": bool(inst.get("drm")),
                                      "read": "phase 05's known answer"})  # fmt: skip
        else:
            built[e.name] = None
        if e.name in now:
            built[e.name] = now[e.name]  # A18 point 4 c: a loaded instance read now
    out["loaded_now"] = sorted(now)
    small = memory.small_term(
        [(needs[e.name], slots.get(e.name) or 1) for e in entries if e.role != "chat"]
    )
    space = memory.room(
        total, vms, small, h_read if h_read is not None else defaults.HOST_RAM_BYTES
    )
    out["room_with_the_readings"] = space
    for e in entries:
        if e.role != "chat":
            continue
        need, n = needs[e.name], slots.get(e.name)
        part = T06A_FILE_PART.get(e.name, 0)
        expected = need.base - part + (n or 0) * need.per_window
        row: dict[str, Any] = {"n": n, "need_as_built": built[e.name], "expected": expected,
                               "file_part": part}  # fmt: skip
        row.update(split.get(e.name) or {"anonymous": None, "device": None, "read": None})
        if (
            _place(e) == "gpu"
            and e.name in split
            and not (split[e.name]["drm_client"] and split[e.name]["device"])
        ):
            row["stop"] = "a GPU entry's instance with no device memory (R40)"
            ok = False
        if built[e.name] is not None and n:
            base = built[e.name] + part - n * need.per_window
            again = memory.Need(e.name, 1, base, need.per_window, need.checkpoints)
            row["n_again"] = min(engine.SLOTS, memory.largest(again, space))
            row["difference"] = built[e.name] - expected
            ok = ok and row["n_again"] == n and row["n_again"] >= 1
        out["entries"][e.name] = row
    out["ok"] = ok
    return out, 0 if ok else 3


def measure_i915_limit(runner) -> tuple[dict[str, Any], int]:
    """probe/i915-limit (addendum 1 e): the running value, the boot's notice, the taint bits, the
    device's copy where debugfs reads, the option file's sha256."""
    param = Path("/sys/module/i915/parameters/request_timeout_ms")
    value = param.read_text().strip() if param.exists() else None
    notice = runner.run(
        ["journalctl", "-k", "-b", "--grep", I915_NOTICE, "--no-pager"], timeout=60, ok_codes=(0, 1)
    ).stdout
    tainted = Path("/proc/sys/kernel/tainted").read_text().strip()
    conf = Path(defaults.I915_MODPROBE_CONF)
    device = read_gpu_limit(gpu_limit_dirs())
    out = {
        "kernel": platform.release(),
        "request_timeout_ms": value,
        "notice_lines": len(journal_entries(notice)),
        "tainted": tainted,
        "taint_user_bit_64": bool(int(tainted or 0) & 64),
        "device_copy": device,
        "conf_sha256": hashlib.sha256(conf.read_bytes()).hexdigest() if conf.exists() else None,
    }
    return out, 0 if value == str(defaults.I915_REQUEST_TIMEOUT_MS) else 3


def stack_front_doors(host, runner, instances, cfg) -> tuple[dict[str, Any], int]:
    """probe/front-doors (A2, C13): per instance through nginx on the VM's address, GET / without
    credentials, with a wrong pair and with the pair; every container's state."""
    user, password = cfg.admin_username, cfg.admin_password.reveal()
    out: dict[str, Any] = {}
    ok = True
    for key, inst in instances.items():
        url = stacks.published_url(inst)
        codes = {
            "no_credentials": stacks.http(host.urlopen, "GET", url)[0],
            "wrong_pair": stacks.http(host.urlopen, "GET", url, basic=(user, secrets.token_urlsafe(18)))[0],
            "pair": stacks.http(host.urlopen, "GET", url, basic=(user, password))[0],
        }  # fmt: skip
        found = _containers(runner, inst)
        verdicts = _container_verdicts(key, inst, found, stacks.STORE_CONTAINERD)
        for service in verdicts["services"].values():
            if service.get("error"):
                service["error"] = HEX_ID.sub("<id>", str(service["error"]))[:200]
        out[key] = {"codes": codes, "containers": verdicts}
        ok = ok and codes == {"no_credentials": 401, "wrong_pair": 401, "pair": 200}
    out["ok"] = ok
    return out, 0 if ok else 3


# --- the trial's requests (R30 e) ---------------------------------------------------------------


def _host_sample(host, runner, model: str | None) -> dict[str, Any]:
    """R31 as A19 has it: the host's MemAvailable, SwapTotal and SwapFree, every process of the
    engine's units with its VmSwap, and the instance of ``model`` (anonymous and device memory,
    and its own swap) where it runs."""
    mem = _meminfo(host)
    swap = {}
    for role in engine.ROLES.values():
        for pid in _unit_pids(host, runner, role.unit):
            swap[f"{role.name}:{pid}"] = _process_fields(host, pid).get("VmSwap") or 0
    instance = None
    pid = engine.instance_pid(host, runner, model) if model else None
    if pid is not None:
        fields = _process_fields(host, pid)
        instance = {
            "RssAnon": fields.get("RssAnon"),
            "drm_resident": fields.get("drm_resident"),
            "VmSwap": fields.get("VmSwap") or 0,
        }
    total, free = mem.get("SwapTotal"), mem.get("SwapFree")
    return {
        "MemAvailable": mem.get("MemAvailable"),
        "SwapTotal": total,
        "SwapFree": free,
        "swap_in_use": (total - free) if total is not None and free is not None else None,
        "engine_swap": swap,
        "instance": instance,
    }


def beyond_file_and_swap(host_sample: dict[str, Any], model: str | None) -> int | None:
    """A19 point 2: MemAvailable less the entry's file part less the box's swap in use; under 0
    is R31's stop, and beside the sum's margin it is R31's report (point 3 b)."""
    avail, used = host_sample.get("MemAvailable"), host_sample.get("swap_in_use")
    if avail is None or used is None:
        return None
    return avail - T06A_FILE_PART.get(model or "", 0) - used


class _Sampler:
    """Both VMs back to back (R12 b) and the host (R31) while a trial request runs; a running
    summary, never every sample, and the latest for the driver's poll."""

    def __init__(self, host, runner, instances, name: str, model: str | None, since: str) -> None:
        self.host, self.runner, self.instances = host, runner, instances
        self.name, self.model, self.since = name, model, since
        self.vm: dict[str, dict[str, Any]] = {k: {"samples": 0, "highest_need": None,
                                                  "lowest_SwapFree": None} for k in instances}  # fmt: skip
        self.host_low: dict[str, Any] = {"MemAvailable": None, "SwapFree": None}
        self.swapped: dict[str, int] = {}
        self.first_instance: dict | None = None
        self.last_instance: dict | None = None
        # A19 point 3: the host's figures at the run's start, at their extreme and at its end
        self.host_first: dict[str, Any] | None = None
        self.host_last: dict[str, Any] | None = None
        self.swap_most: dict[str, int] = {}
        self.lowest_beyond: int | None = None
        self.instance_swap_most = 0

    def once(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        latest: dict[str, Any] = {
            "since": self.since,
            "model": self.model,
            "vm": {},
            **(extra or {}),
        }
        for key, inst in self.instances.items():
            s = _vm_sample(self.host, self.runner, inst, key)
            vm = s["vm"]
            need = (
                (vm["MemTotal"] - vm["MemAvailable"])
                if vm.get("MemTotal") and vm.get("MemAvailable")
                else None
            )
            row = self.vm[key]
            row["samples"] += 1
            if need is not None and (row["highest_need"] is None or need > row["highest_need"]):
                row["highest_need"] = need
            if vm.get("SwapFree") is not None and (
                row["lowest_SwapFree"] is None or vm["SwapFree"] < row["lowest_SwapFree"]
            ):
                row["lowest_SwapFree"] = vm["SwapFree"]
            row["MemTotal"] = vm.get("MemTotal")
            latest["vm"][key] = {
                "need": need,
                "SwapTotal": vm.get("SwapTotal"),
                "SwapFree": vm.get("SwapFree"),
            }
            if key == "vault":
                latest["webui_cpu_usec"] = s.get("webui_cpu_usec")
        h = _host_sample(self.host, self.runner, self.model)
        for k in ("MemAvailable", "SwapFree"):
            if h.get(k) is not None and (self.host_low[k] is None or h[k] < self.host_low[k]):
                self.host_low[k] = h[k]
        self.swapped.update({k: v for k, v in h["engine_swap"].items() if v})
        for k, v in h["engine_swap"].items():
            self.swap_most[k] = max(self.swap_most.get(k, 0), v)
        beyond = beyond_file_and_swap(h, self.model)
        if beyond is not None and (self.lowest_beyond is None or beyond < self.lowest_beyond):
            self.lowest_beyond = beyond
        self.host_first = self.host_first or h
        self.host_last = h
        if h["instance"]:
            self.first_instance = self.first_instance or h["instance"]
            self.last_instance = h["instance"]
            self.instance_swap_most = max(self.instance_swap_most, h["instance"].get("VmSwap") or 0)
        latest["host"] = h
        _write_latest(self.name, latest)
        return latest

    def until(self, done: threading.Event, extra: Callable[[], dict] | None = None) -> None:
        while not done.is_set():
            self.once(extra() if extra else None)
        self.once(extra() if extra else None)

    def summary(self) -> dict[str, Any]:
        def host(h: dict[str, Any] | None) -> dict[str, Any] | None:
            keys = ("MemAvailable", "SwapFree", "swap_in_use", "engine_swap")
            return None if h is None else {k: h.get(k) for k in keys}

        return {"vm": self.vm, "host_lowest": self.host_low, "engine_swap_seen": self.swapped,
                "vm_need_that_set_vm_ram_gb": T06A_VM_NEED,
                "host_at_start": host(self.host_first), "host_at_end": host(self.host_last),
                "engine_swap_most": self.swap_most,
                "lowest_beyond_file_part_and_swap": self.lowest_beyond,
                "instance_swap_most": self.instance_swap_most}  # fmt: skip


def _timings(runner, since: str) -> list[dict[str, Any]]:
    """The router's print_timings lines since ``since``: each task's prompt and written tokens."""
    text = engine.journal_since(runner, defaults.ENGINE_UNIT, since)
    out = []
    for line in text.splitlines():
        m = TIMING_RE.search(line)
        if m:
            out.append({"prompt_ms": float(m.group(1)), "prompt_tokens": int(m.group(2))})
            continue
        e = EVAL_RE.search(line)
        if e and out and "eval_tokens" not in out[-1]:
            out[-1].update(eval_ms=float(e.group(1)), eval_tokens=int(e.group(2)))
    for t in out:
        if t.get("prompt_ms"):
            t["prompt_per_second"] = round(t["prompt_tokens"] / t["prompt_ms"] * 1000, 3)
        if t.get("eval_ms"):
            t["eval_per_second"] = round(t["eval_tokens"] / t["eval_ms"] * 1000, 3)
    return out


def _chat(
    host, inst, token: str, model: str, content: str, stream: bool, files=None
) -> dict[str, Any]:
    """One chat through nginx and Open WebUI with the pair's session: the status, the seconds to
    the first byte and to the end, the answer, the engine's refusal where it refused."""
    import urllib.request

    body: dict[str, Any] = {"model": model, "messages": [{"role": "user", "content": content}],
                            "stream": stream}  # fmt: skip
    if files:
        body["files"] = files
    req = urllib.request.Request(  # noqa: S310 - the VM's own address
        stacks.published_url(inst, "/api/chat/completions"),
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    began = time.monotonic()
    out: dict[str, Any] = {"model": model, "stream": stream, "characters": len(content)}
    try:
        resp = host.urlopen(req, timeout=None)
    except Exception as exc:  # noqa: BLE001 - the status and the refusal are the result
        code = getattr(exc, "code", None)
        raw = exc.read() if hasattr(exc, "read") else str(exc).encode()
        out.update(status=code, seconds_to_first_byte=round(time.monotonic() - began, 3),
                   seconds=round(time.monotonic() - began, 3),
                   refusal=raw.decode("utf-8", "replace")[:300])  # fmt: skip
        return out
    with resp:
        out["status"] = resp.status
        out["seconds_to_first_byte"] = round(time.monotonic() - began, 3)
        if not stream:
            data = _json_or_none(resp.read().decode("utf-8", "replace")) or {}
            choice = (data.get("choices") or [{}])[0]
            out["answer"] = ((choice.get("message") or {}).get("content") or "")[:2000]
            out["usage"] = data.get("usage")
            out["engine_timings"] = _engine_timings(data)
            out["error"] = str(data.get("detail") or data.get("error") or "")[:300] or None
        else:
            parts, first = [], None
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                chunk = _json_or_none(line[5:].strip()) or {}
                if chunk.get("error"):
                    out["error"] = str(chunk["error"])[:300]
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if delta:
                    first = first if first is not None else round(time.monotonic() - began, 3)
                    parts.append(delta)
                if chunk.get("usage"):
                    out["usage"] = chunk["usage"]
                if chunk.get("timings"):
                    out["engine_timings"] = _engine_timings(chunk)
            out["seconds_to_first_token"] = first
            out["answer"] = "".join(parts)[:2000]
    out["seconds"] = round(time.monotonic() - began, 3)
    return out


def _engine_timings(data: dict[str, Any]) -> dict[str, Any] | None:
    """R47: the counts of the engine's own timings in a response (the tokens read, the reused ones
    and the ones written), where the response carries them; nothing else of it."""
    t = data.get("timings")
    if not isinstance(t, dict):
        return None
    return {k: t[k] for k in ("prompt_n", "cache_n", "predicted_n") if k in t} or None


def _upload(
    host, inst, token: str, name: str, data: bytes, process: bool, kind: str = "text/markdown"
) -> dict[str, Any]:
    import urllib.request

    body, ctype = multipart("file", name, data, kind)
    req = urllib.request.Request(  # noqa: S310 - the VM's own address
        stacks.published_url(inst, f"/api/v1/files/?process={'true' if process else 'false'}"),
        data=body, method="POST", headers={"Authorization": "Bearer " + token, "Content-Type": ctype},
    )  # fmt: skip
    began = time.monotonic()
    try:
        with host.urlopen(req, timeout=None) as resp:
            status, answer = (
                resp.status,
                _json_or_none(resp.read().decode("utf-8", "replace")) or {},
            )
    except Exception as exc:  # noqa: BLE001 - the status is the verdict
        status, answer = getattr(exc, "code", None), {}
    out = {"status": status, "id": answer.get("id"), "seconds": round(time.monotonic() - began, 3)}
    state = None
    while process and out["id"]:
        _s, _h, raw = stacks.http(host.urlopen, "GET",
                                  stacks.published_url(inst, f"/api/v1/files/{out['id']}/process/status"),
                                  headers={"Authorization": "Bearer " + token})  # fmt: skip
        state = (_json_or_none(raw.decode("utf-8", "replace")) or {}).get("status")
        if state in ("completed", "failed"):
            break
        time.sleep(2)  # Open WebUI's own page polls the same route; a read, no limit
    out["processing"] = state
    return out


def _delete(host, inst, token: str, file_id: str | None) -> int | None:
    if not file_id:
        return None
    return stacks.http(host.urlopen, "DELETE", stacks.published_url(inst, f"/api/v1/files/{file_id}"),
                       headers={"Authorization": "Bearer " + token})[0]  # fmt: skip


def _progress_seen(runner, since: str) -> bool:
    text = engine.journal_since(runner, defaults.ENGINE_UNIT, since)
    return bool(PROGRESS_RE.search(text))


SMALL_TASK_RE = re.compile(r"task (\d+)[^\n]*?new prompt[^\n]*?task\.n_tokens = (\d+)")


def small_server_requests(runner, since: str) -> dict[str, Any]:
    """A19 point 4: each small server's requests in a run from its own journal, in order, with
    their time and tokens ("new prompt" lines); where its log holds none, it says so."""
    out: dict[str, Any] = {}
    for unit in (defaults.ENGINE_EMBED_UNIT, defaults.ENGINE_RERANK_UNIT):
        text = runner.run(
            ["journalctl", "-u", unit, "--since", since, "-o", "short-iso-precise", "--utc", "--no-pager"],
            timeout=120, ok_codes=(0, 1),
        ).stdout  # fmt: skip
        tasks = []
        for line in journal_entries(text):
            m = SMALL_TASK_RE.search(line)
            if m:
                tasks.append(
                    {
                        "time": line.split(" ", 1)[0],
                        "task": int(m.group(1)),
                        "tokens": int(m.group(2)),
                    }
                )
        out[unit] = (
            {"requests": tasks}
            if tasks
            else {"requests": [], "why": "its log holds no new-prompt line in the run"}
        )
    return out


def _small_swap(host, runner) -> dict[str, int]:
    return {
        k: v
        for k, v in _host_sample(host, runner, None)["engine_swap"].items()
        if not k.startswith("chat:")
    }


def measure_trial(
    host, runner, name: str, kind: str, target: str | None, model: str | None
) -> tuple[dict, int]:
    """trial/<kind> (R30 e): one run through nginx and Open WebUI with the pair, sampled back to
    back in both VMs and on the host (R12 b, R31); nothing of ours ends a request (D93, D96)."""
    cfg = _config()
    instances = stacks.from_config(cfg)
    since = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    texts = _texts()
    sampler = _Sampler(host, runner, instances, name, model, since)
    sampler.once()
    out: dict[str, Any] = {"kind": kind, "instance": target, "model": model, "since": since,
                           "kernel": platform.release()}  # fmt: skip
    tokens = {k: _signed_in(host, i, cfg) for k, i in instances.items()}
    if not all(tokens.values()):
        return {**out, "signin": {k: bool(v) for k, v in tokens.items()}}, 3
    done = threading.Event()
    result: dict[str, Any] = {}
    code = 0

    def run(fn) -> None:
        try:
            fn()
        finally:
            done.set()

    inst = instances.get(target or "vault")
    token = tokens.get(target or "vault")
    if kind == "body":

        def body() -> None:
            up = _upload(
                host,
                inst,
                token,
                "t06a-body.bin",
                b"\0" * T06A_BODY_BYTES,
                process=False,
                kind="application/octet-stream",
            )
            up["deleted"] = _delete(host, inst, token, up.get("id"))
            result.update(up)

        work = body
    elif kind == "silence":
        line = trial_line(kind, target, model)

        def work() -> None:
            prompt = trial_prompt(line, texts[T06A_TEXT["reference"]], T06A_QUESTION_REFERENCE)
            result.update(_chat(host, inst, token, model, prompt, False), line=line)
    elif kind in ("doc-under", "doc-above"):
        out["small_swap_before"] = _small_swap(host, runner)  # A19 point 4
        doc = T06A_TEXT["reference" if kind == "doc-under" else "log"]
        question = T06A_QUESTION_REFERENCE if kind == "doc-under" else T06A_QUESTION_LOG

        def work() -> None:
            up = _upload(
                host, inst, token, doc.split("__", 1)[-1], texts[doc].encode(), process=True
            )
            result["upload"] = up
            if up.get("processing") == "completed":
                result.update(_chat(host, inst, token, model, question, True,
                                    files=[{"type": "file", "id": up["id"]}]))  # fmt: skip
            result["deleted"] = _delete(host, inst, token, up.get("id"))
    elif kind == "refuse-idle":

        def work() -> None:
            result.update(_chat(host, inst, token, model, texts[T06A_TEXT["review"]], True))
    elif kind == "refuse-busy":

        def work() -> None:
            busy: dict[str, Any] = {}
            line = trial_line(kind, target, model)
            prompt = trial_prompt(line, texts[T06A_TEXT["reference"]], T06A_QUESTION_REFERENCE)
            t = threading.Thread(target=lambda: busy.update(_chat(
                host, inst, token, model, prompt, True), line=line), daemon=True)  # fmt: skip
            t.start()
            while t.is_alive() and not _progress_seen(runner, since):
                time.sleep(2)  # the router's journal shows the busy request in its slot
            result["refused"] = _chat(
                host, inst, token, model, texts[T06A_TEXT["review-whole"]], True
            )
            t.join()
            result["busy"] = busy
    elif kind == "two":

        def work() -> None:
            got: dict[str, dict] = {}
            pairs = {
                "vault": ("log", T06A_QUESTION_LOG),
                "studio": ("reference", T06A_QUESTION_REFERENCE),
            }
            lines = {k: trial_line(kind, k, model, half=k) for k in pairs}
            threads = [
                threading.Thread(target=lambda k=k, d=d, q=q: got.__setitem__(k, {**_chat(
                    host, instances[k], tokens[k], model, trial_prompt(lines[k], texts[T06A_TEXT[d]], q), True),
                    "line": lines[k]}), daemon=True)
                for k, (d, q) in pairs.items()
            ]  # fmt: skip
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            result.update(got)
    elif kind == "log":
        line = trial_line(kind, target, model)

        def work() -> None:
            prompt = trial_prompt(line, texts[T06A_TEXT["log"]], T06A_QUESTION_LOG)
            result.update(_chat(host, inst, token, model, prompt, True), line=line)
    else:
        return {**out, "error": f"unknown trial kind {kind}"}, 2
    t = threading.Thread(target=run, args=(work,), daemon=True)
    t.start()
    sampler.until(done)
    t.join()
    out["result"] = result
    if kind in ("doc-under", "doc-above"):
        out["small_swap_after"] = _small_swap(host, runner)
        out["small_requests"] = small_server_requests(runner, since)
    out["timings"] = _timings(runner, since)
    out["counts"] = trial_counts(kind, result)  # R47: reported, no stop
    out["samples"] = sampler.summary()
    out["fence"] = fence_lines(runner, since, _stamp(None), ENGINE_COMM)
    verdict, why = trial_verdict(kind, result, out["timings"])
    out["pass"], out["why"] = verdict, why
    if kind in ("log", "two", "refuse-busy"):
        out["growth"] = trial_growth(
            model, sampler.first_instance, sampler.last_instance, out["timings"]
        )
        out["margin"] = trial_margin(host, runner, model, sampler)
    if kind in ("two", "refuse-busy"):
        out["journal"], _ = stack_look_journal(runner, since)
        most, waited, summary = journal_summary(json.dumps(out["journal"]))
        out["busy_at_once"] = {"most": most, "waited": waited, "summary": summary}
    if out["fence"]["own"]:
        out["cut"] = "a kernel fence line names an engine process (addendum 1 f): the result is cut"
        code = 3
    return out, code if verdict else (code or 3)


def trial_verdict(kind: str, result: dict[str, Any], timings: list[dict]) -> tuple[bool, str]:
    """The run's verdict as the plan's section 7 and R30 e have it."""
    if kind == "body":
        ok = result.get("status") not in (None, 413) and result.get("status", 500) < 400
        return ok, f"status {result.get('status')} (not 413), deleted {result.get('deleted')}"
    if kind == "silence":
        ok, why = judge_trial(result.get("answer"), "reference")
        first = result.get("seconds_to_first_byte") or 0
        return ok and result.get(
            "status"
        ) == 200 and first > 600, f"{why}; first byte after {first} s (above 600)"
    if kind in ("doc-under", "doc-above"):
        prompt = max((t.get("prompt_tokens", 0) for t in timings), default=0)
        whole = T06A_FAST_TOKENS[T06A_TEXT["reference" if kind == "doc-under" else "log"]]
        shown = prompt >= whole if kind == "doc-under" else 0 < prompt < whole
        what = "the whole text" if kind == "doc-under" else "retrieval's pieces"
        return shown and result.get(
            "status"
        ) == 200, f"{prompt} prompt tokens against the whole text's {whole}: {what} {shown}"
    if kind == "refuse-idle":
        refused = (
            result.get("status") is not None
            and result.get("status") >= 400
            or bool(result.get("error"))
        )
        return (
            refused,
            f"status {result.get('status')}, refused {refused} after {result.get('seconds')} s",
        )
    if kind == "refuse-busy":
        refused = result.get("refused") or {}
        busy = result.get("busy") or {}
        r = (
            refused.get("status") is not None
            and refused.get("status") >= 400
            or bool(refused.get("error"))
        )
        ok, why = judge_trial(busy.get("answer"), "reference")
        return r and ok, f"refused {r} after {refused.get('seconds')} s; the busy request: {why}"
    if kind == "two":
        v = judge_trial((result.get("vault") or {}).get("answer"), "log")
        s = judge_trial((result.get("studio") or {}).get("answer"), "reference")
        return v[0] and s[0], f"vault {v[1]}; studio {s[1]}"
    ok, why = judge_trial(result.get("answer"), "log")
    return ok and result.get("status") == 200, why


def trial_growth(
    model: str | None, first: dict | None, last: dict | None, timings: list[dict]
) -> dict[str, Any]:
    """R31, R34 a: the instance's growth over the request beside n times checkpoint_ram and beside
    part 0's growth of the same model, with both requests' own counts."""
    from symbiont_install import manifest

    entry = next((e for e in manifest.load() if e.name == model), None)
    named = _phase05_final()
    n = ((named.get("slots") or {}).get(model) or {}).get("n")
    growth = None
    if first and last:
        growth = {k: (last.get(k) or 0) - (first.get(k) or 0) for k in ("RssAnon", "drm_resident")}
    return {
        "growth": growth,
        "from": "the instance's first sample in the run (after its load) to its last",
        "n_times_checkpoint_ram": n * entry.checkpoint_ram
        if entry and n and entry.checkpoint_ram
        else None,
        "part0": T06A_PART0_GROWTH.get(model or ""),
        "prompt_tokens": [t.get("prompt_tokens") for t in timings],
    }


def trial_margin(host, runner, model: str | None, sampler: _Sampler) -> dict[str, Any]:
    """R31: the host's lowest MemAvailable and SwapFree beside the sum's margin for the entry."""
    named = _phase05_final()
    row = (named.get("slots") or {}).get(model or "") or {}
    room = (named.get("sum") or {}).get("room")
    margin = None
    if room is not None and row.get("n") and row.get("C") is not None:
        margin = room - (row["B"] + row["n"] * (row["R"] + row["C"]))
    return {
        "margin": margin,
        "host_lowest": sampler.host_low,
        "file_part": T06A_FILE_PART.get(model or ""),
        # A19 point 3 b: beside the margin, MemAvailable less the file part less the swap in use
        "lowest_beyond_file_part_and_swap": sampler.lowest_beyond,
        "instance_swap_most": sampler.instance_swap_most,
    }


def trial_stops(latest: dict[str, Any] | None) -> list[str]:
    """R31 as A19 point 2 has it and R12 b, read at every poll of a trial run: the host's
    MemAvailable under the entry's file part plus the box's swap in use (the sum has no term for
    swap: it holds while everything in swap could come back beside the file part), or a VM above
    the need that set VM_RAM_GB. Swap of an engine process alone stops nothing."""
    if not latest:
        return []
    out = []
    h = latest.get("host") or {}
    model = latest.get("model")
    beyond = beyond_file_and_swap(h, model)
    if beyond is not None and beyond < 0:
        out.append(
            f"MemAvailable {h['MemAvailable']} is under {model}'s file part "
            f"{T06A_FILE_PART.get(model or '', 0)} plus the swap in use {h['swap_in_use']} (R31, A19)"
        )
    for key, vm in (latest.get("vm") or {}).items():
        if vm.get("need") is not None and vm["need"] > T06A_VM_NEED:
            out.append(
                f"the {key} VM uses {vm['need']}, above the need {T06A_VM_NEED} that set VM_RAM_GB (R12 b)"
            )
    return out


def measure_known_answers_s2(host, runner, name: str) -> tuple[dict[str, Any], int]:
    """measure/known-answers-s2 (A18 point 4 d, C10's check on the running kernel): each chat
    entry's known answer through the product's router with the key, ending with fast, its load
    line and its instance's own reading beside what phase 05 named, its cache type from its
    command line, and the kernel's fence lines of the engine; the first failure stops."""
    from symbiont_install import manifest
    from symbiont_install.phases.p05_models import chat_order

    key = _engine_key()
    cfg = _config()
    named = _phase05_final()
    slots = {k: v.get("n") for k, v in (named.get("slots") or {}).items()}
    windows = named.get("windows") or {}
    since = _stamp(None)
    unit = defaults.ENGINE_UNIT
    out: dict[str, Any] = {"kernel": platform.release(), "since": since, "answers": []}
    _write_latest(name, {"since": since})
    ok = bool(key) and bool(slots)
    for entry in chat_order(manifest.select(manifest.load(), cfg.models)):
        if not ok:
            break
        start = time.monotonic()
        status, body = engine.request(host.urlopen, "POST", engine.url("chat", "/v1/chat/completions"),
                                      engine.chat_body(entry.name), key=key, timeout=None)  # fmt: skip
        elapsed = round(time.monotonic() - start, 3)
        content = engine.chat_content(body) if status == 200 else None
        passed, why = engine.judge(content) if status == 200 else (False, f"status {status}")
        router = engine.start_epoch(runner, unit) or "@0"
        line = engine.router_load_line(
            engine.journal_since(runner, unit, router), engine.model_path(entry)
        )
        _s, props = engine.request(
            host.urlopen, "GET", engine.url("chat", f"/props?model={entry.name}"), key=key
        )
        _s, listed = engine.request(
            host.urlopen, "GET", engine.url("chat", f"/slots?model={entry.name}"), key=key
        )
        reading = engine.props_reading(props, listed)
        mismatch = engine.load_mismatch(
            entry.name, slots.get(entry.name), windows.get(entry.name), line, reading
        )
        pid = engine.instance_pid(host, runner, entry.name)
        args = engine.cmdline(host, pid) if pid else []

        def value(opt: str, a=args) -> str | None:
            return a[a.index(opt) + 1] if opt in a and a.index(opt) + 1 < len(a) else None

        cache = value("--cache-type-k") == engine.CACHE_TYPE == value("--cache-type-v")
        out["answers"].append({
            "entry": entry.name, "status": status, "pass": passed, "why": why, "elapsed_s": elapsed,
            "measured_s": defaults.KNOWN_ANSWER_MEASURED_S,
            "content": (content or "")[: engine.ANSWER_MAX_CHARS],
            "load_line": None if line is None else {"slots": line.slots, "window": line.window, "unified": line.unified},
            "instance": {"slots": reading[0], "windows": reading[1]}, "load_mismatch": mismatch,
            "cache_q8_0": cache,
        })  # fmt: skip
        _write_latest(name, {"since": since, "answered": entry.name})
        ok = ok and passed and mismatch is None and cache
    out["fence"] = fence_lines(runner, since, _stamp(None), ENGINE_COMM)
    ok = ok and not out["fence"]["own"]
    out["ok"] = ok
    return out, 0 if ok else 3


def measure_swap(runner) -> tuple[dict[str, Any], int]:
    """probe/swap-s2 (A19 point 7, D73): /proc/swaps, and for each swap what it lies on down to
    the disk (lsblk's inverse chain of types), and whether an encrypted volume is in that chain.
    The engine's memory holds the Vault's text, and swap can hold it now."""
    rows = []
    for line in (Path("/proc/swaps").read_text().splitlines() or [""])[1:]:
        fields = line.split()
        if len(fields) < 5:
            continue
        name, kind = fields[0], fields[1]
        source = name
        if kind == "file":
            source = runner.run(
                ["findmnt", "-n", "-o", "SOURCE", "-T", name], timeout=30
            ).stdout.strip()
        chain = runner.run(
            ["lsblk", "-s", "-n", "-o", "TYPE", source], timeout=30, ok_codes=(0, 1, 32)
        ).stdout.split()
        rows.append({
            "type": kind, "size_bytes": int(fields[2]) * 1024, "used_bytes": int(fields[3]) * 1024,
            "lies_on": (["file"] if kind == "file" else []) + chain,
            "inside_the_encrypted_volume": "crypt" in chain,
        })  # fmt: skip
    ok = all(r["inside_the_encrypted_volume"] for r in rows)
    return {"kernel": platform.release(), "swaps": rows, "ok": ok}, 0 if ok else 3


def measure_vm_trial() -> tuple[dict[str, Any], int]:
    """measure/vm-trial (R12 b): every trial run's VM samples, the highest need of each VM over
    the trial against the need that set VM_RAM_GB."""
    out: dict[str, Any] = {"runs": {}, "vm_need_that_set_vm_ram_gb": T06A_VM_NEED}
    highest: dict[str, int] = {}
    for path in sorted(Path(T06A_DIR).glob("trial-*.json")):
        if path.stem.endswith(".latest"):
            continue
        data = _json_or_none(path.read_text()) or {}
        vm = (data.get("samples") or {}).get("vm") or {}
        out["runs"][path.stem] = {k: {"samples": v.get("samples"), "highest_need": v.get("highest_need"),
                                      "lowest_SwapFree": v.get("lowest_SwapFree")} for k, v in vm.items()}  # fmt: skip
        for k, v in vm.items():
            if v.get("highest_need") is not None:
                highest[k] = max(highest.get(k, 0), v["highest_need"])
    out["highest_need"] = highest
    above = {k: v for k, v in highest.items() if v > T06A_VM_NEED}
    out["above"] = above
    return out, 3 if above else 0


# --- A20 (the thread's, D73): the readings after trial/silence-vault and the rate of fast --------

# The pinned server prints, at verbosity 4, a line that holds the key's last characters after four
# stars (part 0's serve logs show it): no such line, and nothing of that shape, enters a record.
KEY_LINE_RE = re.compile(r"api_key", re.IGNORECASE)
STARRED_RE = re.compile(r"\*{4}\S+")


def keyless(lines: list[str]) -> list[str]:
    return [STARRED_RE.sub("****<masked>", ln) for ln in lines if not KEY_LINE_RE.search(ln)]


def _utc_of_usec(usec: Any) -> str | None:
    try:
        return dt.datetime.fromtimestamp(int(usec) / 1e6, dt.UTC).isoformat(timespec="milliseconds")
    except (TypeError, ValueError):
        return None


def journal_json(
    runner,
    unit: str | None,
    since: str | None = None,
    until: str | None = None,
    *,
    kernel: bool = False,
    boot: int | None = None,
    grep: str | None = None,
) -> list[tuple[str | None, str]]:
    """(UTC time, message) of each journal entry, from ``-o json``: the message and its time
    only, so that no field of the entry (the host's name among them) is read."""
    argv = ["journalctl", "-o", "json", "--no-pager"]
    if kernel:
        argv.append("-k")
    if unit:
        argv += ["-u", unit]
    if boot is not None:
        argv += ["-b", str(boot)]
    if since:
        argv += ["--since", since]
    if until:
        argv += ["--until", until]
    if grep:
        argv += ["--grep", grep, "--case-sensitive=false"]
    text = runner.run(argv, timeout=120, ok_codes=(0, 1)).stdout  # engine.journal_since's
    out: list[tuple[str | None, str]] = []
    for raw in text.splitlines():
        entry = _json_or_none(raw)
        if not isinstance(entry, dict):
            continue
        msg = entry.get("MESSAGE")
        if isinstance(msg, list):  # journald gives a message that is not UTF-8 as its bytes
            msg = bytes(msg).decode("utf-8", "replace")
        if isinstance(msg, str):
            out.append((_utc_of_usec(entry.get("__REALTIME_TIMESTAMP")), msg))
    return out


TASK_LINE_RE = re.compile(r"\bid +(\d+) \| task (\d+) \| (.*)$")
CLIENT_ERROR_RE = re.compile(r"http client error|proxy error|failed to read", re.IGNORECASE)
CANCEL_RE = re.compile(r"cancel", re.IGNORECASE)


def _port_of(message: str) -> str | None:
    m = engine.PORT_PREFIX_RE.match(message)
    return m.group(1) if m else None


def _form(message: str) -> str:
    return re.sub(r"\d+", "N", message.split("] ", 1)[-1])[:120]


def router_window(entries: list[tuple[str | None, str]]) -> dict[str, Any]:
    """A20 II.2: the batch lines with their times, the client error lines, the cancel lines,
    every task of an instance with its slot and its first and last line, whether two tasks were
    in flight at once; every other line counted by its form (its digits as N)."""
    batches, errors, cancels = [], [], []
    tasks: dict[tuple[str | None, int], dict[str, Any]] = {}
    forms: dict[str, int] = {}
    for stamp, msg in entries:
        if KEY_LINE_RE.search(msg):
            continue
        msg = STARRED_RE.sub("****<masked>", msg)
        port = _port_of(msg)
        p = PROGRESS_T_RE.search(msg)
        if p:
            batches.append({"time": stamp, "port": port, "n_tokens": int(p.group(1)),
                            "progress": float(p.group(2)), "t_s": float(p.group(3))})  # fmt: skip
        if CLIENT_ERROR_RE.search(msg):
            errors.append({"time": stamp, "line": msg})
        if CANCEL_RE.search(msg):
            cancels.append({"time": stamp, "line": msg})
        t = TASK_LINE_RE.search(msg)
        if t:
            row = tasks.setdefault(
                (port, int(t.group(2))),
                {"port": port, "task": int(t.group(2)), "slot": int(t.group(1)), "first": stamp,
                 "first_line": msg, "lines": 0},
            )  # fmt: skip
            row["lines"] += 1
            row["last"], row["last_line"] = stamp, msg
        elif not (p or CLIENT_ERROR_RE.search(msg) or CANCEL_RE.search(msg)):
            forms[_form(msg)] = forms.get(_form(msg), 0) + 1
    rows = sorted(tasks.values(), key=lambda r: (r["first"] or "", r["task"]))
    overlaps = [
        (a["task"], b["task"])
        for i, a in enumerate(rows)
        for b in rows[i + 1 :]
        if (b["first"] or "") <= (a.get("last") or "")
    ]
    return {
        "batches": batches,
        "client_errors": errors,
        "cancels": cancels,
        "tasks": rows,
        "in_flight_at_once": overlaps,
        "other_lines_by_form": dict(sorted(forms.items(), key=lambda kv: -kv[1])),
    }


def measure_router_journal(runner, since: str, until: str) -> tuple[dict[str, Any], int]:
    entries = journal_json(runner, defaults.ENGINE_UNIT, since, until)
    return {"kernel": platform.release(), "since": since, "until": until,
            "entries": len(entries), **router_window(entries)}, 0  # fmt: skip


# A20 II.3: what the pinned engine prints as it settles a load: the device, the offloaded layers,
# the window, the slots, kv_unified, the cache types, flash attention, and the attention path's
# lines (src/llama-context.cpp lines 659 to 716 at b12359: "... enabled", "... not supported, set
# to disabled", "... is assigned to device ...").
LOAD_WANTED_RE = re.compile(
    r"device|offload|n_ctx|n_seq|kv_unified|type_k|type_v|flash|enabled|not supported|"
    r"is assigned to device|n_slots|n_threads|n_batch|n_ubatch|KV buffer|verbosity",
    re.IGNORECASE,
)
MODEL_READY_RE = re.compile(r"model loaded|listening on")


def load_block(entries: list[tuple[str | None, str]], model_file: str) -> dict[str, Any] | None:
    """The lines of an instance's last load of ``model_file``: from its line "loading model
    '<file>'" to its line "model loaded" (or "listening on"), the same bracketed port, or the
    server's own log where no port stands; the wanted lines with their times, no key line."""
    last = None
    for i, (_stamp, msg) in enumerate(entries):
        m = engine.LOADING_RE.search(msg)
        if m and m.group(1) == model_file:
            last = i
    if last is None:
        return None
    port = _port_of(entries[last][1])
    block: list[tuple[str | None, str]] = []
    for stamp, msg in entries[last:]:
        if _port_of(msg) != port:
            continue
        if block and engine.LOADING_RE.search(msg):
            break
        block.append((stamp, msg))
        if MODEL_READY_RE.search(msg) and len(block) > 1:
            break
    wanted = [(s, m) for s, m in block if LOAD_WANTED_RE.search(m) and not KEY_LINE_RE.search(m)]
    load = next((engine._load_line(m) for _s, m in block if engine._load_line(m)), None)
    return {
        "start": block[0][0],
        "end": block[-1][0],
        "lines": len(block),
        "wanted": [{"time": s, "line": STARRED_RE.sub("****<masked>", m)} for s, m in wanted],
        "load_line": None
        if load is None
        else {"slots": load.slots, "window": load.window, "unified": load.unified},
    }


def measure_fast_loads(runner, model: str, since: str, until: str) -> tuple[dict[str, Any], int]:
    """A20 II.3: fast's instance at its load inside the window (run/all-s2's, the boot before)
    and at its last load of this boot, from the router's journal."""
    path = engine.model_path(_entry(model))
    earlier = load_block(journal_json(runner, defaults.ENGINE_UNIT, since, until), path)
    now = load_block(journal_json(runner, defaults.ENGINE_UNIT, boot=0), path)
    return {
        "kernel": platform.release(),
        "window": {"since": since, "until": until, "load": earlier},
        "this_boot_last_load": now,
    }, 0


def slots_reading(models_body: bytes, slots_body: bytes | None, model: str) -> dict[str, Any]:
    listed = _json_or_none(models_body.decode("utf-8", "replace")) or {}
    status = next(
        (m.get("status") for m in (listed.get("data") or []) if m.get("id") == model), None
    )
    value = status.get("value") if isinstance(status, dict) else status
    out: dict[str, Any] = {"model": model, "status": value}
    if slots_body is None:
        return out
    slots = _json_or_none(slots_body.decode("utf-8", "replace"))
    rows = [
        {"id": s.get("id"), "is_processing": s.get("is_processing"), "n_ctx": s.get("n_ctx")}
        for s in (slots if isinstance(slots, list) else [])
    ]
    out["slots"] = rows
    out["busy"] = sum(1 for r in rows if r["is_processing"])
    return out


def measure_slots(host, model: str) -> tuple[dict[str, Any], int]:
    """A20 II.1: the router's status of ``model`` and, where it is loaded, its slots through
    ``/slots?model=<m>&autoload=false``, so that nothing loads; a busy slot stops, nothing is
    ended."""
    key = _engine_key()
    s1, models = engine.request(host.urlopen, "GET", engine.url("chat", "/models"), key=key)
    out = slots_reading(models, None, model)
    out["models_status"] = s1
    if out["status"] != "loaded":
        out["why"] = f"{model} is {out['status']}: its slots not asked, nothing loads"
        return {"kernel": platform.release(), **out}, 0
    s2, slots = engine.request(
        host.urlopen, "GET", engine.url("chat", f"/slots?model={model}&autoload=false"), key=key
    )
    out = {**slots_reading(models, slots, model), "models_status": s1, "slots_status": s2}
    return {"kernel": platform.release(), **out}, 3 if out.get("busy") or s2 != 200 else 0


def _cpu_ranges(cpus: list[int]) -> str:
    parts, start, prev = [], None, None
    for c in sorted(cpus):
        if start is None:
            start = prev = c
        elif c == prev + 1:
            prev = c
        else:
            parts.append(f"{start}-{prev}" if prev != start else str(start))
            start = prev = c
    if start is not None:
        parts.append(f"{start}-{prev}" if prev != start else str(start))
    return ",".join(parts)


def _read_named(paths: list[Path], base: Path) -> dict[str, str]:
    out = {}
    for p in paths:
        name = str(p.relative_to(base))
        try:
            out[name] = p.read_text(encoding="utf-8", errors="replace").strip()
        except OSError as exc:
            out[name] = f"not read: {exc.strerror or exc}"
    return out


def i915_cards(sys_root: str = "/sys") -> list[Path]:
    """The cards the i915 driver serves (``/sys/class/drm/card<N>``, its device's driver link)."""
    found = []
    with contextlib.suppress(OSError):
        for d in sorted(Path(sys_root, "class", "drm").glob("card[0-9]*")):
            if "-" in d.name:
                continue
            with contextlib.suppress(OSError):
                if Path(os.readlink(d / "device" / "driver")).name == "i915":
                    found.append(d)
    return found


GPU_FREQ_GLOBS = ("gt_*freq_mhz", "gt/gt*/rps_*freq_mhz", "gt/gt*/punit_req_freq_mhz",
                  "gt/gt*/throttle_reason_*")  # fmt: skip
CPUFREQ_FILES = ("scaling_driver", "scaling_governor", "energy_performance_preference",
                 "scaling_cur_freq", "scaling_min_freq", "scaling_max_freq", "cpuinfo_min_freq",
                 "cpuinfo_max_freq", "base_frequency")  # fmt: skip


def measure_box_state(runner, sys_root: str = "/sys") -> tuple[dict[str, Any], int]:
    """A20 II.5: the box as it stands, each file named as the kernel has it under /sys."""
    root = Path(sys_root)
    gpu = {}
    for card in i915_cards(sys_root):
        files = sorted({p for g in GPU_FREQ_GLOBS for p in card.glob(g)})
        gpu[card.name] = _read_named(files, root)
    cpu_dirs = sorted(
        (d for d in Path(root, "devices", "system", "cpu").glob("cpu[0-9]*") if d.name[3:].isdigit()),
        key=lambda d: int(d.name[3:]),
    )  # fmt: skip
    cpufreq: dict[str, dict[str, list[int]]] = {}
    throttle: dict[str, dict[str, list[int]]] = {}
    for d in cpu_dirs:
        n = int(d.name[3:])
        for f in CPUFREQ_FILES:
            p = d / "cpufreq" / f
            if p.exists():
                v = _read_named([p], root)[str(p.relative_to(root))]
                cpufreq.setdefault(f, {}).setdefault(v, []).append(n)
        for p in sorted((d / "thermal_throttle").glob("*")):
            v = _read_named([p], root)[str(p.relative_to(root))]
            throttle.setdefault(p.name, {}).setdefault(v, []).append(n)

    def grouped(table: dict[str, dict[str, list[int]]]) -> dict[str, dict[str, str]]:
        return {f: {v: _cpu_ranges(c) for v, c in vals.items()} for f, vals in table.items()}

    pstate = _read_named(sorted(Path(root, "devices", "system", "cpu", "intel_pstate").glob("*")),
                         root)  # fmt: skip
    thermal = {}
    for z in sorted(Path(root, "class", "thermal").glob("thermal_zone*")):
        thermal[z.name] = _read_named([z / f for f in ("type", "temp", "mode", "policy")
                                       if (z / f).exists()], root)  # fmt: skip
    cooling = {}
    for c in sorted(Path(root, "class", "thermal").glob("cooling_device*")):
        cooling[c.name] = _read_named([c / f for f in ("type", "cur_state", "max_state")
                                       if (c / f).exists()], root)  # fmt: skip
    kernel_lines = journal_json(runner, None, kernel=True, boot=0, grep="i915|drm|thermal|throttl")
    return {
        "kernel": platform.release(),
        "gpu_files": gpu,
        "cpufreq_by_value": grouped(cpufreq),
        "cpufreq_files": "devices/system/cpu/cpu<N>/cpufreq/<file>",
        "intel_pstate": pstate,
        "thermal_zones": thermal,
        "cooling_devices": cooling,
        "throttle_by_value": grouped(throttle),
        "throttle_files": "devices/system/cpu/cpu<N>/thermal_throttle/<file>",
        "kernel_lines_since_boot": [{"time": s, "line": m} for s, m in kernel_lines],
    }, 0


# A20 III: ckpt/fast's line (part 0, ckpt-fast.json depth.fit: the seconds of a batch of 2048
# against its middle depth D, 7 batches), and the two durations A20 names, printed as reports.
RATE_LINE = (7.2311, 0.001832799)
T06A_RATE_REPORTS = {
    "probe/rate-product": "by ckpt/fast's line 193 s (part 0 measured 189.2 s); by the line through the trial's two readings 817 s",
    "probe/rate-serve-1": "by ckpt/fast's line 193 s (part 0 measured 189.2 s); by the line through the trial's two readings 817 s",
    "probe/rate-serve-2": "by ckpt/fast's line 193 s (part 0 measured 189.2 s); by the line through the trial's two readings 817 s",
}  # fmt: skip
RATE_FIRST_TOKENS = 16384  # depth-probe/<m>'s request (A12 part II, point 2)
RATE_BATCH = 2048  # the batch of ckpt/fast's line (its fit's size, the server's n_batch)


def batch_table(points: list[tuple[str | None, int, float]]) -> list[dict[str, Any]]:
    """Each batch's seconds (the engine's own t, from the prompt's start) beside the line's value
    at its middle depth, as stretch_fit computed the line over batches of 2048 tokens; a batch of
    another size gets the line's value scaled by its size over 2048, and says so."""
    rows, prev_n, prev_t = [], 0, 0.0
    for stamp, n, t in points:
        if n <= prev_n:
            continue
        size, seconds, middle = n - prev_n, t - prev_t, (prev_n + n) / 2
        line = (RATE_LINE[0] + RATE_LINE[1] * middle) * size / RATE_BATCH
        rows.append({"time": stamp, "n_tokens": n, "size": size, "seconds": round(seconds, 3),
                     "middle_depth": middle, "line_s": round(line, 3),
                     "ratio": round(seconds / line, 3), "scaled": size != RATE_BATCH})  # fmt: skip
        prev_n, prev_t = n, t
    return rows


def a20_summary(label: str, data: dict[str, Any]) -> list[str]:
    """The lines the driver prints after an A20 step (the record holds the whole output)."""
    if label == "probe/slots-fast":
        return [
            f"{label}: fast {data.get('status')}; slots {len(data.get('slots') or [])}, busy {data.get('busy')}"
        ]
    if label == "probe/silence-journal":
        return [f"{label}: {len(data.get('batches') or [])} batch line(s), {len(data.get('client_errors') or [])} client error line(s), "
                f"{len(data.get('cancels') or [])} cancel line(s), {len(data.get('tasks') or [])} task(s), "
                f"in flight at once {data.get('in_flight_at_once')}"]  # fmt: skip
    if label.startswith("probe/rate-") and label != "probe/rate-load-line":
        rows = data.get("batches") or []
        ratios = [r["ratio"] for r in rows if not r["scaled"]]
        samples = data.get("samples") or {}
        return [
            f"{label}: status {data.get('status')} after {data.get('seconds')} s, {data.get('why')}; "
            f"{len(rows)} batch(es), seconds over the line {min(ratios) if ratios else None} to {max(ratios) if ratios else None}",
            f"  fit {data.get('fit')}",
            f"  GPU {samples.get('gpu_range')}; threads that worked {samples.get('threads_that_worked')} of {samples.get('threads')}; "
            f"fence own {(data.get('fence') or {}).get('own')}",
        ]  # fmt: skip
    if label == "probe/rate-load-line":
        return [f"{label}: {data.get('load_line')} beside {data.get('named')}; ok {data.get('ok')}"]
    return []


# R42 f 6: the product's instance on the CPU worked with four threads (probe-rate-product.json,
# A21: four threads near 720 s each); on the GPU it works with one (probe-rate-product.a2.json).
RATE_CPU_THREADS = 4


def rate_stop(data: dict[str, Any]) -> str | None:
    """R42 f 6: a stop where the instance works with four threads, or where gt0 is not asked
    above its minimum (its rps_cur never above its rps_min)."""
    samples = data.get("samples") or {}
    if (samples.get("threads_that_worked") or 0) >= RATE_CPU_THREADS:
        return (f"the instance worked with {samples['threads_that_worked']} threads, "
                f"{samples.get('per_thread_cpu_s')}")  # fmt: skip
    ranges = samples.get("gpu_range") or {}
    cur = next((v for k, v in ranges.items() if k.endswith("/gt/gt0/rps_cur_freq_mhz")), None)
    low = next((v for k, v in ranges.items() if k.endswith("/gt/gt0/rps_min_freq_mhz")), None)
    if cur is None or low is None:
        return f"gt0's requested or minimum frequency was not read: {ranges}"
    if cur[1] <= low[0]:
        return f"gt0 was not asked above its minimum: rps_cur {cur}, rps_min {low}"
    return None


A22_READINGS = ("probe/router-unit-a22", "probe/node-order", "probe/device-timeout")


def _show_blocks(text: str) -> list[dict[str, str]]:
    """systemctl show's output of several units: one dict per unit (Id= or the first block)."""
    blocks: list[dict[str, str]] = [{}]
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if not sep or not key or " " in key:
            continue
        if key == "Id" and blocks[-1]:
            blocks.append({})
        blocks[-1][key] = value
    return [b for b in blocks if b]


def a22_reading(label: str, text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if label == "probe/node-order":
        return [f"{label}: {ln}" for ln in lines if ln.startswith(("running", "newest", "--"))]
    return [f"{label}: {ln}" for ln in lines if "=" in ln and not ln.startswith("ExecStart")]


def a22_stop(label: str, text: str) -> str | None:
    """R42 c and f: the router's unit and its device units read back, the boot's lines."""
    if label == "probe/node-order":
        running = re.search(r"^running (\S+)", text, re.M)
        newest = re.search(r"^newest (\S+)", text, re.M)
        if not running or not newest or running.group(1) != newest.group(1):
            return (f"the running kernel {running and running.group(1)} is not the newest installed "
                    f"{newest and newest.group(1)} (R42)")  # fmt: skip
        part = text.split("-- couldnt-stat", 1)[-1].split("\n-- ", 1)[0]
        found = [ln for ln in part.splitlines() if "Couldn't stat device" in ln]
        if found:
            return f'a line "Couldn\'t stat device" at this boot (R42): {found}'
        return None
    blocks = _show_blocks(text)
    devices = [b for b in blocks if b.get("Id", "").endswith(".device")]
    if not devices:
        return "no device unit of a render node is read (R37)"
    for d in devices:
        if d.get("JobRunningTimeoutUSec") != "infinity":
            return (
                f"{d.get('Id')}: JobRunningTimeoutUSec={d.get('JobRunningTimeoutUSec')} (R38, D117)"
            )
        if d.get("ActiveState") not in (None, "active"):
            return f"{d.get('Id')}: {d.get('ActiveState')}"
    if label == "probe/router-unit-a22":
        router = blocks[0]
        for prop in ("Requires", "After"):
            names = router.get(prop, "").split()
            missing = [d["Id"] for d in devices if d["Id"] not in names]
            if missing:
                return f"the router's {prop}= does not name {missing} (R37)"
        exec_line = next((ln for ln in text.splitlines() if ln.startswith("ExecStart=")), "")
        if f"--timeout {defaults.ENGINE_ROUTER_TIMEOUT_S}" not in exec_line.replace(" ; ", " "):
            return "the router's command line holds no --timeout 2147483 (R35, D114)"
    return None


def _thread_ticks(proc_root: Path, pid: int) -> dict[int, tuple[str, int]]:
    """Each thread of ``pid``: its name and utime + stime (clock ticks)."""
    out: dict[int, tuple[str, int]] = {}
    with contextlib.suppress(OSError):
        for t in (proc_root / str(pid) / "task").iterdir():
            with contextlib.suppress(OSError, IndexError, ValueError):
                text = (t / "stat").read_text()
                comm = text[text.index("(") + 1 : text.rindex(")")]
                rest = text.rsplit(")", 1)[-1].split()
                out[int(t.name)] = (comm, int(rest[11]) + int(rest[12]))
    return out


class RateSampler:
    """A20 III: while the prompt is read, every POLL_S (the driver's poll interval, T03's), the
    i915 card's frequency files and the CPU time of each thread of the serving process. The
    card's own gt_cur and gt_act files are not one GT's (probe/box-state: gt_act_freq_mhz 1300
    beside gt0's rps_act_freq_mhz 350 and gt1's 1300), so each GT's rps_cur and rps_act are read
    beside them, and each GT's throttle_reason_status."""

    FILES = ("gt_cur_freq_mhz", "gt_act_freq_mhz", "gt/gt*/rps_cur_freq_mhz",
             "gt/gt*/rps_act_freq_mhz", "gt/gt*/rps_min_freq_mhz",
             "gt/gt*/throttle_reason_status")  # fmt: skip

    def __init__(self, proc_root: Path, pid: int, sys_root: str = "/sys", *,
                 interval: float = POLL_S, clock: Callable[[], float] = time.monotonic) -> None:  # fmt: skip
        self.proc_root, self.pid, self.interval, self.clock = proc_root, pid, interval, clock
        self.cards = i915_cards(sys_root)
        self.samples: list[dict[str, Any]] = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def once(self) -> None:
        gpu = {}
        for card in self.cards:
            for pattern in self.FILES:
                for f in sorted(card.glob(pattern)):
                    with contextlib.suppress(OSError, ValueError):
                        gpu[str(f.relative_to(card.parent))] = int(f.read_text().strip())
        self.samples.append(
            {"t": self.clock(), "gpu": gpu, "threads": _thread_ticks(self.proc_root, self.pid)}
        )

    def _loop(self) -> None:
        while not self.done.wait(self.interval):
            self.once()

    def start(self) -> None:
        self.once()
        self.thread.start()

    def stop(self) -> None:
        self.done.set()
        if self.thread.is_alive():
            self.thread.join()
        self.once()

    def result(self, hz: int | None = None) -> dict[str, Any]:
        hz = hz or os.sysconf("SC_CLK_TCK")
        rows = []
        for a, b in zip(self.samples, self.samples[1:], strict=False):
            span = b["t"] - a["t"]
            grown = [
                b["threads"][k][1] - v[1] for k, v in a["threads"].items() if k in b["threads"]
            ]
            rows.append({"at_s": round(b["t"] - self.samples[0]["t"], 1), "gpu_mhz": b["gpu"],
                         "cpu_s_per_s": round(sum(grown) / hz / span, 2) if span > 0 else None,
                         "threads_working": sum(1 for g in grown if g > 0)})  # fmt: skip
        first, last = (self.samples[0], self.samples[-1]) if self.samples else ({}, {})
        per = sorted(
            ((v[0], (last.get("threads", {}).get(k, v)[1] - v[1]) / hz)
             for k, v in first.get("threads", {}).items()),
            key=lambda x: -x[1],
        )  # fmt: skip
        ranges: dict[str, list[int]] = {}
        for sample in self.samples:
            for k, v in sample["gpu"].items():
                r = ranges.setdefault(k, [v, v])
                r[0], r[1] = min(r[0], v), max(r[1], v)
        return {
            "interval_s": self.interval,
            "samples": len(self.samples),
            "per_interval": rows,
            "threads": len(per),
            "threads_that_worked": sum(1 for _n, s in per if s > 0),
            "per_thread_cpu_s": [{"thread": n, "cpu_s": round(s, 2)} for n, s in per if s > 0],
            "gpu_range": ranges,
        }


def _first_tokens_router(host, key, model: str, text: str, n: int) -> tuple[str | None, dict]:
    """The first ``n`` tokens of ``text`` by the instance's own tokenizer through the router."""
    s, body = engine.request(host.urlopen, "POST", engine.url("chat", "/tokenize"),
                             {"model": model, "content": text}, key=key, timeout=None)  # fmt: skip
    tokens = (
        (_json_or_none(body.decode("utf-8", "replace")) or {}).get("tokens") if s == 200 else None
    )
    if not tokens:
        return None, {"asked": n, "why": f"tokenize: status {s}"}
    s, body = engine.request(host.urlopen, "POST", engine.url("chat", "/detokenize"),
                             {"model": model, "tokens": tokens[:n]}, key=key, timeout=None)  # fmt: skip
    content = (
        (_json_or_none(body.decode("utf-8", "replace")) or {}).get("content") if s == 200 else None
    )
    if content is None:
        return None, {"asked": n, "of": len(tokens), "why": f"detokenize: status {s}"}
    return content, {"asked": n, "of": len(tokens), "characters": len(content)}


def measure_rate(
    host,
    runner,
    name: str,
    model: str,
    via: str,
    slots: int | None = None,
    *,
    now: Callable[[], dt.datetime] | None = None,
) -> tuple[dict, int]:
    """A20 III: depth-probe/<m>'s request on ``model`` to the product's instance through the router
    (``via`` product) or to a measuring serve at ``slots`` (``via`` serve, as ckpt/fast ran: q8_0,
    flash attention on, verbosity 4); every batch line with its time beside ckpt/fast's line, a
    line fitted to them, the GPU's frequency and each thread's CPU time sampled while it is read,
    and the kernel's fence lines of the serving process in its window."""
    since = _stamp(now)
    entry = _entry(model)
    key = _engine_key()
    text = _texts().get("docs__decision_log.md", "")
    out: dict[str, Any] = {"model": model, "via": via, "slots": slots,
                           "kernel": platform.release(), "since": since}  # fmt: skip
    unit = f"symbiont-t06a-serve-{name}"
    if via == "product":
        pid = engine.instance_pid(host, runner, model)
        if pid is None:
            out["why"] = f"{model}'s instance is not running: nothing sent"
            return out, 3
        prefix, cut = _first_tokens_router(host, key, model, text, RATE_FIRST_TOKENS)
        own = ENGINE_COMM
    else:
        served = _run_serve(host, runner, name, entry, slots=slots or 1, cache="q8_0",
                            known_answer=False, verbosity=CKPT_VERBOSITY)  # fmt: skip
        out["serve"] = {k: served.get(k) for k in ("started", "loaded", "load_line", "load_seconds",
                                                   "device_line", "window", "bound", "why")}  # fmt: skip
        if not served.get("loaded") or _key_failed(served):
            _stop_serve(runner, unit)
            return out, 3
        pid = served["unit_pid"]
        prefix, cut = _first_tokens(pid, text, RATE_FIRST_TOKENS, runner)
        own = f"[{pid}]"
    out["first_tokens"] = cut
    if prefix is None:
        if via == "serve":
            _stop_serve(runner, unit)
        return out, 3
    _write_latest(name, {"since": since, "via": via})
    body = trial_body(prefix, T06A_QUESTION_PROBE)
    body["model"] = model
    sampler = RateSampler(host.proc_root, pid)
    sampler.start()
    if via == "product":
        began = time.monotonic()
        status, raw = engine.request(host.urlopen, "POST", engine.url("chat", "/v1/chat/completions"),
                                     body, key=key, timeout=None)  # fmt: skip
        seconds, raw_text = round(time.monotonic() - began, 3), raw.decode("utf-8", "replace")
    else:
        answer = _requests(pid, key, [{"url": f"http://127.0.0.1:{T06A_PORT}/v1/chat/completions",
                                       "body": body}], runner)[0]  # fmt: skip
        status, seconds, raw_text = (
            answer.get("status"),
            answer.get("seconds"),
            answer.get("body", ""),
        )
    sampler.stop()
    parsed = _json_or_none(raw_text) or {}
    content = engine.chat_content(raw_text.encode()) if status == 200 else None
    ok, why = judge_trial(content, "date")
    if via == "product":
        entries = journal_json(runner, defaults.ENGINE_UNIT, since, None)
        points = [(s, int(m.group(1)), float(m.group(3)))
                  for s, msg in entries if (m := PROGRESS_T_RE.search(msg))]  # fmt: skip
        out["window"] = router_window(entries)
        out["load"] = None  # A20 II.3 reads the product's load lines
    else:
        log = _serve_log(name)
        stamped = [((ln.split(" ", 1)[0]), ln) for ln in log.splitlines()]
        points = [(s, int(m.group(1)), float(m.group(3)))
                  for s, ln in stamped if (m := PROGRESS_T_RE.search(ln))]  # fmt: skip
        out["load"] = load_block([(None, ln) for ln in log.splitlines()], engine.model_path(entry))
        _stop_serve(runner, unit)
    out.update({
        "status": status, "seconds": seconds, "pass": ok, "why": why,
        "answer": (content or "")[:600], "timings": parsed.get("timings"),
        "usage": parsed.get("usage"),
        "batches": batch_table(points), "fit": stretch_fit([(n, t) for _s, n, t in points]),
        "line": {"seconds_at_0": RATE_LINE[0], "seconds_per_token_of_depth": RATE_LINE[1],
                 "of": "ckpt/fast (part 0)"},
        "samples": sampler.result(),
    })  # fmt: skip
    out["fence"] = fence_lines(runner, since, _stamp(now), own)
    if out["fence"]["own"]:
        out["cut"] = CUT
        return out, 3
    return out, 0 if status == 200 else 3


def measure_load_line(host, runner, name: str, model: str) -> tuple[dict, int]:
    """A20 III, after c: the router started again loads ``model`` (load-on-startup); its load line
    and its load block since the router's main process started, read every 0.5 s (the start
    helper's reading interval, T04) until it stands or the router's unit is no longer active;
    the window and slots beside what phase 05 named."""
    unit = defaults.ENGINE_UNIT
    path = engine.model_path(_entry(model))
    named = _phase05_final()
    want = (
        (named.get("slots") or {}).get(model, {}).get("n"),
        (named.get("windows") or {}).get(model),
    )
    since = engine.start_epoch(runner, unit) or "@0"
    _write_latest(name, {"since": since})
    while True:
        line = engine.router_load_line(engine.journal_since(runner, unit, since), path)
        if line is not None:
            break
        state = _unit_show(runner, unit, "ActiveState").get("ActiveState")
        if state != "active":
            return {
                "kernel": platform.release(),
                "router": state,
                "why": "the router is not active",
            }, 3
        time.sleep(0.5)
    block = load_block(journal_json(runner, unit, since), path)
    got = (line.slots, line.window, line.unified)
    ok = got == (*want, False)
    return {"kernel": platform.release(), "model": model,
            "load_line": {"slots": line.slots, "window": line.window, "unified": line.unified},
            "named": {"slots": want[0], "window": want[1]}, "load": block, "ok": ok}, 0 if ok else 3  # fmt: skip


T06A_LONG = {
    "counts", "small", "bound", "router", "serve", "depth", "ppl", "vm-convert", "vm-chat", "vm-attach",
    "trial", "known-answers", "rate", "load-line",
}  # fmt: skip


def box_measure(args, *, runner=None, out=None) -> int:
    """``box measure <what> ...`` (T06a stage 1): verdicts, counts and figures, masked."""
    out = out or sys.stdout
    redact = _box_redactor()
    host = _box_host(runner)
    runner = host.runner
    what = args.what
    code = 0
    if what == "terms" and args.against_set:
        data, code = terms_against_set(host, runner)
    elif what == "terms":
        data = measure_terms(host, runner)
    elif what == "i915-limit":
        data, code = measure_i915_limit(runner)
    elif what == "swap":
        data, code = measure_swap(runner)
    elif what == "slots":
        data, code = measure_slots(host, args.target)
    elif what == "engine-journal":
        data, code = measure_router_journal(runner, args.since, args.until)
    elif what == "fast-loads":
        data, code = measure_fast_loads(runner, args.target, args.since, args.until)
    elif what == "box-state":
        data, code = measure_box_state(runner)
    elif what == "upgrades":
        data, code = measure_upgrades(runner)
    elif what == "uu-dry-run":
        data, code = measure_uu_dry_run(runner)
    elif what == "upgrade-run":
        data, code = measure_upgrade_run(runner, args.since)
    elif what == "vm-trial":
        data, code = measure_vm_trial()
    elif what == "vm-shutdown":
        data = measure_vm_shutdown(runner)
    elif what == "help":
        data, code = measure_help(runner)
    elif what == "headers":
        data, code = measure_headers()
    elif what == "settings":
        data = measure_settings(runner, stacks.from_config(_config())[args.target or "vault"])
    elif what == "put-texts":
        data, code = measure_put_texts()
    elif what == "dirs":
        data, code = measure_dirs(runner)
    elif what == "clean":
        data, code = measure_clean(runner)
    elif what == "gpu-limit":
        data, code = measure_gpu_limit(args.set)
    elif what == "progress":
        data = measure_progress(host, runner, args.run, args.kind or "", args.target)
    elif what == "fetch":
        out.write(redact(measure_fetch(args.run)))
        return 0
    else:
        name = args.run
        if not name:
            raise ValueError(f"measure {what} runs as a long step with --run <name>")
        again = start_mark(name)  # R53: before anything is sent
        if again:
            data, code = {"why": again, "kind": what}, 3
        elif what == "counts":
            data, code = measure_counts(runner, name)
        elif what == "small":
            data, code = measure_small(host, runner, name, args.target)
        elif what == "bound":
            data, code = measure_bound(host, runner, name, args.target)
        elif what == "router":
            data, code = measure_router(host, runner, name, args.target)
        elif what == "serve":
            data, code = measure_serve(host, runner, name, args.target, args.slots, args.cache)
        elif what == "depth":
            data, code = measure_depth(
                host,
                runner,
                name,
                args.target,
                args.cache,
                gpu_limit_off=args.gpu_limit_off,
                ubatch=args.ubatch,
                first_tokens=args.first_tokens,
                checkpoints=args.checkpoints,
            )
        elif what == "trial":
            data, code = measure_trial(host, runner, name, args.trial, args.target, args.model)
        elif what == "known-answers":
            data, code = measure_known_answers_s2(host, runner, name)
        elif what == "rate":
            data, code = measure_rate(host, runner, name, args.target, args.via, args.slots)
        elif what == "load-line":
            data, code = measure_load_line(host, runner, name, args.target)
        elif what == "ppl":
            data, code = measure_ppl(
                host,
                runner,
                name,
                args.target,
                args.ctx,
                args.chunks,
                args.cache,
                args.fa,
                args.compare,
                gpu_limit_off=args.gpu_limit_off,
            )
        else:
            cfg = _config()
            inst = stacks.from_config(cfg)[args.target]
            if what == "vm-convert":
                data, code = measure_vm_convert(host, runner, inst, args.target, name)
            elif what == "vm-chat":
                data, code = measure_vm_chat(host, runner, inst, args.target, name, cfg)
            else:
                data, code = measure_vm_attach(host, runner, inst, args.target, name, cfg)
        data = {**data, "exit": code}
        from symbiont_install.state import atomic_write_text

        atomic_write_text(
            Path(_t06a_paths(name)["result"]),
            redact(json.dumps(data, indent=1, sort_keys=True, default=str)) + "\n",
            0o600,
        )
    out.write(redact(json.dumps(data, indent=1, sort_keys=True, default=str)) + "\n")
    return code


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
            "load-lines",
            "argv",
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
    st.add_argument("--measured", type=float)
    me = sub.add_parser("measure")
    me.add_argument(
        "what",
        choices=(
            "terms",
            "vm-shutdown",
            "help",
            "headers",
            "settings",
            "put-texts",
            "dirs",
            "clean",
            "gpu-limit",
            "progress",
            "fetch",
            "i915-limit",
            "vm-trial",
            "swap",
            "slots",
            "engine-journal",
            "fast-loads",
            "box-state",
            "upgrades",  # A26 R54 c
            "uu-dry-run",  # A26 R54 d
            "upgrade-run",  # A26 R55
            *sorted(T06A_LONG),
        ),
    )
    me.add_argument("target", nargs="?")
    me.add_argument("--run")
    me.add_argument("--kind")
    me.add_argument("--slots", type=int)
    me.add_argument("--cache", choices=("q8_0", "f16"))
    me.add_argument("--ctx")
    me.add_argument("--chunks", type=int)
    me.add_argument("--fa", default="on", choices=("on", "off"))
    me.add_argument("--compare", action="store_true")
    me.add_argument("--gpu-limit-off", action="store_true")
    me.add_argument("--ubatch", type=int)
    me.add_argument("--first-tokens", type=int)
    me.add_argument("--checkpoints", action="store_true")
    me.add_argument("--set", type=int, choices=(T06A_GPU_LIMIT_MS,))
    me.add_argument("--against-set", action="store_true")
    me.add_argument(
        "--trial",
        choices=(
            "body",
            "silence",
            "doc-under",
            "doc-above",
            "refuse-idle",
            "refuse-busy",
            "two",
            "log",
        ),
    )
    me.add_argument("--model")
    me.add_argument("--via", choices=("product", "serve"))
    me.add_argument("--since")
    me.add_argument("--until")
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
    if args.cmd == "measure":
        return box_measure(args)
    if args.cmd == "stack":
        if args.what in STACK_PER_VM and not args.name:
            print(f"stack {args.what} needs vault or studio", file=sys.stderr)
            return 2
        return box_stack(
            args.what, args.name, args.since, args.until, args.previous_boot, args.measured
        )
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
    parser.add_argument("--stage", type=int, choices=(1, 2), help="T06a: the stage whose part runs")
    parser.add_argument("--fetched", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--through")
    parser.add_argument("--only", help="run this one step of the list again")
    parser.add_argument("--note", help="with --only: why the step runs again (on its record line)")
    parser.add_argument(
        "--redact-again", metavar="LABEL", help="rewrite a step's outputs from the originals"
    )
    parser.add_argument(
        "--command-file",
        metavar="RUN_DIR",
        type=Path,
        help="write RUN_DIR/" + COMMAND_FILE + " and print the body's section (A28)",
    )
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(list_lines(args.task)))
        return 0
    if args.command_file:
        if not args.task:
            parser.error("--command-file needs --task")
        print(write_command_file(args.command_file, args.task))
        return 0
    if not args.task:
        parser.error("--task is required (no default)")
    if args.note and not args.only:
        parser.error("--note goes with --only")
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
        note=args.note,
        fetched=args.fetched,
        stage=args.stage,
    )
    if args.redact_again:
        print("rewritten: " + ", ".join(driver.redact_again(args.redact_again)))
        return 0
    return driver.run(resume=args.resume, through=args.through, only=args.only)


if __name__ == "__main__":
    sys.exit(main())
