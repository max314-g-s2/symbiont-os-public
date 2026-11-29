T05 of `docs/TASKS.md`, bound by `docs/handoffs/handoff_2026-11-20_T05.md`; the plan approved after round 1 of the T05 thread's review (R1 to R7, A1 to A3). Phase 06 of the installer (KVM): the host's packages, libvirt's default network removed, the Vault's isolated network without a forward element and the Studio's NAT network with one static reservation each, the bridges' part of the ruleset with the guard for the engine's ports, the base image from the pinned cloud image of D77, two hardened VMs with SSH by key and known host keys, the engine's three ports on each bridge's gateway address through sockets and proxies of their own (D68). Run on the K9 on 2026-11-21 with one reboot unlocked by Max; the record is `docs/runs/2026-11-21_T05/` and the session's section of `docs/decision_log.md`. The expectations file was not opened.

## Acceptance (the handoff's items; the row's are in 3 to 9)

| # | item | result |
|---|---|---|
| 1 | pytest green; `tests_at_main` plus the new tests; `test_literals` green | 714 passed (425 subtests) = 589 (364) plus 125 new tests (61 subtests); `test_literals` green; none skipped, deleted or marked as expected to fail |
| 2 | `ruff check .`, `ruff format --check .` | clean (shellcheck and the compose render check clean too) |
| 3 | every template of phase 06 rendered and checked; XML through `xmllint`; the Vault's network without a forward element | `test_t05_templates.py` (24 tests; `FamilyTest` names every template of the families `libvirt/`, `kvm/`, `vm/`); `NetworkXmlTest.test_xmllint_accepts_both_for_both_subnets` and `DomainXmlTest.test_xmllint_accepts_both`; `NetworkXmlTest.test_the_vaults_network_has_no_forward_element` |
| 4 | `virsh list` shows both VMs running; SSH by key to both | both running (`probe-virsh-list.txt`); SSH by key with the known host key and no other: true for both (`probe-vm-vault.txt`, `probe-vm-studio.txt`) |
| 5 | from inside each VM, the three ports at the gateway: `/health` 200, `/v1/models` 401 without the key | 200 and 401 on 8081, 8082, 8083 from both VMs (the same two files; again after the boot) |
| 6 | from the dev link no engine port answers on a gateway address | the thread's block, run by Max: RESULT: pass, 6 of 6 ports without an answer, both route controls answered (`qube-bridge-probe.txt`, below) |
| 7 | the Vault: no default route, no outside name, nothing beyond its bridge; the Studio reaches the internet | Vault: 0 IPv4 and 0 IPv6 default routes, 0 global IPv6 addresses, no resolution, the internet address, the LAN and WAN addresses, the other gateway and the other VM unreachable, plain and with a default route added for the probe and removed after it (`probe-vm-vault.txt`, `probe-vm-vault-routed.txt`); Studio: a resolved name and a connection to the internet address (`probe-vm-studio.txt`) |
| 8 | `--phase all` ends at 07 "not implemented yet" with 00 to 06 done or in place; a second invocation: 06 in place, no byte fetched, no VM restarted | run/all: 00 done, 01 in place, 02 done (`changed` = `/etc/nftables.conf`), 03 to 05 in place, 06 done in 167.1 s, 07 "not implemented yet"; run/all-again: 01 to 06 "already in place, nothing to do" in 16.1 s, domain ids equal, uptimes grown, image files and ruleset equal (`probe-marks-before.txt`, `probe-marks-after.txt`), the login key's stat line `5505061 1795232195 600 root:root` before and after. Two invocations of `--phase all`, the two the list names; none repeated |
| 9 | after a reboot and Max's unlock both VMs run and answer SSH by key with no step of the installer | both networks active with every verdict true, both domains running with every verdict true, both VMs SSH by key, 200 and 401 from inside, uptimes 29.48 s and 43.17 s (a boot) (`probe-after-boot-*.txt`; transcript below) |
| 10 | the body lists commands, packages, verdicts and codes, measurements, changed tests, touched and untouched files | the sections below |

## Every on-box command with its mark and exit code

