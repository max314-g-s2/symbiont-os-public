# T06a stage 1: the stage report

The plan's 6.3, with A14's points a to g. Every figure stands in a file of this folder; "record" names the step's label and attempt in `commands.jsonl`. Hours are one rounding of the seconds beside them. A projection is named as a projection, with the misfit of the line it comes from. Nothing beyond 6.3 is proposed, and nothing is proposed on the 8-bit cache (D95).

Stage 1 ran from 2026-11-24 04:08:00 UTC to 22:03:07 UTC. Its 194 record lines all hold their outputs' digests (local/record-s1). The box's tree at the end was attempt 7's upload, which is 72f142c's code. Commit c693245 (D5, A14 point 2) and commit 56c7bc6 (measurements.txt) came after the last perplexity run; nothing of c693245 ran on the box.

## 0. What stands in place of the held runs (A14 point 1, in the thread's words)

By Max's word none of the held runs ran: neither the depth pairs of deep, fast-vision and deep-moe (25.44 h by the lines) nor their largest-chunk pairs (8.68 h by the lines). The record's line for ask/projection carries his word.

In their place: "the tool's figure at depth stands for fast (chunk 48128); for deep, fast-vision and deep-moe the deviation of the 8-bit cache stands at 512 tokens by the tool and at 16384 tokens by the two probes' answers, and the decision log is read on every chat model in stage 2's trial, through the product, with the cache the revision names". The thread writes the decision line.

## 1. Item 1: the starting state and D105's terms

| reading | figure | record |
|---|---|---|
| packages | systemd 255.4-1ubuntu8.19, openssl 3.0.13-0ubuntu3.16, nftables 1.0.9-1ubuntu0.1, mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5, libvirt-daemon-system 10.0.0-2ubuntu8.19; kernel 7.0.0-43-generic | probe/stack 1 |
| root file system | ext4, 772378320896 bytes available | probe/df 1 |
| phases | 00 to 08 done | probe/state 1 |
| units | the fourteen active and enabled | probe/units 1 |
| engine ports | 8081, 8082, 8083: /health 200; with the key 200, without 401, wrong key 401; fast loaded | probe/status 1 |
| domains | both running | probe/virsh-list 1 |
| help of the pinned server | every quote of 4.1 contained (--kv-unified-per-slot, -c, -cms, -fit, -kvu, -np) | probe/help 1 |
| headers | the six entries on the box as row model_own_context has them | probe/headers 1 |
| pinned settings | every name of 4.9 found with its file and line (Open WebUI, docling-serve) | probe/settings-pins 1 |
| MemTotal (T) | 100777140224 | probe/memory 1 |
| MemAvailable, engine as installed (fast loaded at 8192), stacks idle | 48433737728 | probe/memory 1 |
| H, the host's own part | 1634566144 (04:08:07 UTC); 1572839424 (22:00:05 UTC) | probe/memory 1; probe/terms-end 2 |
| H, read during fast's startup load (not the installed state) | 2125340672 | probe/terms-end 1 |
| Q vault, idle | 298786816; 299790336 at the end | probe/memory 1; probe/terms-end 2 |
| Q studio, idle | 305192960; 301203456 at the end | probe/memory 1; probe/terms-end 2 |
| QEMU start times at the end | equal to the start's (no VM ended) | probe/terms-end 2 |
| embedding and reranker timestamps | equal before and after (Sun 2026-11-22 06:18:05 UTC) | probe/engine-times-before 1; probe/engine-times-after 1 |
| kernel's memory lines since the stage's start | serve/bound's three lines only | probe/oom 1 |

At the end, the installed embedding and reranker servers held 614400 and 520192 bytes of anonymous memory, with 1076031488 and 1044586496 bytes in swap. At the start they held 1009729536 each and nothing in swap (probe/memory 1, probe/terms-end 2). The swap came during deep-moe's loads at their bound (section 13, point c).

R12 a, the overlap on the GPU: the instance's RssShmem stays near 0 (57344 bytes), while its drm-resident holds the device memory. The host's Shmem rises by that memory, and the serve's group is charged for it as "file" (fast q8, 1 slot: drm-resident 24277299200, Shmem rise 24229814272, the group's file 24229822464). So RssShmem and drm-resident do not overlap in the process, and the formulas of 4.4 count the device memory once.

The guests' shutdown at T06's reboot: vault 5.163 s, studio 5.179 s (probe/vm-shutdown 1).

## 2. Item 2: requests in flight at once

