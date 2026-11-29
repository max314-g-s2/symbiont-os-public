# T06a, the D104 proposals after stage 1, as given to Max (2026-11-24, about 23:00 UTC)

Source: the session's stage report as Max attached it (/mnt/user-data/uploads/fed78a47-attachment.txt, 543 lines; committed on the
session's branch as docs/runs/2026-11-24_T06a/stage1-report.md at f2578a8, not pushed). The thread's arithmetic:
d104/d104_sums.py with transcript_d104_sums.txt, d104/trial_packages.py with transcript_trial_packages.txt. Source readings at
b12359: common/common.h lines 654 and 656; tools/server/server-context.cpp lines 4415 to 4428, 4526 to 4556, 4583 to 4612, 2791 to 2794.

## What stage 1 changes

1. The VMs hold 12 GiB each and use 3.7 GB (largest need in a guest 3709300736 bytes, the Studio converting the 40-page document;
   report section 9). At 4 GiB per VM the sum's room is 85.07 GB in place of 67.89 GB.
2. The two CPU models keep their weights as anonymous memory, about the size of their file (section 3). The plan's choice
   "anonymous only, or plus the file" is void in that form: plus the file counts deep-moe at 124.4 GB.
3. The 8-bit cache: section 13 e.
4. The title request as the page ships it wrote 1000 tokens, its cap, in 301.7 s and returned no title (section 2; A6).

Erratum (m), the thread's: the sum approved in three plan rounds, B + n R, has no term for the server's context checkpoints. The
handoff named them as standing in no figure (stage 2, the fills) and D102 point 3 named them; the thread let the sum pass without
one. At the pin: up to 32 per slot (common.h line 654), at least 8192 tokens apart at the starts of user messages (line 656), and
at two points before a prompt's end; a prompt of one message makes up to three (server-context.cpp lines 4526 to 4556 and 4583 to
4612); made for a model that cannot remove part of a sequence or that attends over a sliding window (lines 4415 to 4428); the size
line is printed at trace level only (lines 2791 to 2794; log.h lines 25 and 123). Stage 1's only figures are the instances' growth
over one request (section 8): fast +179916800 and +46489600 (device) over 106542 tokens; deep +365154304 and +96194560 over 16427;
fast-vision +354897920 (q8) and +554491904 (f16); deep-moe +126554112 (q8) and +130424832 (f16). Divided by three and times 32:
2.4, 4.9, 3.8 and 5.9, 1.4 GB per slot. The thread's arithmetic from one request each; the growth may hold more than checkpoints.
Bounded: nothing was built on the sum.

## Values proposed from the measurements

- engine.SLOTS (K): 4 (four tasks busy at once, probe/journal-two 2: two chats and two title requests). 2 if the page's side
  requests go (question 3), by the replica's structure (R10), counted again in Max's look.
- HOST_RAM_BYTES: 1634566144 (probe/memory 1, the larger settled reading; 1572839424 at the end; 2125340672 during a load is named
  in its row and not taken).
- VM_QEMU_RAM_BYTES: vault 433004544, studio 422633472 (measure/vm-convert-* 1, the largest of five readings each, at 12 GiB).
- VM_RAM_GB: 4. 3709300736 + 342704128 (the part of a 12 GiB domain outside the guest's MemTotal) = 4052004864, up to whole GiB
  (4294967296); spare 242962432 bytes; the guests have no swap; nothing above 40 pages was converted (question 2).
- models.json, 8-bit: min_ram, window_ram, min_vram: fast 21524766720, 2949898240, 21341159424; deep 20575965184, 9346609152,
  20294365184; fast-vision 13919825920, 3034353664, null; deep-moe 61038682112, 2589765632, null; embed 67575808, 1998454784;
  rerank 66674688, 2498461696. 16-bit window_ram, derived (1-slot f16 need minus the q8 base): fast 5513146368, deep 17440677888,
  fast-vision 5686501376, deep-moe 4868542464, embed 3757453312, rerank 4698324992.
- ENGINE_START_MEASURED_S 5.7 (rerank, 4 slots; the slowest start measured). KNOWN_ANSWER_MEASURED_S 84.9 (deep-moe, 4 slots, at
  its bound; the slowest measured). VM_SHUTDOWN_MEASURED_S 5.179.
- WHOLE_TEXT_CHARS_PER_TOKEN: fast and deep (82370, 42323), fast-vision (82370, 45427), deep-moe (82370, 33469); qwen3-32b: the
  thread's count, owed with the revision (R11 b).
- MIN_RAM_BYTES: by 4.4's formula once the checkpoint term is measured; without it 86393208352 with the file parts counted.

## Max's four questions

1. Cache type per model (D95).
2. One PDF of real size before the VMs' memory is set.
3. The page's title, tags and follow-up requests: on or off.
4. Which trial runs are made (packages 1 to 3; transcript_trial_packages.txt).

## Four proposals, Max's to overrule

A. The two small servers: one slot each (461.1, 463.1, 461.8 s and 104.2, 104.8, 104.2 s at 1, 2, 4 slots; a pair of slots costs
   4496916480 bytes).
B. The file part of an entry on the CPU is counted at the least amount the box showed working: deep-moe 5775151104 (its RssFile at
   the 2-slot load, 11.62 tok/s; at 1041592320 it wrote 1.70 tok/s); fast-vision and the two small servers their whole file
   (14618145824; 639150592 and 639153184), because no smaller state was measured, and for the small servers the weights are there.
C. The checkpoints are counted in the sum at the server's own 32 per slot, and their size per model and cache type is measured on
   the box before the build.
D. The whole-text number takes D101's own base, the fewest characters per token over the set: 322579 characters (deep-moe,
   docs/benchmarks/2026-11-k9.md, 82370 characters and 33469 tokens). The decision log (348504 characters) is then above it.