From `docs/runs/2026-11-21_T05/commands.jsonl` (91 records, 02:51:53 to 04:06:20 UTC; 69 read-only, 22 writing). Per record: number, UTC time, label, attempt, mark, path, exit code, status, then the command as sent. For `run/all`, `run/all-again` and the cell, the first record starts the transient unit on the box and the second reads its end (exit 1 of `run/all` is the installer's exit at phase 07's placeholder). `diag/serial` and `diag/engine-journal` were skipped; their condition did not arise. Repeats: `upload/tree`, `probe/tree` and `probe/listeners` at attempt 2 after `8df6857`; `local/measurements` at attempts 2 and 3 after `d643aff`; `local/record` at attempt 2 after `d090989`.

```
 1 02:51:53 probe/connect a1 read-only lan exit=0 done
     $ true
 2 02:51:53 probe/id a1 read-only lan exit=0 done
     $ id
 3 02:51:53 probe/hostname a1 read-only lan exit=0 done
     $ hostname
 4 02:51:53 probe/router-side a1 read-only router exit=0 done
     $ true
 5 02:51:53 probe/stack a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "dpkg-query -W -f='\${Package} \${Version}\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1 nftables iptables; uname -r"
 6 02:51:54 probe/packages a1 read-only lan exit=1 done
     $ dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\n' qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients guestfs-tools libxml2-utils dnsmasq-base isc-dhcp-client iptables dhcpcd-base
 7 02:51:55 probe/sim-kvm a1 read-only lan exit=0 done
     $ apt-get -s install --no-install-recommends qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients guestfs-tools libxml2-utils dnsmasq-base isc-dhcp-client
 8 02:51:56 probe/sim-upgrade a1 read-only lan exit=0 done
     $ apt-get -s upgrade --with-new-pkgs
 9 02:51:56 probe/df a1 read-only lan exit=0 done
     $ df -B1 -T /
10 02:51:56 probe/meminfo a1 read-only lan exit=0 done
     $ grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
11 02:51:56 probe/links a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- ip -br link
12 02:51:56 probe/ruleset a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'nft list tables; nft list table inet symbiont'
13 02:51:57 probe/iptables a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'iptables --version; update-alternatives --query iptables'
14 02:51:57 probe/nftables-unit a1 read-only lan exit=0 done
     $ systemctl cat nftables.service
15 02:51:57 probe/nft-include a1 read-only lan exit=0 done
     $ printf 'include "%s/*.nft"\n' /etc/symbiont/nftables.d | sudo -n nft -c -f -
16 02:51:57 probe/units a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket; systemctl is-enabled symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket'
17 02:51:58 probe/status a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status
18 02:51:58 probe/listening a1 read-only lan exit=0 done
     $ sudo -n ss -tlnpH
19 02:51:58 probe/kvm-device a1 read-only lan exit=0 done
     $ sh -c 'ls -l /dev/kvm; grep -c -w vmx /proc/cpuinfo'
20 02:51:58 probe/dev-config a1 read-only lan exit=0 done
     $ sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json
21 02:51:59 probe/state a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box show state
22 03:34:16 upload/tree a1 writing:upload lan exit=0 done
     $ sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive 7f01b2605dc02d9e526bec688341592b13e0d117 bootstrap.sh installer scripts/dev_install.py)
23 03:34:16 probe/tree a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest
24 03:34:19 dry/preflight a1 read-only lan exit=0 done
     $ sudo -n /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase preflight --dry-run
25 03:34:19 run/all a1 writing:install lan exit=0 started
     $ sudo -n systemd-run --quiet --unit=symbiont-install-t05-all-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all
26 03:37:41 run/all a1 writing:install lan exit=1 done
     $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t05-all-1
27 03:38:05 probe/engine-through-upgrade a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "systemctl show -p Id -p ActiveEnterTimestamp -p MainPID symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service; grep -E '^(Start-Date|End-Date):' /var/log/apt/history.log | tail -4; systemctl --version | head -1"
28 03:38:05 probe/kvm-packages a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\n' qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients guestfs-tools libxml2-utils dnsmasq-base isc-dhcp-client iptables dhcpcd-base
29 03:38:05 probe/host-validate a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- virt-host-validate qemu
30 03:38:05 probe/virsh-list a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- virsh --connect qemu:///system list
31 03:38:06 probe/networks a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm networks
32 03:38:06 probe/domains a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm domains
33 03:38:06 probe/leases a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm leases
34 03:38:07 probe/images a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm images
35 03:38:07 probe/image-packages a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm image-packages
36 03:38:07 probe/ruleset-after a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm ruleset
37 03:38:07 probe/listeners a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm listeners
38 03:38:08 probe/bridge-sockets a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; systemctl is-enabled symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket'
39 03:38:08 probe/engine-ns a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine probe
40 03:38:11 probe/vm-vault a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe vault
41 03:38:29 probe/vm-vault-routed a1 writing:vm-route lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe vault --with-route
42 03:38:44 probe/vm-studio a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe studio
43 03:38:45 probe/vm-identity a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm identity
44 03:38:45 probe/libvirt-guests a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "systemctl is-enabled libvirt-guests.service libvirtd.service; grep -E '^[A-Z_]+=' /etc/default/libvirt-guests"
45 03:38:46 probe/libvirt-journal a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -u libvirtd.service --since '2026-11-21 03:34:19 UTC' -o short-iso-precise --no-pager
46 03:38:46 probe/oom a1 read-only lan exit=1 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -k --since '2026-11-21 03:34:19 UTC' --grep 'Out of memory|oom-kill|Killed process' --no-pager
47 03:38:46 probe/memory-vms a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm memory
48 03:38:46 diag/serial a0 read-only lan exit=- skipped: runs only with --only
     $ @B@ kvm serial-tail
49 03:40:16 upload/tree a2 writing:upload lan exit=0 done
     $ sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive 8df6857fee182d76164d8ef671ecff51c29fb78c bootstrap.sh installer scripts/dev_install.py)
50 03:40:17 probe/tree a2 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest
51 03:40:17 probe/listeners a2 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm listeners
52 03:41:05 probe/login-stat-before a1 read-only lan exit=0 done
     $ sudo -n stat -c '%i %Y %a %U:%G' /etc/symbiont/secrets/vm-login
53 03:41:06 probe/marks-before a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm marks
54 03:41:07 run/all-again a1 writing:install lan exit=0 started
     $ sudo -n systemd-run --quiet --unit=symbiont-install-t05-all-again-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all
55 03:41:39 run/all-again a1 writing:install lan exit=1 done
     $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t05-all-again-1
56 03:41:40 probe/login-stat-after a1 read-only lan exit=0 done
     $ sudo -n stat -c '%i %Y %a %U:%G' /etc/symbiont/secrets/vm-login
57 03:41:40 probe/marks-after a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm marks
58 03:43:24 measure/known-answers a1 writing:requests lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine known-answers
59 03:43:25 probe/oom-after-ka a1 read-only lan exit=1 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -k --since '2026-11-21 03:41:59 UTC' --grep 'Out of memory|oom-kill|Killed process' --no-pager
60 03:43:25 diag/engine-journal a0 read-only lan exit=- skipped: runs only with --only
     $ @B@ run -- journalctl -u symbiont-llm.service -k --since '@KASTART@' -o short-iso-precise --no-pager
61 03:43:25 cells/stop a1 writing:engine lan exit=0 done
     $ sudo -n systemctl stop symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket symbiont-llm-proxy-chat-vault.service symbiont-llm-proxy-embed-vault.service symbiont-llm-proxy-rerank-vault.service symbiont-llm-proxy-chat-studio.service symbiont-llm-proxy-embed-studio.service symbiont-llm-proxy-rerank-studio.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat.service symbiont-llm-proxy-embed.service symbiont-llm-proxy-rerank.service symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
62 03:43:25 probe/cells-before a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
63 03:43:26 cells/dir a1 writing:cells lan exit=0 done
     $ sudo -n install -d -m 0700 /var/lib/symbiont/t05-cells
64 03:43:26 cell/4 a1 writing:cells lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
65 03:43:26 cell/4 a1 writing:cells lan exit=0 started
     $ sudo -n systemd-run --quiet --unit=symbiont-t05-cell-4-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t05-cells/cell-4-1.json -p StandardError=file:/var/lib/symbiont/t05-cells/cell-4-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 0 -d 0
66 03:46:16 cell/4 a1 writing:cells lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
67 03:46:16 cell/4 a1 writing:cells lan exit=0 done
     $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t05-cell-4-1
68 03:46:16 cells/clean a1 writing:cells lan exit=0 done
     $ sudo -n rm -r /var/lib/symbiont/t05-cells
69 03:46:17 probe/cells-after a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
70 03:46:19 cells/start a1 writing:engine lan exit=0 done
     $ sudo -n systemctl start symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
71 03:46:19 probe/status-after-cells a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status
72 03:46:19 local/measurements a1 writing:repo local exit=0 done
     $ measurements
73 03:46:42 local/measurements a2 writing:repo local exit=0 done
     $ measurements
74 03:47:06 local/measurements a3 writing:repo local exit=0 done
     $ measurements
75 03:47:56 probe/guard-before a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm guard
76 03:47:56 max/dev-link-probe a1 read-only max exit=- asked
     $ the thread's block, run by Max in the dev qube
77 04:00:48 probe/guard-after a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm guard
78 04:00:48 box/reboot a1 writing:reboot lan exit=0 done
     $ sudo -n systemctl reboot
79 04:01:43 wait/unlock a1 read-only unlock exit=255 done
     $ ssh -v -o BatchMode=yes -o ConnectTimeout=5 -o PreferredAuthentications=none '<unlock alias>' true
80 04:03:33 wait/lan a1 read-only lan exit=0 done
     $ true
81 04:03:33 probe/after-boot-networks a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm networks
82 04:03:34 probe/after-boot-domains a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm domains
83 04:03:38 probe/after-boot-vault a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe vault
84 04:03:50 probe/after-boot-studio a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe studio
85 04:03:50 probe/after-boot-status a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status
86 04:03:50 probe/after-boot-ruleset a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm ruleset
87 04:03:51 probe/after-boot-analyze a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager; systemd-analyze critical-chain --no-pager'
88 04:03:51 probe/after-boot-engine-ns a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine probe
89 04:03:52 probe/final-state a1 read-only lan exit=0 done
     $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "dpkg-query -W -f='\${Package} \${Version}\n' qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients guestfs-tools libxml2-utils dnsmasq-base isc-dhcp-client iptables dhcpcd-base; uname -r; df -B1 -T /; systemctl is-active libvirtd.service symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; virsh --connect qemu:///system net-list --all; virsh --connect qemu:///system list --all"
90 04:03:52 local/record a1 writing:repo local exit=1 failed
     $ record
91 04:06:20 local/record a2 writing:repo local exit=0 done  [superseded by a later attempt: measurements.txt of local/measurements attempt 1, measurements.txt of local/measurements attempt 2]
     $ record
```

