# Plan revision: T04, round 1 (the T04 companion thread, 2026-11-20)

Given to Max on 2026-11-20 at about 10:15 UTC as the text of the "revise" answer to the session's first plan (56580 bytes, sha256 `288c48bbb38de24e7286443496187da948932100c6e8ff563c83dc8ccc9be637`, kept by the thread outside the repository). Pasted as it stands below; its sha256 as given is `8ecffa673ec546a7fb46a414cb96444222b4fd5c3f0a6bf9efa7618cdf79a548` (6425 bytes with its final newline).

Before the plan the session had asked no question. The line numbers are those of ggml-org/llama.cpp at the pinned commit `b1b770d` (D52) and of systemd/systemd-stable at `v255.4` (commit `387a14a`), both read in the thread's own clones. R1 and R9 were also run in the thread's workspace under systemd 255.4-1ubuntu8.18, the version the box carries, with a stand-in for the engine; the record goes to the run folder's `thread/` with the closing packet (D64).

```
T04 thread, plan review, round 1: not approved yet. qc §B holds on its ten items, the acceptance list and the stop conditions are verbatim, and the handoff's "State in the plan" is complete. The nine changes below are small; they are needed before any step runs on the box. What is not named here stands as written. The 25 defaults of the table in section 2 are approved by name with the values of the table. In the revised plan, list R1 to R9 and A1 to A5 in a section "Changes in revision 1" at the top, one line each, and change nothing else.

R1. Step `units` of phase 04: run `systemd-analyze verify --recursive-errors=one <the nine files>`. The rejection is a non-zero exit, or any message that names one of the nine files; messages about other units are recorded, not judged. Without the option the tool exits 0 whatever it warns about (man/systemd-analyze.xml at v255.4, `--recursive-errors=`; src/analyze/analyze-verify-util.c lines 349 to 367). An unknown directive is only such a warning, and systemd then ignores the line: a misspelt sandbox directive would be installed without effect. Tests against the fake runner: exit 0 without a message passes; a warning that names one of the nine stops and nothing is installed; a message about a foreign unit with exit 0 passes.

R2. Step `version`: at the pin the version line goes to stderr (common/build-info.h line 13, common/build-info.cpp.in lines 32 to 35, common/arg.cpp lines 1422 to 1427; T02's records are *.stderr.txt). The check reads stderr and stdout.

R3. After the reboot, where `fast` sits. Add the read-only step `probe/after-boot-memory` (`@B@ engine memory`) after `probe/after-boot-first`, expected as `probe/memory`; the rule of 3.5 applies to it as before the reboot. Reason: a `DeviceAllow=` path takes effect only if the node exists when the unit starts (systemd 255.4, src/core/bpf-devices.c lines 373 to 375: a warning and no rule), and at the pin `-ngl` without a usable device is ignored with a warning (common/arg.cpp lines 2783 to 2787), so the model would load on the CPU and still answer: acceptance 8 would pass with `fast` on the CPU. In `probe/after-boot-first` also read the time of the instance's line "model loaded" (tools/server/server.cpp line 708), so that the load after a boot stands apart from the wait for the unlock and the reconnection.

R4. The stack the run measures on. Phase 01's `check()` simulates the upgrade, so run/all applies whatever Ubuntu published since T03, Mesa and the kernel included. Add the read-only step `probe/stack` at the start of part 3: through `@B@ run`, the versions of mesa-vulkan-drivers, libvulkan1, systemd, linux-generic-hwe-24.04 and libgomp1 from dpkg-query, and `uname -r`. Put the same query into `probe/final-state` in place of its libgomp1 query. The pull request body names the Mesa version and the kernel the cells ran on and the kernel after the reboot, beside T02's (docs/benchmarks/2026-11-k9.md, "Versions on the box": mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5, kernel 7.0.0-43-generic). A difference is reported beside the cells; it is not a stop.

R5. `run/all-again`: its verdict binds what acceptance 7 names: 04 and 05 "already in place", 0 bytes fetched, the archive not fetched, the key file's line unchanged. Phases 01 to 03 are "already in place" or, where Ubuntu published upgrades in between, phase 01 is "done" with its upgrade step; that is reported and is not a failure.

R6. The probe of 3.4. (a) It also reports the network namespace of the installer's own process, of each engine unit's main process and of each running proxy (the link /proc/<pid>/ns/net). Expected: three engine namespaces, each equal to its proxy's, none equal to the host's. With the same port numbers inside and outside, this and the owners in `probe/host-listeners` are what show that 8081 to 8083 answer through the proxy. (b) Its report names ports and outcomes. An address of the box appears as its scope (loopback, LAN, other) with a count, never as an address (qc §H, D61).

R7. The cells. A GPU cell is valid with `devices` "auto" and `n_gpu_layers` 99 besides `backends` and `gpu_info`: on the Vulkan archive `gpu_info` names the Arc in rows run with `-dev none` as well (docs/benchmarks/2026-11-k9/2026-11-19_run-vulkan-fast-bench-devnone.a2.json), so it cannot tell a GPU row from a CPU row. `cells.txt` and the pull request's table carry pp512 beside tg128 for every cell.

R8. The `memory` field (3.5, phase 05's final data, `probe/status`). At the pin `GET /models` carries a `memory` object only with `--models-memory-margin` above 0 (tools/server/server-models.cpp lines 2218 to 2220; tools/server/server-models-sched.cpp lines 312 to 314). The option is beyond D69 and is not added. An absent field is the expected reading and no difference; the evidence of 3.5 is the resident sizes, the DRM keys where the driver reports them, and the cells.

R9. `diag/sandbox`: `ProtectClock=yes` implies `DeviceAllow=char-rtc r` (man/systemd.exec.xml at v255.4), and with any `DeviceAllow=` the default device policy admits only what is listed. The variant without the device pair therefore drops `ProtectClock=yes` too; otherwise it takes the render node away and shows nothing.

Answers to section 8:

A1. Stands as written: `auto` with an Intel or AMD GPU and no Vulkan device of another type than CPU stops at `backend` with your message. The documents name two cases, and nothing defaults silently. Whether `auto` falls back to `cpu` there is an open question for the T14 handoff, not this task's.

A2. Accepted. The pin and the values of D69 and D50 are their own decision lines: constants in `engine.py`, each with its decision number in a comment; the test against row `llama_cpp_pin` stays.

A3. `--cache-ram 0` stays on the two servers: D69 item 4 names the option per instance.

A4. Struck. D71 names one error, a name the manifest does not hold. A name given twice selects its entry once (`select()` returns each entry once, in manifest order), and no further rule enters the loader: the config schema changes in one thing. Test: a repeated name loads and selects the entry once.

A5. Approved by name, with the other 22: `SYSTEMD_UNIT_DIR`, `SOCKET_PROXYD`, `PYTHON3`. D70's kinds are those it expected, not a closed list. The rows of `DOWNLOAD_READ_TIMEOUT_S`, `DOWNLOAD_RETRIES` and `DOWNLOAD_RETRY_WAIT_S` in docs/reference.md say that the values are assumptions.
```

What became of it: the session's revised plan (62392 bytes, sha256 `5d66902af296dd8e6822e37f4b2da60c601c4ffe2e1dcaddd7539a7d38eb1a04`, kept by the thread outside the repository) carried R1 to R9 and A1 to A5 in a section "Changes in revision 1" at its top and changed nothing else: 351 of the 372 lines of round 1 unchanged, 22 changed blocks, each one of the fourteen; 68 steps against 66, the two new ones `probe/stack` and `probe/after-boot-memory`. Approved on 2026-11-20 at about 15:15 UTC by the button, without text.
