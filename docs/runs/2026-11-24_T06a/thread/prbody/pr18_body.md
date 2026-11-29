T06 of `docs/TASKS.md`, bound by `docs/handoffs/handoff_2026-11-21_T06.md`; the plan approved after round 2 of the T06 thread's review (R1 to R15), the pins and defaults of D80 by name, and the thread's answers: Local Deep Research left out (fallback item 4: no pin, no service, no socket on 5000), the Vault through nginx, D88, D89, D90, D91; during the run R16 (D92), R17 and R18. Phase 07 gives each VM its stack as one compose project (nginx in front with Basic credentials or a session Open WebUI confirms, Open WebUI 0.13.4 on a network with nginx alone, Docling, and in the Studio SearXNG and Valkey), every image pinned by digest, pulled in the Studio and carried into the Vault over the host and the isolated bridge; the first admin from the trusted header with the `.invalid` address; the settings, the two retrieval templates and one profile per chat tier (in the legacy function calling, D92) through Open WebUI's API. Phase 08 carries the Vault's and the Studio's ports from the LAN address by socket proxies, with no rule (D83). The run is `docs/runs/2026-11-22_T06/`. `origin/main` (`e37d7bf`, PRs #16 and #17, docs only) is merged in before the last commit, as Max asked.

## Acceptance (the handoff's items)