## Packages

On the host, the eight of the plan with `--no-install-recommends` (`probe-sim-kvm.txt`: 11 upgraded, 119 newly installed, 0 to remove; `probe-kvm-packages.txt`, `probe-final-state.txt`):

| package | version |
|---|---|
| qemu-system-x86 | 1:8.2.2+ds-0ubuntu1.18 |
| qemu-utils | 1:8.2.2+ds-0ubuntu1.18 |
| libvirt-daemon-system | 10.0.0-2ubuntu8.19 |
| libvirt-clients | 10.0.0-2ubuntu8.19 |
| guestfs-tools | 1.52.0-2ubuntu5 |
| libxml2-utils | 2.9.14+dfsg-1.3ubuntu3.10 |
| dnsmasq-base | 2.91-0ubuntu0.24.04.2 (already installed by phase 02) |
| isc-dhcp-client | 4.4.3-P1-4ubuntu2 |

Beside them: iptables 1.8.10-3ubuntu2, dhcpcd-base 1:10.0.6-1ubuntu3.2, seabios 1.16.3-2, ipxe-qemu 1.21.1+git-20220113.fbbdc3926-0ubuntu2, libguestfs0t64 1:1.52.0-5ubuntu3, supermin 5.2.2-4ubuntu4, systemd-container 255.4-1ubuntu8.19; the kernel stays `7.0.0-43-generic`.

