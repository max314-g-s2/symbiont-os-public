T04 of `docs/TASKS.md`, bound by `docs/handoffs/handoff_2026-11-20_T04.md`: installer phases 04 (engine) and 05 (models), the dev driver's T04 list, the run on the K9 with the eight cells and one reboot unlocked by Max over SSH. The plan was approved after round 1 of the T04 thread's review (R1 to R9, A1 to A5). The expectations file was not opened.

- Phase 04: `auto` resolved after phase 01's packages (vulkan on the K9); `libgomp1` after a simulation; the pinned archive of b12359 (`b1b770d`) by size and sha256; the version read as the engine's account; the key made per install (root 0600) and masked from the moment it is read or made; nine units checked with `systemd-analyze verify --recursive-errors=one` before install; the router and its socket enabled.
- The engine (D68, D69): the router `symbiont-llm.service` (`--models-preset`, `--models-max 1`, no model option), `symbiont-llm-embed.service` and `symbiont-llm-rerank.service`, each with `PrivateNetwork=yes` in a namespace of its own shared only with its `systemd-socket-proxyd` service; sockets on `127.0.0.1` 8081, 8082, 8083; the key as a systemd credential; the sandbox as one table in `engine.py`.
- Phase 05: the default lineup of D71, resumable downloads with sha256 and a record of verified files, the preset INI of D69, the known-answer checks, the embedding and rerank checks.
- `defaults.py`: the 25 names of D70 approved by name; `ENGINE_CPU_FLASH_ATTN` moved to `off` by the eight cells (commit `bddf88c`). The config schema changes in one thing: `sycl` leaves `backend`. `models.json` untouched; no dependency pin; no decision number.
- Tests: 589 passed (364 subtests), 451 at `main` plus 138; `ruff check .` and `ruff format --check .` clean; shellcheck and the compose render clean. At `5a0d475` the 589 held in the dev qube only: CI gave 1 failed, 588 passed, because `test_dry_run_writes_nothing` still ran phase 04, whose dry run detects the machine's GPU (D62); `bb91923` moves it to phase 06, and `ff398f9` ignores the two gitleaks false positives under D74 (`.gitleaksignore`).

## Acceptance (the handoff's items)

| # | item | result |
|---|---|---|
| 1 | pytest green, the count 451 plus the new tests, `test_literals` green | 589 passed (364 subtests) in the dev qube under Python 3.12.16; `test_literals` among them |
| 2 | `ruff check .` and `ruff format --check .` clean | clean ("All checks passed!", "145 files already formatted") |
| 3 | every template of phases 04 and 05 has a test that renders and checks it | the seven templates of `engine/` in `test_t04_templates.py`, with a test that every `engine/` template is named there |
| 4 | `/v1/models` through the proxied port: 200 with the key, 401 without and with a wrong key | 200, 401, 401 at phase 04's verify, at `probe/status`, after the cells and after the reboot; 8082 and 8083 the same |
| 5 | no engine port accepts a connection from the host's namespace except through the proxy's sockets (D68) | `probe-engine-ns.txt` and `probe-after-boot-ns.txt`: `accepted` empty; three engine namespaces, each equal to its proxy's, none the host's |
| 6 | each default entry answers its known-answer request | fast-vision, deep, deep-moe, fast: "Paris"; embedding 1024 dimensions; reranker top score at index 0 |
| 7 | `--phase all`: 00 to 05 done or in place, stops at 06 "not implemented yet"; a further invocation: 04 and 05 in place, no byte fetched | `run/all`: 00 done, 01 to 03 in place, 04 and 05 done, 06 "not implemented yet (phase 06_kvm is implemented in S5)"; `run/all-again`: 04 and 05 "already in place, nothing to do", 0 bytes, the archive not fetched, the key file's stat line unchanged |
| 8 | after a reboot and Max's unlock, `/v1/models` 200 with the key without a step of the installer | `probe-after-boot-status.txt`: 200 with the key, 401 without and with a wrong key; six units active and enabled |
| 9 | the eight cells recorded with their raw files; the three lineup cells beside T02's values | `cell-1.json` to `cell-8.json` with their stderr; `cells.txt`; the table below |
| 10 | the loader refuses `backend: sycl`; an empty `models` list selects the six default entries | `test_config.py` `BackendAndModelsTest`; `test_manifest.py`; on the box the dev config without `models` selected the six (`run-all.progress.txt`) |
| 11 | this body lists every on-box command with its mark and exit code, the packages with versions, the status codes, the known-answer table, the changed tests, the touched files and the untouched list | the sections below |