| reading | figure | record |
|---|---|---|
| most tasks busy at once | 4, from 03:41:44 to 03:45:19 UTC (the installed server's four slots) | probe/journal-two 2 |
| tasks launched right after a release while every slot was busy | task 386, 73 ms after task 12's release | probe/journal-two 2 |
| Max's report | both answered; no error, no notice on either page | local/max-report-1 1 (max-step-1.txt) |

By the thread's reading, task 386 (a follow-ups request) did not wait: follow-up requests leave only once the answer has ended. The tasks were: 10 and 13 the titles' requests, 12 and 14 the chats, 386 and 1498 the follow-ups, 2099 and 2383 the tags. Task 10 wrote 1000 tokens, the cap of the title's request (routers/tasks.py line 178), and gave no title. The first attempt of probe/journal-two printed 0 tasks busy (section 13, point g).

## 3. Items 3 and 4: the chat models' loads

Each load was at its own window, with flash attention on and the VMs' stacks idle. "Need" is anonymous plus device memory after the known answer. Every key check was 401 without the key and 200 with it, every load line named the slots and window given with kv_unified false, and every known answer passed.

| model | cache, slots | window | load (s) | need (bytes) | MemAvailable before, with it | group peak | memory.events max | record |
|---|---|---|---|---|---|---|---|---|
| fast | q8_0, 1 | 262144 | 6.9 | 24474664960 | 70557036544, 46132318208 | 24440643584 | 0 | serve/fast-q8-1 |
| fast | q8_0, 2 | 262144 | 8.0 | 27424563200 | 70529417216, 43113730048 | 27390160896 | 0 | serve/fast-q8-2 |
| fast | q8_0, 4 | 262144 | 9.9 | 33324273664 | 70465441792, 37230886912 | 33288732672 | 0 | serve/fast-q8-k |
| fast | f16, 1 | 262144 | 8.5 | 27037913088 | 70551146496, 43507757056 | 27003731968 | 0 | serve/fast-f16-1 |
| deep | q8_0, 1 | 262144 | 15.9 | 29922574336 | 70629781504, 40615829504 | 47064748032 | 0 | serve/deep-q8-1 |
| deep | q8_0, 2 | 262144 | 13.9 | 39269183488 | 70493372416, 31266099200 | 41335349248 | 0 | serve/deep-q8-2 |
| deep | q8_0, 4 | 262144 | 28.2 | 57975025664 | 70517522432, 12494536704 | 62487674880 | 0 | serve/deep-q8-k |
| deep | f16, 1 | 262144 | 19.8 | 38016643072 | 70621765632, 32577560576 | 54752833536 | 0 | serve/deep-f16-1 |
| fast-vision | q8_0, 1 | 262144 | 14.7 | 16954179584 | 70621200384, 53607514112 | 31625572352 | 0 | serve/fast-vision-q8-1 |
| fast-vision | q8_0, 2 | 262144 | 11.3 | 19988533248 | 70625673216, 50583031808 | 20060987392 | 0 | serve/fast-vision-q8-2 |
| fast-vision | q8_0, 4 | 262144 | 14.1 | 26056761344 | 70240337920, 44286943232 | 26140930048 | 0 | serve/fast-vision-q8-k |
| fast-vision | f16, 1 | 262144 | 10.7 | 19606327296 | 70415400960, 50957017088 | 19678027776 | 0 | serve/fast-vision-f16-1 |
| deep-moe | q8_0, 1 | 131072 | 71.4 | 63628447744 | 70620377088, 7274786816 | 70620377088 | 14750 | serve/deep-moe-q8-1 |
| deep-moe | q8_0, 2 | 131072 | 70.9 | 66218213376 | 71008899072, 6120710144 | 71008899072 | 15927 | serve/deep-moe-q8-2 |
| deep-moe | q8_0, 4 | 131072 | 75.1 | 71397441536 | 72059379712, 1218326528 | 72059383808 | 112916 | serve/deep-moe-q8-k |
| deep-moe | f16, 1 | 131072 | 70.7 | 65907224576 | 72778911744, 6792536064 | 72778911744 | 17413 | serve/deep-moe-f16-1 |

The two CPU entries hold their weights as anonymous memory, about the size of their file (fast-vision 14618145824 bytes, deep-moe 63387346208), besides the file's pages.

### 3.1 A14 b: base and per-slot figure, and the sum's margin

For the 8-bit cache, B and R are measured: R is the 2-slot need minus the 1-slot need, and B is the 1-slot need minus R. For the 16-bit cache only one slot was loaded, so its R is derived as the 1-slot f16 need minus the q8 B, and its 2- and 4-slot margins are derived too. The header's figure for one window stands beside each (A1, condition 4).

The sum's room is T - V - S - H = 67885965312 bytes, on this basis:
- T = 100777140224;
- V = two domains at 12 GiB (2 x 12884901888) plus the largest Q per instance (433004544 and 422633472), which is 26625441792;
- S = both small servers at 1 slot with the 8-bit cache (2066030592 + 2565136384 = 4631166976);
- H = the larger settled reading, 1634566144.

Other choices move the room:
- each GiB less of vm_ram_gb gives +2147483648 (Q not measured at another size);
- small servers at 2 slots each give -4496916480, at 4 slots -13491720192, at f16 with 1 slot -3958861824.

| model | cache | B (bytes) | R per slot (bytes) | R by the header | margin, 1 slot | margin, 2 slots | margin, 4 slots | the sum's bound |
|---|---|---|---|---|---|---|---|---|
| fast | q8_0 | 21524766720 | 2949898240 (2 to 4 slots: 2949855232) | 2852126720 | +43411300352 | +40461402112 | +34561691648 | 15 slots |
| fast | f16 | 21524766720 (q8's) | 5513146368, derived | 5368709120 | +40848052224 | +35334905856, derived | +24308613120, derived | 8 slots |
| deep | q8_0 | 20575965184 | 9346609152 (2 to 4: 9352921088) | 9126805504 | +37963390976 | +28616781824 | +9910939648 | 5 slots |
| deep | f16 | 20575965184 (q8's) | 17440677888, derived | 17179869184 | +29869322240 | +12428644352, derived | -22452711424, derived | 2 slots |
| fast-vision | q8_0 | 13919825920 | 3034353664 (2 to 4: 3034114048) | 2852126720 | +50931785728 | +47897432064 | +41829203968 | 17 slots |
| fast-vision | f16 | 13919825920 (q8's) | 5686501376, derived | 5368709120 | +48279638016 | +42593136640, derived | +31220133888, derived | 9 slots |
| deep-moe | q8_0 | 61038682112 | 2589765632 (2 to 4: 2589614080) | 2566914048 (fallback bytes per token) | +4257517568 | +1667751936 | -3511476224 | 2 slots |
| deep-moe | f16 | 61038682112 (q8's) | 4868542464, derived | 4831838208 (fallback) | +1978740736 | -2889801728, derived | -12626886656, derived | 1 slot |

For the GPU entries, B and R include device memory; the K9's GPU memory is the system's (D51's rule). The device part of B, as min_vram, is fast 21341159424 and deep 20294365184.

### 3.2 C12: the sum's prediction beside what the box showed

With the router stopped and the engine otherwise as installed, the sum's room before a load is 70749331456 bytes. That is T minus both domains at 12 GiB with the idle Q (298786816 and 305192960), minus the installed small servers' 1009729536 each, minus H 1634566144. The box's first way is MemAvailable with the load. The second way (T minus the anonymous and device memory of everything that runs) was read only in probe/memory and probe/terms-end, not per load.

| load | MemAvailable before (beside the sum's room) | before minus need | MemAvailable shown with it | difference |
|---|---|---|---|---|
| fast q8 1 | 70557036544 (-192294912) | 46082371584 | 46132318208 | +49946624 |
| fast q8 2 | 70529417216 (-219914240) | 43104854016 | 43113730048 | +8876032 |
| fast q8 4 | 70465441792 (-283889664) | 37141168128 | 37230886912 | +89718784 |
| fast f16 1 | 70551146496 (-198184960) | 43513233408 | 43507757056 | -5476352 |
| deep q8 1 | 70629781504 (-119549952) | 40707207168 | 40615829504 | -91377664 |
| deep q8 2 | 70493372416 (-255959040) | 31224188928 | 31266099200 | +41910272 |
| deep q8 4 | 70517522432 (-231809024) | 12542496768 | 12494536704 | -47960064 |
| deep f16 1 | 70621765632 (-127565824) | 32605122560 | 32577560576 | -27561984 |
| fast-vision q8 1 | 70621200384 (-128131072) | 53667020800 | 53607514112 | -59506688 |
| fast-vision q8 2 | 70625673216 (-123658240) | 50637139968 | 50583031808 | -54108160 |
| fast-vision q8 4 | 70240337920 (-508993536) | 44183576576 | 44286943232 | +103366656 |
| fast-vision f16 1 | 70415400960 (-333930496) | 50809073664 | 50957017088 | +147943424 |
| deep-moe q8 1 | 70620377088 (-128954368) | 6991929344 | 7274786816 | +282857472 |
| deep-moe q8 2 | 71008899072 (+259567616) | 4790685696 | 6120710144 | +1330024448 |
| deep-moe q8 4 | 72059379712 (+1310048256) | 661938176 | 1218326528 | +556388352 |
| deep-moe f16 1 | 72778911744 (+2029580288) | 6871687168 | 6792536064 | -79151104 |

From deep-moe's second load on, the box showed more MemAvailable than the sum's room. Those loads pushed the installed small servers into swap (section 13, point c), so the box's figure counts memory that the sum keeps for them. By the sum's room, deep-moe q8 at 4 slots does not fit (-648110080), yet it loaded. Every difference is named; none is absorbed into a term.

## 4. A14 d: the rates per slot count, beside each load

The known answer, with the model loaded and one request in flight.

| model | cache, slots | load (s) | known answer (s) | reading (tok/s) | writing (tok/s) | record |
|---|---|---|---|---|---|---|
| fast | q8_0, 1 | 6.9 | 1.224 | 23.58 | 8.51 | serve/fast-q8-1 |
| fast | q8_0, 2 | 8.0 | 1.237 | 23.25 | 8.62 | serve/fast-q8-2 |
| fast | q8_0, 4 | 9.9 | 1.170 | 24.75 | 8.63 | serve/fast-q8-k |
| fast | f16, 1 | 8.5 | 1.158 | 25.02 | 8.69 | serve/fast-f16-1 |
| deep | q8_0, 1 | 15.9 | 3.636 | 8.05 | 2.48 | serve/deep-q8-1 |
| deep | q8_0, 2 | 13.9 | 3.586 | 8.17 | 2.51 | serve/deep-q8-2 |
| deep | q8_0, 4 | 28.2 | 3.667 | 7.98 | 2.46 | serve/deep-q8-k |
| deep | f16, 1 | 19.8 | 3.647 | 8.02 | 2.50 | serve/deep-f16-1 |
| fast-vision | q8_0, 1 | 14.7 | 0.618 | 49.36 | 14.74 | serve/fast-vision-q8-1 |
| fast-vision | q8_0, 2 | 11.3 | 0.622 | 49.09 | 14.74 | serve/fast-vision-q8-2 |
| fast-vision | q8_0, 4 | 14.1 | 0.619 | 49.49 | 14.30 | serve/fast-vision-q8-k |
| fast-vision | f16, 1 | 10.7 | 0.610 | 49.94 | 15.25 | serve/fast-vision-f16-1 |
| deep-moe | q8_0, 1 | 71.4 | 3.770 | 27.91 | 11.71 | serve/deep-moe-q8-1 |
| deep-moe | q8_0, 2 | 70.9 | 3.708 | 28.59 | 11.62 | serve/deep-moe-q8-2 |
| deep-moe | q8_0, 4 | 75.1 | 9.839 | 20.53 | 1.70 | serve/deep-moe-q8-k |
| deep-moe | f16, 1 | 70.7 | 3.861 | 26.96 | 11.85 | serve/deep-moe-f16-1 |

The measuring router (fast alone, the preset as the build writes it): the instance's arguments were q8_0 for both caches, --fit off, flash attention on, --kv-unified-per-slot 262144 and --parallel 1. The load line was 1, 262144, false. /health answered after 0.6 s, and the known answer with its load took 8.02 s (serve/router-fast 1).

## 5. Item 5: a window that does not fit

The embedding model with 2 slots at its window, under a MemoryMax of 2076762112 (serve/embed's 1-slot peak):
- The kernel's memory-group OOM killer ended it 1.1 s into its load, with Result oom-kill and status 9.
- The server's last line was a tokenizer warning; it printed no error of its own.
- QEMU and the installed servers were unchanged, and the kernel printed three lines for the group (serve/bound 1; probe/oom 1).
- The installer would see the unit fail with "oom-kill". The sum's stop of 4.4 comes before any preset is written.

## 6. Item 6: the two small servers

All loads were at their own window, each with a load line naming its slots and window, kv_unified false, and the key check 401 and 200. The embedding was timed on the decision log at 06fa265 cut into 88 pieces of 4000 characters, all sent at once. The reranker was timed on one query against 20 pieces.

| server | cache, slots | load (s) | need (bytes) | group peak | time (s) | against the installed server | record |
|---|---|---|---|---|---|---|---|
| embed | q8_0, 1 | 1.7 | 2066030592 | 2076762112 | 461.1 | cosine 0.999663 | serve/embed 1 |
| embed | q8_0, 2 | 2.9 | 4064485376 | 4078854144 | 463.1 | cosine 0.999663 | serve/embed 1 |
| embed | q8_0, 4 | 4.5 | 8062316544 | 8084606976 | 461.8 | cosine 0.999663 | serve/embed 1 |
| embed | f16, 1 | 2.3 | 3825029120 | 3838398464 | 351.1 | cosine 1.0 | serve/embed 1 |
| rerank | q8_0, 1 | 1.7 | 2565136384 | 2576699392 | 104.2 | scores 0.00009, 0.00001, 0.00002, 0.00005 against 0.00014, 0.00002, 0.00003, 0.00004 | serve/rerank 1 |
| rerank | q8_0, 2 | 2.9 | 5063598080 | 5080428544 | 104.8 | the same | serve/rerank 1 |
| rerank | q8_0, 4 | 5.7 | 10060570624 | 10086268928 | 104.2 | the same | serve/rerank 1 |
| rerank | f16, 1 | 2.9 | 4764999680 | 4780810240 | 79.5 | 0.00014, 0.00002, 0.00002, 0.00005 | serve/rerank 1 |

- embed: R 1998454784, B 67575808.
- rerank: R 2498461696, B 66674688.
- As installed (4 unified slots at 8192, 16-bit cache), each server held 1009729536 bytes of anonymous memory (probe/memory 1).
- More slots bought no time in these runs. The 16-bit cache was about a quarter faster on both.
- The embedding's q8-against-f16 field came back empty (section 13, point g).

## 7. Item 7: the deviation, by the tool

Every run used flash attention on and the 16-bit base, against the 8-bit cache unless named otherwise.

| model | chunk | compared | Mean KLD | same top | PPL(Q)/PPL(base) | record |
|---|---|---|---|---|---|---|
| fast | 512 x 16 | q8_0 | 0.004831 +- 0.000133 | 95.098 +- 0.338 % | 1.000007 +- 0.001796 | ppl/fast-512-q8 1 |
| deep | 512 x 16 | q8_0 | 0.000557 +- 0.000022 | 98.186 +- 0.209 % | 1.000282 +- 0.000823 | ppl/deep-512-q8 1 |
| fast-vision | 512 x 16 | q8_0 | 0.096168 +- 0.003553 | 86.078 +- 0.542 % | 1.092264 +- 0.013920 | ppl/fast-vision-512-q8 1 |
| fast-vision | 512 x 16 | flash attention off, f16 | 0.074537 +- 0.003755 | 88.113 +- 0.507 % | 1.086485 +- 0.012944 | ppl/fast-vision-512-fa-off 2 |
| deep-moe | 512 x 16 | q8_0 | 0.039773 +- 0.002257 | 89.412 +- 0.482 % | 1.024588 +- 0.006007 | ppl/deep-moe-512-q8 1 |
| deep-moe | 512 x 16 | flash attention off, f16 | 0.027099 +- 0.001574 | 90.931 +- 0.450 % | 1.001475 +- 0.004439 | ppl/deep-moe-512-fa-off 2 |
| fast | 48128 x 2 | q8_0 | 0.006276 +- 0.000312 | 96.137 +- 0.088 % | 1.000543 +- 0.000672 | ppl/fast-max-q8 2 |

Further readings of these runs:
- fast at 48128: maximum KLD 13.463313, 99.9 % 0.212559, median 0.002344, RMS of the change in probability 2.123 +- 0.068 %.
- The base runs' own estimates:
  - fast at 512: 15.4783 +/- 0.69511 (probe/ppl-log-fast-512-base 1);
  - fast at 48128: 5.7765 +/- 0.06327 (ppl/fast-max-base 2);
  - fast-vision at 512: 621.1777 +/- 51.04881 (ppl/fast-vision-512-base 2);
  - deep-moe at 512: 58.7441 +/- 2.74081 (ppl/deep-moe-512-base 2);
  - deep at 512: not in the record (D4; its log was removed by serve/clean).
- Mean PPL(base) from the new base and from the first base: fast-vision 578.566382 and 578.566382, deep-moe 58.744070 and 58.744070. They are equal.

### 7.1 A13 point 3 e: fast's largest chunk

| term | figure |
|---|---|
| the text as the tool reads it | 106452 tokens (-f strips one trailing newline; measure/counts' 106453 keeps it) |
| the tool's bound (half the text, down to a multiple of 512) | 52736 |
| the memory bound | 48128 |
| which binds | memory |
| 4 C V (V 248320) | 47804579840 |
| 4 B V (B 2048) | 2034237440 |
| need(C): 27037913088 - 20480 x 262144 + 20480 x 48128 | 22654865408 |
| total | 72493682688 |
| MemAvailable just before the base run (19:41:26 UTC) | 72792453120 |
| the next multiple, 48640 | would need 73012727808 |
| the group's memory.peak, both runs | absent, with the cause of section 13 (D5) |
| the units | measuring units: MemoryMax at MemAvailable (72792453120 and 72813854720), MemorySwapMax 0, OOMScoreAdjust 1000; Result success, status 0 |
| durations of the main processes | 2277.0 s (base), 2910.9 s (q8_0) |
| the fence | the kernel's request timeout off during each run, 20000 written back and read back under all three names after each; 0 kernel lines, 0 hangs or resets in either window |

While fast's base run started, the router and the chat role's proxies were stopped (since engine/stop-chat), the installed embedding and reranker servers ran (partly in swap), both VMs ran with their stacks idle, and no other measuring unit was running.

The rule's 4 bytes per token and per vocabulary entry have no reading on the box: they stand on the tool's source and on the thread's workspace measurement. The three chunk bounds below (section 10) follow from that rule; the thread recomputed them as 47104, 52736 and 11776 against MemAvailable 72792453120.

## 8. Item 8: the depth

fast, the decision log plus the trial's question, 106542 tokens, one slot at 262144:

| run | prompt (s) | writing | answer and verdict | record |
|---|---|---|---|---|
| f16, kernel request timeout 20000 | 3250.1 | 256 tokens, 4.38 tok/s, length | "1" and "#" repeated; date False, minutes False; cut by the i915 driver (189 fence lines) | depth/fast-f16 1 |
| q8_0, kernel request timeout 20000 | 3592.5 | 256 tokens, 2.95 tok/s, length | "1" repeated; False, False (326 fence lines) | depth/fast-q8 1 |
| f16, timeout off | 3904.5 | 23 tokens, 4.37 tok/s, stop | "(1) 2026-01-28 (2) 63 minutes"; True, True; mean log-probability -0.0671 | depth/fast-f16-wd0 1 |
| q8_0, timeout off | 5731.2 | 23 tokens, 2.96 tok/s, stop | the same; True, True; -0.0648 | depth/fast-q8-wd0 1 |

The two uncut runs agree at every one of the 23 written positions, with the same top token each time ("none"). The largest gap between them is at position 3, the space: f16 -0.6928, q8 -0.6162.

The instance grew by RssAnon +179916800 and drm +46489600 (f16), and by +180441088 and +46489600 (q8).

Stretch lines over 51 stretches of 2048 tokens, in seconds per stretch at depth D:
- f16: 8.4412 + 0.001236758 D, misfit max 1.938, rms 0.295;
- q8: 4.5914 + 0.001960957 D, misfit max 2.975, rms 1.054.

The probes: the first 16384 tokens of the decision log by each model's own tokenizer, then the D2 question, one slot at the own window:

| model | cache | prompt tokens | prompt (s) | reading (tok/s) | writing (tok/s) | seconds per 2048 tokens at depth D | misfit max / rms (s) | verdict | group peak; memory.events max | record |
|---|---|---|---|---|---|---|---|---|---|---|
| deep | q8_0 | 16427 | 563.9 | 29.13 | 1.92 | 27.5991 + 0.004774519 D | 3.648 / 1.900 | date True | 47717187584; 0 | depth-probe/deep 1 |
| deep | f16 | 16427 | 478.0 | 34.37 | 2.14 | 28.4179 + 0.003456334 D | 4.007 / 2.076 | date True | 55819005952; 0 | depth-probe/deep-f16 1 |
| fast-vision | q8_0 | 16428 | 561.6 | 29.25 | 8.82 | 35.6360 + 0.004205497 D | 0.411 / 0.254 | date True | 31611113472; 0 | depth-probe/fast-vision 1 |
| fast-vision | f16 | 16428 | 351.0 | 46.80 | 6.24 | 31.8632 + 0.001432338 D | 0.145 / 0.073 | date True | 34267500544; 0 | depth-probe/fast-vision-f16 1 |
| deep-moe | q8_0 | 16482 | 1301.9 | 12.66 | 4.41 | 27.0256 + 0.015798828 D | 6.087 / 3.978 | recorded date False; date True by A13 point 2's rule, computed locally | 72755314688; 10585 | depth-probe/deep-moe 1; local/verdict-depth-probe-deep-moe 1 |
| deep-moe | f16 | 16482 | 591.3 | 27.88 | 3.75 | 53.1073 + 0.002385324 D | 0.401 / 0.214 | date True (the rule on the box) | 72666537984; 14879 | depth-probe/deep-moe-f16 1 |

- **First written position where the top tokens differ, f16 against q8:** none, for all three models (11, 21 and 26 positions).
- **Largest gaps:**
  - deep at position 1, "2": -0.6165 (q8) against -0.6170 (f16);
  - fast-vision at position 1, "Intel": -0.3285 against -0.2444;
  - deep-moe at position 18, the narrow no-break space: -0.2547 against -0.5797.
- **deep-moe's position 4:** "<|end|>" is written in both runs (-26.37 and -26.18), while the top token is "We" in both.
- **deep's GPU probes:** the kernel's request timeout was off, then 20000 was written back and read back; the kernel printed 0 lines.
- **deep-moe's q8 line bends upward:** its residuals run +4.3, 0.0, -3.3, -4.8, -2.4, +6.1.
- **Instance growth over a probe** (RssAnon, plus drm on the GPU):
  - deep: +365154304 and +96194560 (q8), +365088768 and +94093312 (f16);
  - fast-vision: +354897920 (q8), +554491904 (f16);
  - deep-moe: +126554112 (q8), +130424832 (f16).
- **fast's check of a 0 to 16384 line:** it projects 5417 s (q8) and 4061 s (f16) for the full run, against 5676.6 s and 3869.2 s measured (the last progress line). That is 4.6 % short and 5.0 % long. The check holds for fast only.

## 9. Item 9: what a VM uses (the installed engine, 12 GiB domains, guest MemTotal 12542197760)

| instance | state | need in the guest (bytes) | lowest MemAvailable | largest Q | samples | duration | record |
|---|---|---|---|---|---|---|---|
| vault | idle | 2110844928 | 10431352832 | | | | measure/vm-idle 1 |
| studio | idle | 2217816064 | 10324381696 | | | | measure/vm-idle 1 |
| vault | Docling converts the 40-page document | 3592323072 | 8949874688 | 433004544 | 13 | 22.57 s by Docling's log | measure/vm-convert-vault 1 |
| studio | the same | 3709300736 | 8832897024 | 422633472 | 13 | 21.92 s | measure/vm-convert-studio 1 |
| vault | the decision log pasted | 2573869056 | 9968328704 | 332341248 | 2 | refused at once, 400 (106567 tokens against 8192), 5.0 s | measure/vm-chat-vault 1 |
| studio | the same | 2624327680 | 9917870080 | 305192960 | 2 | 5.1 s | measure/vm-chat-studio 1 |
| vault | the decision log attached | 2650124288 | 9892073472 | 421490688 | 207 | processed in 424.1 s; 119 embedding and 19 reranker tasks | measure/vm-attach-vault 1 |
| studio | the same | 2714640384 | 9827557376 | 397467648 | 205 | 420.9 s | measure/vm-attach-studio 1 |

- SwapTotal is 0 in both guests.
- A 12 GiB domain is 12884901888 bytes, of which 342704128 are not in the guest's MemTotal (measured at 12 GiB only).
- The full chat's VM side was not sampled in stage 1 (R12 b); stage 2 samples it.
- Row t06_convert's 189.9 s is an upper bound taken when the driver first asked (A7).

## 10. Item 10: the projections, and Max's word

Max's words at ask/projection stand on its record line: A12 part II (received 15:33:42 UTC), and A14 point 1 (21:55:19 UTC): none of the held runs runs.

The held runs by each model's own two lines, with T(N) = (a N + b N^2 / 2) / 2048 (projections, with the misfits of section 8):

| held run | deep | fast-vision | deep-moe |
|---|---|---|---|
| depth f16, N | 11057 s (3.07 h), 106542 | 5996 s (1.67 h), 110572 | 7970 s (2.21 h), 96824 |
| depth q8_0 | 14667 s (4.07 h) | 14477 s (4.02 h) | 37438 s (10.40 h) |
| largest chunk (by the rule) | 47104 x 2 (memory binds; the tool's bound 52736) | 52736 x 2 (memory; the tool's 54784) | 11776 x 8 (memory; the tool's 48128) |
| largest chunk, f16 | 5052 s (1.40 h) | 3586 s (1.00 h) | 3089 s (0.86 h) |
| largest chunk, q8_0 | 6442 s (1.79 h) | 7546 s (2.10 h) | 5522 s (1.53 h) |

The N of the three models are their decision log's count plus fast's 89 tokens of question and template (deep, the same count as fast), the probe's 44 plus 46 (fast-vision) and 98 plus 46 (deep-moe).

fast's own measured runs at 48128 took 2277.0 s and 2910.9 s, against 1796 s and 2434 s by its lines: about 480 s more each. That is seen, not added to the projections above.

## 11. The stage 2 trial's runs, projected (for the revision; each model's own lines)

| run | fast q8 / f16 | deep q8 / f16 | fast-vision q8 / f16 | deep-moe q8 / f16 |
|---|---|---|---|---|
| trial/log-m: decision log and question | 5731.2 s / 3904.5 s measured | 14667 / 11057 s | 14477 / 5996 s | 37438 / 7970 s |
| trial/review-m: PR #18's diff without the run folder (fast and deep 145167, fast-vision 158952, deep-moe 132412 tokens of text) | 10427 / 6969 s | 26552 / 19820 s | 28738 / 11320 s | above its window of 131072: refused |
| trial/fill-m: the window minus 23 tokens | 33481 / 21826 s | 83621 / 61615 s | 75105 / 28105 s | 67971 / 13400 s |
| the smallest prompt past 600 s, for trial/silence-k | 33138 / 38272 tokens | 17633 / 19683 | 17143 / 24773 | 10879 / 16800 |

- **trial/two on fast** (the decision log in the Vault, docs/reference.md, 49326 tokens of text, in the Studio): the sum of both readings is 6953 s with the 8-bit cache and 4808 s with 16 bits. The rate with two slots busy at depth is not measured.
- **trial/doc-under on fast with docs/reference.md whole:** 1280 s with the 8-bit cache, 941 s with 16 bits.
- **trial/refuse-idle on deep-moe:** the review's material is above its window.
- **trial/refuse-busy:** the whole diff (fast and deep 362148, fast-vision 384042, deep-moe 315023 tokens) is above every window.

What a projection reaches beyond:
- Past 16384 tokens, every figure for deep, fast-vision and deep-moe is an extrapolation of a line fitted on 0 to 16384.
- fast's lines are measured to 106542 tokens.
- The fills reach 262121 tokens.

### 11.1 Max's look as the page sends it (R10)

In each instance, the pasted text is read three times: by the chat, by the title's request and by the tags' request. The title's request leaves before the chat. The follow-ups' request also leaves, carrying an amount of text no record shows.

Both instances at once give six whole readings of the decision log on one model. As summed work by each model's lines:

| model | q8_0 | f16 |
|---|---|---|
| fast | 34039 s (9.46 h) | 23199 s (6.44 h) |
| deep | 88004 s (24.45 h) | 66341 s (18.43 h) |
| fast-vision | 86862 s (24.13 h) | 35974 s (9.99 h) |
| deep-moe | 224627 s (62.40 h) | 47822 s (13.28 h) |

- **On a model with one slot,** the title's request runs before the chat.
- **With several slots,** the readings share one device. How the rate is shared at depth is not measured; the only reading is Max's short questions at four busy (3.36 and 3.23 tok/s written) against two busy (4.13 to 4.16).
- **The attached file** is above the whole-text number, so it is taken in through retrieval: 424.1 s and 420.9 s with the installed small servers (section 9), then a chat over the ten pieces.
- **The driver's own requests** through Open WebUI's API carry no such side requests.

## 12. The counts of 4.8: the whole-text number

The five texts with the fewest characters per token, per chat model, and the number each gives, floor(W x c / t) (measure/counts 1):

| model (window) | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| fast (262144) | benchmarks/2026-11-k9.md 82370/42323: 510190 | PR #18 diff, whole 945115/362148: 684129 | reference.md 136963/49326: 727892 | sync_addenda 2026-11-20_T02_quick_add.md 3678/1307: 737693 | reference-build.md 23526/7807: 789957 |
| deep (262144) | the same counts as fast: 510190 | 684129 | 727892 | 737693 | 789957 |
| fast-vision (262144) | 82370/45427: 475329 | 945115/384042: 645127 | 136963/51647: 695181 | 3678/1334: 722762 | prompts/T04_prepush_check.md 25028/8762: 748794 |
| deep-moe (131072) | 82370/33469: 322579 | 945115/315023: 393235 | 136963/42981: 417673 | 3678/1110: 434308 | prompts/T04_prepush_check.md 25028/7536: 435306 |

The minimum falls on deep-moe: 322579 characters, against the decision log's 348504. Which base the number takes is Max's (R11).

## 13. A14 a, c, e, f, g

### a. The terms of the memory sum, in bytes

| term | figure | record |
|---|---|---|
| T, the box | 100777140224 | probe/memory 1 |
| a VM on the host at 12 GiB | vault 12884901888 + Q 433004544 = 13317906432; studio 12884901888 + 422633472 = 13307535360; both 26625441792 | measure/vm-convert-* 1 (largest Q) |
| Q in every reading | vault 298786816, 433004544, 332341248, 421490688, 299790336; studio 305192960, 422633472, 305192960, 397467648, 301203456 (probe/memory, convert, chat, attach, terms-end 2) | as named |
| a VM's own use in part 4 | section 9: idle 2110844928 and 2217816064, largest 3709300736 (studio converting) | measure/vm-* 1 |
| embed per slot count and cache | q8_0 2066030592, 4064485376, 8062316544 (1, 2, 4); f16 3825029120 (1); as installed 1009729536 | serve/embed 1; probe/memory 1 |
| rerank per slot count and cache | q8_0 2565136384, 5063598080, 10060570624; f16 4764999680; as installed 1009729536 | serve/rerank 1; probe/memory 1 |
| H, the host's own part | 1634566144 and 1572839424 (2125340672 during fast's load) | probe/memory 1; probe/terms-end 2 and 1 |
| MemAvailable before fast's base run | 72792453120, with the router stopped, the small servers as installed (partly in swap), both VMs with stacks idle, no other measuring unit | ppl/fast-max-base 2 |

### c. deep-moe at its bound

The file is 63387346208 bytes. For each load and probe: its bound, then its anonymous memory, the file's pages in its group (and RssFile), memory.events, and the rates beside them.

| load | bound (MemoryMax) | anonymous | file in the group (RssFile) | memory.events | SwapFree before, after | rates | record |
|---|---|---|---|---|---|---|---|
| q8_0, 1 slot | 70620377088 | 63628447744 | 6721032192 (6736134144) | max 14750, sock_throttled 48 | 8589922304, 8173158400 | reading 27.91, writing 11.71 tok/s | serve/deep-moe-q8-1 |
| q8_0, 2 slots | 71008899072 | 66218213376 | 4525674496 (5775151104) | max 15927, sock_throttled 18 | 8195145728, 6595358720 | 28.59, 11.62 | serve/deep-moe-q8-2 |
| q8_0, 4 slots | 72059379712 | 71397441536 | 380035072 (1041592320) | max 112916, sock_throttled 40 | 6622912512, 6369296384 | 20.53, 1.70 | serve/deep-moe-q8-k |
| f16, 1 slot | 72778911744 | 65907224576 | 6606540800 (6607986688) | max 17413, sock_throttled 24 | 6401650688, 6363324416 | 26.96, 11.85 | serve/deep-moe-f16-1 |
| probe q8_0 | 72755314688 | 63610470400 | 8887156736 (8812642304; 8277872640 after) | max 10585, sock_throttled 22 | 6385369088, 6349242368 | 16482 tokens in 1301.9 s (12.66 tok/s), writing 4.41 | depth-probe/deep-moe 1 |
| probe f16 | 72666537984 | 65887158272 | 6419083264 (6337912832; 5829332992 after) | max 14879, sock_throttled 45 | 6385057792, 6351192064 | 591.3 s (27.88 tok/s), writing 3.75 | depth-probe/deep-moe-f16 1 |

Every load's group reached its bound (memory.peak equal to MemoryMax), and the file's pages were given back and read again. During these loads the box's SwapFree fell from 8589922304 to 6363324416: the installed small servers' memory went to swap (VmSwap 1076031488 and 1044586496 at the end). The 4-slot load wrote at 1.70 tok/s against 11.71 at 1 slot.

### e. D95's three figures per chat model, nothing proposed

**Memory the 8-bit cache saves, at 1 slot** (f16 need minus q8 need, bytes; one window by the header beside it):

| model | measured | by the header |
|---|---|---|
| fast | 2563248128 | 2516582400 |
| deep | 8094068736 | 8053063680 |
| fast-vision | 2652147712 | 2516582400 |
| deep-moe | 2278776832 (both loads at the bound) | 2264924160 (the code's fallback bytes per token) |

**Deviation it adds** (Mean KLD and same top):

| model | at 512 | at the largest chunk | the depth answers, f16 against q8 |
|---|---|---|---|
| fast | 0.004831, 95.098 % | 0.006276, 96.137 % (48128 x 2) | none differ (full depth, 23 positions) |
| deep | 0.000557, 98.186 % | not run (A14 point 1) | none differ (16384, 11 positions) |
| fast-vision | 0.096168, 86.078 % (flash attention off alone at 16 bits: 0.074537, 88.113 %) | not run | none differ (16384, 21) |
| deep-moe | 0.039773, 89.412 % (flash attention off alone at 16 bits: 0.027099, 90.931 %) | not run | none differ (16384, 26) |

**Time it costs:**

| model | measured (q8_0 against f16) | decision log's size by both lines (projection) |
|---|---|---|
| fast | 5731.2 s against 3904.5 s, the full depth | 5673 s against 3867 s (misfit 2.975 / 1.054 and 1.938 / 0.295) |
| deep | 563.9 s against 478.0 s at 16384 | 14667 s (4.07 h) against 11057 s (3.07 h) |
| fast-vision | 561.6 s against 351.0 s | 14477 s (4.02 h) against 5996 s (1.67 h) |
| deep-moe | 1301.9 s against 591.3 s (both at the bound) | 37438 s (10.40 h) against 7970 s (2.21 h) |

Writing rates at depth, q8 against f16: fast 2.96 against 4.37, deep 1.92 against 2.14, fast-vision 8.82 against 6.24, deep-moe 4.41 against 3.75 tok/s.

### f. fast-vision's two perplexities of the base

The base run printed 621.1777 +/- 51.04881 (ppl/fast-vision-512-base 2). The comparing runs read it back as Mean PPL(base) 578.566382 (ppl/fast-vision-512-q8 1, ppl/fast-vision-512-fa-off 2).

The source reading, tools/perplexity/perplexity.cpp at b12359:
- **Line 86:** the base file stores each log-probability in 16 bits over at most 16 nats below the top logit.
- **Lines 92 to 101:** a logit below that floor is stored as the floor.
- **Line 106:** the base run's own estimate takes the exact value.
- **Line 214:** the comparing run's nll_base reads the stored value.
- **Line 230:** the KLD's sum leaves out every entry at or below -16.

A token whose log-probability lies more than 16 nats below the top therefore counts at the floor in Mean PPL(base). Read in the source; no run shows it.

By this, a run identical to the base would read PPL(Q) at the exact 621.1777 and PPL(base) at 578.566382: a ratio of 1.07365, not 1. Against the exact base, the q8_0 run's PPL(Q) 631.947356 gives 1.01734, and flash attention off's 628.603553 gives 1.01195.

The other bases read back as printed:
- deep-moe: 58.7441 against 58.744070;
- fast at 512: 15.4783 against 15.478336;
- fast at 48128: 5.7765 against 5.774952 (ratio 1.00027).

### g. Every defect of the measuring side that touched a figure

| defect | what it did | runs it touched | where it stands |
|---|---|---|---|
| the journal's summary | busy_at_once read the children at the top level: "0 tasks busy at once", @SLOTSK@ 1 | probe/journal-two 1 | fixed; attempt 2: 4 (A6) |
| the work counter of measure/counts | read live processes only: no counter grew, a stop (exit 3) after 31 s | measure/counts 1's first verdict | fixed (A5: the group's CPU time); the result came from the unit that ran |
| the count's glob | measure-counts-*.json also matched measure-counts-1.latest.json, which sorts last: text_tokens null | ppl/fast-max-base 1, ppl/fast-max-q8 1 | moot: the tool's own tokenizer counts (72f142c) |
| D1 | the comparing run removed the shared base: "failed to open" | ppl/fast-vision-512-fa-off 1, ppl/deep-moe-512-fa-off 1 | fixed (72f142c); attempt 2 of the bases and of the fa-off runs |
| D2 | the chunk by memory alone, 68096, above half the text: the tool refused (136192 needed against 106452), base file 12 bytes; and 0 bytes of weights for the CPU entries | ppl/fast-max-base 1, ppl/fast-max-q8 1 | fixed (72f142c, A13 point 3 d and e); attempt 2 at 48128 |
| D3 | a run with no result recorded exit 0 | the four runs above | fixed (72f142c); their record lines carry a note of their cause (0af6c43) |
| D4 | the final estimate not found (the prefix "<time> I ") | ppl/fast-512-base 1, ppl/deep-512-base 1, ppl/fast-vision-512-base 1, ppl/deep-moe-512-base 1, ppl/fast-max-base 1 | fixed (72f142c); fast's 512 estimate stands in its fetched log; deep's 512 estimate is in no record (its log removed by serve/clean) |
| D5, first form | the unit ran with --wait --collect; its group was gone when read, and {} was recorded | the twelve first perplexity runs (fast, deep, fast-vision and deep-moe at 512, base and q8; both fa-off; fast-max base and q8) | replaced by the second form |
| D5, second form (the fix of 72f142c) | RemainAfterExit kept the unit, but systemd 255 removes a service's group when it enters "exited" (src/core/service.c lines 1262 to 1265 at v255.4) and keeps no memory counter of it (src/core/cgroup.c line 3134, lines 4046 to 4100): the four counters absent | ppl/fast-vision-512-base 2, ppl/fast-vision-512-fa-off 2, ppl/deep-moe-512-base 2, ppl/deep-moe-512-fa-off 2, ppl/fast-max-base 2, ppl/fast-max-q8 2 | no third fix (A14 point 2): c693245 lists the four as absent with that cause; no code, comment or test says they are read after the tool's end |
| the judge | U+2011 hyphens in the date: "date False" | depth-probe/deep-moe 1 | A13 point 2's rule (72f142c); the verdict by it beside the record (0af6c43) |
| the kernel count | journalctl's own "-- No entries --" counted as a kernel line | probe/kernel-gpu-wd0 2's count, depth/fast-f16-wd0 1's kernel count | fixed (aefc42b); depth/fast-f16-wd0's line carries the corrected count (f7daa77) |
| the stretch rates by poll times | each up to 15 s late | depth/fast-f16-wd0 1's first report | replaced by the log (probe/depth-log-fast-f16-wd0 1) |
| the embedding's q8-against-f16 field | not computed | serve/embed 1 | not fixed; each serve's cosine against the installed server stands |
| the order of probe/terms-end | read 2 s after engine/start-chat, during fast's startup load | probe/terms-end 1 (H 2125340672) | attempt 2, named before it ran: 1572839424 |
| the measuring bound at MemAvailable | deep-moe's groups took all the box had; the kernel swapped the installed small servers | deep-moe's four loads and two probes, their MemAvailable before; probe/terms-end 1 and 2's small servers | seen, not changed (section 5 of the plan) |

## 14. What the session proposes for each value of D104 (6.3)

| name | proposed | the measurement behind it |
|---|---|---|
| engine.SLOTS (K) | 4 | four tasks busy at once, the installed server's four slots (probe/journal-two 2); task 386 named, and by the thread's reading it did not wait |
| the slots per chat entry | min(K, the sum's bound): fast 4, deep 4, fast-vision 4, deep-moe 2 at 12 GiB domains; 4 for every entry at the VM_RAM_GB below (deep-moe's bound 9, with Q as measured at 12 GiB) | section 3.1 |
| SLOTS_EMBED, SLOTS_RERANK | Max's choice (D102 point 3): slots bought no time (461.1, 463.1, 461.8 s; 104.2, 104.8, 104.2 s), each slot costs 1998454784 and 2498461696 bytes | section 6 |
| models.json min_ram (B), window_ram (R), min_vram, q8_0 | fast 21524766720, 2949898240, 21341159424; deep 20575965184, 9346609152, 20294365184; fast-vision 13919825920, 3034353664, null; deep-moe 61038682112, 2589765632, null; embed 67575808, 1998454784, null; rerank 66674688, 2498461696, null | sections 3 and 6 |
| min_ram's second way, for the CPU entries | B plus the file: fast-vision 28537971744; deep-moe 124426028320 (more than the box); embed 706726400; rerank 705827872 | the files' sizes (probe/headers 1) |
| HOST_RAM_BYTES | 1634566144, the larger of the two settled readings (beside 1572839424) | probe/memory 1; probe/terms-end 2 |
| VM_QEMU_RAM_BYTES | vault 433004544, studio 422633472, the largest readings, at 12 GiB domains | measure/vm-convert-vault 1, measure/vm-convert-studio 1 |
| VM_RAM_GB | 4: the largest need 3709300736 plus the part outside MemTotal 342704128 (measured at 12 GiB) is 4052004864, up to whole GiB. Not sampled: the full chat's VM side (R12 b, stage 2's measure/vm-trial) and a 60 MiB upload | section 9 |
| MIN_RAM_BYTES | 79339753472 = V at 4 GiB (2 x 4294967296 + 433004544 + 422633472 = 9445572608) + S at 1 slot q8_0 each (4631166976) + H (1634566144) + deep-moe's 1 slot q8_0 (63628447744); with deep-moe at f16, 81618530304; each slot more on both small servers adds 4496916480 | sections 3, 6, 9 |
| WHOLE_TEXT_CHARS_PER_TOKEN | the pair of each model's fewest: fast (82370, 42323), deep (82370, 42323), fast-vision (82370, 45427), deep-moe (82370, 33469); the base is Max's (R11) | section 12 |
| ENGINE_START_MEASURED_S | 5.7 s, the slowest start to /health 200 (rerank, 4 slots); 1.7 s at 1 slot; the router 0.6 s | serve/rerank 1, serve/router-fast 1 |
| KNOWN_ANSWER_MEASURED_S | 84.9 s, deep-moe at 4 slots, load included (75.1 + 9.839, at its bound); at 2 slots 74.6 s, at 1 slot 75.2 s | serve/deep-moe-q8-k, -q8-2, -q8-1 |
| VM_SHUTDOWN_MEASURED_S | 5.179 s (studio; vault 5.163 s) | probe/vm-shutdown 1 |
| the 8-bit cache | nothing proposed (D95): section 13 e | |

Where two real limits compete, with the box's figures:
1. **deep-moe's window against the memory.** At 12 GiB domains, the margin is +4257517568 at 1 slot, +1667751936 at 2 and -3511476224 at 4. Every load ran at its bound, giving its file's pages back and pushing the installed small servers into swap; at 4 slots it wrote at 1.70 against 11.71 tok/s.
2. **The small servers' slots against the chat models' slots.** An embed and rerank slot pair costs 4496916480 bytes, which deep-moe's margin at 2 slots does not hold, and those slots bought no time here.
3. **The VMs' memory against the room.** Each GiB of vm_ram_gb takes 2147483648 bytes of the room.
4. **The CPU entries' min_ram.** Anonymous memory only, or plus the file's pages: the weights are read again from the disk, against fewer slots.
5. **The 8-bit cache's memory, deviation and time** (section 13 e; D95, Max's).

## 15. The state of the box at the end

- The router runs with fast loaded at the installed settings, after engine/start-chat. The chat role's sockets are started, and the embedding and reranker servers run as installed, with memory in swap.
- @W@ and @E@ are removed and shown gone (serve/clean 1). Before that, probe/serve-folders 1 named what the record does not hold:
  - 47 of the 54 serve logs;
  - 11 progress files;
  - 78 texts sent by stdin;
  - the three base files (27682170668 bytes; never fetched, A4 point 6);
  - the decision log's copy;
  - the measuring router's preset (404 bytes).
- The kernel's request timeout reads 20000.
- Nothing of stage 2 ran. Nothing is pushed.