The 11 upgrades (all from 255.4-1ubuntu8.18 to 255.4-1ubuntu8.19): libnss-systemd, libpam-systemd, libsystemd-shared, libsystemd0, libudev1, systemd, systemd-dev, systemd-resolved, systemd-sysv, systemd-timesyncd, udev.

The install of the eight packages upgraded systemd under the running engine (systemd-container, which libvirt-daemon-system-systemd needs, wants the newer systemd), and `probe/engine-through-upgrade` showed the engine's three units still running with their ActiveEnterTimestamp of 2026-11-20 22:11:05 to 22:11:06 UTC, before the install's Start-Date 2026-11-21 03:34:46, under `systemd 255 (255.4-1ubuntu8.19)`.

In the image (`probe-image-packages.txt`; 686 packages; the upgrade's simulation 62 upgraded and 6 new, the install's 16 new, none removed; the cloud image fetched once, 621284352 bytes, with the pin's sha256):

| package | version |
|---|---|
| docker.io | 29.1.3-0ubuntu3~24.04.2 |
| docker-compose-v2 | 2.40.3+ds1-0ubuntu1~24.04.1 |
| pandoc | 3.1.3+ds-2 |
| python3-venv | 3.12.3-0ubuntu2.1 |
| containerd | 2.2.1-0ubuntu1~24.04.4 |
| runc | 1.3.4-0ubuntu1~24.04.1 |
| openssh-server | 1:9.6p1-3ubuntu13.20 |
| cloud-init | 26.2-0ubuntu1~24.04.2 |
| python3 | 3.12.3-0ubuntu2.1 |

## Verdicts and status codes

- Networks (`probe-networks.txt`, again in `probe-after-boot-networks.txt`): both active, persistent, autostart. The Vault: `no_forward_element`, `one_reservation`, `reservation_matches`, `no_range`, `dns_off`, `bridge`, `gateway`, `name` all true. The Studio: `forward_nat`, `dns_on` and the same structure true. The default network is absent.
- Domains (`probe-domains.txt`, again after the boot): both running, autostart; per domain `name`, `machine_q35`, `memory_from_config`, `memory_locked`, `nosharepages`, `vcpus`, `cpu_host_passthrough`, `no_usb_controller`, `no_memballoon`, `virtio_disk`, `virtio_network`, `one_interface_on_its_network`, `mac_equals_reservation`, `no_graphics`, `no_hostdev` all true.
- Leases (`probe-leases.txt`): one per network, the reservation's address.
- The ruleset (`probe-ruleset-after.txt`): the guard first in the input chain, the two jumps, the part's chains; libvirt's six tables present, 14 LIBVIRT chains; the Vault's bridge in no forward rule.
- Listeners (`probe-listeners.a2.txt`): 8081 to 8083 on both gateways and on 127.0.0.1, each held by systemd and `systemd-socket-proxyd` (`held_by_systemd` true for all six bridge sockets); DNS (53) by dnsmasq on the Studio's gateway, the LAN address and loopback, none on the Vault's gateway; DHCP (67) by dnsmasq on both bridges and the LAN. The bridge sockets: six active, six enabled (`probe-bridge-sockets.txt`).
- Inside the VMs (`probe-vm-vault.txt`, `probe-vm-studio.txt`): Docker 29.1.3 client and server, compose 2.40.3+ds1-0ubuntu1~24.04.1, pandoc 3.1.3, Python 3.12.3, `docker` active, apt's hosts on ubuntu.com only. Engine codes without the key on 8081, 8082, 8083: `/health` 200, `/v1/models` 401, both VMs, before and after the boot.
- Identity (`probe-vm-identity.txt`): machine ids differ and neither is the host's; host keys differ and each equals its known_hosts entry.
- The engine on loopback (`probe-status.txt`, `probe-status-after-cells.txt`, `probe-after-boot-status.txt`): 200 with the key, 401 without and with a wrong key on the three ports.
- The namespace probe (`probe-engine-ns.txt`, `probe-after-boot-engine-ns.txt`): `accepted` empty; each proxied port through the proxy at loopback and at the two gateways, refused on the LAN and other addresses; the instance ports refused everywhere; every bridge proxy in its engine's namespace, none in the host's.
- The guard's counter: 0 before Max's block, 18 after it (`probe-guard-before.txt`, `probe-guard-after.txt`).
- `virt-host-validate qemu`: no FAIL, one WARN (secure guest support unknown). No out-of-memory line in the kernel's journal (`probe-oom.txt`, `probe-oom-after-ka.txt`).

## Measurements of scope item 8, beside T04's values

From `measurements.txt` (reported, not asserted):

| what | T05 | T04 |
|---|---|---|
| available on `/` | 807509803008 before, 802280091648 after (802242871296 at the end) | 807510806528 at T04's end |
| base image | 3564367872 allocated of 8589934592 virtual | |
| cloud image | 621289472 allocated | |
| VM disks | 152121344 (Vault), 152383488 (Studio) allocated of 42949672960 virtual each | |
| the sum the disks can grow to, with the base, the cloud image and the models | 214340777728, above the provisional floor of 200000000000 by 14340777728 (a finding) | |
| phase 06 | 167.1 s: packages 37.4, image 12.7, base 64.6 (pass 0 3.5, pass 1 11.5, pass 2 37.6, pass 3 10.1), disks 4.8, domains 3.5, boot 38.0, sockets 0.6 | |
| first boot until SSH by key | Vault 12.1 s, Studio 39.3 s | |
| the second invocation | 16.1 s, its phase 06 0.8 s | |
| MemAvailable before the VMs | 75448242176 | 76431839232 with fast loaded |
| MemAvailable, both VMs and fast | 48703827968 | |
| each QEMU | Vault VmRSS 13275459584, VmLck 16262926336; Studio VmRSS 13369479168, VmLck 16755228672 | |
| deep-moe's known answer beside the VMs | pass in 68.488 s; MemAvailable 13023416320 while loaded; instance VmRSS 72387723264 | 62.528 s (68.468 s after the preset change) |
| fast's known answer | pass in 16.114 s; MemAvailable 50948259840 after | 16.298 s |
| cell 4 (deep-moe, CPU, flash attention off, depth 0) tg128 | 11.31 ± 0.01 tok/s | 11.34 ± 0.05 |
| cell 4 pp512 | 33.53 ± 0.92 tok/s | 34.14 ± 0.02 |

## What Max reported of the probe from the dev link

Max ran the thread's block in the dev qube and pasted its output, recorded unchanged as `qube-bridge-probe.txt`:

```
the block arrived unchanged: yes
the dev link: an interface holds 10.10.10.2/24: yes, enu1
control 1, the link (10.10.10.1 port 22): answered
route to 192.168.100.1 (the Vault's bridge) over 10.10.10.1 on enu1: added, in effect
control 2, the route (192.168.100.1 port 22): answered
192.168.100.1 port 8081 (the engine, the Vault's bridge): no answer in 3 s
192.168.100.1 port 8082 (the engine, the Vault's bridge): no answer in 3 s
192.168.100.1 port 8083 (the engine, the Vault's bridge): no answer in 3 s
route to 192.168.200.1 (the Studio's bridge) over 10.10.10.1 on enu1: added, in effect
control 2, the route (192.168.200.1 port 22): answered
192.168.200.1 port 8081 (the engine, the Studio's bridge): no answer in 3 s
192.168.200.1 port 8082 (the engine, the Studio's bridge): no answer in 3 s
192.168.200.1 port 8083 (the engine, the Studio's bridge): no answer in 3 s
routes removed: 2 of 2; the qube's routes are as before the block: yes
the engine's ports: 6 of 6 tried; 0 answered, 0 refused, 6 without an answer, 0 unreachable
RESULT: pass (no port of the engine answers on a bridge's gateway address from the dev link; the link's control and both route controls answered)
```

## The reboot

```
-> probe/guard-after (read-only)
-> box/reboot (writing:reboot)
-> wait/unlock (read-only)
the initramfs answers with ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q, the key phase 03 reported.
Max: unlock the box from your own terminal now, then run --resume
driver exit 4
```

The reboot was sent at 04:00:48 UTC, the initramfs answered at 04:01:43 (`wait-unlock.txt`: `Server host key: ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q`). Asked "Have you unlocked the box from your terminal?", Max answered "Unlocked, resume". Then:

```
-> wait/lan (read-only)
-> probe/after-boot-networks (read-only)
-> probe/after-boot-domains (read-only)
-> probe/after-boot-vault (read-only)
-> probe/after-boot-studio (read-only)
-> probe/after-boot-status (read-only)
-> probe/after-boot-ruleset (read-only)
-> probe/after-boot-analyze (read-only)
-> probe/after-boot-engine-ns (read-only)
-> probe/final-state (read-only)
-> local/record (writing:repo)
stop: outputs differ from their record: measurements.txt, measurements.txt
driver exit 3
```

and after `d090989`, `--only local/record`:

```
-> local/record (writing:repo)
superseded by a later attempt: measurements.txt of local/measurements attempt 1, measurements.txt of local/measurements attempt 2
all steps done
driver exit 0
```

The box answered on the LAN at 04:03:33. The boot (`probe-after-boot-analyze.txt`): 3.143 s to userspace, 1min 29.936s in the kernel with the wait for the passphrase; the critical chain `graphical.target` after `multi-user.target` after `symbiont-llm-embed.service`, no unit of phase 06 in it. The stateless table after the boot equals `probe/ruleset-after`'s (the driver's check); only the order of `nft list tables` differs (`inet symbiont` first after the boot, last before it).