## On the box

2026-11-20, 15:49:53 to 22:12:07 UTC, 95 records in `docs/runs/2026-11-20_T04/commands.jsonl` (46 read-only, 49 writing; `diag/sandbox` skipped, its condition did not arise). The wait for Max's unlock lies between 16:53:03 and 22:12:03. Every command is a step of the committed list (`scripts/dev_install.py --list --task T04`); no step was added after the approval. The tree went up twice: `56de122` for `run/all` up to the cells, `bddf88c` for `run/05` and after. Every output after the key existed went through the box side, which masks the key before an output leaves the box; only `stat` touched the key file. The dev config was neither fetched nor printed.

<details><summary>The 95 records of <code>docs/runs/2026-11-20_T04/commands.jsonl</code>: time (UTC), label, mark, path, exit code, command</summary>

1. 15:49:53 `probe/connect` read-only, lan, exit 0: `true`
2. 15:49:53 `probe/id` read-only, lan, exit 0: `id`
3. 15:49:53 `probe/hostname` read-only, lan, exit 0: `hostname`
4. 15:49:54 `probe/router-side` read-only, router, exit 0: `true`
5. 15:49:54 `probe/uname` read-only, lan, exit 0: `uname -r`
6. 15:49:54 `probe/packages` read-only, lan, exit 1: `dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\n' libgomp1 linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools systemd util-linux python3`
7. 15:49:55 `probe/sim-gomp` read-only, lan, exit 0: `apt-get -s install libgomp1`
8. 15:49:55 `probe/sim-upgrade` read-only, lan, exit 0: `apt-get -s upgrade --with-new-pkgs`
9. 15:49:55 `probe/df` read-only, lan, exit 0: `df -B1 -T /`
10. 15:49:56 `probe/meminfo` read-only, lan, exit 0: `grep -E '^(MemTotal|MemAvailable):' /proc/meminfo`
11. 15:49:56 `probe/governor` read-only, lan, exit 0: `cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c`
12. 15:49:56 `probe/listening` read-only, lan, exit 0: `sudo -n ss -tlnpH`
13. 15:49:56 `probe/services` read-only, lan, exit 0: `systemctl is-active dnsmasq unbound nftables`
14. 15:49:56 `probe/timers` read-only, lan, exit 0: `systemctl list-timers --all --no-pager`
15. 15:49:57 `probe/vulkan-engine` read-only, lan, exit 0: `sudo -n runuser -u symbiont-llm -- vulkaninfo --summary`
16. 15:49:57 `probe/dev-config` read-only, lan, exit 0: `sudo -n stat -c '%a %U:%G %s' /opt/symbiont/config.json`
17. 15:49:57 `probe/engine-absent` read-only, lan, exit 2: `ls -d /opt/symbiont-llm /srv/symbiont /etc/symbiont /var/cache/symbiont-llm`
18. 15:49:57 `probe/state` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box show state`
19. 15:50:14 `upload/tree` writing:upload, lan, exit 0: `sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive 56de12215cc8df8a3dbf3b40bf100ee73e9c7417 bootstrap.sh installer scripts/dev_install.py)`
20. 15:50:14 `probe/tree` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest`
21. 15:50:16 `dry/preflight` read-only, lan, exit 0: `sudo -n /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase preflight --dry-run`
22. 15:50:31 `run/all` writing:install, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-install-t04-all-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all`
23. 16:11:32 `run/all` writing:install, lan, exit 1: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t04-all-1`
24. 16:12:13 `local/known-answers` writing:repo, local, exit 0: `known-answers`
25. 16:12:13 `probe/stack` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "dpkg-query -W -f='\${Package} \${Version}\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1; uname -r"`
26. 16:12:13 `probe/units` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat.service symbiont-llm-proxy-embed.service symbiont-llm-proxy-rerank.service; systemctl is-enabled symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket'`
27. 16:12:14 `probe/unit-files` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- systemctl cat symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat.service symbiont-llm-proxy-embed.service symbiont-llm-proxy-rerank.service`
28. 16:12:14 `probe/host-listeners` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- ss -tlnpH`
29. 16:12:14 `probe/engine-ns` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine probe`
30. 16:12:15 `probe/status` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status`
31. 16:12:15 `probe/models` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'ls -l --time-style=+%s /srv/symbiont/models; cat /var/lib/symbiont/model-files.json'`
32. 16:12:15 `probe/preset` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- cat /etc/symbiont/engine/presets.ini`
33. 16:12:15 `probe/memory` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine memory`
34. 16:12:16 `probe/engine-journal` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- journalctl -u symbiont-llm.service -u symbiont-llm-embed.service -u symbiont-llm-rerank.service -u symbiont-llm-proxy-chat.service -u symbiont-llm-proxy-embed.service -u symbiont-llm-proxy-rerank.service --since '2026-11-20 15:50:31 UTC' -o short-iso-precise --no-pager`
35. 16:12:16 `diag/sandbox` writing:diag, lan, exit none, skipped: DIAG not set: `@B@ engine diag-sandbox`
36. 16:13:22 `probe/key-before` read-only, lan, exit 0: `sudo -n stat -c '%i %Y %a %U:%G' /etc/symbiont/secrets/engine-api-key`
37. 16:13:22 `run/all-again` writing:install, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-install-t04-all-again-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase all`
38. 16:13:54 `run/all-again` writing:install, lan, exit 1: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t04-all-again-1`
39. 16:13:54 `probe/key-after` read-only, lan, exit 0: `sudo -n stat -c '%i %Y %a %U:%G' /etc/symbiont/secrets/engine-api-key`
40. 16:13:54 `probe/models-again` read-only, lan, exit 0: `ls -l --time-style=+%s /srv/symbiont/models`
41. 16:14:23 `cells/stop` writing:engine, lan, exit 0: `sudo -n systemctl stop symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm-proxy-chat.service symbiont-llm-proxy-embed.service symbiont-llm-proxy-rerank.service symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service`
42. 16:14:24 `probe/cells-before` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'`
43. 16:14:24 `cells/dir` writing:cells, lan, exit 0: `sudo -n install -d -m 0700 /var/lib/symbiont/t04-cells`
44. 16:14:24 `cell/1` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
45. 16:14:24 `cell/1` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-1-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-1-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-1-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/Qwen3.6-35B-A3B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -ngl 99 -fa 0 -d 0,4096`
46. 16:16:28 `cell/1` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
47. 16:16:28 `cell/1` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-1-1`
48. 16:16:28 `cell/2` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
49. 16:16:28 `cell/2` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-2-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-2-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-2-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/Qwen3.8-27B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -ngl 99 -fa 0 -d 0`
50. 16:19:49 `cell/2` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
51. 16:19:49 `cell/2` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-2-1`
52. 16:19:49 `cell/3` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
53. 16:19:49 `cell/3` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-3-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-3-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-3-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 1 -d 0,4096`
54. 16:26:00 `cell/3` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
55. 16:26:00 `cell/3` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-3-1`
56. 16:26:00 `cell/4` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
57. 16:26:00 `cell/4` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-4-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-4-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-4-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gpt-oss-120b-MXFP4.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 0 -d 0,4096`
58. 16:32:57 `cell/4` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
59. 16:32:57 `cell/4` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-4-1`
60. 16:32:57 `cell/5` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
61. 16:32:58 `cell/5` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-5-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-5-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-5-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gemma-4-26B-A4B-it-Q4_0.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 1 -d 0,4096`
62. 16:36:34 `cell/5` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
63. 16:36:34 `cell/5` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-5-1`
64. 16:36:34 `cell/6` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
65. 16:36:34 `cell/6` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-6-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-6-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-6-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/gemma-4-26B-A4B-it-Q4_0.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 0 -d 0,4096`
66. 16:40:11 `cell/6` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
67. 16:40:11 `cell/6` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-6-1`
68. 16:40:11 `cell/7` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
69. 16:40:11 `cell/7` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-7-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-7-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-7-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/Qwen3.6-35B-A3B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 1 -d 0`
70. 16:41:44 `cell/7` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
71. 16:41:44 `cell/7` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-7-1`
72. 16:41:45 `cell/8` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
73. 16:41:45 `cell/8` writing:cells, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-t04-cell-8-1 -p RemainAfterExit=yes --uid=symbiont-llm --gid=symbiont-llm -p SupplementaryGroups=render -p SupplementaryGroups=video -p StandardOutput=file:/var/lib/symbiont/t04-cells/cell-8-1.json -p StandardError=file:/var/lib/symbiont/t04-cells/cell-8-1.stderr -E XDG_CACHE_HOME=/var/cache/symbiont-llm -E LC_ALL=C /opt/symbiont-llm/vulkan/llama-b12359/llama-bench -m /srv/symbiont/models/Qwen3.8-27B-Q4_K_M.gguf -p 512 -n 128 -r 3 -o json -dev none -t 14 -fa 1 -d 0`
74. 16:47:41 `cell/8` writing:cells, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active apt-daily.service apt-daily-upgrade.service fwupd-refresh.service man-db.service logrotate.service e2scrub_all.service dpkg-db-backup.service motd-news.service update-notifier-download.service; cat /proc/loadavg'`
75. 16:47:41 `cell/8` writing:cells, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-t04-cell-8-1`
76. 16:47:41 `cells/clean` writing:cells, lan, exit 0: `sudo -n rm -r /var/lib/symbiont/t04-cells`
77. 16:47:41 `probe/cells-after` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor | sort | uniq -c; ss -tlnH; grep MemAvailable /proc/meminfo'`
78. 16:47:43 `cells/start` writing:engine, lan, exit 0: `sudo -n systemctl start symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service`
79. 16:47:44 `probe/status-after-cells` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status`
80. 16:47:44 `local/cells` writing:repo, local, exit 0: `cells`
81. 16:50:07 `upload/tree-2` writing:upload, lan, exit 0: `sudo -n sh -c 'install -d -m 0700 /opt/symbiont && rm -rf /opt/symbiont/tree.new && install -d -m 0700 /opt/symbiont/tree.new && tar -x --no-same-owner -C /opt/symbiont/tree.new -f - && rm -rf /opt/symbiont/tree && mv /opt/symbiont/tree.new /opt/symbiont/tree'  (stdin: git archive bddf88c68b64bd7bf892786717fb00bfb9a7f61c bootstrap.sh installer scripts/dev_install.py)`
82. 16:50:07 `probe/tree-2` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box tree-digest`
83. 16:50:07 `run/05` writing:install, lan, exit 0, started: `sudo -n systemd-run --quiet --unit=symbiont-install-t04-05-1 -p RemainAfterExit=yes /opt/symbiont/tree/bootstrap.sh --config /opt/symbiont/config.json --phase 05`
84. 16:52:12 `run/05` writing:install, lan, exit 0: `systemctl show -p ActiveState -p SubState -p ExecMainStatus symbiont-install-t04-05-1`
85. 16:52:38 `box/reboot` writing:reboot, lan, exit 0: `sudo -n systemctl reboot`
86. 16:53:03 `wait/unlock` read-only, unlock, exit 255: `ssh -v -o BatchMode=yes -o ConnectTimeout=5 -o PreferredAuthentications=none '<unlock alias>' true`
87. 22:12:03 `wait/lan` read-only, lan, exit 0: `true`
88. 22:12:04 `probe/after-boot-units` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket; systemctl is-enabled symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket'`
89. 22:12:04 `probe/after-boot-status` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine status`
90. 22:12:06 `probe/after-boot-first` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine first-answer`
91. 22:12:06 `probe/after-boot-memory` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine memory`
92. 22:12:06 `probe/after-boot-blame` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c 'systemd-analyze; systemd-analyze blame --no-pager'`
93. 22:12:07 `probe/after-boot-ns` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box engine probe`
94. 22:12:07 `probe/final-state` read-only, lan, exit 0: `sudo -n python3 -I /opt/symbiont/tree/scripts/dev_install.py box run -- sh -c "dpkg-query -W -f='\${Package} \${Version}\n' mesa-vulkan-drivers libvulkan1 systemd linux-generic-hwe-24.04 libgomp1; uname -r; df -B1 -T /; du -sb /opt/symbiont-llm /srv/symbiont/models /var/cache/symbiont-llm; systemctl is-active symbiont-llm.service symbiont-llm-embed.service symbiont-llm-rerank.service symbiont-llm-proxy-chat.socket symbiont-llm-proxy-embed.socket symbiont-llm-proxy-rerank.socket"`
95. 22:12:07 `local/record` writing:repo, local, exit 0: `record`

</details>

Exit codes that are not 0 and are expected: `probe/packages` 1 (libgomp1 not installed yet, D56); `probe/engine-absent` 2 (none of the four paths existed); `run/all` and `run/all-again` 1 (they stop at phase 06, "not implemented yet"); `wait/unlock` 255 (`PreferredAuthentications=none` ends every attempt; the step reads the host key).

## Packages installed

| phase | package | version |
|---|---|---|
| 04 | libgomp1 | 14.2.0-4ubuntu2~24.04.1 |

Nothing else: phase 01 found nothing to do (`probe-sim-upgrade.txt`: "0 upgraded, 0 newly installed, 0 to remove and 11 not upgraded", the 11 being systemd packages Ubuntu holds back for phasing), and phases 02, 03 and 05 install nothing. The simulation `apt-get -s install libgomp1` removed nothing. The archive: `llama-b12359-bin-ubuntu-vulkan-x64.tar.gz`, 36153377 bytes, sha256 `19b60f00395a3f4954e46a5037695bc1d843404fc9d3124f82a612ecd8fbe9f0`, as pinned (D52).

## Status codes

| when | port | /health | /v1/models without the key | with a wrong key | with the key |
|---|---|---|---|---|---|
| phase 04 verify | 8081 | 200 | 401 | 401 | 200 |
| phase 05 verify | 8082 | not read (the unit's start condition waits for it) | 401 | 401 | 200 |
| phase 05 verify | 8083 | not read (the same) | 401 | 401 | 200 |
| `probe/status` | 8081, 8082, 8083 | 200 | 401 | 401 | 200 |
| `probe/status-after-cells` | 8081, 8082, 8083 | 200 | 401 | 401 | 200 |
| `run/05` verify | 8082, 8083 | not read (the same) | 401 | 401 | 200 |
| `probe/after-boot-status` | 8081, 8082, 8083 | 200 | 401 | 401 | 200 |

`GET /models` with the key: 200, the four chat entries with `fast` loaded and the others unloaded; no `memory` field, as R8 expects. Inside the router's namespace the instance port answers `/v1/models` 200 without the key (`probe-engine-ns.txt`, `probe-after-boot-ns.txt`); from the host's namespace it refuses.

## Known answers

T02's prompt 1 ("What is the capital of France? Answer with the city name only."), judge `\bparis\b`, temperature 0, seed 42, 256 tokens, `reasoning_budget_tokens: 0`, limit 360 s, in the order asked (`known-answers.txt`, `run-05.progress.txt`):

| entry | place | `run/all` status, reply, seconds | instance VmRSS | DRM total | `run/05` reply, seconds |
|---|---|---|---|---|---|
| fast-vision | CPU | 200, "Paris", 27.238 | 29723594752 | 0 | "Paris", 15.15 |
| deep | GPU | 200, "Paris", 17.2 | 397942784 | 20795592 KiB | "Paris", 16.302 |
| deep-moe | CPU | 200, "Paris", 62.528 | 98043817984 | 0 | "Paris", 68.468 |
| fast | GPU | 200, "Paris", 16.298 | 304705536 | 20998160 KiB | "Paris", 16.812 |

The embedding (`POST /v1/embeddings`, "the capital of France"): 200, one vector of 1024 finite numbers. The rerank (`POST /v1/rerank`, T02's three documents): 200, scores 0.9979138374328613, 0.00015957484720274806, 1.604841418156866e-05, index 0 highest. After the boot fast answered "Paris" again (`probe-after-boot-first.txt`).

## The eight cells beside T02's values

`llama-bench` of the installed build, three repetitions, tok/s mean ± sd (`cells.txt`, raw `cell-<n>.json` and `cell-<n>.stderr.txt`); the governor `performance` on all 18 CPUs before and after; no background service active before or after any cell, so no cell ran twice. The GPU cells ran with `devices` auto and `n_gpu_layers` 99, the CPU cells with `devices` none and 14 threads (R7).

| cell | entry | device, flash attention | depth | pp512 | tg128 | T02 pp512 | T02 tg128 |
|---|---|---|---|---|---|---|---|
| 1 | fast | GPU, off | 0 | 214.19 ± 1.07 | 13.57 ± 0.01 | 214.06 ± 0.78 | 13.52 ± 0.02 |
| 1 | fast | GPU, off | 4096 | 175.10 ± 0.18 | 12.83 ± 0.10 | | |
| 2 | deep | GPU, off | 0 | 56.56 ± 0.01 | 2.58 ± 0.26 | 56.91 ± 0.02 | 2.58 ± 0.28 |
| 3 | deep-moe | CPU, on | 0 | 38.64 ± 0.24 | 12.11 ± 0.10 | 37.30 ± 0.86 | 12.07 ± 0.05 |
| 3 | deep-moe | CPU, on | 4096 | 32.78 ± 0.14 | 9.51 ± 0.06 | | |
| 4 | deep-moe | CPU, off | 0 | 34.14 ± 0.02 | 11.34 ± 0.05 | | |
| 4 | deep-moe | CPU, off | 4096 | 26.88 ± 0.17 | 9.55 ± 0.06 | | |
| 5 | fast-vision | CPU, on | 0 | 70.74 ± 0.04 | 14.95 ± 0.05 | | |
| 5 | fast-vision | CPU, on | 4096 | 55.12 ± 0.36 | 11.27 ± 0.05 | | |
| 6 | fast-vision | CPU, off | 0 | 66.60 ± 0.52 | 14.42 ± 0.09 | | |
| 6 | fast-vision | CPU, off | 4096 | 51.81 ± 0.15 | 12.50 ± 0.06 | | |
| 7 | fast | CPU, on | 0 | 63.32 ± 0.32 | 12.15 ± 0.07 | 62.36 ± 0.18 | 12.16 ± 0.07 |
| 8 | deep | CPU, on | 0 | 11.18 ± 0.07 | 2.48 ± 0.11 | 11.11 ± 0.09 | 2.43 ± 0.17 |

The three lineup cells are 1 (fast on the GPU), 2 (deep on the GPU) and 4 (deep-moe on the CPU under the state the presets now take). T02 measured under `powersave`, T04 under `performance` (D65).

- The flash-attention rule at depth 4096: deep-moe a tie (9.51 ± 0.06 on, 9.55 ± 0.06 off), fast-vision off (12.50 ± 0.06 against 11.27 ± 0.05); two different verdicts give off. A difference under the sum of the two standard deviations is a tie, about 1.7 to 2.4 standard errors of the difference at three repetitions. The default changed in its own commit, `bddf88c`, with its test, before `upload/tree-2`; `run/05` then changed the preset only and fetched 0 bytes. The lineup's rate of deep-moe is cell 4's tg128 at depth 0, 11.34 ± 0.05.
- D50 read again under the shipped governor: fast GPU 13.57 ± 0.01 against CPU 12.15 ± 0.07, deep GPU 2.58 ± 0.26 against CPU 2.48 ± 0.11: no finding.
- The stack (R4): the cells and the boot after them ran on mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5 and kernel `7.0.0-43-generic` (`probe-stack.txt`, `probe-final-state.txt`), the versions T02 measured on.

## The reboot

The driver's output at the reboot (exit 4, by design: it stops for Max):

```
-> box/reboot (writing:reboot)
-> wait/unlock (read-only)
the initramfs answers with ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q, the key phase 03 reported.
Max: unlock the box from your own terminal now, then run --resume
exit=4
```

`wait-unlock.txt`: `Server host key: ssh-ed25519 SHA256:ArYKNDB82XifaXyr7YNudSLwbZbDpU7uEBKY4U0l18Q`. Max unlocked from his own terminal (block 11 of `docs/dev_link.md`); asked "Have you unlocked the box from your terminal?", he answered "Unlocked, resume". The resumed driver:

```
-> wait/lan (read-only)
-> probe/after-boot-units (read-only)
-> probe/after-boot-status (read-only)
-> probe/after-boot-first (read-only)
-> probe/after-boot-memory (read-only)
-> probe/after-boot-blame (read-only)
-> probe/after-boot-ns (read-only)
-> probe/final-state (read-only)
-> local/record (writing:repo)
stopped after local/record (--through)
exit=0
```

After the boot, with no step of the installer: `symbiont-llm.service`, `symbiont-llm-embed.service`, `symbiont-llm-rerank.service` and their three sockets active and enabled; the codes above. fast's instance logged "model loaded" 13.196 s after the router's start (`server_run_i: model loaded`). The reply came 61.624 s after the router's start, a span that includes the time from the unlock to the driver's resume. Its weights sit on the GPU: VmRSS 276500480, `drm-total-system0` 20998160 KiB (`probe-after-boot-memory.txt`; the rule of 3.5 gives no diagnosis). `systemd-analyze`: 3.236 s to userspace; the kernel's 5h 18min 11.076s includes the wait for the passphrase. Blame: `symbiont-llm-embed.service` 1.653 s, `symbiont-llm-rerank.service` 1.650 s, `symbiont-llm.service` 646 ms.

## Changed tests

New files: `test_manifest.py`, `test_engine.py`, `test_download.py`, `test_t04_templates.py`, `test_p04_engine.py`, `test_p05_models.py`, `test_dev_install_t04.py`. Changed existing files:

| file | test | old | new | reason |
|---|---|---|---|---|
| `test_preflight.py` | `EvaluateChecksTest.test_gpu_is_advisory_unless_a_backend_is_named` | `config(backend="sycl")` gives pass with an Intel GPU | `config(backend="vulkan")` gives pass | D50: the loader refuses `sycl` |
| `test_config.py` | `ParseConfigTest.test_optional_values_are_accepted` | `models=["fast-default"]` | `models=["fast"]` | D71: names are checked against the manifest, which has no `fast-default` |
| `test_config.py` | new class `BackendAndModelsTest` | none | `sycl` refused with its message; the four backends load; absent and empty `models`; an unknown name; a repeated name loads (A4) | acceptance 10 |
| `test_hw_parsers.py` | `CpuinfoTest.test_k9` and two new tests | logical CPUs only | plus `physical_cores` 14 and `"core ids"`; without core ids the logical count stands in; two sockets counted apart | D50, one thread per physical core |
| `test_cli.py` | `test_placeholder_phase_fails_with_state_entry` | phase 04, "implemented in S4" | phase 06, "implemented in S5" | phase 04 is no longer a placeholder; running it would have run real GPU detection on the test machine (D62) |
| `test_cli.py` | `test_all_stops_at_the_first_failing_phase` | 00 to 03 recorded done, stops at 04 | 00 to 05 recorded done, stops at 06 | the same |
| `test_cli.py` | `test_dry_run_writes_nothing` | `--phase 04 --dry-run`, exit 1 expected | `--phase 06 --dry-run`, the three assertions unchanged | phase 04's dry run detects the machine's GPU, so the verdict depended on the machine (D62): exit 0 on CI's runner, exit 1 in the dev qube; fixed in `bb91923` |
| `test_phase_base.py` | `RegistryTest.test_placeholders_name_their_session` | `all_phases()[4:]` | `all_phases()[6:]` | phases 04 and 05 are implemented |
| `test_dev_install.py` | `DriverCase.driver()` | no task | `task="T03"` | the driver takes a task; nothing else changed |

`helpers.py`: `phase_host` and `phase_context` take `urlopen` and `connect`; one shared `Redactor`; `FakeResponse` and `FakeWeb` for the download source and the engine. No fixture changed. No test was deleted, skipped or marked as expected to fail. No test uses the network, starts `llama-server` or reads the wall clock (D62).

## Touched files

- `installer/symbiont_install/`: `config.py` (sycl, the models rule), `defaults.py` (the D70 names only), `hw.py` (physical cores, injectable `urlopen` and `connect`), `progress.py` (`Emitter.add_secret`), `phases/p00_preflight.py` (the sycl cases), `phases/p04_engine.py`, `phases/p05_models.py`, new `manifest.py`, `download.py`, `engine.py`, new `templates/engine/` (seven templates), `templates/README.md`.
- `installer/tests/`: the seven new files, `helpers.py` and the six changed files above.
- `scripts/dev_install.py` (the task option, T04's 68 steps, the box side's `engine` commands), `scripts/README.md`.
- Documents: `docs/architecture.md` (phases 04 and 05 as built), `docs/reference.md` (11 [traced] rows), `THIRD_PARTY.md` (libgomp1), `docs/README.md` (the runs row), `docs/STATUS.md`, `docs/TASKS.md` (T04 to review), `docs/decision_log.md` (the session's section), `CHANGELOG.md`.
- `docs/runs/2026-11-20_T04/`: 94 files.
- `.gitleaksignore` (new, D74): the two global fingerprints of the generic-api-key false positives in `docs/runs/2026-11-20_T04/commands.jsonl`, lines 36 and 39.

Untouched (empty diff against `main`): `installer/symbiont_install/models.json`; `phases/p01_base.py` to `p03_encryption.py` and their template families; `phases/p06_kvm.py` to `p12_verify.py`; `phases/optional/`; `apt.py`, `network.py`, `sshkey.py`, `cli.py`, `state.py`, `files.py`, `templates.py`, `proc.py`; `installer/tests/fixtures/`; `verify/`; `console/`; `companion/`; `.github/`; `bootstrap.sh`; `requirements-dev.txt`; `ruff.toml`; `scripts/bench_engine.py`; `scripts/capture_reference_build.py`; `docs/spec.md`; `docs/install.md`; `docs/dev_link.md`; `docs/benchmarks/`; `docs/runs/2026-11-20_T03/`; `docs/handoffs/`; `docs/prompts/`.

## Reported for the thread, not asserted

The full list is in the session's section of `docs/decision_log.md`. In short:

- At depth 0, flash attention on is ahead for both CPU entries; the rule reads depth 4096 only. The lineup's deep-moe rate under off (11.34 ± 0.05) is below T02's 12.07 ± 0.05 under on.
- The engine's journal has no error line. Its warnings include the router's "router mode enabled - do not expose to untrusted environments" and the instances' "no API key is set and CORS allows all origins": the instances are reachable only inside their namespace (D68). There is also "--cache-idle-slots requires --cache-ram, disabling" (`cache-ram = 0`, D69), and 12 "Invalid API Key" lines from the 401 checks.
- Memory: MemAvailable 76431839232 bytes with fast loaded, and 75490185216 after the boot. deep-moe's instance had VmRSS 98043817984 against MemTotal 98415172 kB, which counts the mapped file's pages.
- The download came in one go: 119230212864 bytes from 15:50:59.970 to 16:09:11.406 UTC, none resumed or restarted. The resume and the restart are shown by the unit tests only.
- SSH on the router's side answered (`probe/router-side` exit 0, O11).

## Redaction

Before every commit of the run folder, a scan found no login, host name, MAC address, UUID or address outside the kept ranges. The two IPv4-shaped tokens left are vulkaninfo's conformance versions. The interface names in phase 02's data and in one unit name of `systemd-analyze blame` are kept, as in T03's record. So is the fixed PCI slot of Intel's integrated GPU in the DRM keys. The qc §I grep of `git diff main` prints nothing.

## Check locally

```
cd installer && ../.venv/bin/python -m pytest -q
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python scripts/dev_install.py --list --task T04
```

🤖 Generated with [Claude Code](https://claude.com/claude-code)