| # | item | result |
|---|---|---|
| 1 | pytest green; `tests_at_main` plus the new tests; `test_literals` green | 852 passed (568 subtests) = 714 (425) at `main` plus 138 new tests (143 subtests); `test_literals` green; none skipped, deleted or marked as expected to fail |
| 2 | `ruff check .`, `ruff format --check .` | clean |
| 3 | the compose templates pass `docker compose config` in tests | CI's step "docker compose config on rendered templates" (`scripts/check-compose.py`) on this pull request; in pytest the render and structure assertions decide (`test_t06_templates.py`), and no test calls docker (R6); `--render-only` passes in the dev qube |
| 4 | both instances log in with the wizard's name and password through nginx: 401 without and with wrong credentials, admin with them | Vault and Studio: 401, 401, 200 with role admin (`probe-login-vault.txt`, `probe-login-studio.txt`; again after the boot); D88's three probes 401, 401, 401 with the user count 1 before and after; Max's two looks below |
| 5 | the address is `<username>@vault.invalid` and `<username>@studio.invalid`, or C4 escalated | `address` true in both (the same files); C4 not escalated |
| 6 | a chat request through Open WebUI answered with the known answer | `engine.judge` pass, 3.2 s (Vault), 2.8 s (Studio); again after the boot |
| 7 | the test document uploaded, converted by Docling, embedded through the engine, found; the Vault fetching nothing beyond its bridge | both: uploaded, converted (the sentence in the text, 1 convert line in Docling's log), embedded (3 slot lines), found by the query, deleted (`probe-document-*.txt`); the Vault reaching nothing beyond its bridge with its stack running (`probe-vm-vault.txt`) |
| 8 | the Vault's images have the pinned ids and arrived over the isolated bridge; the Vault pulled nothing | three pins with their ids, no other image; image events since `run/all`: load 3, tag 3, no pull (`probe-images-vault.txt`); phase 07's carry over the host (`run-all.progress.txt`) |
| 9 | 3000, 3001 and 5000 answer on the LAN address from the dev link; none from the router's side | 3000 and 3001: 401 with the Basic challenge; 5000: refused (not served, LDR left out); router side 3000, 3001, 5000 no answer with the control on 22 connected: Max's block A "RESULT: pass" at both looks (`max-ports.txt`); from the box's own LAN address the same (`probe-lan-ports.txt`) |
| 10 | the Vault VM: no default route, no outside name, nothing beyond its bridge, with its stack running | 0 IPv4 and 0 IPv6 default routes, no resolution, the internet address, the box's LAN and WAN addresses, the other bridge's gateway and the other VM unreachable (`probe-vm-vault.txt`, `probe-after-boot-vault.txt`) |
| 11 | a further invocation: 07 and 08 in place, nothing pulled, no container made anew | `run/all-again`: 01 to 08 "already in place, nothing to do" (20.9 s); marks before and after equal; no pull, save, load or tag (`probe-marks-*.txt`, `probe-images-again-*.txt`) |
| 12 | after a reboot and Max's unlock both stacks answer with no step of the installer | every service running, healthy where it has a check, after 1.7 s of `wait/stacks`; the containers of the first run (creation times kept); logins, chats, ports and the Vault's probe as before (`probe-after-boot-*.txt`) |
| 13 | the body lists commands, pins, verdicts and codes, Max's report, the measurements, the changed tests, the touched and untouched files | the sections below |

## Every on-box command with its mark and exit code

From `docs/runs/2026-11-22_T06/commands.jsonl`. Per record: number, UTC time, label, attempt, mark, path, exit code (`-` for a step that asks Max), status, then the command as sent with its placeholders. `run/all`, `run/d92` and `run/all-again` have a start and an end record each.

115 records, 2026-11-22 00:35:19 to 2026-11-22 06:30:07 UTC; 78 read-only, 37 writing.

```
  1 00:35:19 probe/connect a1 read-only lan exit=0 done
      $ true
  2 00:35:20 probe/id a1 read-only lan exit=0 done
      $ id
  3 00:35:20 probe/hostname a1 read-only lan exit=0 done
      $ hostname
  4 00:35:20 probe/router-side a1 read-only router exit=0 done
      $ true
  5 00:35:20 probe/stack a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "dpkg-query -W -f='\${Package} \${Version}\n' systemd openssl nftables mesa-vulkan-drivers; uname -r"
  6 00:35:20 probe/df a1 read-only lan exit=0 done
      $ df -B1 -T /
  7 00:35:21 probe/meminfo a1 read-only lan exit=0 done
      $ grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
  8 00:35:21 probe/state a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box show state
  9 00:35:21 probe/units a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; systemctl is-enabled symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket'
 10 00:35:21 probe/engine-times-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- systemctl show -p Id -p ActiveEnterTimestamp symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 11 00:35:22 probe/status a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status
 12 00:35:22 probe/virsh-list a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- virsh --connect qemu:///system list
 13 00:35:22 probe/vm-disks-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm images
 14 00:35:22 probe/dev-config a1 read-only lan exit=0 done
      $ sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json
 15 00:35:23 probe/ruleset a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm ruleset
 16 00:35:23 probe/listening a1 read-only lan exit=0 done
      $ sudo -n ss -tlnpH
 17 00:35:36 upload/tree a1 writing:upload lan exit=0 done
      $ sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive f72f7dbfdac059ccdcaeb3cd0b619733f3fd114b bootstrap.sh installer scripts/dev_install.py)
 18 00:35:36 probe/tree a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest
 19 00:35:37 probe/memory a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine memory
 20 00:35:57 probe/chunk a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine chunk
 21 00:35:59 probe/vm-docker-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack facts vault
 22 00:36:01 probe/vm-docker-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack facts studio
 23 00:36:16 dry/preflight a1 read-only lan exit=0 done
      $ sudo -n /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase preflight --dry-run
 24 00:36:16 run/all a1 writing:install lan exit=0 started
      $ sudo -n systemd-run --quiet --unit=symbiont-install-t06-all-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all
 25 00:41:41 run/all a1 writing:install lan exit=1 done
      $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t06-all-1
 26 00:42:05 probe/engine-times-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- systemctl show -p Id -p ActiveEnterTimestamp symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 27 00:42:06 probe/chunk-cl100k a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack chunk-tokens
 28 00:42:08 probe/images-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack images vault --since '2026-11-22 00:36:16 UTC'
 29 00:42:11 probe/images-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack images studio --since '2026-11-22 00:36:16 UTC'
 30 00:42:12 probe/containers-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack containers vault
 31 00:42:13 probe/containers-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack containers studio
 32 00:42:14 probe/model-dirs-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack model-dirs studio
 33 00:42:15 probe/webui-port a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack webui-port
 34 00:42:16 probe/isolation-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack isolation vault
 35 00:42:17 probe/isolation-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack isolation studio
 36 00:42:18 probe/login-vault a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack login vault
 37 00:42:19 probe/login-studio a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack login studio
 38 00:42:20 probe/settings-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack settings vault
 39 00:42:20 probe/settings-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack settings studio
 40 00:42:24 probe/chat-vault a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack chat vault
 41 00:42:27 probe/chat-studio a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack chat studio
 42 00:42:37 probe/document-vault a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack document vault
 43 00:42:47 probe/document-studio a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack document studio
 44 00:42:49 probe/vm-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe vault
 45 00:42:49 probe/lan-ports a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack lan-ports
 46 00:42:50 probe/port-units a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-port-vault.socket symbiont-port-studio.socket; systemctl is-enabled symbiont-port-vault.socket symbiont-port-studio.socket'
 47 00:42:50 probe/listeners a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm listeners
 48 00:42:50 probe/ruleset-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm ruleset
 49 00:42:51 probe/oom a1 read-only lan exit=1 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -k --since '2026-11-22 00:36:16 UTC' --grep 'Out of memory|oom-kill|Killed process' --no-pager
 50 00:43:56 max/ports-and-look a1 read-only max exit=- asked
      $ the plan's blocks A and B, run by Max in the dev qube
 51 02:20:11 upload/tree-d92 a1 writing:upload lan exit=0 done
      $ sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive dd9ac9efc208834b7bceadc09ed1d6d6f43f4cec bootstrap.sh installer scripts/dev_install.py)
 52 02:20:12 probe/tree-d92 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest
 53 02:20:12 probe/look-journal a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack look-journal --since '2026-11-22 00:43:56 UTC'
 54 02:20:13 probe/usage-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack usage vault
 55 02:20:14 probe/usage-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack usage studio
 56 02:20:16 probe/marks-d92-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack marks
 57 02:20:58 probe/engine-times-d92-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- systemctl show -p Id -p ActiveEnterTimestamp symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 58 02:21:15 dry/d92 a1 read-only lan exit=1 done
      $ sudo -n /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all --dry-run
 59 02:21:16 run/d92 a1 writing:install lan exit=0 started
      $ sudo -n systemd-run --quiet --unit=symbiont-install-t06-d92-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all
 60 02:21:49 run/d92 a1 writing:install lan exit=1 done
      $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t06-d92-1
 61 02:21:50 probe/marks-d92-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack marks
 62 02:21:51 probe/engine-times-d92-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- systemctl show -p Id -p ActiveEnterTimestamp symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 63 02:21:51 probe/settings-vault-d92 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack settings vault
 64 02:21:52 probe/settings-studio-d92 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack settings studio
 65 02:21:52 max/look-d92 a1 read-only max exit=- asked
      $ the thread's blocks, run by Max in the dev qube
 66 06:00:23 local/max-report a1 writing:repo local exit=0 done (RESULT: pass)
      $ max-report
 67 06:00:24 probe/usage-vault-2 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack usage vault
 68 06:00:25 probe/usage-studio-2 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack usage studio
 69 06:01:13 probe/marks-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack marks
 70 06:01:14 run/all-again a1 writing:install lan exit=0 started
      $ sudo -n systemd-run --quiet --unit=symbiont-install-t06-all-again-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all
 71 06:01:47 run/all-again a1 writing:install lan exit=1 done
      $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t06-all-again-1
 72 06:01:49 probe/marks-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack marks
 73 06:01:52 probe/images-again-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack images studio --since '2026-11-22 06:01:14 UTC'
 74 06:01:54 probe/images-again-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack images vault --since '2026-11-22 06:01:14 UTC'
 75 06:02:00 measure/stack-memory a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack memory
 76 06:03:30 measure/known-answers a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine known-answers
 77 06:03:30 probe/oom-after-ka a1 read-only lan exit=1 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -k --since '2026-11-22 06:02:00 UTC' --grep 'Out of memory|oom-kill|Killed process' --no-pager
 78 06:03:31 cells/stop a1 writing:engine lan exit=0 done
      $ sudo -n systemctl stop symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket symbiont-llm-proxy-chat-vault.service symbiont-llm-proxy-embed-vault.service symbiont-llm-proxy-rerank-vault.service symbiont-llm-proxy-chat-studio.service symbiont-llm-proxy-embed-studio.service symbiont-llm-proxy-rerank-studio.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat.service symbiont-llm-proxy-embed.service symbiont-llm-proxy-rerank.service symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 79 06:03:31 probe/cells-before a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
 80 06:03:31 cells/dir a1 writing:cells lan exit=0 done
      $ sudo -n install -d -m 0700 /var/lib/symbiont/t06-cells
 81 06:03:31 cell/4 a1 writing:cells lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
 82 06:03:32 cell/4 a1 writing:cells lan exit=0 started
      $ sudo -n systemd-run --quiet --unit=symbiont-t06-cell-4-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t06-cells/cell-4-1.json -p StandardError=file:/var/lib/symbiont/t06-cells/cell-4-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 0 -d 0
 83 06:06:22 cell/4 a1 writing:cells lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
 84 06:06:22 cell/4 a1 writing:cells lan exit=0 done
      $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t06-cell-4-1
 85 06:06:23 convert/start a1 writing:convert lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack convert-start vault
 86 06:06:23 cell/4-converting a1 writing:cells lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
 87 06:06:23 cell/4-converting a1 writing:cells lan exit=0 started
      $ sudo -n systemd-run --quiet --unit=symbiont-t06-cell-4-converting-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t06-cells/cell-4-converting-1.json -p StandardError=file:/var/lib/symbiont/t06-cells/cell-4-converting-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 0 -d 0
 88 06:09:29 cell/4-converting a1 writing:cells lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'
 89 06:09:29 cell/4-converting a1 writing:cells lan exit=0 done
      $ systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t06-cell-4-converting-1
 90 06:09:32 convert/wait a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack convert-wait vault
 91 06:09:33 cells/clean a1 writing:cells lan exit=0 done
      $ sudo -n rm -r /var/lib/symbiont/t06-cells
 92 06:09:33 probe/cells-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'
 93 06:09:35 cells/start a1 writing:engine lan exit=0 done
      $ sudo -n systemctl start symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat-vault.socket symbiont-llm-proxy-embed-vault.socket symbiont-llm-proxy-rerank-vault.socket symbiont-llm-proxy-chat-studio.socket symbiont-llm-proxy-embed-studio.socket symbiont-llm-proxy-rerank-studio.socket symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service
 94 06:09:35 probe/status-after-cells a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status
 95 06:09:36 probe/df-after a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- df -B1 -T /
 96 06:09:36 probe/vm-disks a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm images
 97 06:09:36 local/measurements a1 writing:repo local exit=0 done
      $ measurements
 98 06:11:22 box/reboot a1 writing:reboot lan exit=0 done
      $ sudo -n systemctl reboot
 99 06:12:18 wait/unlock a1 read-only unlock exit=255 done
      $ ssh -v -o BatchMode=yes -o ConnectTimeout=5 -o PreferredAuthentications=none '<unlock alias>' true
100 06:23:43 wait/lan a1 read-only lan exit=0 done
      $ true
101 06:23:45 wait/stacks a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack wait-ready
102 06:23:46 probe/after-boot-containers-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack containers vault
103 06:23:46 probe/after-boot-containers-studio a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack containers studio
104 06:23:47 probe/after-boot-login-vault a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack login vault
105 06:23:49 probe/after-boot-login-studio a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack login studio
106 06:23:51 probe/after-boot-chat-vault a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack chat vault
107 06:23:54 probe/after-boot-chat-studio a1 writing:requests lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack chat studio
108 06:23:55 probe/after-boot-ports a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack lan-ports
109 06:23:57 probe/after-boot-vault a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box kvm probe vault
110 06:23:58 probe/after-boot-analyze a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager; systemd-analyze critical-chain --no-pager'
111 06:28:44 upload/tree-r18 a1 writing:upload lan exit=0 done
      $ sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive 1f446e01f412a1327ad4a14f3a89caa7a63f7a14 bootstrap.sh installer scripts/dev_install.py)
112 06:28:44 probe/tree-r18 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest
113 06:28:44 probe/look-journal-r18 a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack look-journal --previous-boot --since '2026-11-22 05:10:00 UTC' --until '2026-11-22 05:22:00 UTC'
114 06:30:07 probe/final-state a1 read-only lan exit=0 done
      $ sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box stack final
115 06:30:07 local/record a1 writing:repo local exit=0 done
      $ record
```

## The pins as found on the box

Both VMs' Docker 29.1.3 keeps images in the containerd store (`probe-vm-docker-*.txt`), where `docker image inspect --format '{{.Id}}'` gives the digest the image was pulled by; every pin's id read on the box equals its amd64 manifest digest (`pinned_id` true in `probe-images-studio.txt`, `probe-images-vault.txt`, again in `probe-final-state.txt`). The probes print the verdict, not the id; the id is the digest below.

| name | repository | tag (comment) | amd64 manifest digest = image id on the box | in | size on the box, bytes |
|---|---|---|---|---|---|
| nginx | `docker.io/library/nginx` | `1.30.7-alpine` | `sha256:4d1d4ce08432dc7dfe4af762cb224ce6b5273ae878f41e020ea2425d02ea91a4` | Studio, Vault | 26070144 |
| open-webui | `ghcr.io/open-webui/open-webui` | `v0.13.4` | `sha256:aa90751262a383d1279d76542fadab3a80c28b527f5415e9ed774182062525c1` | Studio, Vault | 1645065090 |
| docling | `ghcr.io/docling-project/docling-serve-cpu` | `v1.38.2` | `sha256:7b31b3c2efa17534dfcffb61665b71bbc959ad309b5b7ed82c3bbdcc63cc3d58` | Studio, Vault | 2217562310 |
| searxng | `docker.io/searxng/searxng` | `2026.11.21-c6ee3e9fd` | `sha256:27c6f6eca6aa5284eb8ec6ec40eee787cc4fe3014fad0c82059991a631ea741f` | Studio | 103044856 |
| valkey | `docker.io/valkey/valkey` | `9.2.0-alpine` | `sha256:e99efc1c5573be5e444c9ddeef424ad65f15b5e948206159274a2ca1c01f5541` | Studio | 24206429 |

In the Vault each of the three carries the local tag `symbiont-pin` in its own repository (R2). The wholeness test (a container created with `--pull never --network none` and removed) passed for all three (`run-all.progress.txt`, `tested`).

## Verdicts and status codes

- The starting state (`probe-stack.txt`, `probe-state.txt`, `probe-units.txt`, `probe-status.txt`, `probe-virsh-list.txt`, `probe-listening.txt`): systemd 255.4-1ubuntu8.19, openssl 3.0.13-0ubuntu3.16, nftables 1.0.9-1ubuntu0.1, kernel 7.0.0-43-generic; phases 00 to 06 done; the engine's units active and enabled; 8081 to 8083: health 200, the key 200, no key 401, a wrong key 401, fast loaded; both domains running; nothing on 3000, 3001, 5000.
- D90's chunk (`probe-chunk.txt`, `probe-chunk-cl100k.txt`): 5951 characters, 2358 `cl100k_base` tokens; status 200 on 8082 and 8083 with 2383 and 2557 tokens as each server counts them; VmRSS after 1747628032 and 1747300352, VmSwap 0.
- The VMs' Docker (`probe-vm-docker-vault.txt`, `probe-vm-docker-studio.txt`): Docker 29.1.3, compose 2.40.3+ds1-0ubuntu1~24.04.1, the containerd store, 0 images, 37732048896 and 37706547200 bytes free on `/`.
- `dry/preflight`: exit 0, every required check passed. `dry/d92`: exit 1 (09 not implemented), 01 to 06 and 08 in place.
- Phase 07's own verdicts (`run-all.progress.txt`): stores containerd; secrets made (four); pulled five; carried three; tested three, whole; files written per VM; both started; admin 200 with role admin and the address in both; settings written (retrieval and four profiles per VM) and every reading true; verify passed. Phase 08: four units changed, both sockets active and enabled, 401 with the challenge on both ports, `rules` "none (D83)".
- Containers (`probe-containers-*.txt`, again after the boot): every service running from its pinned image, healthy where it has a check (SearXNG has none in the compose file); only nginx publishes a port, on its VM's address; Open WebUI's network holds nginx and Open WebUI only (D91).
- Open WebUI's port (`probe-webui-port.txt`): 8080 not connected from the host nor from inside either VM. D91's isolation (`probe-isolation-*.txt`): from Docling's container, and in the Studio from SearXNG's, `open-webui:8080` gives no answer.
- Login (`probe-login-*.txt`): no credentials 401, wrong credentials 401, sign-in 200, role admin, address true, sign-up off; a made-up Bearer token 401, a made-up token cookie 401, a made-up Bearer token with a trusted header of its own on `/` and on the sign-in 401 and 401, users 1 before and 1 after; Tether's route 403 in the Vault (D89, the G31 verdict), 200 in the Studio.
- Settings (`probe-settings-*.txt`, after D92 `probe-settings-*-d92.txt`): every reading true; the template "the pinned default" by its sha256; the Vault's G31 list: API keys, web search, memories, community sharing, channels and webhooks off, no version check, direct connections absent with Tether's route refused; the version route's `latest` equal to `current`; after D92 every profile's `function_calling` "legacy". The Studio: SearXNG's own lines for wikipedia, wikidata and openstreetmap, "requires general.contact_url (SEARXNG_CONTACT_URL)".
- Chat and document: as in items 6 and 7; the reranker's slot lines 3 and Open WebUI's rerank error lines 0 in both.
- The ports (`probe-lan-ports.txt`, `probe-port-units.txt`, `probe-listeners.txt`): 3000 and 3001 401 with the challenge, 5000 not connected; both sockets active and enabled; 3000 and 3001 held by systemd on the LAN address. The ruleset after the run equal to before it (`probe-ruleset.txt`, `probe-ruleset-after.txt`). No out-of-memory line (`probe-oom.txt`, `probe-oom-after-ka.txt`, exit 1 each).
- The engine's start times: equal before and after `run/all`, around `run/d92` (`probe-engine-times-*.txt`).

## What Max reported

The first look (R16 A, in his words as the thread relayed them; no file, his photographs of the usage panels stay outside the repository): block A "RESULT: pass" with the eight expected lines; the Vault: the browser's dialog, the chat page without Open WebUI's login form, "What is 17 times 3?" answered; the Studio: "Context size has been exceeded." at the first attempt (01:16 by the page's clock), answered at the second (01:19). The Vault's panel: input_tokens 12616, output_tokens 178, prompt_tokens 6396, cache_n 6216, prompt_n 180, completion_tokens 1; the Studio's second attempt: cache_n 0, prompt_n 7447, prompt_ms 164526.813, predicted_n 64, predicted_ms 8880.146.

The second look (`max-ports.txt`, `max-look.txt`, recorded from his file with their sha256):

```
LAN 3000: 401 with the Basic challenge
LAN 3001: 401 with the Basic challenge
LAN 5000: refused
router side 22 (control): CONNECTED
router side 3000: no answer
router side 3001: no answer
router side 5000: no answer
RESULT: pass
The browser showed its own dialog for name and password.
After it the chat page appeared, with no login form of Open WebUI.
The question was answered.
The browser showed its own dialog for name and password.
After it the chat page appeared, with no login form of Open WebUI.
The question was answered.
```

The first three sentences are the Vault's, the last three the Studio's, in a private window of the browser, in two tabs, each question answered at its first attempt. For the record, as Max wrote it and not in the file: before the private window he opened both addresses in a normal window of the browser of the first look, and both pages came without the browser's dialog; the thread reads that as D88's session or the browser's memory of the credentials at work, not as a fault.

## R16, R17 and R18 (reported, not asserted)

- C1 (`probe-look-journal.txt`): fast's child loaded 2026-11-21 04:03:25 UTC with `n_slots = 4, n_ctx_slot = 8192, kv_unified = 'true'`; at 01:16:07 UTC "Context size has been exceeded. off = 19, n_batch = 1, ret = 1" after "failed to find free space in the KV cache" from n_batch 1024 down to 1, with 3 tasks busy (B4's mechanism; three, not two): released at n_tokens 862 (a task launched at the Vault chat's creation, still running), 382 and 7428 (the Studio's chat request), 8672 together; purges at 01:12:29 (slot 1, 6396 tokens) and 01:19:16 (slot 0, 7510 tokens), no error after; the second attempt read 7447 tokens in 164526.81 ms.
- C2 (`probe-usage-vault.txt`, `probe-usage-studio.txt`): equal to the panels above; the Studio's first answer an error with no usage.
- C3, E: `probe-marks-d92-before.txt`; `dry/d92` (the guard, named before it ran); `run/d92` 33 s, 07 writing the four profiles per VM and nothing else (no pull, carry, test, start or file; secrets kept); marks after equal but the VMs' uptimes; engine times equal; every profile "legacy".
- R17 (`probe-usage-vault-2.txt`, `probe-usage-studio-2.txt`): answers since the first look's: Vault 1 (05:14:03 UTC: input_tokens 124, cache_n 120, prompt_n 4, output_tokens 589, prompt_ms 338.3); Studio 2 (05:12:33 UTC: done, no error, no usage; 05:16:16 UTC: input_tokens 124, cache_n 0, prompt_n 124, output_tokens 580, prompt_ms 4013.446).
- R18 (`probe-look-journal-r18.txt`; the journal of the boot before the reboot was readable): fast's tasks from 05:10 to 05:22 UTC.

| task | slot | start (UTC) | slot chosen by | read anew | written | n_tokens at release |
|---|---|---|---|---|---|---|
| 3963 | 1 | 05:12:33.772 | LCP similarity 0.299, f_keep 0.098 | 273 | 377 | 754 |
| 3965 | 3 | 05:12:40.726 | LCP similarity 0.871, f_keep 0.100 | no timing lines | no timing lines | 213 (05:12:54) |
| 4344 | 1 | 05:14:04.010 | LCP similarity 1.000, f_keep 0.501 | 4 | 805 | 1182 |
| 4346 | 3 | 05:14:04.258 | LCP similarity 1.000, f_keep 0.582 | 4 (338.30 ms) | 589 | 712 |
| 4937 | 3 | 05:15:28.428 | LCP similarity 0.235, f_keep 0.152 | 354 | 1941 | 2399 |
| 5239 | 1 | 05:16:16.880 | LCP similarity 1.000, f_keep 0.320 | 4 | 542 | 919 |
| 5241 | 2 | 05:16:17.246 | LRU, n_tokens 0 | 124 (4013.45 ms) | 580 | 703 |
| 5825 | 1 | 05:18:21.369 | LCP similarity 0.248, f_keep 0.122 | 346 | 449 | 899 |
| 6277 | 1 | 05:19:33.903 | LCP similarity 0.351, f_keep 0.125 | 214 | 361 | 679 |
| 6884 | 1 | 05:20:56.190 | LCP similarity 0.887, f_keep 0.427 | 222 | 808 | 1134 (05:22:27) |

  No failure and no purge in the window. The session's reading, by the engine's formula (f_keep is the shared prefix over the slot's tokens, `server-context.cpp` line 1857 at `b1b770d`): 4346 is the Vault's stored answer (4 read in 338.3 ms, 589 written), given slot 3, where 3965 had left 213 tokens; 124/213 is 0.582, so the Vault's whole request of 124 tokens matched the start of what 3965 left. 3965 started 7 s after the Studio's chat of 05:12:33 was created and was released without its timing lines, the pattern of a stopped request, which fits the Studio's answer of 05:12:33 with no usage. 5241 is the Studio's second stored answer (124 read in 4013.45 ms, 580 written), given the empty slot 2 by LRU while slot 3 ran 4937: cache_n 0. Each chat came with a request of 378 tokens equal in all three (3963, 4344, 5239; n_tokens at release is the prompt and the written tokens less one, as 4346's 124 + 589 - 1 = 712 shows); what it is the journal does not say. A request of the Vault was given the slot that held a request of the Studio (C11).

## Measurements of scope item 8, beside T04's and T05's values

From `measurements.txt` (reported, not asserted):

| what | T06 | T05 | T04 |
|---|---|---|---|
| available on `/`, bytes | 802101186560 before, 772472348672 after, 772425220096 at the end | 807509803008 before, 802280091648 after | 807510806528 at T04's end |
| VM disks allocated, bytes | Vault 210448384 before, 14779490304 after; Studio 259928064 before, 15317897216 after | 152121344 and 152383488 | |
| phase 07, s | 305.6: pull 110.0 (Docling 48.8, Open WebUI 48.5, SearXNG 5.1, nginx 3.8, Valkey 2.6), carry 121.4 (Docling 62.5, Open WebUI 50.2, nginx 5.3), files 0.8, up 66.0 (Vault 32.5, Studio 32.7), admin 1.5, settings 1.7 | | |
| phase 08, s | 0.5 | | |
| the second invocation, s | 20.9 (its phase 07 4.6) | 16.1 | |
| MemAvailable on the host, bytes | 51961995264 before the run; 50479693824 with both stacks idle; SwapFree 8589930496 both | 48703827968 with both VMs and fast | |
| the VMs with their stacks idle | Vault MemAvailable 9971449856: Docling 1.101GiB, Open WebUI 978.2MiB, nginx 12.42MiB; Studio 9844072448: Docling 1.116GiB, Open WebUI 1.058GiB, SearXNG 103.1MiB, nginx 11.25MiB, Valkey 4.754MiB | | |
| deep-moe's known answer beside the VMs | pass in 73.436 s; MemAvailable 13081219072 while loaded; VmRSS 72176529408 | pass in 68.488 s; 13023416320; 72387723264 | 62.528 s |
| fast's known answer | pass in 15.941 s; MemAvailable 50777513984 after | 16.114 s; 50948259840 | 16.298 s |
| the two small servers after the chunk, VmRSS | 1747628032 and 1747300352 | | 1041895424 and 1014591488 after one request each (row `t04_small_servers_mem`) |
| cell 4 tg128, tok/s | 11.16 ± 0.02 | 11.31 ± 0.01 | 11.34 ± 0.05 |
| cell 4 pp512, tok/s | 33.58 ± 0.33 | 33.53 ± 0.92 | 34.14 ± 0.02 |
| cell 4 after a conversion was handed to the Vault's Docling | tg128 11.13 ± 0.08, pp512 33.94 ± 0.32 | | |
| the conversion (40 pages) | success, at most 189.9 s from its start | | |

The conversion: `convert/start` handed the 40-page task to the Vault's Docling just before `cell/4-converting` began (06:06:23 UTC); `convert/wait`, which polls only after the cell (06:09:29), found it done at its first poll. So 189.9 s is an upper bound of its duration, and its one memory sample (the Vault's MemAvailable 9587331072, Docling 1.424GiB) was taken after it, although `measurements.txt` labels it "while Docling converted"; whether the conversion ran through the whole cell of 186 s the record does not show.

## The reboot

```
-> box/reboot (writing:reboot)
-> wait/unlock (read-only)
the initramfs answers with ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q, the key phase 03 reported.
Max: unlock the box from your own terminal now, then run --resume
driver exit 4
```

The reboot was sent at 06:11:22 UTC, the initramfs answered at 06:12:18 (`wait-unlock.txt`: `Server host key: ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q`). Asked "Have you unlocked the box from your terminal?", Max answered "Unlocked, resume" (block 11 ended with "cryptsetup: dm_crypt-0 set up successfully", block 10 answered SUDO_OK).

```
-> wait/lan (read-only)
-> wait/stacks (read-only)
-> probe/after-boot-containers-vault (read-only)
-> probe/after-boot-containers-studio (read-only)
-> probe/after-boot-login-vault (writing:requests)
-> probe/after-boot-login-studio (writing:requests)
-> probe/after-boot-chat-vault (writing:requests)
-> probe/after-boot-chat-studio (writing:requests)
-> probe/after-boot-ports (read-only)
-> probe/after-boot-vault (read-only)
-> probe/after-boot-analyze (read-only)
stopped after probe/after-boot-analyze (--through)
driver exit 0
```

then, after `1f446e0` (R18):

```
-> upload/tree-r18 (writing:upload)
-> probe/tree-r18 (read-only)
-> probe/look-journal-r18 (read-only)
stopped after probe/look-journal-r18 (--through)
driver exit 0
-> probe/final-state (read-only)
-> local/record (writing:repo)
all steps done
driver exit 0
```

The box answered on the LAN at 06:23:43 (`wait/lan`); `wait/stacks` found every service of both projects running, healthy where it has a check, after 1.7 s; the containers kept the creation times of the first run (2026-11-22 00:40:27 to 00:40:28 UTC in the Vault, 00:41:01 in the Studio), so they were restarted, not made anew. The boot (`probe-after-boot-analyze.txt`): 3.502 s to userspace and 5min 52.443s in the kernel with the wait for the passphrase; the critical chain `graphical.target` after `multi-user.target` after `symbiont-llm-embed.service`, no unit of this task in it.

## Changes during the run

- `f72f7db` (before the run): the read-only step `probe/chunk-cl100k` added to the approved list, named to Max before it ran.
- R16: `aa17ae0` (D92: `PROFILE_FUNCTION_CALLING = "legacy"` beside `params.system`, written and read back, compared by `check()`), `dd9ac9e` (part 4b: `upload/tree-d92` and `probe/tree-d92` repeated and named, the readings C1 to C3, `dry/d92` as the guard against phase 01's upgrade, `run/d92`, the readings after it, Max's step again, `local/max-report` after it, C2 once more), `e69a82a` (its records).
- R18: `1f446e0` (part 7b: `upload/tree-r18` and `probe/tree-r18` repeated and named to Max before they ran, `probe/look-journal-r18` named by R18; the box side's `look-journal` gains `--until`, `--previous-boot` and the per-task reading).
- The tree on the box: `f72f7db` for parts 1 to 4, `dd9ac9e` for parts 4b to 7, `1f446e0` for parts 7b and 8; `bootstrap.sh` is equal in all three; the installer's code (`installer/symbiont_install/`) differs between them only in `stacks.py` and `stack_webui.py` (D92 and the usage action, from `dd9ac9e` on); the rest of the difference is tests and the driver.
- No wait ran out and no step hung, before or after D96 (merged into the branch as `8bb6c3a`). The approved rule that a disturbed cell runs once more did not come into play: both cells ran once.

## Changed tests (file, test, old, new, what moved it)

Items 1 to 3 replace the seven made-up values of the T05 review's finding 3, which lay outside the documentation ranges (D84); the old values stand in `803eb66`'s diff and are not repeated here.

1. `installer/tests/test_dev_install_t05.py`, `RedactionTest.test_the_engines_stamp_stays_and_an_address_beside_it_goes`: three addresses, now `198.51.100.202` (2), `198.51.100.201` (6) and `203.0.113.200` (2).
2. `installer/tests/test_p06_kvm.py`: `test_a_config_with_another_lan_subnet_changes_no_network`, the subnet now `198.51.100.0/24`; `test_a_network_defined_otherwise_stops`, the hardware address now `00:00:5e:00:53:09`.
3. `installer/tests/test_kvm.py`: the module constant `DUMPED_VAULT`, its hardware address now `00:00:5e:00:53:00`, and `test_each_verdict_fails_alone`, now `00:00:5e:00:53:09` and `00:00:5e:00:53:02`; the two `VM_MACS` values stay.
4. `installer/tests/test_cli.py`, `CliTest.test_placeholder_phase_fails_with_state_entry`: phase 07, "implemented in S6", `07_vm_stacks`; now phase 09, "implemented in S7", `09_security` (D79; `90ae7a8`).
5. `installer/tests/test_cli.py`, `CliTest.test_all_stops_at_the_first_failing_phase`: `07_vm_stacks` and `08_portforward` join the done list, `events[:7]` to `events[:9]`, `{"07_vm_stacks"}` to `{"09_security"}`.
6. `installer/tests/test_cli.py`, `CliTest.test_dry_run_writes_nothing`: `--phase 07` to `--phase 09`.
7. `installer/tests/test_phase_base.py`, `RegistryTest.test_placeholders_name_their_session`: `all_phases()[7:]` to `[9:]` and its comment.
8. Not named by the plan: `installer/tests/test_dev_install_t04.py`, `ListTest.test_list_with_and_without_the_task`: it asserted that `--list` ends with T05's list; it now asserts T05's list and T06's after it (`f72f7db`, named in its message).
9. Not named by the plan, a test of this task: `installer/tests/test_dev_install_t06.py`, the module's `FILLED` gains `SINCE` for the new placeholder `@SINCE@` (`dd9ac9e`).

New: `test_t06_templates.py` 38, `test_stacks.py` 23, `test_p07_vm_stacks.py` 35, `test_p08_portforward.py` 8, `test_dev_install_t06.py` 34; 138 in all. `test_check_compose.py` and the engine's tests did not change.

## Reported for the thread, not decided

The session's section of `docs/decision_log.md` (2026-11-21 to 2026-11-22) holds them with their outputs: (1) D90's chunk is 2358 `cl100k_base` tokens, about twice a chunk of 1024, and both servers passed it; (2) Tether's route 200 in the Studio; (3) SearXNG did not register wikipedia, wikidata and openstreetmap without a contact address, none invented; (4) the compose files mount the stack's files and read the environment files by paths relative to the project's directory (`./nginx.conf` and so on, resolved in `/opt/symbiont/stack`), where the plan's section 6.5 wrote them absolute, so that `scripts/check-compose.py` resolves them in its scratch directory; (5) the Studio's SearXNG server stands in its own template, `stack/nginx-search.conf.tmpl`; (6) C11: a request of the Vault reused 120 tokens that a request of the Studio had left in the shared slots (R17, R18); (7) the first look's request of 7447 tokens and C1's three busy tasks are the facts behind F of R16, which this pull request does not change (D93, D94); the conversion's bound above.

qc §I's pattern check over `git diff origin/main` (`e37d7bf`) prints these lines, each a placeholder, a name or code: `installer/symbiont_install/templates/stack/webui-environment.tmpl` `WEBUI_SECRET_KEY={{ session_secret }}`; `installer/symbiont_install/stacks.py` the docstring that names `WEBUI_SECRET_KEY` among the environment file's variables, and the list of the environment file's keys; `installer/tests/test_t06_templates.py` the assertion that the environment file holds `WEBUI_SECRET_KEY` with the made-up session secret, and the assertion that SearXNG's settings hold no `secret_key`; and three code lines where `password:` ends a condition or annotates a name (`phases/p07_vm_stacks.py`'s check of the password for line breaks, `installer/tests/test_p07_vm_stacks.py`'s `fake_crypt(password: str, ...)` and `self.password: str | None`). The name check prints nothing. The scanner's generic rule, emulated over every commit's diff and the drafted body: 0 candidates.

## Files

Touched: `CHANGELOG.md`, `THIRD_PARTY.md`, `docs/STATUS.md`, `docs/TASKS.md`, `docs/architecture.md`, `docs/decision_log.md`, `docs/reference.md` ([traced] rows only), `docs/runs/2026-11-22_T06/` (117 files), `installer/symbiont_install/defaults.py` (D80's section only), `stacks.py`, `stack_vm.py` and `stack_webui.py` (new), `phases/p07_vm_stacks.py`, `phases/p08_portforward.py`, `templates/README.md`, `templates/stack/` (11 new), `templates/portforward/` (2 new), `installer/tests/` (the nine changed tests above and the five new files), `scripts/README.md`, `scripts/check-compose.py`, `scripts/dev_install.py`.

Untouched, empty diff against `main` (`e37d7bf`): `installer/symbiont_install/models.json`, the preset template and every template of `engine/`, `engine.py`, `phases/p00_preflight.py` to `phases/p06_kvm.py` with the templates of `libvirt/`, `kvm/`, `vm/` and `nftables/`, `templates.py`, `config.py`, `requirements-dev.txt`, `.gitleaksignore`, `.github/`, `.claude/`, `CLAUDE.md`, `docs/spec.md`, `docs/qc_checklist.md`, `docs/sync_addenda/`, `installer/tests/fixtures/`, every earlier run folder, `docs/handoffs/`, `docs/prompts/`.

## Secrets

The engine's key came from its file on the host into both VMs on standard input and stood on no command line, in no output and in no record; only verdicts about it left the VMs. The dev config's admin password was never fetched or printed; nginx's hash was made on the box from standard input, and its salt was masked before the command ran; the record holds the users file's stat line, not its content. The session secrets of both Open WebUI instances and SearXNG's secret were made on the box and never fetched; every Open WebUI token stayed inside the in-container script. The host's login key into the VMs stayed on the box; only `stat` touched the secret files. The disk passphrase did not pass through the session: Max unlocked from his own terminal. No output file name carries a keyword of the scanner, and `.gitleaksignore` is unchanged.

🤖 Generated with [Claude Code](https://claude.com/claude-code)