## Changes during the run

- `7f01b26`: the read-only step `probe/engine-through-upgrade` after `run/all`, on the thread's answer to the session's question about the systemd upgrade (D73), named to Max before it ran.
- `8df6857`: the box side's listeners verdict read only the first holder of a socket, so "held by systemd" was false where systemd and the proxy both hold it; every holder is listed now (test in `test_dev_install_t05.py`); the tree uploaded again, `probe/tree` and `probe/listeners` repeated with `--only`.
- `d643aff`: the measurements report left out the base's last pass; `local/measurements` ran three times (attempt 2 still on the old code).
- `d090989`: `local/record` stopped because a local step writes its file under one name at every attempt; each output is now checked against the last record that names it, an earlier attempt of the same step is listed as superseded in the record's note, anything else still stops (`RecordTest`, 4 tests).

The tree on the box: `7f01b26` for `run/all` and the probes after it, `8df6857` from the repeats on; `installer/` and `bootstrap.sh` are equal in both and at the head.

## Changed tests (file, test, old, new, what moved it)

1. `installer/tests/test_cli.py`, `CliTest.test_placeholder_phase_fails_with_state_entry`: phase 06, "implemented in S5", entry `06_kvm`; now phase 07, "implemented in S6", entry `07_vm_stacks`; phase 06 is real.
2. `installer/tests/test_cli.py`, `CliTest.test_all_stops_at_the_first_failing_phase`: 00 to 05 marked done, `events[:6]`, `{"06_kvm"}`; now 00 to 06 done, `events[:7]`, `{"07_vm_stacks"}`; the same.
3. `installer/tests/test_cli.py`, `CliTest.test_dry_run_writes_nothing`: `--phase 06 --dry-run`; now `--phase 07`; a dry run of the real phase 06 would detect the machine (D62, D79).
4. `installer/tests/test_phase_base.py`, `RegistryTest.test_placeholders_name_their_session`: `all_phases()[6:]` and its comment; now `[7:]`; the same.
5. `installer/tests/test_t03_templates.py`: the module's `VALUES` gains `"parts"`, and `Phase02TemplatesTest.test_nftables` gains the assertion that the last line is the include; phase 02's template gained it (D75 item 1).
6. `installer/tests/test_dev_install_t04.py`, `ListTest.test_list_with_and_without_the_task`: `both[len(T03):] == T04`; now T04's lines right after T03's and T05's after them; `--list` prints T05's list too.

