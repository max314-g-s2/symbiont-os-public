# T06a addendum 3: the router's unit waits for its render nodes (A21 part III a)

This file sits beside addendum 1 (D108, R18 to R25) and addendum 2 (R26 to R33), which stand as approved. It answers A21 part III a: part I.1 shows the line at this boot, and part II is on the line. It is a plan only. No code of it runs on the box before the thread's review, and it adds no decision number. Every value names its source; the readings are files of `docs/runs/2026-11-24_T06a/`, and the sources are read at their pins (systemd v255.4 from systemd-stable, llama.cpp b12359).

## 1. The defect

At this boot (7.0.0-44-generic), the journal holds three lines in this order:
- systemd's `Couldn't stat device /dev/dri/renderD128: No such file or directory` at 02:40:37.051804;
- `Starting symbiont-llm.service - SymbiontOS engine: the chat router (symbiont-llm)...` at 02:40:37.052380;
- the kernel's `[drm] Initialized i915 1.6.0 for 0000:00:02.0 on minor 1` at 02:40:37.065221.

These are in `probe-boot-order.txt`, by the journal's own stamps.

When systemd starts a unit it builds the unit's device filter. It stats each `DeviceAllow=` path, and a path that does not exist is left out with that one warning (`src/core/bpf-devices.c` line 374). The unit keeps that filter for as long as it runs.

The router's unit has three lines that matter here (`probe-router-devices.txt`):
- `DevicePolicy=closed`;
- `DeviceAllow=/dev/dri/renderD128 rw`;
- `After=local-fs.target`, so nothing orders it after the node.

So the router, and every instance it started, could not open the render node, and the model ran on the CPU:
- **Before the restart:** fast's instance read depth-probe's request at 21.76 tokens per second, with four threads busy and gt0 asking for its minimum of 800 MHz (`probe-rate-product.json`).
- **After the router's start at 05:12:36:** the same request ran at 86.53 tokens per second, with one thread and gt0 at 2200 MHz (`probe-rate-product.a2.json`). That is the line of the measuring serve at 1 and at 2 slots (`probe-rate-serve-1.json`, `probe-rate-serve-2.json`).

The same order stands in boot -2 (2026-11-21, 7.0.0-43), and the node came first in boots -1 and -3. Of the four boots that started the router at boot, two lost the race.

| boot | kernel | "Couldn't stat device" | the router's "Starting" | the kernel's "Initialized i915" |
|---|---|---|---|---|
| 0 | 7.0.0-44 | 02:40:37.051804 | 02:40:37.052380 | 02:40:37.065221 |
| -1 | 7.0.0-43 | none | 06:18:03.792171 | 06:18:03.244171 |
| -2 | 7.0.0-43 | 04:03:02.725907 | 04:03:02.726449 | 04:03:02.736503 |
| -3 | 7.0.0-43 | none | 22:11:04.440316 | 22:11:03.899635 |
| -4 | 7.0.0-43 | none | 15:50:59.751000 (installed in that boot, long after it) | 08:12:48.804486 |
| -5 to -8 | 7.0.0-43, 6.8.0-149 | none | no router unit | |

The order across the kernel's lines and systemd's own rests on the journal's stamps of two sources. The warning line does not: it is systemd's own reading that the node did not exist when it built the filter.

## 2. The change

### 2.1 A device unit for each render node, by a rule of the product

udev gives a render node no device unit:
- `rules.d/99-systemd.rules.in` has no drm line;
- `rules.d/71-seat.rules.in` line 34 tags `card[0-9]*` for the seat only.

This is the thread's check, and the session read the same.

systemd makes a device unit for every kernel device that udev tags `systemd` (`man/systemd.device.xml` lines 42 to 44, and the rule's form `TAG+="systemd"` at lines 55 to 56). The product therefore writes one rule:

```
SUBSYSTEM=="drm", KERNEL=="renderD[0-9]*", TAG+="systemd"
```

It names no node: it matches every render node by subsystem and kernel name.

- **Its file:** `/etc/udev/rules.d/72-symbiont-render.rules`, a path in `defaults.py` beside `I915_MODPROBE_CONF`. The number places it after `71-seat.rules` and before `99-systemd.rules`. The name is a question to the thread (no decision line is written for it before the review).
- **Who writes it:** phase 04, beside the i915 option file.
- **In the same boot:** `udevadm control --reload`, then `udevadm trigger --action=change --subsystem-match=drm --sysname-match='renderD*' --settle`. A device unit follows a "changed" event (`man/systemd.device.xml` lines 59 to 60). `--settle` waits for the events it triggered (`man/udevadm.xml` lines 565 to 573). The session read no timer of its own on that path: it runs the event loop until the set of triggered devices is empty (`src/udev/udevadm-trigger.c` lines 222 and 562 to 563). The ping's 5 s at line 327 belongs to `--ping`, which this call does not use.
- **At a boot:** the rule is in `/etc` when the main system's udev handles the node's first event. i915 is in no initramfs image (A18 point 3, `probe-i915-boot.txt`), so its node is made after the root is mounted.

### 2.2 The router's unit orders itself after the node

For each detected render node N, the router's unit gains two lines:

```
Requires=<N's device unit>
After=<N's device unit>
```

N's device unit is `dev-dri-renderD128.device` on this box, named by systemd's path escaping (`man/systemd.unit.xml` lines 279 to 300, "String Escaping for Inclusion in Unit Names"). The nodes are `engine.json`'s `render_nodes` from phase 04's detection, the same list that renders `DeviceAllow=` today.

- **Requires= pulls the device unit's job in**, and its failure fails the router's start job:
  - `UNIT_REQUIRED_BY` carries `UNIT_ATOM_PROPAGATE_START_FAILURE` (`src/core/unit-dependency-atom.c` lines 44 to 48);
  - a start job that does not end done fails those jobs (`src/core/job.c` lines 1020 to 1025).
- **After= starts the router only once the device job is done:** "Found device %s." (`src/core/device.c` line 1297). The stat at `bpf-devices.c` line 374 then finds the node.

Two other forms, not proposed:
- **`BindsTo=`** would also stop the router when the node goes away (`unit-dependency-atom.c` lines 60 to 66). That choice is the thread's.
- **The `/dev/char/<major>:<minor>` form** is taken without the node (`bpf-devices.c` lines 365 to 368), but it does not order the start. The router starts fast at once (`load-on-startup`), and an instance that starts before the node finds no GPU.

The small servers' units are not touched: they run on the CPU with `PrivateDevices=yes`.

### 2.3 systemd's own time, and the box's time to the node

A job that waits for a device unit times out by default. This is the one unit type for which that holds (`src/core/device.c` lines 127 to 132: `job_running_timeout` is the manager's `DefaultDeviceTimeoutSec`).

- **The default:** the manager's default timeout (`src/core/manager.c` line 4956, `src/core/manager.h` lines 525 to 527). It is 90 s as the build option ships (`meson_options.txt` line 196, `default-timeout-sec`) and as the manual has it (`man/systemd-system.conf.xml` lines 401 to 412). The box's own value is not read yet: the proof reads it (section 6).
- **The box's time from the boot to the node, by the journal's realtime stamps,** from the kernel's first line to "Initialized i915":

  | boot | time to the node |
  |---|---|
  | 0 | 0.786 s |
  | -1 | 0.782 s |
  | -2 | 0.783 s |
  | -3 | 0.809 s |
  | -4 | 0.790 s |
  | -5 | 0.836 s |
  | -6 | 0.822 s |
  | -7 | 0.658 s |
  | -8 | 0.675 s |

  The record holds no monotonic stamp, so whether these figures stand beside the wait for the passphrase is not read. The proof reads the kernel's own stamp.

## 3. When the node never comes

The router does not run its models on the CPU: it does not start.
- **systemd's lines:** the device job ends with "Timed out waiting for device dev-dri-renderD128.device." (`src/core/device.c` line 1298) after the device timeout. The router's start job then fails with "Dependency failed for symbiont-llm.service - SymbiontOS engine: the chat router (symbiont-llm)." (`src/core/job.c` line 631).
- **The unit's state:** it stays inactive. Its process never started, so `Restart=on-failure` had nothing that exited. That follows from the job's failure; the restart logic was not read.

What the installer's check sees:
- Phase 04's `check()` reads `is-active` of the router (`p04_engine.py` line 361) and finds it not active, so the phase runs.
- Its `systemctl enable --now` of the router (line 572, through `waits.watch`, which reports past `ENGINE_START_MEASURED_S`) returns non-zero once the device timeout has passed. Phase 04 then fails at its step `start` with systemctl's message, and the Companion shows phase 04 failed.

What a user sees:
- A chat finds no answer behind the chat role's proxies; the page's own wording was not read.
- The Symbiont Console's engine status is T09's and is not built yet.

A second guard, for the thread to take or leave (A21 does not ask for it). Phase 05's known-answer event already carries the instance's drm keys (`run-all-s2.progress.txt`). The step could fail where an entry the manifest places on the GPU answers with no device memory, and name both values. That would catch an instance on the CPU for any cause, not only this one.

## 4. No literal

- The rule matches by subsystem and kernel name pattern.
- The unit's lines are rendered from the detected nodes.
- The escaping is a function of `engine.py` with its tests (systemd's rule: the leading "/" dropped, "/" as "-", any other character outside `[A-Za-z0-9:_.]` as `\xNN`).
- The rule's file name is a `defaults.py` value.
- `test_literals` stays green.

## 5. Tests

- **The router's unit:** it carries `Requires=` and `After=` for each detected node, and none where none is detected (the CPU backend renders no device line today). The small servers' units carry none. T06's renders stay byte for byte (`T06_UNITS` renders no device unit line).
- **The escaping:** checked against made-up paths, among them `/dev/dri/renderD129` to `dev-dri-renderD129.device`, and a name with a character that is escaped.
- **The rule's text:** the subsystem, the kernel name pattern and the tag, and no node.
- **Phase 04 on the fake runner:**
  - the rule is written before the units, and udev is reloaded and triggered with `--settle` before the router's start;
  - `verify` reads the device unit active;
  - `check()` is not in place where the rule is missing or differs;
  - a further run writes and triggers nothing.
- **If the thread takes the guard of section 3:** phase 05's known answer for a GPU entry with no device memory fails with both values.

## 6. The proof on the box, after one more reboot

The thread orders the writing steps: the upload, `run/all` (phase 04 writes the rule, reloads and triggers udev, renders the unit, restarts the router), `box/reboot`, `wait/unlock` (Max, block U), `wait/lan` and `wait/stacks`. Then, read-only:
1. **This boot's journal:** no line "Couldn't stat device". The device unit's "Found device dev-dri-renderD128.device." with its time, beside the router's "Starting" with its time. The kernel's "Initialized i915" by its monotonic stamp (`journalctl -k -b 0 -o short-monotonic`).
2. **systemd's own device timeout:** `systemctl show -p DefaultDeviceTimeoutUSec`.
3. **`probe/rate-product`** on the line: part II read 191.441 s, which is a report.

## 7. What the earlier boots of I.1 touch

### Boot -2

Boot -2 ran from 2026-11-21 04:03:01 to 2026-11-22 06:11:58 on 7.0.0-43. Its router started at 04:03:02.726, after the line, and ran until 2026-11-22 06:03:30.826. Everything that router answered in that time ran without the render node.

**T05:**
- **After-boot probes:** these ran from 2026-11-21 04:03:33 to 04:03:52, among them `probe/after-boot-status` and `probe/after-boot-engine-ns`. They read status codes and the namespace, and no model's rate. Their statements stand as written, but the engine they describe had no render node.
- **Rows:** T05's rows were measured in boot -3, where the node came first, and are untouched.

**T06:** from 2026-11-22 00:35:19 to 06:03:30, all of it inside that router's run.
- **Rows touched:**
  - `t06_native_request`: 7447 tokens read in 164526.813 ms. D92's reason rests on the token counts, which the device does not change; its seconds do change.
  - `t06_legacy_request`: its times and rates.
  - `t06_deep_moe_beside_stacks`: fast after it in 15.941 s. deep-moe itself runs on the CPU by its manifest.
  - `t06_host_memory`: fast's instance was loaded in both readings, on the CPU.
  - Through these rows, the thread's input row `t06a_memory_sums`.
- **Steps touched:** T06's `run/all` known answers of phase 05, and Max's two looks.
- **Rows untouched:**
  - `t06_cell4_beside_stacks`: cell 4 ran in a unit of its own at 06:03:32, after the router's stop.
  - `t06_after_boot`: boot -1.
  - `t06_phase_times`, `t06_small_servers_chunk` (the small servers are on the CPU), `t06_convert`, `t06_vm_memory`, `t06_disk` and `t06_login`.

### Boots -3 and -4: T04

The node came before the router's start in both, so T04's rows and its after-boot first answer are untouched.

### Boot 0: T06a itself

Boot 0 is touched until the router's start at 05:12:36. The steps:
- `measure/known-answers-s2`: fast 24.352 s and deep 30.878 s (fast-vision and deep-moe are CPU entries), and with it the 7.0.0-44 column of A20 II.4;
- `probe/after-boot-load-lines`;
- `probe/after-boot-terms`: fast's need of 24097775616 bytes, its instance on the CPU;
- `probe/after-boot-chat-vault` and `-studio`: acceptance 13 held as written, with fast on the CPU;
- `trial/silence-vault`;
- `probe/rate-product` attempt 1.

Boot -1 (stage 1, part 0, `run/all-s2`, `run/all-again-s2`) is untouched.