`installer/tests/helpers.py` gains the `xmllint` helper (fails, never skips, where the tool is missing) and flow sequences in its YAML subset. New: `test_t05_templates.py` 24, `test_kvm.py` 8, `test_vmimage.py` 12, `test_p06_kvm.py` 43, `test_engine_bridges.py` 4, `test_dev_install_t05.py` 34 (125).

## Reported for the thread, not decided

The session's section of `docs/decision_log.md` (2026-11-21) holds them with their outputs: the disk sum above the floor; no `<memtune>` limit beside `<locked/>`; BIOS, no Secure Boot; the systemd upgrade under the running engine; the two first-boot times; cell 4 beside T04's; the order of the tables across the boot; the boot's figures; libvirt-guests (`PARALLEL_SHUTDOWN=10`, `SHUTDOWN_TIMEOUT=120`, no `ON_SHUTDOWN`; the VMs booted after the reboot); VmLck before and after the boot; the Studio's view of the host's other addresses; `virt-host-validate`'s WARN; the record step's fix.

For the thread's emulation of the scanner before the push (`gl_emulate.py`, which needs the scanner's config from the thread's workspace): a rough version without the allowlists and stopwords found three candidates over `main..HEAD`, none a secret: `docs/runs/2026-11-21_T05/run-all.kvm.txt:417` and `run-all-again.kvm.txt:417` (the package `libvolume-key1` with its version `0.3.12-7build2`, entropy 3.52), and `installer/tests/test_p06_kvm.py:52` (the test placeholder `example-not-a-secret-engine-key-0123456789`). `.gitleaksignore` is unchanged.

## Files

Touched: `.github/workflows/lint.yml` (the one step of D75), `CHANGELOG.md`, `THIRD_PARTY.md`, `docs/README.md`, `docs/STATUS.md`, `docs/TASKS.md`, `docs/architecture.md`, `docs/decision_log.md`, `docs/reference.md` ([traced] rows only), `docs/runs/2026-11-21_T05/` (new), `installer/symbiont_install/defaults.py` (the 21 additions of D75), `engine.py`, `kvm.py` (new), `vmimage.py` (new), `phases/p02_network.py` (the include's value), `phases/p06_kvm.py`, `templates/README.md`, `templates/nftables/nftables.conf.tmpl` (the include line), `templates/kvm/` (new), `templates/libvirt/` (new), `templates/vm/` (new), `installer/tests/helpers.py`, `test_cli.py`, `test_dev_install_t04.py`, `test_phase_base.py`, `test_t03_templates.py`, the six new test files, `scripts/dev_install.py`, `scripts/README.md`.

Untouched, empty diff against `main`: `installer/symbiont_install/models.json`, `config.py`, `manifest.py`, `download.py`, `apt.py`, `sshkey.py`, `phases/p00_preflight.py`, `phases/p01_base.py`, `phases/p03_encryption.py`, `phases/p04_engine.py`, `phases/p05_models.py`, `phases/p07_vm_stacks.py` to `phases/p12_verify.py`, `phases/optional/`, the template families `engine/`, `netplan/`, `dnsmasq/`, `unbound/`, `dropbear/`, `initramfs/`, `cryptsetup/`, `verify/`, `console/`, `companion/`, `bootstrap.sh`, `requirements-dev.txt`, `ruff.toml`, `.gitleaksignore`, `scripts/bench_engine.py`, `scripts/capture_reference_build.py`, `docs/spec.md`, `docs/install.md`, `docs/dev_link.md`, `docs/benchmarks/`, `docs/runs/2026-11-20_T03/`, `docs/runs/2026-11-20_T04/`.

## Secrets

The engine's key never entered a VM, an output or a command line; no request from a VM carried it. The host's login key was made on the box, and only `stat` touched it. The VMs' host keys were made in a root scratch directory, and only verdicts about them left the box. The dev config was never fetched or printed; the disk passphrase did not pass through the session. No output file name carries a keyword of the scanner. The checklist's §I greps over `git diff main` print only a test line that asserts the absence of `PRIVATE KEY`.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

