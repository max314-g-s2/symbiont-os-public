#!/usr/bin/env python3
# ruff: noqa: E501
# The step table below reproduces the approved T02 plan's `--list` output line for line, so its
# lines keep their length; everything else in this file follows the 100-column rule by hand.
"""Engine benchmark of T02 on the K9: llama.cpp v1.0.0 on CPU, Vulkan and SYCL (D3, D42 to D47).

Developer tool with two roles in one file, standard library only (Python 3.12):

- In the dev qube it is the orchestrator. It runs the committed step list (``STEP_TABLE``) over
  ``ssh -o BatchMode=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=4``, one ``ssh`` per
  step, and writes every fetched output, redacted, under ``--out`` with a sidecar per file.
  Every command that reaches the box is a step of the list or the poll and fetch form of the
  list's header (R2 of the plan review); ``commands.jsonl`` is the record.
- On the box, copied to ``/srv/symbiont-bench/driver/``, it is the driver: ``box exec`` runs one
  measurement inside a transient systemd unit and keeps its output on the scratch volume,
  ``box fetch`` downloads one file with size and sha256 checks, ``box unwheel`` unpacks the
  oneAPI runtime wheels, ``box make-key`` writes the run's API key, and ``box serve``,
  ``box swap`` and ``box router`` drive ``llama-server``.

Nothing in this file names a machine: the host is ``--host`` (no default), the login, the host
name, the volume group and the CPU counts are read from the box at run time (placeholders
``@USER@``, ``@HOST@``, ``@VG@``, ``@CORES@``, ``@CPUS@``), validated, and the login and the host
name never enter a committed file.

Exit codes: 0 done (or stopped at ``--through``); 1 the box does not answer; 2 usage; 3 a stop
condition of the handoff; 4 waiting for Max (the passphrase after a reboot or a power cut);
5 a lost connection or a step that ran out of time (run ``--resume``).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import glob
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

REPO = Path(__file__).resolve().parents[1]
DEFAULT_OUT = "docs/benchmarks/2026-11-k9"
REPORT = "docs/benchmarks/2026-11-k9.md"
QUBE_ARCHIVES = "~/symbiont-archive/llama-b12359"
FETCHED = "~/symbiont-archive/bench-2026-11-k9-fetched"

BENCH = "/srv/symbiont-bench"
BUILD = "b12359"
COMMIT = "b1b770d90d94cad9e9ea5b993bdbc383a522fb28"
LLAMA_VERSION = "v1.0.0, release build b12359"
REPO_GH = "ggml-org/llama.cpp"

SSH_OPTIONS = (
    "-o",
    "BatchMode=yes",
    "-o",
    "ServerAliveInterval=15",
    "-o",
    "ServerAliveCountMax=4",
)
POLL_SECONDS = 60.0
LOST_AFTER_SECONDS = 600.0
CHUNK = 1 << 20

# --- what is downloaded (the plan's resolution tables; A7: a download list, not a pin) --------


@dataclass(frozen=True)
class Model:
    key: str
    repo: str
    rev: str
    file: str
    size: int
    sha256: str
    quant: str
    role: str  # benchmarked, control, support


MODELS: dict[str, Model] = {
    m.key: m
    for m in (
        Model(
            "fast",
            "ggml-org/Qwen3.6-35B-A3B-GGUF",
            "52f9f9b8052fb9c8b69bba4a95eda0f319ac3d2a",
            "Qwen3.6-35B-A3B-Q4_K_M.gguf",
            20542732576,
            "f4ffe03c9139e6a905a5d346f77d9fabdd179367c3280dfd005d1e75ca5ed8c8",
            "Q4_K_M",
            "benchmarked",
        ),
        Model(
            "dense",
            "ggml-org/gemma-4-31B-it-GGUF",
            "f39d380138390ea246513ff0f087352f3cfc3a1b",
            "gemma-4-31B-it-Q4_0.gguf",
            17992313088,
            "031dc1c5fa9c5a0abbf3c39c5173fb2af65f5ac2dc2a090268561d3c72dcd834",
            "Q4_0",
            "benchmarked",
        ),
        Model(
            "moe",
            "ggml-org/gpt-oss-120b-GGUF",
            "f59990363fbbb67f01bce03e5e7bf0929e3e320b",
            "gpt-oss-120b-MXFP4.gguf",
            63387346208,
            "582bd40f6886200101f4c4ed9f25f3fe80cc14c86e9e2b37746cd8904a0c622d",
            "MXFP4",
            "benchmarked",
        ),
        Model(
            "ctl-moe",
            "ggml-org/Qwen3-30B-A3B-GGUF",
            "5e715e4820c9800095ca3e0b217139ceb2ba38f0",
            "Qwen3-30B-A3B-Q4_K_M.gguf",
            18556686240,
            "642a1eda167db5f55de673cbd19fd8b4aac69c766d01bdbeaf5820f457c7790d",
            "Q4_K_M",
            "control",
        ),
        Model(
            "ctl-dense",
            "ggml-org/Qwen3-32B-GGUF",
            "e4005dee6f6a2628021dc11026193fd389c476ba",
            "Qwen3-32B-Q4_K_M.gguf",
            19762149152,
            "4d7312a48e7f11572045afe2b27b3bc3407f3f01ceb9aedb594ea82364f91194",
            "Q4_K_M",
            "control",
        ),
        Model(
            "vision",
            "ggml-org/gemma-4-26B-A4B-it-GGUF",
            "1ca99aae748b4b01f609fa51eb23682ee5f00b85",
            "gemma-4-26B-A4B-it-Q4_0.gguf",
            14618145824,
            "d208665ab1cd3a69f7a9a4bc59430e8448c8093d9b06334f566ac59d6d504a03",
            "Q4_0",
            "support",
        ),
        Model(
            "deep-alt",
            "ggml-org/Qwen3.8-27B-GGUF",
            "c1869413dece09109e55b7dcc2c77ef382b0d0bd",
            "Qwen3.8-27B-Q4_K_M.gguf",
            19403684480,
            "d15d4b6de55f662ac40e867702d31afe738d032fa06b829b2b1a21a49d4a48ee",
            "Q4_K_M",
            "support",
        ),
        Model(
            "embed",
            "Qwen/Qwen3-Embedding-0.6B-GGUF",
            "370f27d7550e0def9b39c1f16d3fbaa13aa67728",
            "Qwen3-Embedding-0.6B-Q8_0.gguf",
            639150592,
            "06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439",
            "Q8_0",
            "support",
        ),
        Model(
            "rerank",
            "ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF",
            "a02f48bb4f057028298c21fa033da2b30d7742d5",
            "qwen3-reranker-0.6b-q8_0.gguf",
            639153184,
            "22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48",
            "Q8_0",
            "support",
        ),
    )
}
BENCHMARKED = ("fast", "dense", "moe")
CONTROLS = ("ctl-moe", "ctl-dense")

ARCHIVES: dict[str, tuple[str, int, str]] = {
    "cpu": (
        "llama-b12359-bin-ubuntu-x64.tar.gz",
        23311084,
        "0bc1f091e8916102b6d8f2cf944233a620e90a0f856c72d0ce41150c65c2e72e",
    ),
    "vulkan": (
        "llama-b12359-bin-ubuntu-vulkan-x64.tar.gz",
        36153377,
        "19b60f00395a3f4954e46a5037695bc1d843404fc9d3124f82a612ecd8fbe9f0",
    ),
    "sycl16": (
        "llama-b12359-bin-ubuntu-sycl-fp16-x64.tar.gz",
        67060089,
        "d99294800f95a9d65440a067a04ca89fe4eb35966a69243c176b8a4392fef18c",
    ),
    "sycl32": (
        "llama-b12359-bin-ubuntu-sycl-fp32-x64.tar.gz",
        66974937,
        "d5238b1af1314322206048559a6101d07527771d4cdaa78136c851f3e1e840ad",
    ),
}
BACKENDS = ("cpu", "vulkan", "sycl16", "sycl32")
GPU_BACKENDS = ("vulkan", "sycl16", "sycl32")
# A13b: perplexity variants, reported only; counted neither for D47 nor for spec §8's rule
REPORT_ONLY = (
    "run/vulkan/dense/ppl-fa0",
    "run/vulkan/dense/ppl-b512",
    "run/cpu/dense/ppl-b512",
    "run/vulkan/fast/ppl-fa0",
    "run/vulkan/moe/ppl-fa0",
)
BACKEND_NAME = {"vulkan": "Vulkan", "sycl16": "SYCL", "sycl32": "SYCL", "cpu": "CPU"}
# A14: the steps of the thread's review answer stand in sections named "A14..."; they are reported
# only: no verdict, counted neither for D47 nor for spec §8's rule, and an exit code stops no leg
A14_SECTION = "A14"
# A15c: the thread's answer A15 adds two such cells, in a section named "A15..."
A15_SECTION = "A15"
# A14g: the Vulkan archive's binary without offload, and A15c: with no device; under no device rule
NO_DEVICE_RULE = (
    "run/vulkan/moe/bench-ngl0",
    "run/vulkan/moe/bench-devnone",
    "run/vulkan/fast/bench-devnone",
)

# The reference build (docs/reference-build.md "Models"; docs/reference.md rows ref_build_tps_*).
REF_SIZES = {"ctl-moe": 18556699314, "ctl-dense": 20201253829}
REF_RATES = {
    "ctl-moe": ("ref_build_tps_moe_30b_a3b", "18 to 22 tok/s"),
    "ctl-dense": ("ref_build_tps_dense_32b", "3.0 to 3.5 tok/s"),
    "fast": ("ref_build_tps_moe_30b_a3b", "18 to 22 tok/s"),
    "dense": ("ref_build_tps_dense_32b", "3.0 to 3.5 tok/s"),
}

# --- the ten known-answer prompts (frozen from the first run on the box on, A5) --------------

PROMPTS: tuple[tuple[int, str, str], ...] = (
    (1, "What is the capital of France? Answer with the city name only.", r"\bparis\b"),
    (2, "What is 7 multiplied by 8? Answer with the number only.", r"\b56\b"),
    (3, "What is the chemical symbol for gold? Answer with the symbol only.", r"\bau\b"),
    (4, "How many days does a leap year have? Answer with the number only.", r"\b366\b"),
    (5, "Which planet of the solar system is the largest? Answer with one word.", r"\bjupiter\b"),
    (
        6,
        "At what temperature in degrees Celsius does water boil at sea level? "
        "Answer with the number only.",
        r"\b100\b",
    ),
    (7, "Who wrote the play Romeo and Juliet? Answer with the surname only.", r"\bshakespeare\b"),
    (8, "What is the square root of 144? Answer with the number only.", r"\b12\b"),
    (9, 'Translate the German word "Hund" into English. Answer with one word.', r"\bdog\b"),
    (10, "In which year did the Second World War end? Answer with the year only.", r"\b1945\b"),
)
ANSWER_MAX_CHARS = 200
PPL_TOLERANCE = 0.01  # D47
RULE_MARGIN = 0.10  # spec §8: a difference under 10 percent keeps Vulkan


def normalise_answer(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[*_`]", "", text).strip()


def judge(content: str | None, expected: str) -> tuple[bool, str]:
    """The rule of the plan: the final answer only; reasoning is never judged."""
    if content is None or not content.strip():
        return False, "no final answer"
    text = normalise_answer(content)
    if len(text) > ANSWER_MAX_CHARS:
        return False, f"longer than {ANSWER_MAX_CHARS} characters"
    if re.search(expected, text, flags=re.IGNORECASE):
        return True, "pass"
    return False, "expected content missing"


def prompt_by_id(pid: int) -> tuple[int, str, str]:
    for p in PROMPTS:
        if p[0] == pid:
            return p
    raise KeyError(pid)


# --- the committed step list ------------------------------------------------------------------

LIST_HEADER = """\
bench_engine.py: the T02 step list. llama.cpp v1.0.0 = release build b12359, commit b1b770d90d94cad9e9ea5b993bdbc383a522fb28.
$B=/srv/symbiont-bench  $M=$B/models  $D=$B/driver/bench_engine.py  $L(x)=$B/bin/x/llama-b12359  $Q=~/symbiont-archive/llama-b12359 (dev qube)
$E=env HOME=$B/home XDG_CACHE_HOME=$B/home/.cache LC_ALL=C   $W=$B/data/wikitext-2-raw/wiki.test.raw   $K=--key-file $B/run/api-key
models: $m(fast)=$M/Qwen3.6-35B-A3B-Q4_K_M.gguf  $m(dense)=$M/gemma-4-31B-it-Q4_0.gguf  $m(moe)=$M/gpt-oss-120b-MXFP4.gguf
        $m(ctl-moe)=$M/Qwen3-30B-A3B-Q4_K_M.gguf  $m(ctl-dense)=$M/Qwen3-32B-Q4_K_M.gguf  $m(vision)=$M/gemma-4-26B-A4B-it-Q4_0.gguf
        $m(deep-alt)=$M/Qwen3.8-27B-Q4_K_M.gguf  $m(embed)=$M/Qwen3-Embedding-0.6B-Q8_0.gguf  $m(rerank)=$M/qwen3-reranker-0.6b-q8_0.gguf
        GPU backends (vulkan, sycl16, sycl32) add -ngl 99 to every llama tool and --ngl 99 to the driver;
        their llama-perplexity runs add -lv 4 and their driver runs --lv 4, so the log holds the "using device" line (A12);
        a run on @FAV@ gets both when @FAV@ is a GPU backend.
placeholders, read from the box and validated: @USER@ (probe/id), @HOST@ (probe/hostname), @VG@ (probe/root-vg),
        @CORES@ and @CPUS@ (probe/lscpu), @FAV@ (the backend spec §8's rule favours on the results so far);
        @USER@ and @HOST@ stay unfilled in commands.jsonl and every sidecar
fetched originals: ~/symbiont-archive/bench-2026-11-k9-fetched/ (dev qube, outside the clone, mode 0700); their redacted
        forms (login, host name, addresses, MACs; rule in the plan, R12) are what goes under --out
how: ssh      ssh -o BatchMode=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <host> '<command>'
     scp      scp -o BatchMode=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=4 <files> <host>:<dir>
     unit     sudo -n systemd-run --quiet --collect --unit=symbiont-bench-<slug> --uid=@USER@ --gid=@USER@
                -p SupplementaryGroups=render -p SupplementaryGroups=video -p WorkingDirectory=$B
                -E HOME=$B/home -E XDG_CACHE_HOME=$B/home/.cache -E LC_ALL=C
                /usr/bin/python3 -I $D box exec --run $B/runs/<slug>/<attempt> -- <command>
     sunit    unit, plus -E LD_LIBRARY_PATH=$B/oneapi/lib -E ONEAPI_DEVICE_SELECTOR=level_zero:gpu -E SYCL_CACHE_PERSISTENT=1
     rootunit sudo -n systemd-run --quiet --collect --unit=symbiont-bench-<slug> -E DEBIAN_FRONTEND=noninteractive
                /bin/sh -c '<command>; echo exit=$?'
     local    in the dev qube, outside the clone, working directory $Q, file names relative (local-repo: inside the clone)
after a unit: read-only polls once a minute (cat $B/runs/<slug>/<attempt>/rc; systemctl is-active symbiont-bench-<slug>), then
read-only fetches (cat of stdout, stderr, meta.json; for a rootunit sudo -n journalctl -u symbiont-bench-<slug> -o cat --no-pager).
marks: read-only; writing:pkg (apt, D42); writing:reboot; writing:volume (D43); writing:bench (only under $B);
       writing:cache (drops the page cache, changes no file); writing:qube (dev qube, outside the clone); writing:repo (the report)
device rule: a GPU result counts only if it names the Intel Arc iGPU (llama-bench: backends, gpu_info, n_gpu_layers 99;
       other tools: the log's "using device" line); else it is reported, not used, and its leg stops.
"""

_WHEEL = "python3 -I $D box fetch --url https://files.pythonhosted.org/packages/"
_DROP = "sudo -n sh -c 'sync; echo 1 > /proc/sys/vm/drop_caches'"

STEP_TABLE = (
    """\

label                         mark            how       command
== part 0: probes ==
probe/connect                 read-only       ssh       true
    expect: exit 0, no output; exit 255 is the stop "the box does not answer"
probe/id                      read-only       ssh       id
    expect: uid=<n>(<login>) gid=<n>(<login>) groups=... (redacted on fetch); render is not among the groups; fills @USER@
probe/hostname                read-only       ssh       hostname
    expect: one line, the box's host name; fills @HOST@; the output is not written under --out (commands.jsonl: the step and its exit code only)
probe/dri                     read-only       ssh       ls -l /dev/dri/
    expect: by-path, card<n>, renderD128; renderD128 is crw-rw----+ root render 226, 128
probe/uname                   read-only       ssh       uname -r
    expect: 6.8.0-149-generic (row k9_fresh_os)
probe/os-release              read-only       ssh       cat /etc/os-release
    expect: VERSION="24.04.5 LTS (Noble Numbat)"
probe/root-vg                 read-only       ssh       LC_ALL=C sudo -n lvs --reportformat json --units b --nosuffix -o vg_name,lv_name,lv_size "$(findmnt -no SOURCE /)"
    expect: one volume ubuntu-lv of 107374182400 bytes; its vg_name fills @VG@
probe/vgs                     read-only       ssh       LC_ALL=C sudo -n vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free
    expect: vg_free 889532186624 (row k9_fresh_vg_free); under 322122547200 (300 GiB) is the stop "the scratch volume cannot be created"
probe/lvs                     read-only       ssh       LC_ALL=C sudo -n lvs --reportformat json --units b --nosuffix -o vg_name,lv_name,lv_size
    expect: ubuntu-lv only (an existing symbiont-bench means a resumed run: vol/lvcreate and vol/mkfs are skipped)
probe/free                    read-only       ssh       LC_ALL=C free -b
    expect: Mem total between 95 and 104 GB (row k9_ram_gb)
probe/lscpu                   read-only       ssh       LC_ALL=C lscpu
    expect: Model name Intel(R) Core(TM) Ultra 5 125H, CPU(s) 18, 14 cores (Core(s) per socket x Socket(s)); fills @CPUS@ and @CORES@
probe/lspci                   read-only       ssh       LC_ALL=C lspci -nnk
    expect: the VGA line of the Meteor Lake Arc iGPU (vendor 8086) with "Kernel driver in use: i915"
probe/cpufreq                 read-only       ssh       cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_driver /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor
    expect: intel_pstate, powersave (reported; nothing is changed)
probe/packages                read-only       ssh       dpkg-query -W -f='${Package} ${Version} ${db:Status-Abbrev}\\n' linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools libze1 libze-intel-gpu1
    expect: none of the six in state ii; exit 0 or 1
probe/timers                  read-only       ssh       systemctl list-timers --all --no-pager
    expect: Ubuntu's timers, among them apt-daily, apt-daily-upgrade, dpkg-db-backup, fwupd-refresh, logrotate, man-db, motd-news
probe/auto-upgrades           read-only       ssh       cat /etc/apt/apt.conf.d/20auto-upgrades
    expect: APT::Periodic::Update-Package-Lists "1"; APT::Periodic::Unattended-Upgrade "1";
probe/df-root                 read-only       ssh       df -B1 /
    expect: the ext4 root on the 100 GiB volume
== part 0: the HWE stack and Vulkan (D42) ==
pkg/apt-update                writing:pkg     ssh       sudo -n apt-get update
    expect: exit 0; last line "Reading package lists..."
pkg/sim-hwe                   read-only       ssh       apt-get -s install --install-recommends linux-generic-hwe-24.04
    expect: Inst linux-generic-hwe-24.04 (7.0.0-43.43~24.04.1), linux-image-generic-hwe-24.04, linux-headers-generic-hwe-24.04, linux-image-7.0.0-43-generic, linux-modules-7.0.0-43-generic, linux-modules-extra-7.0.0-43-generic, linux-headers-7.0.0-43-generic and dependencies; no Remv (a Remv stops); an Inst of an installed package is a dependency upgrade, kept with old and new version for the PR body (A4)
pkg/uris-hwe                  read-only       ssh       apt-get install --print-uris -qq --install-recommends linux-generic-hwe-24.04
    expect: one line per .deb with URL, size and hash; their sum is the download size
pkg/install-hwe               writing:pkg     rootunit  apt-get install -y --install-recommends linux-generic-hwe-24.04
    expect: exit=0; update-initramfs generates /boot/initrd.img-7.0.0-43-generic
box/reboot                    writing:reboot  ssh       sudo -n systemctl reboot
    expect: done once sent, whatever ssh returns (0 or 255); never sent twice; the box waits at its passphrase prompt; the script exits 4: "type the passphrase at the box, then run --resume"
probe/uname-hwe               read-only       ssh       uname -r
    expect: 7.0.0-43-generic (repeated on --resume until the box answers); a 6.8 kernel is a stop
probe/leds-hwe                read-only       ssh       ls /sys/class/leds/
    expect: the keyboard LEDs and, if the r8169 of the HWE kernel registers them, entries of the two Ethernet ports (reported, for O8)
pkg/sim-vulkan                read-only       ssh       apt-get -s install mesa-vulkan-drivers libvulkan1 vulkan-tools
    expect: Inst mesa-vulkan-drivers (25.2.8-0ubuntu0.24.04.5), libvulkan1 (1.3.275.0-1build1), vulkan-tools (1.3.275.0+dfsg1-1) and dependencies; no Remv; upgrades kept as in pkg/sim-hwe
pkg/uris-vulkan               read-only       ssh       apt-get install --print-uris -qq mesa-vulkan-drivers libvulkan1 vulkan-tools
    expect: sizes and hashes
pkg/install-vulkan            writing:pkg     rootunit  apt-get install -y mesa-vulkan-drivers libvulkan1 vulkan-tools
    expect: exit=0
probe/versions                read-only       ssh       uname -r; dpkg-query -W -f='${Package} ${Version}\\n' linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools
    expect: 7.0.0-43-generic and the four versions simulated; the source of the versions sidecar
== part 0: the scratch volume (D43) ==
vol/lvcreate                  writing:volume  ssh       sudo -n lvcreate --yes -n symbiont-bench -L 300G @VG@
    expect: Logical volume "symbiont-bench" created.  (a failure is a stop)
vol/mkfs                      writing:volume  ssh       sudo -n mkfs.ext4 -q -L symbiont-bench /dev/@VG@/symbiont-bench
    expect: exit 0, no output
vol/mountpoint                writing:volume  ssh       sudo -n mkdir -p /srv/symbiont-bench
    expect: exit 0
vol/mount                     writing:volume  ssh       sudo -n mount /dev/@VG@/symbiont-bench /srv/symbiont-bench
    expect: exit 0; repeated after every reboot when probe/vol finds nothing mounted (no fstab entry)
vol/chown                     writing:volume  ssh       sudo -n chown @USER@: /srv/symbiont-bench
    expect: exit 0
probe/vol                     read-only       ssh       findmnt -b -J -o SOURCE,TARGET,FSTYPE,SIZE,AVAIL /srv/symbiont-bench
    expect: ext4 on /dev/mapper/<vg>-symbiont--bench at /srv/symbiont-bench, SIZE about 316 GB
vol/layout                    writing:bench   ssh       mkdir -p $B/archives $B/bin/cpu $B/bin/vulkan $B/bin/sycl16 $B/bin/sycl32 $B/models $B/data $B/oneapi/wheels $B/driver $B/run $B/runs $B/home/.cache
    expect: exit 0
vol/driver                    writing:bench   scp       scripts/bench_engine.py -> $B/driver/
    expect: exit 0
probe/driver-sha              read-only       ssh       sha256sum $D
    expect: the sha256 of scripts/bench_engine.py at the branch head
vol/api-key                   writing:bench   ssh       python3 -I $D box make-key $B/run/api-key
    expect: "key file written, mode 0600" (the key is never printed, fetched or committed)
probe/vulkaninfo-login        read-only       ssh       $E vulkaninfo --summary
    expect: as the login over ssh without the render node: llvmpipe only, or no device (why the units carry the render group)
run/vulkaninfo                writing:bench   unit      vulkaninfo --summary
    expect: PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU, deviceName Intel(R) Arc(tm) Graphics (MTL), DRIVER_ID_INTEL_OPEN_SOURCE_MESA, Mesa 25.2.8
== part 0: engine archives (D44) ==
qube/fetch-archives           writing:qube    local     gh release download b12359 --repo ggml-org/llama.cpp --dir . -p llama-b12359-bin-ubuntu-x64.tar.gz -p llama-b12359-bin-ubuntu-vulkan-x64.tar.gz -p llama-b12359-bin-ubuntu-sycl-fp16-x64.tar.gz -p llama-b12359-bin-ubuntu-sycl-fp32-x64.tar.gz
    expect: four files of 23311084, 36153377, 67060089, 66974937 bytes
qube/sha-archives             read-only       local     sha256sum llama-b12359-bin-ubuntu-*.tar.gz
    expect: 0bc1f091..., 19b60f00..., d9929480..., d5238b1a... (the release's published digests)
qube/attest-cpu               read-only       local     gh attestation verify llama-b12359-bin-ubuntu-x64.tar.gz --repo ggml-org/llama.cpp --format json
    expect: exit 0 (a non-zero exit, or no way to run the check, is the stop); the commit, workflow and trigger the attestation names go into the sidecar and the report; a commit other than b1b770d9 there is reported, no stop
qube/attest-vulkan            read-only       local     gh attestation verify llama-b12359-bin-ubuntu-vulkan-x64.tar.gz --repo ggml-org/llama.cpp --format json
    expect: as qube/attest-cpu
qube/attest-sycl16            read-only       local     gh attestation verify llama-b12359-bin-ubuntu-sycl-fp16-x64.tar.gz --repo ggml-org/llama.cpp --format json
    expect: as qube/attest-cpu
qube/attest-sycl32            read-only       local     gh attestation verify llama-b12359-bin-ubuntu-sycl-fp32-x64.tar.gz --repo ggml-org/llama.cpp --format json
    expect: as qube/attest-cpu
box/copy-archives             writing:bench   scp       llama-b12359-bin-ubuntu-*.tar.gz -> $B/archives/   (from $Q)
    expect: exit 0
probe/sha-archives            read-only       ssh       sha256sum $B/archives/llama-b12359-bin-ubuntu-*.tar.gz
    expect: the four digests of qube/sha-archives
box/extract-cpu               writing:bench   ssh       tar -xzf $B/archives/llama-b12359-bin-ubuntu-x64.tar.gz -C $B/bin/cpu
    expect: exit 0; $L(cpu) with llama-bench, llama-perplexity, llama-server
box/extract-vulkan            writing:bench   ssh       tar -xzf $B/archives/llama-b12359-bin-ubuntu-vulkan-x64.tar.gz -C $B/bin/vulkan
    expect: as box/extract-cpu
box/extract-sycl16            writing:bench   ssh       tar -xzf $B/archives/llama-b12359-bin-ubuntu-sycl-fp16-x64.tar.gz -C $B/bin/sycl16
    expect: as box/extract-cpu
box/extract-sycl32            writing:bench   ssh       tar -xzf $B/archives/llama-b12359-bin-ubuntu-sycl-fp32-x64.tar.gz -C $B/bin/sycl32
    expect: as box/extract-cpu
probe/ldd-cpu                 read-only       ssh       ldd $L(cpu)/llama-server $L(cpu)/llama-bench $L(cpu)/llama-perplexity $L(cpu)/lib*.so
    expect: the shared libraries of the CPU build; "=> not found" names what the box lacks (added under R2 after probe/version-cpu failed on libgomp.so.1)
probe/ldd-vulkan              read-only       ssh       ldd $L(vulkan)/llama-server $L(vulkan)/llama-bench $L(vulkan)/llama-perplexity $L(vulkan)/lib*.so
    expect: as probe/ldd-cpu, for the Vulkan build
probe/gomp-policy             read-only       ssh       apt-cache policy libgomp1
    expect: the candidate version of libgomp1 in the box's Ubuntu archive, nothing installed (added under R2)
pkg/sim-gomp                  read-only       ssh       apt-get -s install libgomp1
    expect: Inst libgomp1 with its version, from the Ubuntu archive; no Remv (a Remv stops); any other Inst is a dependency of this install, kept for the PR body with old and new version where it upgrades (A10a, A4)
pkg/install-gomp              writing:pkg     rootunit  apt-get install -y libgomp1
    expect: exit=0 (A10b)
probe/gomp-version            read-only       ssh       dpkg-query -W -f='${Package} ${Version}\\n' libgomp1
    expect: the version simulated (A10c)
probe/version-cpu             read-only       ssh       $E $L(cpu)/llama-server --version
    expect: build 12359 and a commit that is a prefix of b1b770d90d94cad9e9ea5b993bdbc383a522fb28 with at least 7 hex characters; the label (1.0.0-dev) is reported, not judged; anything else stops and goes back to the thread (A10d, A11)
probe/version-vulkan          read-only       ssh       $E $L(vulkan)/llama-server --version
    expect: build 12359 and a commit that is a prefix of b1b770d90d94cad9e9ea5b993bdbc383a522fb28 with at least 7 hex characters; the label (1.0.0-dev) is reported, not judged; anything else stops and goes back to the thread (A10d, A11)
probe/ldd-sycl16              read-only       ssh       ldd $L(sycl16)/libggml-sycl.so
    expect: "=> not found" for oneAPI libraries such as libsycl.so.9 (reported; checked again after the runtime is in place)
== part 1: downloads (D45; one unit at a time, never during a measured window; a cut download continues its .part file) ==
dl/fast                       writing:bench   unit      python3 -I $D box fetch --repo ggml-org/Qwen3.6-35B-A3B-GGUF --rev 52f9f9b8052fb9c8b69bba4a95eda0f319ac3d2a --file Qwen3.6-35B-A3B-Q4_K_M.gguf --size 20542732576 --sha256 f4ffe03c9139e6a905a5d346f77d9fabdd179367c3280dfd005d1e75ca5ed8c8 --dest $M
    expect: result.json "ok": size and sha256 computed on the box over the whole file equal the published ones; licence apache-2.0 read from the card at the revision; the result names the client (curl, or urllib with a Range header where the box has no curl, R14); a mismatch or another licence is a stop
dl/dense                      writing:bench   unit      python3 -I $D box fetch --repo ggml-org/gemma-4-31B-it-GGUF --rev f39d380138390ea246513ff0f087352f3cfc3a1b --file gemma-4-31B-it-Q4_0.gguf --size 17992313088 --sha256 031dc1c5fa9c5a0abbf3c39c5173fb2af65f5ac2dc2a090268561d3c72dcd834 --dest $M
    expect: as dl/fast
dl/embed                      writing:bench   unit      python3 -I $D box fetch --repo Qwen/Qwen3-Embedding-0.6B-GGUF --rev 370f27d7550e0def9b39c1f16d3fbaa13aa67728 --file Qwen3-Embedding-0.6B-Q8_0.gguf --size 639150592 --sha256 06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439 --dest $M
    expect: as dl/fast
dl/rerank                     writing:bench   unit      python3 -I $D box fetch --repo ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF --rev a02f48bb4f057028298c21fa033da2b30d7742d5 --file qwen3-reranker-0.6b-q8_0.gguf --size 639153184 --sha256 22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48 --dest $M
    expect: as dl/fast
dl/vision                     writing:bench   unit      python3 -I $D box fetch --repo ggml-org/gemma-4-26B-A4B-it-GGUF --rev 1ca99aae748b4b01f609fa51eb23682ee5f00b85 --file gemma-4-26B-A4B-it-Q4_0.gguf --size 14618145824 --sha256 d208665ab1cd3a69f7a9a4bc59430e8448c8093d9b06334f566ac59d6d504a03 --dest $M
    expect: as dl/fast
dl/deep-alt                   writing:bench   unit      python3 -I $D box fetch --repo ggml-org/Qwen3.8-27B-GGUF --rev c1869413dece09109e55b7dcc2c77ef382b0d0bd --file Qwen3.8-27B-Q4_K_M.gguf --size 19403684480 --sha256 d15d4b6de55f662ac40e867702d31afe738d032fa06b829b2b1a21a49d4a48ee --dest $M
    expect: as dl/fast
dl/wikitext                   writing:bench   unit      python3 -I $D box fetch --dataset ggml-org/ci --rev 927b3642933080f1b0e811e2f916e14c292992f9 --file wikitext-2-raw-v1.zip --size 4721645 --sha256 ef7edb566e3e2b2d31b29c1fdb0c89a4cc683597484c3dc2517919c615435a11 --dest $B/data
    expect: "ok" (data: no licence check)
data/unzip-wikitext           writing:bench   ssh       python3 -I -m zipfile -e $B/data/wikitext-2-raw-v1.zip $B/data/
    expect: exit 0; $W exists
probe/sha-wikitext            read-only       ssh       sha256sum $W
    expect: a hash, recorded in the sidecar (the tag's script names none)
== part 1: runs on CPU (the reference of D47) ==
run/cpu/devices               writing:bench   unit      $L(cpu)/llama-bench --list-devices
    expect: no GPU device
run/cpu/fast/bench-fa0        writing:bench   unit      $L(cpu)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json
    expect: JSON array of 4 results (pp512 and tg128 at depth 0 and 4096, flash attention off), each with avg_ts, stddev_ts, cpu_info, n_threads (the tool's default), build_number 12359 and build_commit a prefix of the tag commit (A11; else a stop)
run/cpu/fast/bench-fa1        writing:bench   unit      $L(cpu)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json
    expect: as bench-fa0, flash attention on
run/cpu/fast/threads          writing:bench   unit      $L(cpu)/llama-bench -m $m(fast) -p 512 -n 128 -d 0 -fa 0,1 -t 8,12,@CORES@,@CPUS@ -r 3 -o json
    expect: JSON array of 16 results (pp512 and tg128, flash attention off and on, 8, 12, 14 and 18 threads; a repeated count is dropped), reported beside the default cells of the two steps before (R7)
run/cpu/fast/ppl              writing:bench   unit      $L(cpu)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16
    expect: 16 chunk values and "Final estimate: PPL = <x> +/- <y>"
cache/cpu/fast                writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/cpu/fast/serve            writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(fast) --ctx 8192 $K --cold
    expect: result.json: resident share of the file before the start under 1 percent; cold and warm time from process start to the first streamed token; health-to-first-token of the first and second request; ten answers, each pass; MemTotal, MemAvailable, Shmem, SwapFree before the start, after the load and after the answers, VmRSS and VmHWM of the server (R9)
run/cpu/dense/bench-fa0       writing:bench   unit      $L(cpu)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json
    expect: as run/cpu/fast/bench-fa0
run/cpu/dense/bench-fa1       writing:bench   unit      $L(cpu)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json
    expect: as run/cpu/fast/bench-fa1
run/cpu/dense/ppl             writing:bench   unit      $L(cpu)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16
    expect: as run/cpu/fast/ppl
cache/cpu/dense               writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/cpu/dense/serve           writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(dense) --ctx 8192 $K --cold
    expect: as run/cpu/fast/serve
cache/cpu/swap                writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/cpu/swap                  writing:bench   unit      python3 -I $D box swap --server $L(cpu)/llama-server --fast $m(fast) --dense $m(dense) --ctx 8192 $K
    expect: result.json: router mode, --models-max 1; four timed loads from request to first token: Fast cold, Dense cold, Fast warm, Dense warm; /models states between them (G4, G5)
== part 1: runs on Vulkan ==
run/vulkan/devices            writing:bench   unit      $L(vulkan)/llama-bench --list-devices
    expect: Vulkan0: Intel(R) Arc(tm) Graphics (MTL) with its memory; no iGPU named stops the Vulkan leg
run/vulkan/fast/bench-fa0     writing:bench   unit      $L(vulkan)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/cpu/fast/bench-fa0, with backends Vulkan, gpu_info naming the Arc iGPU, n_gpu_layers 99 (else invalid, the leg stops)
run/vulkan/fast/bench-fa1     writing:bench   unit      $L(vulkan)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa0, flash attention on
run/vulkan/fast/ppl           writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/cpu/fast/ppl; the log's "using device" line names the Arc iGPU
cache/vulkan/shaders          writing:bench   ssh       mkdir -p $B/home/.cache && find $B/home/.cache -mindepth 1 -delete
    expect: exit 0; $B/home/.cache empty (Mesa's shader cache removed, R6)
cache/vulkan/fast             writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/vulkan/fast/serve         writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(fast) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/cpu/fast/serve, plus for the first start (shader cache empty) and the restart (cache filled) both times (start to first token, health to first token), the page cache state and the size of $B/home/.cache after each (R6); "using device" names the Arc iGPU
run/vulkan/dense/bench-fa0    writing:bench   unit      $L(vulkan)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa0
run/vulkan/dense/bench-fa1    writing:bench   unit      $L(vulkan)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa1
run/vulkan/dense/ppl          writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/vulkan/fast/ppl
cache/vulkan/dense            writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/vulkan/dense/serve        writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(dense) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/cpu/fast/serve; "using device" names the Arc iGPU
cache/vulkan/swap             writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/vulkan/swap               writing:bench   unit      python3 -I $D box swap --server $L(vulkan)/llama-server --fast $m(fast) --dense $m(dense) --ctx 8192 $K --ngl 99 --lv 4
    expect: as run/cpu/swap; each instance's "using device" names the Arc iGPU
== part 1: router and support checks, on @FAV@ (A6) ==
run/support/router            writing:bench   unit      python3 -I $D box router --server $L(@FAV@)/llama-server --chat $m(fast) --embed $m(embed) --rerank $m(rerank) --ctx 8192 $K
    expect: result.json: each route of the router (GET /v1/models, /models, /props; POST /v1/chat/completions, /v1/embeddings, /v1/rerank, /models/load, /models/unload) without the key, with a wrong key and with the key, status codes (401 expected without), /health as it answers; the listening sockets of the router and of every model instance it started, address and port (ss -ltnpH as the login, the run's processes only); on each instance's own port GET /v1/models and one POST /v1/chat/completions without the key and with a wrong key, status codes (R3); whether one instance serves chat, embeddings and rerank (else the three-instance fallback with the same checks); --models-max 2 evicts the least recently used; --sleep-idle-seconds 30 puts an idle model to sleep and the next request reloads it, with times; all reported
run/support/vision            writing:bench   unit      python3 -I $D box serve --server $L(@FAV@)/llama-server --model $m(vision) --ctx 8192 $K --prompts 1
    expect: loads; prompt 1 answered, pass (text only; no mmproj); memory as R9
run/support/deep-alt          writing:bench   unit      python3 -I $D box serve --server $L(@FAV@)/llama-server --model $m(deep-alt) --ctx 8192 $K --prompts 1
    expect: loads; prompt 1 answered, pass; memory as R9
== split point (see "Split point") ==
== part 2: downloads ==
dl/moe                        writing:bench   unit      python3 -I $D box fetch --repo ggml-org/gpt-oss-120b-GGUF --rev f59990363fbbb67f01bce03e5e7bf0929e3e320b --file gpt-oss-120b-MXFP4.gguf --size 63387346208 --sha256 582bd40f6886200101f4c4ed9f25f3fe80cc14c86e9e2b37746cd8904a0c622d --dest $M
    expect: as dl/fast
dl/ctl-moe                    writing:bench   unit      python3 -I $D box fetch --repo ggml-org/Qwen3-30B-A3B-GGUF --rev 5e715e4820c9800095ca3e0b217139ceb2ba38f0 --file Qwen3-30B-A3B-Q4_K_M.gguf --size 18556686240 --sha256 642a1eda167db5f55de673cbd19fd8b4aac69c766d01bdbeaf5820f457c7790d --dest $M
    expect: as dl/fast
dl/ctl-dense                  writing:bench   unit      python3 -I $D box fetch --repo ggml-org/Qwen3-32B-GGUF --rev e4005dee6f6a2628021dc11026193fd389c476ba --file Qwen3-32B-Q4_K_M.gguf --size 19762149152 --sha256 4d7312a48e7f11572045afe2b27b3bc3407f3f01ceb9aedb594ea82364f91194 --dest $M
    expect: as dl/fast
== part 2: the large MoE, CPU then Vulkan ==
run/cpu/moe/bench-fa0         writing:bench   unit      $L(cpu)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json
    expect: as run/cpu/fast/bench-fa0
run/cpu/moe/bench-fa1         writing:bench   unit      $L(cpu)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json
    expect: as run/cpu/fast/bench-fa1
run/cpu/moe/ppl               writing:bench   unit      $L(cpu)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16
    expect: as run/cpu/fast/ppl
cache/cpu/moe                 writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/cpu/moe/serve             writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(moe) --ctx 8192 $K --cold
    expect: as run/cpu/fast/serve (a failure to load is reported; F3)
run/vulkan/moe/bench-fa0      writing:bench   unit      $L(vulkan)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa0
run/vulkan/moe/bench-fa1      writing:bench   unit      $L(vulkan)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa1
run/vulkan/moe/ppl            writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/vulkan/fast/ppl
cache/vulkan/moe              writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/vulkan/moe/serve          writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(moe) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/vulkan/dense/serve
== part 2: controls for V2 (D46): depth 0 only, no perplexity ==
run/cpu/ctl-moe/bench-fa0     writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-moe) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json
    expect: JSON array of 2 results (pp512 and tg128 at depth 0)
run/cpu/ctl-moe/bench-fa1     writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-moe) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json
    expect: as run/cpu/ctl-moe/bench-fa0
run/cpu/ctl-moe/kap           writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(ctl-moe) --ctx 8192 $K
    expect: ten answers, each pass; memory as R9
run/cpu/ctl-dense/bench-fa0   writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-dense) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json
    expect: as run/cpu/ctl-moe/bench-fa0
run/cpu/ctl-dense/bench-fa1   writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-dense) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json
    expect: as run/cpu/ctl-moe/bench-fa0
run/cpu/ctl-dense/kap         writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(ctl-dense) --ctx 8192 $K
    expect: ten answers, each pass; memory as R9
run/vulkan/ctl-moe/bench-fa0  writing:bench   unit      $L(vulkan)/llama-bench -m $m(ctl-moe) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json -ngl 99
    expect: as run/cpu/ctl-moe/bench-fa0, device rule as run/vulkan/fast/bench-fa0
run/vulkan/ctl-moe/bench-fa1  writing:bench   unit      $L(vulkan)/llama-bench -m $m(ctl-moe) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/ctl-moe/bench-fa0
run/vulkan/ctl-moe/kap        writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(ctl-moe) --ctx 8192 $K --ngl 99 --lv 4
    expect: ten answers, each pass; memory as R9; "using device" names the Arc iGPU
run/vulkan/ctl-dense/bench-fa0 writing:bench  unit      $L(vulkan)/llama-bench -m $m(ctl-dense) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json -ngl 99
    expect: as run/vulkan/ctl-moe/bench-fa0
run/vulkan/ctl-dense/bench-fa1 writing:bench  unit      $L(vulkan)/llama-bench -m $m(ctl-dense) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/ctl-moe/bench-fa0
run/vulkan/ctl-dense/kap      writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(ctl-dense) --ctx 8192 $K --ngl 99 --lv 4
    expect: as run/vulkan/ctl-moe/kap
== part 2: the SYCL leg, last (A2) ==
pkg/sim-l0                    read-only       ssh       apt-get -s install libze1 libze-intel-gpu1
    expect: Inst libze1 (1.16.1-1build1), libze-intel-gpu1 (23.43.27642.40-1ubuntu3) and dependencies such as libigc1 and libigdgmm12; no Remv; upgrades kept as in pkg/sim-hwe
pkg/uris-l0                   read-only       ssh       apt-get install --print-uris -qq libze1 libze-intel-gpu1
    expect: sizes and hashes
pkg/install-l0                writing:pkg     rootunit  apt-get install -y libze1 libze-intel-gpu1
    expect: exit=0
probe/l0-versions             read-only       ssh       dpkg-query -W -f='${Package} ${Version}\\n' libze1 libze-intel-gpu1
    expect: the two versions simulated
dl/oneapi-sycl-rt             writing:bench   unit      """
    + _WHEEL
    + """2d/e4/d00d83c95510bbf3837f956d1ad61245a5ca533bd1a84b176b789cb1e558/intel_sycl_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_sycl_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 172457265 --sha256 ad920da1ffcb43edbc03422a7c85094997e6d578f9ab534743442af70bcbfaa1 --dest $B/oneapi/wheels
    expect: "ok", size and sha256 equal over the whole file; the wheel's own licence field recorded
dl/oneapi-cmplr-ur            writing:bench   unit      """
    + _WHEEL
    + """f3/5b/10acaa79feeae68db3ee7e1e712cb007c665b05000c71a7e7afdab1750e6/intel_cmplr_lib_ur-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_cmplr_lib_ur-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 33070367 --sha256 0d0a5099aa2e1e38375b509c2a8182e719ed74aa656b2a800ddf6cfbd3384b80 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-cmplr-rt            writing:bench   unit      """
    + _WHEEL
    + """7a/60/c9232e85f37a7f9e40d800679341b27eae240e4992221b861e0f3882d109/intel_cmplr_lib_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_cmplr_lib_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 41454395 --sha256 9f713083073a820d2496a6da8e8d4f3482aba6640f74521d25ea48dcebe72748 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-openmp              writing:bench   unit      """
    + _WHEEL
    + """79/fd/8c80ef4b540e62761bb62b6bde10c17339218f6a25e27aedac816ac5c4c1/intel_openmp-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_openmp-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 50322489 --sha256 2308a1a3e74718a9cd8cccf218c34d8cd80b43d3b89dfbb01b38dee205c50980 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-mkl                 writing:bench   unit      """
    + _WHEEL
    + """e9/31/53bb8fd1098caaf2c634cae75a1abbc1d3c67089a085afa38eeea79f7ea7/mkl-2026.2.1-py2.py3-none-manylinux_2_28_x86_64.whl --file mkl-2026.2.1-py2.py3-none-manylinux_2_28_x86_64.whl --size 229090670 --sha256 76322a3abf512594ab7b4e82cb72df91e4e5d195498769aa8b292373c1ddd6d1 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-mkl-sycl-blas       writing:bench   unit      """
    + _WHEEL
    + """0f/a8/e143fde37d403c8ff554fb0c8e99a1d292f6171b818f4defa3a20f732d64/onemkl_sycl_blas-2026.2.1-py2.py3-none-manylinux_2_28_x86_64.whl --file onemkl_sycl_blas-2026.2.1-py2.py3-none-manylinux_2_28_x86_64.whl --size 21892660 --sha256 ae64990901643783f87c076957c4acaa0326261d2e35648e41e729ae21be3d7e --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-tbb                 writing:bench   unit      """
    + _WHEEL
    + """59/fd/8ca476c7b2513b1e64e08d3f5404c8ed19b34d0213000b5e23b3a91676c2/tbb-2023.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file tbb-2023.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 6864088 --sha256 7d80615b6e970f11671fa05b6eaa9483ac864fbfe525ac280271a78b37870b7c --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-umf                 writing:bench   unit      """
    + _WHEEL
    + """e9/98/4df9fdfac2af58f63652936c6f90c4dbf7c237f6aed2c4310c9583e177b0/umf-1.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file umf-1.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 429931 --sha256 238d186fdd9e9c0fe1489da95b19b0b79045fe26c4aa98bd0a022a2a3603c195 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-tcm                 writing:bench   unit      """
    + _WHEEL
    + """a4/95/d2616129c971d989c1f5ec2ea697a6885165570c69d9fa50bfbde8195d26/tcmlib-1.6.0-py2.py3-none-manylinux_2_28_x86_64.whl --file tcmlib-1.6.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 2802717 --sha256 46c2491988bfd18c4733eeb08aca6a386706a497b92cc51d155f37ddea003c14 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
dl/oneapi-onednn              writing:bench   unit      """
    + _WHEEL
    + """c0/36/3afb0a4a1e34e22d84b8af5a2f512bdd58f99f28900fccd519e5cb54148d/onednn-2026.1.0-py2.py3-none-manylinux_2_28_x86_64.whl --file onednn-2026.1.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 97048451 --sha256 b04a8ffa6ebcd011f1091902d59d9707c2f620cce626fba2961520c671f3247f --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt
sycl/unwheel                  writing:bench   ssh       python3 -I $D box unwheel --dest $B/oneapi $B/oneapi/wheels
    expect: $B/oneapi/lib holds the wheels' shared libraries (members under *.data/data/lib/ only; nothing outside $B/oneapi)
probe/ldd-sycl16-rt           read-only       ssh       env LD_LIBRARY_PATH=$B/oneapi/lib ldd $L(sycl16)/libggml-sycl.so
    expect: no "not found"; any missing name triggers A2's two ways once: the three conditional wheels below, all together (R13b), then the probe after them decides; a name only an Ubuntu package carries goes through A2a (a step pair committed first); anything else stops the leg as "not run"
dl/oneapi-opencl-rt           writing:bench   unit      """
    + _WHEEL
    + """b9/ae/f011c86c610c631624d7caec75020d307080ddb0815d286b597b17e4e6e2/intel_opencl_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_opencl_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 224964968 --sha256 6b6215a420598b4999ee01caca6d5cbe106aa4155c46c52377619c5aafce9f67 --dest $B/oneapi/wheels
    expect: as dl/oneapi-sycl-rt (conditional: the three wheels are fetched together, once, when probe/ldd-sycl16-rt or run/sycl16/devices-trace names a missing library)
dl/oneapi-cmplr-lic-rt        writing:bench   unit      """
    + _WHEEL
    + """72/d6/58dcf2e05d7978d6786d61581ff85ff2559965a53dbc9f847223678b944d/intel_cmplr_lic_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file intel_cmplr_lic_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 18913 --sha256 402d9bc7fd418ab2df7a75b0545cf447bb52e02bedf4e3af0e7d5809b66d749d --dest $B/oneapi/wheels
    expect: as dl/oneapi-opencl-rt (conditional, together)
dl/oneapi-dpcpp-cpp-rt        writing:bench   unit      """
    + _WHEEL
    + """de/47/ff9c0efa790d3d58e776a43726db8118f26c80e91b191d29bb7091dca7d3/dpcpp_cpp_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --file dpcpp_cpp_rt-2026.2.0-py2.py3-none-manylinux_2_28_x86_64.whl --size 28739 --sha256 aa614528b93506075eac5d5c0f1eae74e29559156d2633bf2b091059f766c812 --dest $B/oneapi/wheels
    expect: as dl/oneapi-opencl-rt (conditional, together)
sycl/unwheel-extra            writing:bench   ssh       python3 -I $D box unwheel --dest $B/oneapi $B/oneapi/wheels
    expect: as sycl/unwheel (only after the three conditional wheels)
probe/ldd-sycl16-rt-extra     read-only       ssh       env LD_LIBRARY_PATH=$B/oneapi/lib ldd $L(sycl16)/libggml-sycl.so
    expect: no "not found" (only after the three conditional wheels); a name still missing goes through A2a or stops the leg as "not run"
probe/version-sycl16          read-only       ssh       $E LD_LIBRARY_PATH=$B/oneapi/lib $L(sycl16)/llama-server --version
    expect: build 12359 and a commit that is a prefix of b1b770d90d94cad9e9ea5b993bdbc383a522fb28 with at least 7 hex characters; the label (1.0.0-dev) is reported, not judged; anything else stops and goes back to the thread (A10d, A11)
run/sycl16/devices            writing:bench   sunit     $L(sycl16)/llama-bench --list-devices
    expect: SYCL0 naming the Intel Arc iGPU (level_zero); none: run/sycl16/devices-trace (R13a)
run/sycl16/devices-trace      writing:bench   sunit     env LD_DEBUG=libs SYCL_UR_TRACE=1 $L(sycl16)/llama-bench --list-devices
    expect: (only if run/sycl16/devices names no Arc device) the dynamic loader's search and open lines and the runtime's adapter trace on stderr, fetched; a library that could not be opened sends the leg through A2's two ways once (the three conditional wheels together, if not fetched yet, or a committed Ubuntu step pair), then run/sycl16/devices runs once more as its next attempt; still no Arc device: the leg is "not run", with both outputs; no further attempt without the thread
run/sycl16/fast/bench-fa0     writing:bench   sunit     $L(sycl16)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/cpu/fast/bench-fa0, with backends SYCL, gpu_info naming the Arc iGPU, n_gpu_layers 99 (else invalid, the leg stops)
run/sycl16/fast/bench-fa1     writing:bench   sunit     $L(sycl16)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0, flash attention on
run/sycl16/fast/ppl           writing:bench   sunit     $L(sycl16)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/cpu/fast/ppl; "using device" names the Arc iGPU
cache/sycl16/kernels          writing:bench   ssh       mkdir -p $B/home/.cache && find $B/home/.cache -mindepth 1 -delete
    expect: exit 0; $B/home/.cache empty (the SYCL and compiler kernel caches removed, R6)
cache/sycl16/fast             writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/sycl16/fast/serve         writing:bench   sunit     python3 -I $D box serve --server $L(sycl16)/llama-server --model $m(fast) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/vulkan/fast/serve: for the first start (kernel cache empty) and the restart (cache filled) both times, the page cache state and the cache size after each; the delay of the first inference after a load stands against row ref_build_sycl_cold_start_s (reported)
run/sycl16/dense/bench-fa0    writing:bench   sunit     $L(sycl16)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0
run/sycl16/dense/bench-fa1    writing:bench   sunit     $L(sycl16)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa1
run/sycl16/dense/ppl          writing:bench   sunit     $L(sycl16)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/sycl16/fast/ppl
cache/sycl16/dense            writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/sycl16/dense/serve        writing:bench   sunit     python3 -I $D box serve --server $L(sycl16)/llama-server --model $m(dense) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/vulkan/dense/serve, plus the delay of the first inference after a load
run/sycl16/moe/bench-fa0      writing:bench   sunit     $L(sycl16)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0
run/sycl16/moe/bench-fa1      writing:bench   sunit     $L(sycl16)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa1
run/sycl16/moe/ppl            writing:bench   sunit     $L(sycl16)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/sycl16/fast/ppl
cache/sycl16/moe              writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/sycl16/moe/serve          writing:bench   sunit     python3 -I $D box serve --server $L(sycl16)/llama-server --model $m(moe) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/sycl16/dense/serve
cache/sycl16/swap             writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output
run/sycl16/swap               writing:bench   sunit     python3 -I $D box swap --server $L(sycl16)/llama-server --fast $m(fast) --dense $m(dense) --ctx 8192 $K --ngl 99 --lv 4
    expect: as run/vulkan/swap
== part 2, conditional: SYCL FP32, only for a model on which SYCL FP16 failed correctness ==
probe/ldd-sycl32-rt           read-only       ssh       env LD_LIBRARY_PATH=$B/oneapi/lib ldd $L(sycl32)/libggml-sycl.so
    expect: no "not found"
probe/version-sycl32          read-only       ssh       $E LD_LIBRARY_PATH=$B/oneapi/lib $L(sycl32)/llama-server --version
    expect: build 12359 and a commit that is a prefix of b1b770d90d94cad9e9ea5b993bdbc383a522fb28 with at least 7 hex characters; the label (1.0.0-dev) is reported, not judged; anything else stops and goes back to the thread (A10d, A11)
run/sycl32/devices            writing:bench   sunit     $L(sycl32)/llama-bench --list-devices
    expect: as run/sycl16/devices
run/sycl32/fast/bench-fa0     writing:bench   sunit     $L(sycl32)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0 (only if sycl16 failed fast)
run/sycl32/fast/bench-fa1     writing:bench   sunit     $L(sycl32)/llama-bench -m $m(fast) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa1 (only if sycl16 failed fast)
run/sycl32/fast/ppl           writing:bench   sunit     $L(sycl32)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/sycl16/fast/ppl (only if sycl16 failed fast)
cache/sycl32/fast             writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output (only if sycl16 failed fast)
run/sycl32/fast/serve         writing:bench   sunit     python3 -I $D box serve --server $L(sycl32)/llama-server --model $m(fast) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/sycl16/dense/serve (only if sycl16 failed fast)
run/sycl32/dense/bench-fa0    writing:bench   sunit     $L(sycl32)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0 (only if sycl16 failed dense)
run/sycl32/dense/bench-fa1    writing:bench   sunit     $L(sycl32)/llama-bench -m $m(dense) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa1 (only if sycl16 failed dense)
run/sycl32/dense/ppl          writing:bench   sunit     $L(sycl32)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/sycl16/fast/ppl (only if sycl16 failed dense)
cache/sycl32/dense            writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output (only if sycl16 failed dense)
run/sycl32/dense/serve        writing:bench   sunit     python3 -I $D box serve --server $L(sycl32)/llama-server --model $m(dense) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/sycl16/dense/serve (only if sycl16 failed dense)
run/sycl32/moe/bench-fa0      writing:bench   sunit     $L(sycl32)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 0 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa0 (only if sycl16 failed moe)
run/sycl32/moe/bench-fa1      writing:bench   sunit     $L(sycl32)/llama-bench -m $m(moe) -p 512 -n 128 -d 0,4096 -fa 1 -r 3 -o json -ngl 99
    expect: as run/sycl16/fast/bench-fa1 (only if sycl16 failed moe)
run/sycl32/moe/ppl            writing:bench   sunit     $L(sycl32)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16 -ngl 99 -lv 4
    expect: as run/sycl16/fast/ppl (only if sycl16 failed moe)
cache/sycl32/moe              writing:cache   ssh       """
    + _DROP
    + """
    expect: exit 0, no output (only if sycl16 failed moe)
run/sycl32/moe/serve          writing:bench   sunit     python3 -I $D box serve --server $L(sycl32)/llama-server --model $m(moe) --ctx 8192 $K --cold --ngl 99 --lv 4
    expect: as run/sycl16/dense/serve (only if sycl16 failed moe)
== part 2, conditional: support checks again on SYCL, only if SYCL is favoured at the end ==
run/support-sycl/router       writing:bench   sunit     python3 -I $D box router --server $L(sycl16)/llama-server --chat $m(fast) --embed $m(embed) --rerank $m(rerank) --ctx 8192 $K --ngl 99 --lv 4
    expect: as run/support/router, sockets and per-port key checks included (R3)
run/support-sycl/vision       writing:bench   sunit     python3 -I $D box serve --server $L(sycl16)/llama-server --model $m(vision) --ctx 8192 $K --prompts 1 --ngl 99 --lv 4
    expect: as run/support/vision
run/support-sycl/deep-alt     writing:bench   sunit     python3 -I $D box serve --server $L(sycl16)/llama-server --model $m(deep-alt) --ctx 8192 $K --prompts 1 --ngl 99 --lv 4
    expect: as run/support/deep-alt
== part 2, added by A13: perplexity variants, reported only ==
run/vulkan/dense/ppl-fa0      writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -fa off -ngl 99 -lv 4
    expect: as run/vulkan/dense/ppl with flash attention off; reported only (A13b), counted neither for D47 nor for the rule of spec §8
run/vulkan/dense/ppl-b512     writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/dense/ppl with one sequence per batch (n_seq 1); reported only (A13b)
run/cpu/dense/ppl-b512        writing:bench   unit      $L(cpu)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 -b 512 -ub 512
    expect: as run/cpu/dense/ppl with one sequence per batch (n_seq 1); reported only (A13b)
run/vulkan/fast/ppl-fa0       writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16 -fa off -ngl 99 -lv 4
    expect: as run/vulkan/fast/ppl with flash attention off, the setting of Vulkan's faster tg128 (A6); reported only (A13b)
run/vulkan/moe/ppl-fa0        writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16 -fa off -ngl 99 -lv 4
    expect: as run/vulkan/moe/ppl with flash attention off; reported only (A13b)
== A14d: /etc/fstab, read only ==
probe/fstab                   read-only       ssh       cat /etc/fstab
    expect: no entry names the volume symbiont-bench (as /dev/<vg>/symbiont-bench, /dev/mapper/<vg>-symbiont--bench or LABEL=symbiont-bench) or the mount point /srv/symbiont-bench (reported)
== A14e: KL divergence against the CPU's log-probabilities, reported only ==
vol/kld                       writing:bench   ssh       mkdir -p $B/kld
    expect: exit 0; $B/kld takes the base files of the ppl-base steps, which stay on the volume and are never fetched
run/cpu/fast/ppl-base         writing:bench   unit      $L(cpu)/llama-perplexity -m $m(fast) -f $W -c 512 --chunks 16 --kl-divergence-base $B/kld/fast.kld
    expect: as run/cpu/fast/ppl, plus the base file $B/kld/fast.kld (about 2 GB), whose size and sha256 the meta file carries; its final estimate is reported beside the committed one of run/cpu/fast/ppl; reported only (A14), counted neither for D47 nor for the rule of spec §8
run/cpu/dense/ppl-base        writing:bench   unit      $L(cpu)/llama-perplexity -m $m(dense) -f $W -c 512 --chunks 16 --kl-divergence-base $B/kld/dense.kld
    expect: as run/cpu/fast/ppl-base, beside run/cpu/dense/ppl
run/cpu/moe/ppl-base          writing:bench   unit      $L(cpu)/llama-perplexity -m $m(moe) -f $W -c 512 --chunks 16 --kl-divergence-base $B/kld/moe.kld
    expect: as run/cpu/fast/ppl-base, beside run/cpu/moe/ppl
run/cpu/fast/kld-self         writing:bench   unit      $L(cpu)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence
    expect: the null of the method: the statistics blocks of the CPU against its own log-probabilities (tokens and chunk count from the base file); reported only
run/vulkan/fast/kld           writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence -ngl 99 -lv 4
    expect: the statistics blocks of perplexity, KL divergence and token probability against the CPU's base file (tokens and chunk count from it, the tool's default batch); "using device" names the Arc iGPU; reported only, counted neither for D47 nor for the rule of spec §8
run/vulkan/fast/kld-fa0       writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence -fa off -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld with flash attention off
run/vulkan/fast/kld-b512      writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld with one sequence per batch
run/vulkan/fast/kld-fa0-b512  writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence -fa off -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld with flash attention off and one sequence per batch
run/vulkan/dense/kld          writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -c 512 --kl-divergence-base $B/kld/dense.kld --kl-divergence -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld; ending without the statistics block or with values that are not finite is reported as such (as run/vulkan/dense/ppl)
run/vulkan/dense/kld-fa0      writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -c 512 --kl-divergence-base $B/kld/dense.kld --kl-divergence -fa off -ngl 99 -lv 4
    expect: as run/vulkan/dense/kld with flash attention off
run/vulkan/dense/kld-b512     writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -c 512 --kl-divergence-base $B/kld/dense.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/dense/kld with one sequence per batch
run/vulkan/dense/kld-fa0-b512 writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(dense) -c 512 --kl-divergence-base $B/kld/dense.kld --kl-divergence -fa off -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/dense/kld with flash attention off and one sequence per batch
run/vulkan/moe/kld            writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -c 512 --kl-divergence-base $B/kld/moe.kld --kl-divergence -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld
run/vulkan/moe/kld-fa0        writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -c 512 --kl-divergence-base $B/kld/moe.kld --kl-divergence -fa off -ngl 99 -lv 4
    expect: as run/vulkan/moe/kld with flash attention off
run/vulkan/moe/kld-b512       writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -c 512 --kl-divergence-base $B/kld/moe.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/moe/kld with one sequence per batch
run/vulkan/moe/kld-fa0-b512   writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(moe) -c 512 --kl-divergence-base $B/kld/moe.kld --kl-divergence -fa off -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/moe/kld with flash attention off and one sequence per batch
run/vulkan/fast/kld-f32-b512  writing:bench   unit      env GGML_VK_DISABLE_F16=1 $L(vulkan)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld-b512 with the device's 16-bit floats off (ggml-vulkan.cpp lines 4526 to 4528 at the tag); the variable stands in the meta file
run/vulkan/dense/kld-f32-b512 writing:bench   unit      env GGML_VK_DISABLE_F16=1 $L(vulkan)/llama-perplexity -m $m(dense) -c 512 --kl-divergence-base $B/kld/dense.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/dense/kld-b512 with the device's 16-bit floats off (ggml-vulkan.cpp lines 4526 to 4528 at the tag); the variable stands in the meta file
run/vulkan/moe/kld-f32-b512   writing:bench   unit      env GGML_VK_DISABLE_F16=1 $L(vulkan)/llama-perplexity -m $m(moe) -c 512 --kl-divergence-base $B/kld/moe.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/moe/kld-b512 with the device's 16-bit floats off (ggml-vulkan.cpp lines 4526 to 4528 at the tag); the variable stands in the meta file
run/vulkan/fast/bench-f32     writing:bench   unit      env GGML_VK_DISABLE_F16=1 $L(vulkan)/llama-bench -m $m(fast) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json -ngl 99
    expect: as run/vulkan/fast/bench-fa0 at depth 0 with the device's 16-bit floats off; the device line on stderr names fp16, quoted in the report; reported only
== A14g: the CPU at 14 threads, and one Vulkan binary without offload, reported only ==
run/cpu/dense/bench-t14       writing:bench   unit      $L(cpu)/llama-bench -m $m(dense) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json
    expect: JSON array of 2 results (pp512 and tg128 at depth 0, flash attention on) at 14 threads, the count that was fastest on Fast (run/cpu/fast/threads); reported only
run/cpu/moe/bench-t14         writing:bench   unit      $L(cpu)/llama-bench -m $m(moe) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json
    expect: as run/cpu/dense/bench-t14
run/cpu/ctl-moe/bench-t14     writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-moe) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json
    expect: as run/cpu/dense/bench-t14
run/cpu/ctl-dense/bench-t14   writing:bench   unit      $L(cpu)/llama-bench -m $m(ctl-dense) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json
    expect: as run/cpu/dense/bench-t14
run/cpu/deep-alt/bench-t14    writing:bench   unit      $L(cpu)/llama-bench -m $m(deep-alt) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json
    expect: as run/cpu/dense/bench-t14
run/vulkan/moe/bench-ngl0     writing:bench   unit      $L(vulkan)/llama-bench -m $m(moe) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json -ngl 0
    expect: as run/cpu/moe/bench-t14 with the Vulkan archive's binary and no layer offloaded, whether one engine binary serves both ways; under no device rule; the report quotes what its log says about devices and offloaded layers
== A14f: the other Deep candidate (deep-alt) as one more control, reported only ==
run/cpu/deep-alt/bench-fa1    writing:bench   unit      $L(cpu)/llama-bench -m $m(deep-alt) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json
    expect: as run/cpu/ctl-dense/bench-fa1; reported only
run/cpu/deep-alt/kap          writing:bench   unit      python3 -I $D box serve --server $L(cpu)/llama-server --model $m(deep-alt) --ctx 8192 $K
    expect: ten answers, judged by the driver as the controls' (reported, no verdict); memory as R9
run/cpu/deep-alt/ppl-base     writing:bench   unit      $L(cpu)/llama-perplexity -m $m(deep-alt) -f $W -c 512 --chunks 16 --kl-divergence-base $B/kld/deep-alt.kld
    expect: as run/cpu/fast/ppl-base (no run/cpu/deep-alt/ppl stands beside it)
run/vulkan/deep-alt/bench-fa0 writing:bench   unit      $L(vulkan)/llama-bench -m $m(deep-alt) -p 512 -n 128 -d 0 -fa 0 -r 3 -o json -ngl 99
    expect: as run/vulkan/ctl-dense/bench-fa0; reported only
run/vulkan/deep-alt/bench-fa1 writing:bench   unit      $L(vulkan)/llama-bench -m $m(deep-alt) -p 512 -n 128 -d 0 -fa 1 -r 3 -o json -ngl 99
    expect: as run/vulkan/ctl-dense/bench-fa1; reported only
run/vulkan/deep-alt/kap       writing:bench   unit      python3 -I $D box serve --server $L(vulkan)/llama-server --model $m(deep-alt) --ctx 8192 $K --ngl 99 --lv 4
    expect: as run/vulkan/ctl-dense/kap (reported, no verdict)
run/vulkan/deep-alt/kld       writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(deep-alt) -c 512 --kl-divergence-base $B/kld/deep-alt.kld --kl-divergence -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld, against $B/kld/deep-alt.kld
run/vulkan/deep-alt/kld-fa0   writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(deep-alt) -c 512 --kl-divergence-base $B/kld/deep-alt.kld --kl-divergence -fa off -ngl 99 -lv 4
    expect: as run/vulkan/deep-alt/kld with flash attention off
run/vulkan/deep-alt/kld-b512  writing:bench   unit      $L(vulkan)/llama-perplexity -m $m(deep-alt) -c 512 --kl-divergence-base $B/kld/deep-alt.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/deep-alt/kld with one sequence per batch
run/vulkan/deep-alt/kld-fa0-b512 writing:bench unit     $L(vulkan)/llama-perplexity -m $m(deep-alt) -c 512 --kl-divergence-base $B/kld/deep-alt.kld --kl-divergence -fa off -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/deep-alt/kld with flash attention off and one sequence per batch
run/vulkan/deep-alt/kld-f32-b512 writing:bench unit     env GGML_VK_DISABLE_F16=1 $L(vulkan)/llama-perplexity -m $m(deep-alt) -c 512 --kl-divergence-base $B/kld/deep-alt.kld --kl-divergence -b 512 -ub 512 -ngl 99 -lv 4
    expect: as run/vulkan/fast/kld-f32-b512
== A15c: the Vulkan archive's binary with no device, reported only ==
run/vulkan/moe/bench-devnone  writing:bench   unit      $L(vulkan)/llama-bench -m $m(moe) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json -dev none
    expect: as run/vulkan/moe/bench-ngl0 with -dev none in place of -ngl 0 (no device: tools/llama-bench/llama-bench.cpp lines 144 to 158 and 678 to 686 at the tag); under no device rule; the report quotes what its log says about devices, beside run/cpu/moe/bench-t14 and run/vulkan/moe/bench-ngl0
run/vulkan/fast/bench-devnone writing:bench   unit      $L(vulkan)/llama-bench -m $m(fast) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json -dev none
    expect: as run/vulkan/moe/bench-devnone on Fast, beside the 14-thread row of run/cpu/fast/threads with flash attention on (no bench-ngl0 runs on Fast)
== end ==
probe/versions-end            read-only       ssh       uname -r; dpkg-query -W -f='${Package} ${Version}\\n' linux-generic-hwe-24.04 mesa-vulkan-drivers libvulkan1 vulkan-tools libgomp1 libze1 libze-intel-gpu1
    expect: unchanged since probe/versions and probe/l0-versions (a change, for example by unattended-upgrades, is reported)
probe/apt-journal             read-only       ssh       sudo -n journalctl -u apt-daily.service -u apt-daily-upgrade.service -u unattended-upgrades.service --since @<session start, epoch seconds> -o short-iso --no-pager
    expect: the package timers' runs during the session (hostname redacted on fetch)
probe/df-bench                read-only       ssh       df -B1 /srv/symbiont-bench
    expect: about 176 GB used
local/report                  writing:repo    local     python3 scripts/bench_engine.py --report
    expect: docs/benchmarks/2026-11-k9.md written from the fetched outputs only; refused if a raw file lacks its sidecar
"""
)

MARKS = (
    "read-only",
    "writing:pkg",
    "writing:reboot",
    "writing:volume",
    "writing:bench",
    "writing:cache",
    "writing:qube",
    "writing:repo",
)
HOWS = ("ssh", "scp", "unit", "sunit", "rootunit", "local")
SPLIT_MARKER = "split point"

# Conditional steps (each runs at most once, when its trigger fires).
TRIGGERED = {
    "run/sycl16/devices-trace": "trace",
    "dl/oneapi-opencl-rt": "oneapi-extra",
    "dl/oneapi-cmplr-lic-rt": "oneapi-extra",
    "dl/oneapi-dpcpp-cpp-rt": "oneapi-extra",
    "sycl/unwheel-extra": "oneapi-extra",
    "probe/ldd-sycl16-rt-extra": "oneapi-extra",
}
NO_OUTPUT = {"probe/hostname"}  # R12a: never written under --out
# R13a: judged by what they print, a crash included ("none: run/sycl16/devices-trace"); their exit
# code stops no leg
JUDGED_BY_OUTPUT = ("run/sycl16/devices", "run/sycl16/devices-trace")


@dataclass(frozen=True)
class Step:
    label: str
    mark: str
    how: str
    command: str
    expect: str
    section: str
    part: int
    index: int

    @property
    def slug(self) -> str:
        return self.label.replace("/", "-")

    @property
    def backend(self) -> str | None:
        parts = self.label.split("/")
        if parts[0] in ("run", "cache") and len(parts) > 1 and parts[1] in BACKENDS:
            return parts[1]
        m = re.fullmatch(
            r"probe/(?:version|ldd)-(sycl16|sycl32|cpu|vulkan)(?:-rt(?:-extra)?)?", self.label
        )
        return m.group(1) if m else None

    @property
    def model(self) -> str | None:
        parts = self.label.split("/")
        if parts[0] in ("run", "cache") and len(parts) > 2 and parts[2] in MODELS:
            return parts[2]
        return None

    @property
    def kind(self) -> str:
        return self.label.rsplit("/", 1)[-1]

    @property
    def review(self) -> bool:
        """A14, A15: a step of the review answers, reported only."""
        return self.section.startswith((A14_SECTION, A15_SECTION))

    @property
    def leg(self) -> str | None:
        if self.section.startswith("part 2: the SYCL leg") or self.label.startswith(
            "run/support-sycl"
        ):
            return "sycl16"
        if self.section.startswith("part 2, conditional: SYCL FP32"):
            return "sycl32"
        return self.backend

    @property
    def conditional(self) -> str | None:
        if self.label in TRIGGERED:
            return TRIGGERED[self.label]
        if self.leg == "sycl32":
            return "sycl32" if self.model is None else f"sycl32:{self.model}"
        if self.label.startswith("run/support-sycl/"):
            return "support-sycl"
        return None


def parse_table(text: str) -> tuple[Step, ...]:
    steps: list[Step] = []
    section, part = "", 0
    pending: list[str] | None = None
    for line in text.splitlines():
        if not line.strip() or line.startswith("label "):
            continue
        if line.startswith("== "):
            section = line.strip("= ").strip()
            if section.startswith(SPLIT_MARKER):
                continue
            m = re.match(r"part (\d)", section)
            part = int(m.group(1)) if m else part
            continue
        if line.startswith("    expect: "):
            if pending is None:
                raise ValueError(f"expect line without a step: {line!r}")
            label, mark, how, command = pending
            steps.append(Step(label, mark, how, command, line[12:], section, part, len(steps)))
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


def step(label: str) -> Step:
    return STEP_BY_LABEL[label]


def list_lines() -> list[str]:
    """The `--list` output: the header and the table as committed."""
    return LIST_HEADER.rstrip("\n").split("\n") + STEP_TABLE.rstrip("\n").split("\n")


# --- placeholders and abbreviations -----------------------------------------------------------

VALIDATORS: dict[str, re.Pattern[str]] = {
    "USER": re.compile(r"[a-z_][a-z0-9_-]{0,31}"),
    "HOST": re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,62}"),
    "VG": re.compile(r"[A-Za-z0-9+_.-]{1,127}"),
    "CORES": re.compile(r"[1-9][0-9]{0,2}"),
    "CPUS": re.compile(r"[1-9][0-9]{0,2}"),
    "FAV": re.compile(r"cpu|vulkan|sycl16|sycl32"),
}
IDENTITY = ("USER", "HOST")
PLACEHOLDER_RE = re.compile(r"@([A-Z]+)@")


class UsageError(Exception):
    pass


class StopCondition(Exception):
    """A stop condition of the handoff: exit 3."""


def validate(name: str, value: str) -> str:
    pattern = VALIDATORS.get(name)
    if pattern is None or not pattern.fullmatch(value):
        raise UsageError(f"refusing the value of @{name}@")
    if name in ("CORES", "CPUS") and not 1 <= int(value) <= 512:
        raise UsageError(f"refusing the value of @{name}@")
    return value


def fill(command: str, values: dict[str, str], keep: Iterable[str] = ()) -> str:
    keep = set(keep)

    def sub(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in keep:
            return m.group(0)
        if name not in values:
            raise UsageError(f"@{name}@ is not known yet")
        return validate(name, values[name])

    return PLACEHOLDER_RE.sub(sub, command)


def thread_counts(command: str) -> str:
    """Drop a repeated thread count from `-t a,b,c,d` (R7)."""

    def sub(m: re.Match[str]) -> str:
        seen: list[str] = []
        for value in m.group(1).split(","):
            if value not in seen:
                seen.append(value)
        return "-t " + ",".join(seen)

    return re.sub(r"-t ([0-9,]+)", sub, command)


def expand(command: str) -> str:
    """Expand the list's abbreviations to the commands sent to the box."""
    out = command
    out = re.sub(r"\$L\(([a-z0-9]+)\)", lambda m: f"{BENCH}/bin/{m.group(1)}/llama-{BUILD}", out)
    out = re.sub(r"\$m\(([a-z-]+)\)", lambda m: f"{BENCH}/models/{MODELS[m.group(1)].file}", out)
    simple = {
        "$K": f"--key-file {BENCH}/run/api-key",
        "$E": f"env HOME={BENCH}/home XDG_CACHE_HOME={BENCH}/home/.cache LC_ALL=C",
        "$W": f"{BENCH}/data/wikitext-2-raw/wiki.test.raw",
        "$D": f"{BENCH}/driver/bench_engine.py",
        "$M": f"{BENCH}/models",
        "$B": BENCH,
    }
    for key in ("$K", "$E", "$W", "$D", "$M", "$B"):
        out = out.replace(key, simple[key])
    return out


def render(st: Step, values: dict[str, str], keep: Iterable[str] = ()) -> str:
    command = st.command
    if "$L(@FAV@)" in command and values.get("FAV") in GPU_BACKENDS:
        command += " --ngl 99 --lv 4"
    return thread_counts(expand(fill(command, values, keep)))


def unit_name(st: Step, attempt: int) -> str:
    return f"symbiont-bench-{st.slug}-a{attempt}"


def run_dir(st: Step, attempt: int) -> str:
    return f"{BENCH}/runs/{st.slug}/{attempt}"


def remote_command(st: Step, values: dict[str, str], attempt: int, keep: Iterable[str] = ()) -> str:
    """The exact command line sent over ssh for a box step."""
    inner = render(st, values, keep).replace(
        "<session start, epoch seconds>", values.get("SINCE", "0")
    )
    if st.how == "ssh":
        return inner
    if st.how == "rootunit":
        return (
            f"sudo -n systemd-run --quiet --collect --unit={unit_name(st, attempt)} "
            f"-E DEBIAN_FRONTEND=noninteractive /bin/sh -c " + shlex.quote(f"{inner}; echo exit=$?")
        )
    if st.how in ("unit", "sunit"):
        user = "@USER@" if "USER" in set(keep) else validate("USER", values["USER"])
        parts = [
            "sudo -n systemd-run --quiet --collect",
            f"--unit={unit_name(st, attempt)}",
            f"--uid={user} --gid={user}",
            "-p SupplementaryGroups=render -p SupplementaryGroups=video",
            f"-p WorkingDirectory={BENCH}",
            f"-E HOME={BENCH}/home -E XDG_CACHE_HOME={BENCH}/home/.cache -E LC_ALL=C",
        ]
        if st.how == "sunit":
            parts.append(
                f"-E LD_LIBRARY_PATH={BENCH}/oneapi/lib -E ONEAPI_DEVICE_SELECTOR=level_zero:gpu "
                "-E SYCL_CACHE_PERSISTENT=1"
            )
        argv = shlex.split(inner)
        parts.append(
            f"/usr/bin/python3 -I {BENCH}/driver/bench_engine.py box exec "
            f"--run {run_dir(st, attempt)} -- " + shlex.join(argv)
        )
        return " ".join(parts)
    raise ValueError(st.how)


def poll_command(st: Step, attempt: int) -> str:
    if st.how == "rootunit":
        return f"systemctl is-active {unit_name(st, attempt)}"
    return (
        f"cat {run_dir(st, attempt)}/rc 2>/dev/null; systemctl is-active {unit_name(st, attempt)}"
    )


def fetch_commands(st: Step, attempt: int, since: int | None = None) -> dict[str, str]:
    if st.how == "rootunit":
        extra = f" --since @{since}" if since else ""
        return {
            "journal": f"sudo -n journalctl -u {unit_name(st, attempt)} -o cat --no-pager{extra}"
        }
    base = run_dir(st, attempt)
    return {name: f"cat {base}/{name}" for name in ("stdout", "stderr", "meta.json")}


def ssh_argv(host: str, command: str) -> list[str]:
    return ["ssh", *SSH_OPTIONS, host, command]


def scp_argv(host: str, sources: list[str], dest: str) -> list[str]:
    return ["scp", *SSH_OPTIONS, *sources, f"{host}:{dest}"]


# --- redaction (R12, R15, R16) ----------------------------------------------------------------

FIXED_STRINGS = ("/srv/symbiont-bench", "symbiont-bench-", "symbiont-box")
# A12f: at verbosity 4 llama-server logs the key's last four characters after this prefix
KEY_TAIL_RE = re.compile(r"(api_keys: \*\*\*\*)([^\n]*)")
KEY_TAIL = "<key-tail>"
KEPT_MACS = {"ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00"}
MAC_RE = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
# A15a: disk identifiers (qc §H: no identifying value beyond the hardware description); a
# UUID= without a value directly after the sign stays, and so do vulkaninfo's deviceUUID and
# driverUUID lines (a lower-case letter before "UUID", the sign after spaces)
DISK_ID_FORMS = (
    (re.compile(r"(/dev/disk/by-id/dm-uuid-)[A-Za-z0-9][A-Za-z0-9._:+-]*"), r"\1<id>"),
    (re.compile(r"(/dev/disk/by-uuid/)[A-Za-z0-9][A-Za-z0-9-]*"), r"\1<uuid>"),
    (re.compile(r"(?<![a-z])(UUID=)(?:\"[^\"\s]*\"|[A-Za-z0-9][A-Za-z0-9-]*)"), r"\1<uuid>"),
)
_EDGE = r"[\w.+~-]"
IPV4_RE = re.compile(
    rf"(?<!{_EDGE})(?P<addr>\d{{1,3}}(?:\.\d{{1,3}}){{3}})(?P<pfx>/\d{{1,2}})?(?P<port>:\d{{1,5}})?(?!{_EDGE})"
)
# A14a: two forms the box prints that parse as an IPv4 address and are none: the time field of
# an engine log line (common/log.cpp line 128 at the tag), at the start of a line, after a
# "[<pid>] " prefix there, or directly after "ETA " (the perplexity tool continues its line
# there); and the value of vulkaninfo's conformanceVersion line
LOG_TIME_RE = re.compile(r"\d+\.\d{2}\.\d{3}\.\d{3}")
LOG_TIME_AFTER_RE = re.compile(r" [A-Z] ")
LOG_TIME_BEFORE_RE = re.compile(r"(?:\[\d+\] )?")
CONFORMANCE_BEFORE_RE = re.compile(r"[ \t]*conformanceVersion = ")
IPV6_RE = re.compile(
    r"(?<![\w.+~:-])\[?(?P<addr>(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})"
    r"(?P<zone>%[\w.-]+)?\]?(?P<pfx>/\d{1,3})?(?![\w.+~:-])"
)


def _name_forms(login: str | None, host: str | None) -> list[tuple[str, re.Pattern[str], str]]:
    forms: list[tuple[str, re.Pattern[str], str]] = []
    if login:
        n = re.escape(login)
        end = r"(?![\w-])(?!\.\w)"
        forms += [
            ("login:id", re.compile(rf"(?<=\d\(){n}(?=\))"), "<login>"),
            ("login:home", re.compile(rf"(?<=/home/){n}{end}"), "<login>"),
            ("login:at", re.compile(rf"(?<![\w.-]){n}(?=@)"), "<login>"),
            ("login:uid", re.compile(rf"(?<=--uid=){n}{end}"), "<login>"),
            ("login:gid", re.compile(rf"(?<=--gid=){n}{end}"), "<login>"),
            ("login:chown", re.compile(rf"(?<=chown ){n}(?=:)"), "<login>"),
            ("login:sudo", re.compile(rf"(?<=sudo: ){n}(?=\s*:)"), "<login>"),
            ("login:sudo", re.compile(rf"(?<=\]: ){n}(?= : )"), "<login>"),
            ("login:by", re.compile(rf"(?<=by ){n}(?=\(uid=)"), "<login>"),
            ("login:user", re.compile(rf"(?<=[Ff]or user ){n}{end}"), "<login>"),
            ("login:user", re.compile(rf"(?<=of [Uu]ser ){n}{end}"), "<login>"),
            ("login:needrestart", re.compile(rf"(?m)(?<![\w.-]){n}(?= @ session #)"), "<login>"),
        ]
    if host:
        h = re.escape(host)
        forms += [
            ("host:at", re.compile(rf"(?<=@){h}(?![\w.-])"), "<host>"),
            (
                "host:journal",
                re.compile(
                    rf"(?m)(?<=^\d{{4}}-\d{{2}}-\d{{2}}T\d{{2}}:\d{{2}}:\d{{2}}[+-]\d{{4}} ){h}(?=\s)"
                ),
                "<host>",
            ),
            (
                "host:journal",
                re.compile(
                    rf"(?m)(?<=^\d{{4}}-\d{{2}}-\d{{2}}T\d{{2}}:\d{{2}}:\d{{2}}[+-]\d{{2}}:\d{{2}} ){h}(?=\s)"
                ),
                "<host>",
            ),
        ]
    return forms


LONG_LISTING_RE = re.compile(r"(?m)^([-bcdlps][-rwxsStT]{9}[.+@]?\s+\d+\s+)(\S+)(\s+)(\S+)(?=\s)")


def not_an_address(m: re.Match[str]) -> bool:
    """A14a: the two forms of IPV4_RE's match that the rule leaves alone."""
    if m.group("pfx") or m.group("port"):
        return False
    text, start, end = m.string, m.start("addr"), m.end("addr")
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    before = text[line_start:start]
    after = text[end : len(text) if line_end < 0 else line_end]
    log_time = LOG_TIME_RE.fullmatch(m.group("addr")) and LOG_TIME_AFTER_RE.match(after)
    if log_time and (LOG_TIME_BEFORE_RE.fullmatch(before) or before.endswith("ETA ")):
        return True
    return bool(CONFORMANCE_BEFORE_RE.fullmatch(before)) and not after.strip()


def _address(token: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(token)
    except ValueError:
        return None


def redact(
    text: str, login: str | None, host: str | None, home: str | None = None
) -> tuple[str, dict[str, int]]:
    """R12: names only in their forms, addresses only where they parse, MACs; counts per form."""
    counts: dict[str, int] = {}

    def bump(key: str, n: int = 1) -> None:
        if n:
            counts[key] = counts.get(key, 0) + n

    if home:
        n = text.count(home)
        text = text.replace(home, "~")
        bump("qube_home", n)

    def key_tail(m: re.Match[str]) -> str:
        bump("key_tail")
        return m.group(1) + KEY_TAIL

    text = KEY_TAIL_RE.sub(key_tail, text)
    for pattern, repl in DISK_ID_FORMS:
        text, n = pattern.subn(repl, text)
        bump("disk_id", n)
    for key, pattern, repl in _name_forms(login, host):
        text, n = pattern.subn(repl, text)
        bump(key, n)
    if login:

        def listing(m: re.Match[str]) -> str:
            owner, group = m.group(2), m.group(4)
            hits = 0
            if owner == login:
                owner, hits = "<login>", hits + 1
            if group == login:
                group, hits = "<login>", hits + 1
            bump("login:listing", hits)
            return f"{m.group(1)}{owner}{m.group(3)}{group}"

        text = LONG_LISTING_RE.sub(listing, text)

    def v4(m: re.Match[str]) -> str:
        addr = _address(m.group("addr"))
        if addr is None or addr.is_loopback or addr.is_unspecified or not_an_address(m):
            return m.group(0)
        bump("ipv4")
        return "<ipv4>" + (m.group("port") or "")

    def v6(m: re.Match[str]) -> str:
        addr = _address(m.group("addr"))
        if addr is None or addr.is_loopback or addr.is_unspecified:
            return m.group(0)
        bump("ipv6")
        return "<ipv6>"

    text = IPV4_RE.sub(v4, text)
    text = IPV6_RE.sub(v6, text)

    def mac(m: re.Match[str]) -> str:
        if m.group(0).lower() in KEPT_MACS:
            return m.group(0)
        bump("mac")
        return "<mac>"

    text = MAC_RE.sub(mac, text)
    return text, counts


def residual_hits(text: str, names: dict[str, str]) -> list[tuple[str, int, str]]:
    """R12d: whole-word hits of the login and host name outside the fixed strings."""
    masked = text
    for fixed in FIXED_STRINGS:
        masked = masked.replace(fixed, " " * len(fixed))
    hits = []
    for kind, name in names.items():
        if not name:
            continue
        pattern = re.compile(rf"(?<![\w]){re.escape(name)}(?![\w])", re.IGNORECASE)
        for lineno, line in enumerate(masked.splitlines(), start=1):
            if pattern.search(line):
                hits.append((kind, lineno, text.splitlines()[lineno - 1]))
    return hits


# --- parsers ----------------------------------------------------------------------------------


class ParseError(ValueError):
    pass


BENCH_FIELDS = (
    "n_prompt",
    "n_gen",
    "n_depth",
    "flash_attn",
    "n_threads",
    "n_gpu_layers",
    "avg_ts",
    "stddev_ts",
    "samples_ts",
    "backends",
    "gpu_info",
    "devices",
    "cpu_info",
    "build_commit",
    "build_number",
    "model_filename",
    "model_type",
)


def parse_llama_bench(text: str) -> list[dict[str, Any]]:
    """The JSON of `llama-bench -o json`: one dict per test, with the fields the report uses."""
    start = text.find("[")
    if start < 0:
        raise ParseError("no JSON array")
    try:
        data = json.loads(text[start:])
    except json.JSONDecodeError as exc:
        raise ParseError(f"not JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ParseError("empty result")
    cells = []
    for entry in data:
        if not isinstance(entry, dict) or "avg_ts" not in entry:
            raise ParseError("a result without avg_ts")
        cell = {k: entry.get(k) for k in BENCH_FIELDS}
        cell["test"] = "pp" if entry.get("n_prompt") and not entry.get("n_gen") else "tg"
        cells.append(cell)
    return cells


PPL_RE = re.compile(r"Final estimate: PPL = ([0-9.]+|nan|inf) \+/- ([0-9.]+|nan|inf)")


def parse_perplexity(text: str) -> tuple[float, float] | None:
    hits = PPL_RE.findall(text)
    if not hits:
        return None
    value, err = hits[-1]
    return float(value), float(err)


TIMING_FIELDS = (
    "cache_n",
    "prompt_n",
    "prompt_ms",
    "prompt_per_second",
    "predicted_n",
    "predicted_ms",
    "predicted_per_second",
)


def parse_server_timings(obj: dict[str, Any] | str) -> dict[str, float] | None:
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except json.JSONDecodeError:
            return None
    timings = obj.get("timings") if isinstance(obj, dict) else None
    if not isinstance(timings, dict):
        return None
    return {k: timings[k] for k in TIMING_FIELDS if k in timings}


DEVICE_LINE_RE = re.compile(r"using device (\S+) \((.*?)\)(?: \((.*?)\))? - (\d+) MiB free")


OFFLOAD_RE = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
BUFFER_RE = re.compile(r"(\S+) (model|KV|compute) buffer size = +([0-9.]+) MiB")
PORT_PREFIX_RE = re.compile(r"^\[(\d+)\] ")
SPAWN_RE = re.compile(r"spawning server instance with name=(\S+) on port (\d+)")
START_MARK_RE = re.compile(r"=== bench_engine: start (\S+) of (\S+) ===")


def parse_loads(log: str) -> list[dict[str, Any]]:
    """A12g: per model load, the 'offloaded n/m layers' line and the model, KV and compute buffers.

    A router's instances print with a '[port] ' prefix and are named by its spawn lines; a serve
    log's loads are named by the driver's start markers (cold, warm, single).
    """
    names: dict[str, str] = {}
    marker = ""
    current: dict[str, dict[str, Any]] = {}
    loads: list[dict[str, Any]] = []
    for line in log.splitlines():
        m = SPAWN_RE.search(line)
        if m:
            names[m.group(2)] = m.group(1)
        m = START_MARK_RE.search(line)
        if m:
            marker = m.group(1)
            current = {}
        pm = PORT_PREFIX_RE.match(line)
        key = pm.group(1) if pm else ""
        m = OFFLOAD_RE.search(line)
        if m:
            load = {
                "load": names.get(key, marker),
                "offloaded": int(m.group(1)),
                "layers": int(m.group(2)),
                "buffers": [],
            }
            loads.append(load)
            current[key] = load
            continue
        m = BUFFER_RE.search(line)
        if m:
            load = current.get(key)
            if load is None:
                load = {"load": names.get(key, marker), "offloaded": None, "layers": None}
                load["buffers"] = []
                loads.append(load)
                current[key] = load
            load["buffers"].append(
                {"buffer": m.group(1), "kind": m.group(2), "mib": float(m.group(3))}
            )
    return loads


CHUNK_RE = re.compile(r"\[(\d+)\](-?nan|-?inf|[0-9]+(?:\.[0-9]+)?)")
FA_REQUESTED_RE = re.compile(r"flash_attn\s+=\s+(\S+)")
FA_RESOLVED_RE = re.compile(r"Flash Attention (enabled|disabled)")
ERROR_LINE_RE = re.compile(r"(?:^|\s)\d+\.\d{2}\.\d{3}\.\d{3} E (.+)$", re.MULTILINE)


# A14e: the statistics blocks of --kl-divergence (tools/perplexity/perplexity.cpp lines 1892 to
# 1982 at the tag), written to stdout; "±" between a value and its error
_NUM = r"(-?nan|-?inf|-?[0-9]+(?:\.[0-9]+)?)"
KLD_FIELDS: tuple[tuple[str, str, bool], ...] = (
    ("mean_ppl_q", r"Mean PPL\(Q\)\s*:", True),
    ("mean_ppl_base", r"Mean PPL\(base\)\s*:", True),
    ("cor_ln_ppl", r"Cor\(ln\(PPL\(Q\)\), ln\(PPL\(base\)\)\):", False),
    ("mean_ln_ratio", r"Mean ln\(PPL\(Q\)/PPL\(base\)\)\s*:", True),
    ("mean_kld", r"Mean    KLD:", True),
    ("max_kld", r"Maximum KLD:", False),
    ("p999_kld", r"99\.9%   KLD:", False),
    ("median_kld", r"Median  KLD:", False),
    ("rms_dp", r"RMS Δp    :", True),
    ("same_top_p", r"Same top p:", True),
)
N_SEQ_RE = re.compile(r"\bn_seq=(\d+)")


def parse_kl_divergence(text: str) -> dict[str, Any] | None:
    """The statistics of a --kl-divergence run: value, and error where the tool prints one;
    None when the run printed no statistics block."""
    if "====== KL divergence statistics ======" not in text:
        return None
    found: dict[str, Any] = {}
    for key, head, with_error in KLD_FIELDS:
        tail = rf"\s*{_NUM}\s*±\s*{_NUM}" if with_error else rf"\s*{_NUM}"
        m = re.search(rf"(?m)^{head}{tail}", text)
        if m:
            found[key] = (float(m.group(1)), float(m.group(2))) if with_error else float(m.group(1))
    found["finite"] = all(
        math.isfinite(x) for v in found.values() for x in (v if isinstance(v, tuple) else (v,))
    )
    return found


def parse_n_seq(log: str) -> int | None:
    """The sequences per batch the tool names (`n_seq=` on its computing line)."""
    found = N_SEQ_RE.findall(log)
    return int(found[-1]) if found else None


def parse_chunks(text: str) -> list[tuple[int, float]]:
    """The perplexity tool's running values per chunk; nan and inf as floats."""
    return [(int(m.group(1)), float(m.group(2))) for m in CHUNK_RE.finditer(text)]


def flash_attention_state(log: str) -> str:
    """A13a: what the log names, the requested setting and what the context resolved it to."""
    requested = FA_REQUESTED_RE.findall(log)
    resolved = FA_RESOLVED_RE.findall(log)
    parts = []
    if requested:
        parts.append(f"requested {requested[0]}")
    if resolved:
        parts.append(resolved[0])
    return ", ".join(parts) if parts else "not named in the log"


def error_lines(log: str) -> list[str]:
    """Lines logged at the error level, also where one follows an unfinished progress line."""
    return list(dict.fromkeys(m.group(1).strip() for m in ERROR_LINE_RE.finditer(log)))


def parse_device_lines(log: str) -> list[dict[str, str]]:
    return [
        {"device": m.group(1), "name": m.group(2), "id": m.group(3) or "", "free_mib": m.group(4)}
        for m in DEVICE_LINE_RE.finditer(log)
    ]


def names_arc(text: str) -> bool:
    low = text.lower()
    return "intel" in low and "arc" in low


def gpu_cell_valid(cell: dict[str, Any], backend: str) -> tuple[bool, str]:
    """R4 for a llama-bench cell of a GPU backend."""
    want = BACKEND_NAME[backend]
    if want.lower() not in str(cell.get("backends") or "").lower():
        return False, f"backends is {cell.get('backends')!r}, not {want}"
    if not names_arc(str(cell.get("gpu_info") or "")):
        return False, f"gpu_info {cell.get('gpu_info')!r} names no Intel Arc device"
    if cell.get("n_gpu_layers") != 99:
        return False, f"n_gpu_layers is {cell.get('n_gpu_layers')!r}"
    return True, "valid"


def log_device_valid(log: str) -> tuple[bool, str]:
    """R4 for the log of a GPU-backend ppl, serve, swap or router run."""
    lines = parse_device_lines(log)
    if not lines:
        return False, "no 'using device' line in the log"
    bad = [d for d in lines if not names_arc(d["name"])]
    if bad:
        return False, f"using device {bad[0]['device']} ({bad[0]['name']})"
    return True, "valid"


BUILD_NUMBER = 12359
VERSION_RE = re.compile(r"version: (\S+) \(build (\d+), commit ([0-9A-Za-z]+)\)")


def build_matches(number: Any, commit: Any) -> bool:
    """A11: build 12359, and a commit that abbreviates the tag commit (7 or more hex digits)."""
    commit = str(commit or "")
    try:
        same_build = int(number) == BUILD_NUMBER
    except (TypeError, ValueError):
        return False
    return (
        same_build
        and len(commit) >= 7
        and re.fullmatch(r"[0-9a-f]+", commit) is not None
        and COMMIT.startswith(commit)
    )


def parse_version(text: str) -> dict[str, str] | None:
    m = VERSION_RE.search(text)
    return {"label": m.group(1), "build": m.group(2), "commit": m.group(3)} if m else None


def parse_lscpu(text: str) -> tuple[int, int]:
    """(cores, logical CPUs) from `lscpu`."""
    fields = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    cpus = int(fields["CPU(s)"])
    cores = int(fields["Core(s) per socket"]) * int(fields.get("Socket(s)", "1"))
    return cores, cpus


def parse_id_user(text: str) -> str:
    m = re.match(r"uid=\d+\(([^)]+)\)", text.strip())
    if not m:
        raise ParseError("no uid entry")
    return m.group(1)


def parse_root_vg(text: str) -> str:
    data = json.loads(text)
    rows = data["report"][0]["lv"]
    if len(rows) != 1:
        raise ParseError("not one root volume")
    return rows[0]["vg_name"]


def parse_vg_free(text: str) -> dict[str, int]:
    data = json.loads(text)
    return {row["vg_name"]: int(row["vg_free"]) for row in data["report"][0]["vg"]}


def parse_lv_names(text: str) -> set[str]:
    data = json.loads(text)
    return {row["lv_name"] for row in data["report"][0]["lv"]}


APT_INST_RE = re.compile(r"^Inst (\S+) (?:\[(\S+)\] )?\((\S+)")
APT_REMV_RE = re.compile(r"^Remv (\S+)")


def parse_apt_simulation(text: str) -> dict[str, Any]:
    new, upgrades, removals = [], [], []
    for line in text.splitlines():
        m = APT_INST_RE.match(line)
        if m:
            name, old, version = m.groups()
            if old:
                upgrades.append({"package": name, "old": old, "new": version})
            else:
                new.append({"package": name, "version": version})
        r = APT_REMV_RE.match(line)
        if r:
            removals.append(r.group(1))
    return {"new": new, "upgrades": upgrades, "removals": removals}


def parse_ldd_missing(text: str) -> list[str]:
    return [m.group(1) for m in re.finditer(r"^\s*(\S+) => not found", text, flags=re.M)]


def parse_trace_missing(text: str) -> list[str]:
    """Libraries the dynamic loader or the runtime could not open (LD_DEBUG, SYCL_UR_TRACE)."""
    found = set(re.findall(r"(lib[\w.+-]+\.so[\w.]*): cannot open shared object file", text))
    found |= set(re.findall(r"error while loading shared libraries: (lib[\w.+-]+\.so[\w.]*)", text))
    return sorted(found)


UNDEFINED_SYMBOL_RE = re.compile(
    r"(\S+\.so[\w.]*): error: symbol lookup error: undefined symbol: (\w+)"
)


def undefined_symbols(text: str) -> dict[str, list[str]]:
    """R13a: the symbols the dynamic loader's trace (LD_DEBUG) names as undefined, per library,
    in the order of the trace."""
    found: dict[str, list[str]] = {}
    for lib, symbol in UNDEFINED_SYMBOL_RE.findall(text):
        names = found.setdefault(lib, [])
        if symbol not in names:
            names.append(symbol)
    return found


DEVICE_BUFFER_RE = re.compile(r"(?:Vulkan|SYCL)\d+")


def device_total_mib(load: dict[str, Any]) -> float | None:
    """R9: the model, KV and compute buffers a load puts on the GPU device (Vulkan0, SYCL0, ...),
    host buffers left out; the input of min_vram in the manifest proposal."""
    found = [b["mib"] for b in load["buffers"] if DEVICE_BUFFER_RE.fullmatch(b["buffer"])]
    return sum(found) if found else None


def parse_meminfo(text: str) -> dict[str, int]:
    out = {}
    for line in text.splitlines():
        m = re.match(r"(\w+):\s+(\d+)(?:\s+kB)?", line)
        if m:
            factor = 1024 if line.rstrip().endswith("kB") else 1
            out[m.group(1)] = int(m.group(2)) * factor
    return out


def parse_status(text: str) -> dict[str, int]:
    out = {}
    for key in ("VmRSS", "VmHWM"):
        m = re.search(rf"^{key}:\s+(\d+) kB", text, flags=re.M)
        if m:
            out[key] = int(m.group(1)) * 1024
    return out


SS_RE = re.compile(r"^LISTEN\s+\d+\s+\d+\s+(\S+)\s+\S+\s+users:\((.*)\)\s*$")


def parse_ss(text: str, pids: set[int] | None = None) -> list[dict[str, Any]]:
    rows = []
    for line in text.splitlines():
        m = SS_RE.match(line.strip())
        if not m:
            continue
        local, users = m.groups()
        for name, pid in re.findall(r'\("([^"]+)",pid=(\d+)', users):
            if pids is None or int(pid) in pids:
                address, _, port = local.rpartition(":")
                rows.append({"address": address, "port": int(port), "pid": int(pid), "comm": name})
    return rows


def parse_fincore(text: str) -> dict[str, int] | None:
    try:
        data = json.loads(text)
        row = data["fincore"][0]
        return {"res": int(row["res"]), "size": int(row["size"])}
    except (json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError):
        return None


def parse_attestation(text: str) -> dict[str, Any]:
    """Commit, workflow and trigger from `gh attestation verify --format json` (R1)."""
    found: dict[str, Any] = {}
    wanted = {
        "sourceRepositoryDigest": "commit",
        "sourceRepositoryRef": "ref",
        "buildSignerURI": "workflow",
        "githubWorkflowTrigger": "trigger",
        "githubWorkflowSHA": "workflow_sha",
        "buildTrigger": "trigger",
    }

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in wanted and isinstance(value, str) and wanted[key] not in found:
                    found[wanted[key]] = value
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    with contextlib.suppress(json.JSONDecodeError):
        walk(json.loads(text))
    return found


def _utc_timestamps(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: _utc_timestamps(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_utc_timestamps(v) for v in node]
    if isinstance(node, str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?([+-]\d{2}:\d{2}|Z)", node
    ):
        with contextlib.suppress(ValueError):
            return dt.datetime.fromisoformat(node).astimezone(dt.UTC).isoformat()
    return node


def attestation_extract(text: str) -> str:
    """What enters the repository of `gh attestation verify --format json`.

    The verification result (certificate fields, the attested subjects and their digests, the
    provenance predicate, the verified timestamps in UTC) is kept; the sigstore bundle, whose
    base64 material reads like a key to a secret scanner, stays with the fetched original
    outside the clone, and the sidecar names that original's sha256.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text
    entries = data if isinstance(data, list) else [data]
    kept = [
        {"verificationResult": _utc_timestamps((e or {}).get("verificationResult"))}
        for e in entries
        if isinstance(e, dict)
    ]
    return json.dumps(kept, indent=1, sort_keys=True) + "\n"


def shape_output(label: str, part: str, text: str) -> str:
    if label.startswith("qube/attest-") and part == "stdout":
        return attestation_extract(text)
    return text


# --- sidecars and outputs ---------------------------------------------------------------------


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def utc_date(moment: dt.datetime) -> str:
    return moment.astimezone(dt.UTC).date().isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


SIDECAR_REQUIRED = ("command", "llama_cpp_version", "commit", "sha256", "date", "machine")
SIDECAR_SUFFIX = ".sidecar.json"


def write_output(out: Path, name: str, data: bytes, meta: dict[str, Any]) -> Path:
    """Write one raw file and its sidecar; never overwrite a raw file."""
    path = out / name
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {name}")
    out.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    sidecar = {
        "llama_cpp_version": LLAMA_VERSION,
        "commit": COMMIT,
        "rerun": "none",
        **meta,
        "file": name,
        "sha256": sha256_bytes(data),
        "bytes": len(data),
    }
    missing = [k for k in SIDECAR_REQUIRED if not sidecar.get(k)]
    if missing:
        path.unlink()
        raise ValueError(f"sidecar of {name} lacks {missing}")
    write_sidecar(out, name, sidecar)
    return path


def write_sidecar(out: Path, name: str, sidecar: dict[str, Any]) -> None:
    (out / (name + SIDECAR_SUFFIX)).write_text(
        json.dumps(sidecar, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )


def read_sidecar(out: Path, name: str) -> dict[str, Any]:
    return json.loads((out / (name + SIDECAR_SUFFIX)).read_text(encoding="utf-8"))


def raw_files(out: Path) -> list[Path]:
    return sorted(p for p in out.iterdir() if p.is_file() and not p.name.endswith(SIDECAR_SUFFIX))


def missing_sidecars(out: Path) -> list[str]:
    return [p.name for p in raw_files(out) if not (out / (p.name + SIDECAR_SUFFIX)).exists()]


def output_name(date: str, st: Step | str, part: str, attempt: int = 1) -> str:
    slug = st.slug if isinstance(st, Step) else st
    suffix = "" if attempt == 1 else f".a{attempt}"
    return f"{date}_{slug}{suffix}.{part}"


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
        self,
        argv: list[str],
        timeout: float,
        stdin: bytes | None = None,
        cwd: str | None = None,
    ) -> Result: ...


class SubprocessRunner:
    """argv lists only, own session, LC_ALL=C, explicit return codes."""

    def run(
        self,
        argv: list[str],
        timeout: float,
        stdin: bytes | None = None,
        cwd: str | None = None,
    ) -> Result:
        env = dict(os.environ)
        env["LC_ALL"] = "C"
        start = time.monotonic()
        try:
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                cwd=cwd,
                start_new_session=True,
            )
        except FileNotFoundError as exc:
            return Result(127, b"", str(exc).encode(), time.monotonic() - start)
        try:
            out, err = proc.communicate(input=stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, err = proc.communicate()
            return Result(proc.returncode, out, err, time.monotonic() - start, timed_out=True)
        return Result(proc.returncode, out, err, time.monotonic() - start)


TIMEOUTS = {"ssh": 900.0, "scp": 1800.0, "start": 120.0, "poll": 60.0, "fetch": 600.0}
UNIT_LIMIT = {"dl": 14 * 3600.0, "run": 8 * 3600.0, "pkg": 3600.0}


# --- the record -------------------------------------------------------------------------------


class CommandLog:
    """commands.jsonl under --out: every command sent, its mark, exit code and status."""

    def __init__(self, path: Path, clock: Callable[[], dt.datetime]) -> None:
        self.path = path
        self.clock = clock
        self.entries: list[dict[str, Any]] = []
        if path.exists():
            self.entries = [json.loads(line) for line in path.read_text().splitlines() if line]

    def add(self, **entry: Any) -> dict[str, Any]:
        entry = {"time": self.clock().isoformat(timespec="seconds"), **entry}
        self.entries.append(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def last(self, label: str) -> dict[str, Any] | None:
        for entry in reversed(self.entries):
            if entry.get("label") == label:
                return entry
        return None

    def status(self, label: str) -> str | None:
        last = self.last(label)
        return None if last is None else last.get("status")

    def attempts(self, label: str) -> int:
        """Attempts that ran; a "not run" record carries no attempt and counts for none."""
        return max(
            (e["attempt"] for e in self.entries if e.get("label") == label and "attempt" in e),
            default=0,
        )

    def done(self, label: str) -> bool:
        """The label's last record decides: a step stopped after it ran is not done."""
        last = self.last(label)
        return last is not None and last.get("status") in ("done", "sent")

    def first_time(self) -> dt.datetime | None:
        return dt.datetime.fromisoformat(self.entries[0]["time"]) if self.entries else None


class BoxGone(Exception):
    """The box stopped answering in the middle of a step (exit 5) or after a reboot (exit 4)."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


class Bench:
    """The orchestrator in the dev qube."""

    def __init__(
        self,
        host: str,
        out: Path,
        runner: Runner,
        *,
        fetched: Path | None = None,
        qube: Path | None = None,
        say: Callable[[str], None] = print,
        clock: Callable[[], dt.datetime] = utc_now,
        sleep: Callable[[float], None] = time.sleep,
        resume: bool = False,
        through: str | None = None,
        home: str | None = None,
        fav: str | None = None,
    ) -> None:
        self.fav = fav
        self.host = host
        self.home = home or str(Path.home())
        self.out = out
        self.runner = runner
        self.fetched = fetched or Path(FETCHED).expanduser()
        self.qube = qube or Path(QUBE_ARCHIVES).expanduser()
        self.say = say
        self.clock = clock
        self.sleep = sleep
        self.resume = resume
        self.through = through
        self.log = CommandLog(out / "commands.jsonl", clock)
        self.state_path = self.fetched / "state.json"
        self.values: dict[str, str] = {}
        self.state: dict[str, Any] = {"legs_stopped": {}, "triggers": [], "reruns": {}}
        if self.state_path.exists():
            saved = json.loads(self.state_path.read_text())
            self.values = saved.get("values", {})
            self.state.update(saved.get("state", {}))

    # -- state --

    def save_state(self) -> None:
        self.fetched.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.fetched, 0o700)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"values": self.values, "state": self.state}, indent=1))
        os.chmod(tmp, 0o600)
        tmp.replace(self.state_path)

    def keep(self) -> tuple[str, ...]:
        return IDENTITY

    def note(self, st: Step, attempt: int, command: str, **entry: Any) -> dict[str, Any]:
        return self.log.add(
            label=st.label, mark=st.mark, how=st.how, attempt=attempt, command=command, **entry
        )

    def record_command(self, st: Step, attempt: int) -> str:
        if st.how in ("ssh", "unit", "sunit", "rootunit"):
            return remote_command(st, self.values, attempt, keep=self.keep())
        return fill(st.command, self.values, keep=self.keep())

    def meta(self, st: Step, attempt: int, machine: str, **extra: Any) -> dict[str, Any]:
        return {
            "step": st.label,
            "mark": st.mark,
            "via": st.how,
            "attempt": attempt,
            "command": self.record_command(st, attempt),
            "machine": machine,
            "date": utc_date(self.clock()),
            **extra,
        }

    # -- running --

    def ssh(self, command: str, timeout: float, stdin: bytes | None = None) -> Result:
        return self.runner.run(ssh_argv(self.host, command), timeout, stdin=stdin)

    def write_fetched(
        self, st: Step, attempt: int, part: str, data: bytes, machine: str, **extra: Any
    ) -> str | None:
        """Keep the original outside the clone, write its redacted form under --out."""
        if st.label in NO_OUTPUT:
            return None
        original = self.fetched / st.slug / str(attempt) / part
        original.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        original.write_bytes(data)
        home = self.home if machine == "dev_qube" else None
        shaped = shape_output(st.label, part, data.decode("utf-8", "replace"))
        if shaped is not None and part == "stdout" and st.label.startswith("qube/attest-"):
            extra["original_sha256"] = sha256_bytes(data)
            extra["omitted"] = (
                "attestation.bundle (kept with the fetched original, outside the clone)"
            )
        text, counts = redact(shaped, self.values.get("USER"), self.values.get("HOST"), home)
        ext = {
            "stdout": "json" if text.lstrip().startswith(("[", "{")) else "txt",
            "stderr": "stderr.txt",
            "meta.json": "meta.json",
            "journal": "journal.txt",
        }.get(part, part)
        if st.how in ("ssh", "local") and part == "stdout":
            ext = "json" if text.lstrip().startswith(("[", "{")) else "txt"
        name = output_name(utc_date(self.clock()), st, ext, attempt)
        write_output(
            self.out,
            name,
            text.encode("utf-8"),
            self.meta(
                st,
                attempt,
                machine,
                redactions=counts,
                fetched_original=f"{st.slug}/{attempt}/{part}",
                **extra,
            ),
        )
        return name

    def run_ssh_step(self, st: Step, attempt: int) -> Result:
        command = remote_command(st, self.values, attempt)
        stdin = None
        result = self.ssh(command, TIMEOUTS["ssh"], stdin=stdin)
        return result

    def run_local_step(self, st: Step, attempt: int) -> Result:
        if st.label == "local/report":
            code = write_report(self.out, REPO / REPORT)
            return Result(code)
        self.qube.mkdir(parents=True, exist_ok=True)
        argv = shlex.split(fill(st.command, self.values))
        expanded: list[str] = []
        for arg in argv:
            if any(c in arg for c in "*?["):
                matches = sorted(glob.glob(arg, root_dir=self.qube))
                expanded.extend(matches or [arg])
            else:
                expanded.append(arg)
        return self.runner.run(expanded, TIMEOUTS["scp"], cwd=str(self.qube))

    def run_scp_step(self, st: Step) -> Result:
        src, _, rest = render(st, self.values).partition(" -> ")
        dest = rest.split()[0]
        if "(from " in rest:
            sources = sorted(glob.glob(src.strip(), root_dir=self.qube))
            sources = [str(self.qube / s) for s in sources]
        else:
            sources = [str(REPO / src.strip())]
        if not sources:
            return Result(2, b"", b"no source files")
        return self.runner.run(scp_argv(self.host, sources, dest), TIMEOUTS["scp"])

    def start_unit(self, st: Step, attempt: int) -> Result:
        return self.ssh(remote_command(st, self.values, attempt), TIMEOUTS["start"])

    def wait_unit(self, st: Step, attempt: int, started: float) -> tuple[int | None, str]:
        """Poll until the unit has finished; (exit code, state)."""
        limit = UNIT_LIMIT.get(st.label.split("/", 1)[0], UNIT_LIMIT["run"])
        lost_since: float | None = None
        while True:
            res = self.ssh(poll_command(st, attempt), TIMEOUTS["poll"])
            now = time.monotonic()
            if res.returncode == 255:
                lost_since = lost_since or now
                if now - lost_since > LOST_AFTER_SECONDS:
                    raise BoxGone(f"{st.label}: the box stopped answering (C9?)", 5)
            else:
                lost_since = None
                lines = res.stdout.decode("utf-8", "replace").split()
                state = lines[-1] if lines else ""
                if st.how == "rootunit":
                    if state in ("inactive", "failed", "unknown"):
                        return None, state
                else:
                    rc = lines[0] if lines and lines[0].lstrip("-").isdigit() else None
                    if rc is not None:
                        return int(rc), state
                    if state in ("inactive", "failed", "unknown") and len(lines) <= 1:
                        # gone without an rc file: the unit died (a cut, or a kill)
                        return None, state or "inactive"
            if now - started > limit:
                raise BoxGone(f"{st.label}: ran out of its time limit", 5)
            self.sleep(POLL_SECONDS)

    def fetch_unit(self, st: Step, attempt: int, since: int | None) -> dict[str, bytes]:
        parts: dict[str, bytes] = {}
        for part, command in fetch_commands(st, attempt, since).items():
            res = self.ssh(command, TIMEOUTS["fetch"])
            if res.returncode == 255:
                raise BoxGone(f"{st.label}: lost connection while fetching", 5)
            parts[part] = res.stdout
        return parts

    # -- one step --

    def execute(self, st: Step) -> dict[str, Any]:
        attempt = self.log.attempts(st.label) + 1
        prev = self.log.last(st.label)
        resumed_unit = (
            prev is not None
            and prev.get("status") == "started"
            and st.how in ("unit", "sunit", "rootunit")
        )
        if resumed_unit:
            attempt = prev.get("attempt", 1)
            rc, state = self.wait_unit(st, attempt, time.monotonic())
            gone = rc is None and st.how != "rootunit"
            if gone:
                self.note(
                    st,
                    attempt,
                    self.record_command(st, attempt),
                    exit=None,
                    status="died",
                    unit_state=state,
                )
                self.say(f"[{st.label}] attempt {attempt} ended without a result: a new attempt")
                if st.label.startswith("run/"):
                    for cache in self.preceding_cache_steps(st):
                        self.execute(cache)
                attempt += 1
                resumed_unit = False
        self.say(f"[{st.label}] {st.mark} via {st.how} (attempt {attempt})")
        record = self.record_command(st, attempt)
        t0 = time.monotonic()
        if st.how == "local":
            res = self.run_local_step(st, attempt)
            return self.finish_simple(st, attempt, record, res, "dev_qube")
        if st.how == "scp":
            res = self.run_scp_step(st)
            if res.returncode == 255:
                self.note(st, attempt, record, exit=255, status="lost")
                raise BoxGone(f"{st.label}: lost connection", 5)
            return self.finish_simple(st, attempt, record, res, "dev_qube")
        if st.how == "ssh":
            if st.label == "box/reboot":
                res = self.run_ssh_step(st, attempt)
                self.note(st, attempt, record, exit=res.returncode, status="sent")
                raise BoxGone(
                    "box/reboot sent: type the passphrase at the box, then run --resume", 4
                )
            res = self.run_ssh_step(st, attempt)
            if res.returncode == 255:
                self.note(st, attempt, record, exit=255, status="lost")
                raise BoxGone(f"{st.label}: no answer from the box", 5)
            return self.finish_simple(st, attempt, record, res, "reference_box")
        # units
        since = int(self.clock().timestamp()) - 5
        if not resumed_unit:
            res = self.start_unit(st, attempt)
            if res.returncode == 255:
                self.note(st, attempt, record, exit=255, status="started", since=since)
                raise BoxGone(f"{st.label}: lost connection while starting", 5)
            if res.returncode != 0:
                self.note(
                    st,
                    attempt,
                    record,
                    exit=res.returncode,
                    status="failed",
                    error=res.stderr.decode("utf-8", "replace")[-400:],
                )
                return {"status": "failed", "exit": res.returncode}
            self.note(st, attempt, record, exit=0, status="started", since=since)
        else:
            since = prev.get("since", since)
        rc, state = self.wait_unit(st, attempt, t0)
        parts = self.fetch_unit(st, attempt, since if st.how == "rootunit" else None)
        if st.how == "rootunit":
            journal = parts.get("journal", b"").decode("utf-8", "replace")
            m = re.findall(r"^exit=(\d+)\s*$", journal, flags=re.M)
            rc = int(m[-1]) if m else None
        if rc is None:
            self.note(st, attempt, record, exit=None, status="died", unit_state=state)
            return {"status": "died", "exit": None}
        meta_extra: dict[str, Any] = {"exit": rc}
        box_meta: dict[str, Any] = {}
        if "meta.json" in parts:
            with contextlib.suppress(json.JSONDecodeError):
                box_meta = json.loads(parts["meta.json"].decode("utf-8", "replace") or "{}")
            meta_extra.update(
                started=box_meta.get("started"),
                finished=box_meta.get("finished"),
                background=box_meta.get("background"),
            )
        files = {}
        for part, data in parts.items():
            if part == "meta.json":
                continue
            name = self.write_fetched(st, attempt, part, data, "reference_box", **meta_extra)
            if name:
                files[part] = name
        if "meta.json" in parts:
            name = self.write_fetched(
                st, attempt, "meta.json", parts["meta.json"], "reference_box", **meta_extra
            )
            if name:
                files["meta.json"] = name
        status = "done" if rc == 0 else "failed"
        self.note(
            st,
            attempt,
            record,
            exit=rc,
            status=status,
            files=files,
            duration_s=round(time.monotonic() - t0, 1),
        )
        return {
            "status": status,
            "exit": rc,
            "files": files,
            "background": box_meta.get("background"),
        }

    def finish_simple(
        self, st: Step, attempt: int, record: str, res: Result, machine: str
    ) -> dict[str, Any]:
        files = {}
        extra: dict[str, Any] = {}
        if st.label == "probe/id" and res.returncode == 0:
            # the login is learned before its own output is redacted and written (R12a)
            with contextlib.suppress(ParseError, UsageError):
                user = parse_id_user(res.stdout.decode("utf-8", "replace"))
                self.values["USER"] = validate("USER", user)
        if st.label.startswith("qube/attest-"):
            extra["attestation"] = {
                "exit": res.returncode,
                **parse_attestation(res.stdout.decode("utf-8", "replace")),
            }
        if res.stdout.strip():
            name = self.write_fetched(
                st, attempt, "stdout", res.stdout, machine, exit=res.returncode, **extra
            )
            if name:
                files["stdout"] = name
        if res.stderr.strip():
            name = self.write_fetched(
                st, attempt, "stderr", res.stderr, machine, exit=res.returncode
            )
            if name:
                files["stderr"] = name
        ok_codes = {0, 1} if st.label == "probe/packages" else {0}
        if st.label == "probe/vulkaninfo-login":
            ok_codes = set(range(0, 256)) - {255}
        status = "done" if res.returncode in ok_codes else "failed"
        self.note(
            st,
            attempt,
            record,
            exit=res.returncode,
            status=status,
            files=files,
            duration_s=round(res.duration, 1),
        )
        return {
            "status": status,
            "exit": res.returncode,
            "files": files,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }

    # -- the sequence --

    def original(self, label: str, part: str = "stdout") -> str:
        last = None
        for entry in self.log.entries:
            if entry.get("label") == label and entry.get("status") == "done":
                last = entry
        if last is None:
            return ""
        path = self.fetched / step(label).slug / str(last.get("attempt", 1)) / part
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

    def learn(self, st: Step, outcome: dict[str, Any]) -> None:
        try:
            self._learn(st, outcome)
        except StopCondition as exc:
            self.log.add(
                label=st.label,
                mark=st.mark,
                how=st.how,
                status="stopped",
                reason=str(exc),
                attempt=self.log.attempts(st.label),
            )
            raise
        except (ParseError, KeyError, IndexError, ValueError, UsageError) as exc:
            if isinstance(exc, StopCondition):
                raise
            raise StopCondition(f"{st.label}: a value needed could not be read ({exc})") from exc

    def _learn(self, st: Step, outcome: dict[str, Any]) -> None:
        """Placeholders and stop conditions from a finished step."""
        out = outcome.get("stdout", b"")
        text = out.decode("utf-8", "replace") if isinstance(out, bytes) else ""
        if st.label == "probe/id":
            self.values["USER"] = validate("USER", parse_id_user(text))
        elif st.label == "probe/hostname":
            self.values["HOST"] = validate("HOST", text.strip())
        elif st.label == "probe/root-vg":
            self.values["VG"] = validate("VG", parse_root_vg(text))
        elif st.label == "probe/lscpu":
            cores, cpus = parse_lscpu(text)
            self.values["CORES"] = validate("CORES", str(cores))
            self.values["CPUS"] = validate("CPUS", str(cpus))
        elif st.label == "probe/vgs":
            free = parse_vg_free(text).get(self.values.get("VG", ""), 0)
            if free < 300 * 1024**3 and "symbiont-bench" not in self.state.get("lvs", []):
                raise StopCondition(f"the volume group has {free} bytes free, under 300 GiB")
        elif st.label == "probe/lvs":
            self.state["lvs"] = sorted(parse_lv_names(text))
        elif st.label in ("pkg/sim-hwe", "pkg/sim-vulkan", "pkg/sim-gomp", "pkg/sim-l0"):
            sim = parse_apt_simulation(text)
            self.state.setdefault("apt", {})[st.label] = sim
            if sim["removals"]:
                raise StopCondition(f"{st.label}: the simulation removes {sim['removals']}")
        elif re.fullmatch(r"probe/version-(cpu|vulkan|sycl16|sycl32)", st.label):
            both = text + outcome.get("stderr", b"").decode("utf-8", "replace")
            version = parse_version(both)
            if (
                outcome.get("exit") != 0
                or version is None
                or not build_matches(version["build"], version["commit"])
            ):
                raise StopCondition(f"{st.label}: not build 12359 of the tag commit ({version})")
            self.state.setdefault("build_labels", {})[st.label] = version["label"]
        elif st.label == "probe/uname-hwe":
            if not text.strip().startswith("7.0"):
                raise StopCondition(f"probe/uname-hwe: kernel {text.strip()!r} is not 7.0")
        elif st.label.startswith("qube/attest-"):
            if outcome.get("exit") != 0:
                raise StopCondition(
                    f"{st.label}: gh attestation verify exited {outcome.get('exit')}"
                )
        elif st.label == "probe/sha-archives":
            self.check_archive_hashes(text)
        elif st.label == "probe/ldd-sycl16-rt" and parse_ldd_missing(text):
            self.state["triggers"].append("oneapi-extra")
        elif st.label == "probe/ldd-sycl16-rt-extra" and parse_ldd_missing(text):
            self.stop_leg("sycl16", f"libraries still missing: {parse_ldd_missing(text)}")
        self.save_state()

    def check_archive_hashes(self, box_text: str) -> None:
        qube_text = self.original("qube/sha-archives")
        qube = {line.split()[1]: line.split()[0] for line in qube_text.splitlines() if line.strip()}
        box = {
            PurePosixPath(line.split()[1]).name: line.split()[0]
            for line in box_text.splitlines()
            if line.strip()
        }
        for backend, (name, _size, published) in ARCHIVES.items():
            if qube.get(name) != published or box.get(name) != published:
                raise StopCondition(
                    f"archive {name} ({backend}): sha256 does not match the release"
                )

    def stop_leg(self, leg: str, reason: str) -> None:
        if leg not in self.state["legs_stopped"]:
            self.state["legs_stopped"][leg] = reason
            self.say(f"leg {leg} stopped: {reason}")
        self.save_state()

    def lift_leg(self, leg: str, st: Step) -> None:
        """A12: a later attempt of the step that stopped a leg on R4, valid now, lifts the stop."""
        reason = self.state["legs_stopped"].get(leg, "")
        if reason.startswith(f"{st.label}:") and self.log.attempts(st.label) > 1:
            del self.state["legs_stopped"][leg]
            self.state["lifted"] = self.state.get("lifted", {})
            self.state["lifted"][leg] = {"reason": reason, "by": st.label}
            self.state.pop("fav", None)
            self.say(f"leg {leg} goes on: {st.label} names the Intel Arc device (A12)")

    def skip_reason(self, st: Step) -> str | None:
        leg = st.leg
        if leg and leg in self.state["legs_stopped"]:
            return f"not run: leg {leg} stopped ({self.state['legs_stopped'][leg]})"
        cond = st.conditional
        if cond is None:
            return None
        if cond == "oneapi-extra":
            return (
                None if "oneapi-extra" in self.state["triggers"] else "skipped: no library missing"
            )
        if cond == "trace":
            return None if "trace" in self.state["triggers"] else "skipped: SYCL named the Arc iGPU"
        if cond.startswith("sycl32"):
            if "sycl16" in self.state["legs_stopped"]:
                return "skipped: the SYCL FP16 leg did not run"
            failed = self.state.get("sycl16_failed", [])
            if cond == "sycl32":
                return None if failed else "skipped: SYCL FP16 passed correctness on every model"
            model = cond.split(":", 1)[1]
            return None if model in failed else f"skipped: SYCL FP16 passed correctness on {model}"
        if cond == "support-sycl":
            return None if self.state.get("fav") == "sycl16" else "skipped: SYCL is not favoured"
        return None

    def after_unit(self, st: Step, outcome: dict[str, Any]) -> None:
        """The device rule (R4), the SYCL trace path (R13), the download stops."""
        files = outcome.get("files", {})
        stdout = self.read_out(files.get("stdout"))
        stderr = self.read_out(files.get("stderr"))
        if st.label.startswith("dl/"):
            try:
                res = json.loads(stdout)
            except json.JSONDecodeError as exc:
                raise StopCondition(f"{st.label}: no fetch result") from exc
            if not res.get("ok"):
                raise StopCondition(
                    f"{st.label}: {res.get('error') or 'checksum or licence check failed'}"
                )
            return
        backend = self.values.get("FAV") if st.label.startswith("run/support/") else st.backend
        if st.label.startswith("run/") and (st.kind.startswith("bench") or st.kind == "threads"):
            for cell in parse_llama_bench(stdout):
                if not build_matches(cell.get("build_number"), cell.get("build_commit")):
                    raise StopCondition(
                        f"{st.label}: build {cell.get('build_number')} commit "
                        f"{cell.get('build_commit')} is not build 12359 of the tag commit (A11)"
                    )
        if (
            backend in GPU_BACKENDS
            and st.label.startswith("run/")
            and st.label not in NO_DEVICE_RULE
        ):
            if st.kind == "devices":
                if not names_arc(stdout + stderr):
                    if backend == "sycl16" and "trace" not in self.state["triggers"]:
                        self.state["triggers"].append("trace")
                    elif not self.state.get("trace_retry"):
                        self.stop_leg(backend, f"{st.label} names no Intel Arc device")
            elif st.kind.startswith("bench"):
                for cell in parse_llama_bench(stdout):
                    ok, why = gpu_cell_valid(cell, backend)
                    if not ok:
                        self.stop_leg(backend, f"{st.label}: {why}")
                        break
            elif st.kind.startswith(("ppl", "kld")) or st.kind in (
                "serve",
                "swap",
                "kap",
                "router",
                "vision",
                "deep-alt",
            ):
                ok, why = log_device_valid(stderr)
                if not ok:
                    self.stop_leg(backend, f"{st.label}: {why}")
                else:
                    self.lift_leg(backend, st)
        if st.label == "run/sycl16/devices-trace":
            missing = parse_trace_missing(stdout + stderr)
            self.state["trace_missing"] = missing
            if missing and "oneapi-extra" not in self.state["triggers"]:
                self.state["triggers"].append("oneapi-extra")
            self.state["trace_retry"] = True
        bg = outcome.get("background") or {}
        if bg.get("units") or bg.get("processes"):
            self.state["reruns"].setdefault(st.section, [])
            if (
                st.label not in self.state["reruns"][st.section]
                and self.log.attempts(st.label) == 1
            ):
                self.state["reruns"][st.section].append(st.label)
        self.save_state()

    def read_out(self, name: str | None) -> str:
        if not name:
            return ""
        path = self.out / name
        return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""

    def connect(self) -> None:
        """probe/connect, as the list's first step or as the next attempt on a resume."""
        st = step("probe/connect")
        attempt = self.log.attempts(st.label) + 1
        known = bool(self.log.entries)
        res = self.ssh(remote_command(st, self.values, attempt), 30.0)
        if res.returncode == 255:
            self.note(st, attempt, self.record_command(st, attempt), exit=255, status="lost")
            if known:
                raise BoxGone(
                    "the box does not answer: if it lost power or rebooted it waits for its "
                    "passphrase; run --resume after it is unlocked",
                    4,
                )
            raise BoxGone("the box does not answer on ssh with BatchMode=yes", 1)
        self.finish_simple(st, attempt, self.record_command(st, attempt), res, "reference_box")

    def remount(self) -> None:
        """After a reboot the scratch volume is mounted again (no fstab entry)."""
        if not self.log.done("vol/mount"):
            return
        outcome = self.execute(step("probe/vol"))
        if b"symbiont-bench" in outcome.get("stdout", b""):
            return
        self.say("the scratch volume is not mounted: vol/mount again")
        self.execute(step("vol/mount"))
        self.execute(step("probe/vol"))

    def fill_fav(self, st: Step) -> None:
        if st.label.startswith("run/support/") and self.fav:
            self.values["FAV"] = validate("FAV", self.fav)  # A13c: --only with --fav
            return
        if st.label.startswith("run/support/"):
            self.values["FAV"] = self.state.setdefault(
                "fav", favoured_backend(self.out)[0] or "cpu"
            )
        if st.label.startswith("run/support-sycl/"):
            self.values["FAV"] = "sycl16"

    def run_step(self, st: Step) -> None:
        reason = self.skip_reason(st)
        if reason:
            return
        if st.label in ("vol/lvcreate", "vol/mkfs") and "symbiont-bench" in self.state.get(
            "lvs", []
        ):
            if not self.log.done(st.label):
                self.log.add(
                    label=st.label,
                    mark=st.mark,
                    how=st.how,
                    status="skipped",
                    reason="the volume exists (a resumed run)",
                )
            return
        self.fill_fav(st)
        outcome = self.execute(st)
        if outcome["status"] in ("failed", "died"):
            if st.label.startswith(("run/", "dl/")) and outcome["status"] == "died":
                raise BoxGone(f"{st.label}: the unit ended without a result; run --resume", 5)
            if st.label in JUDGED_BY_OUTPUT:
                self.say(f"{st.label} exited {outcome.get('exit')}: judged by its output (R13a)")
            elif st.review:
                self.say(f"{st.label} exited {outcome.get('exit')}: reported, no stop (A14h)")
            elif st.label.startswith("run/") and st.leg in GPU_BACKENDS:
                self.stop_leg(st.leg, f"{st.label} exited {outcome.get('exit')}")
            elif st.label.startswith("run/"):
                self.say(f"{st.label} exited {outcome.get('exit')}: reported, the list goes on")
            elif st.label.startswith("qube/attest-"):
                raise StopCondition(
                    f"{st.label}: gh attestation verify exited {outcome.get('exit')}"
                )
            elif st.label in ("vol/lvcreate", "vol/mkfs", "vol/mount"):
                raise StopCondition(f"{st.label} failed: the scratch volume cannot be created")
            elif st.label.startswith("dl/"):
                raise StopCondition(f"{st.label} failed")
            elif st.label == "probe/ldd-sycl16-rt" or st.label.startswith(
                ("sycl/", "pkg/install-l0")
            ):
                self.stop_leg("sycl16", f"{st.label} exited {outcome.get('exit')}")
            elif st.mark != "read-only":
                raise StopCondition(f"{st.label} exited {outcome.get('exit')}")
        self.learn(st, outcome)
        if self.judged(st, outcome):
            self.after_unit(st, outcome)

    def judged(self, st: Step, outcome: dict[str, Any]) -> bool:
        """A unit's output is judged when it finished, and for JUDGED_BY_OUTPUT also when it
        exited non-zero (R13a)."""
        if st.how not in ("unit", "sunit"):
            return False
        return outcome["status"] == "done" or (
            st.label in JUDGED_BY_OUTPUT and outcome["status"] == "failed"
        )

    def correct_devices_stop(self) -> None:
        """R13a, the code corrected to the approved list: a SYCL leg stopped on the exit code of
        run/sycl16/devices (the code before this correction) goes on to the trace when that
        run names no Arc device."""
        reason = self.state["legs_stopped"].get("sycl16", "")
        if not re.fullmatch(r"run/sycl16/devices exited -?\d+", reason):
            return
        entry = outputs_by_step(self.out).get("run/sycl16/devices")
        text = _read(self.out, entry, "txt") + _read(self.out, entry, "stderr.txt")
        del self.state["legs_stopped"]["sycl16"]
        self.state.setdefault("corrected", {})["sycl16"] = reason
        if names_arc(text):
            self.say("leg sycl16 goes on: run/sycl16/devices names the Intel Arc device (R13a)")
        else:
            if "trace" not in self.state["triggers"]:
                self.state["triggers"].append("trace")
            self.say(
                f"leg sycl16 goes on to run/sycl16/devices-trace: {reason}, naming no Intel Arc "
                "device (R13a)"
            )
        self.save_state()

    def preceding_cache_steps(self, st: Step) -> list[Step]:
        steps = []
        index = st.index - 1
        while index >= 0 and STEPS[index].label.startswith("cache/"):
            steps.insert(0, STEPS[index])
            index -= 1
        return steps

    def rerun_section(self, section: str) -> None:
        for label in self.state["reruns"].pop(section, []):
            st = step(label)
            if st.leg and st.leg in self.state["legs_stopped"]:
                continue
            self.say(f"[{label}] background activity in the first run: one rerun")
            first = self.log.last(label) or {}
            for cache in self.preceding_cache_steps(st):
                self.execute(cache)
            second = self.execute(st)
            self.link_rerun(first.get("files") or {}, second.get("files") or {})
        self.save_state()

    def link_rerun(self, first: dict[str, str], second: dict[str, str]) -> None:
        a, b = first.get("stdout"), second.get("stdout")
        if not a or not b:
            return
        within: Any = "not applicable"
        with contextlib.suppress(ParseError, OSError):
            one = parse_llama_bench(self.read_out(a))
            two = parse_llama_bench(self.read_out(b))
            within = len(one) == len(two) and all(
                abs(x["avg_ts"] - y["avg_ts"]) <= (x["stddev_ts"] or 0)
                for x, y in zip(one, two, strict=True)
            )
        for name, other, key in ((a, b, "rerun_file"), (b, a, "rerun_of")):
            sidecar = read_sidecar(self.out, name)
            sidecar["rerun"] = {key: other, "within_first_spread": within}
            write_sidecar(self.out, name, sidecar)

    def evaluate_after_section(self, section: str) -> None:
        if section.startswith("part 2: the SYCL leg"):
            self.state["sycl16_failed"] = sycl16_failed(self.out)
        if section.startswith(
            (
                "part 1: runs on Vulkan",
                "part 2: the large MoE",
                "part 2: the SYCL leg",
                "part 2, conditional: SYCL FP32",
            )
        ):
            verdicts = correctness_table(self.out)
            for backend in GPU_BACKENDS:
                models = [m for m in BENCHMARKED if (backend, m) in verdicts]
                if len(models) >= 2 and all(
                    verdicts[(backend, m)]["verdict"] == "fail" for m in models
                ):
                    raise StopCondition(
                        f"{backend} produces wrong output on every model run so far ({models}); "
                        "reported, never picked"
                    )
        if section.startswith("part 1: runs on Vulkan") and "fav" not in self.state:
            self.state["fav"] = favoured_backend(self.out)[0] or "cpu"
        if section.startswith("part 2, conditional: SYCL FP32") or section.startswith(
            "part 2: the SYCL leg"
        ):
            self.state["fav"] = favoured_backend(self.out)[0] or self.state.get("fav", "cpu")
        self.save_state()

    def handle_trace_retry(self) -> None:
        """R13a: after the trace and A2's ways, run/sycl16/devices once more."""
        if not self.state.get("trace_retry") or self.state.get("trace_retried"):
            return
        self.state["trace_retried"] = True
        for label in (
            "dl/oneapi-opencl-rt",
            "dl/oneapi-cmplr-lic-rt",
            "dl/oneapi-dpcpp-cpp-rt",
            "sycl/unwheel-extra",
            "probe/ldd-sycl16-rt-extra",
        ):
            if "oneapi-extra" in self.state["triggers"] and not self.log.done(label):
                self.run_step(step(label))
        st = step("run/sycl16/devices")
        outcome = self.execute(st)
        text = self.read_out(outcome.get("files", {}).get("stdout")) + self.read_out(
            outcome.get("files", {}).get("stderr")
        )
        if not names_arc(text):
            self.stop_leg("sycl16", "no Intel Arc device after the trace and A2's two ways")
        self.save_state()

    def run(self, only: str | None = None) -> int:
        try:
            first = self.log.first_time()
            self.values["SINCE"] = str(int((first or self.clock()).timestamp()))
            self.connect()
            if self.resume:
                self.remount()
                self.correct_devices_stop()
            if only:
                st = step(only)
                self.fill_fav(st)
                outcome = self.execute(st)
                self.learn(st, outcome)
                if self.judged(st, outcome):
                    self.after_unit(st, outcome)
                return 0 if outcome["status"] == "done" else 3
            section = None
            for st in STEPS:
                if section is not None and st.section != section:
                    self.rerun_section(section)
                    self.evaluate_after_section(section)
                section = st.section
                status = self.log.status(st.label)
                judged = st.label in JUDGED_BY_OUTPUT and status == "failed"  # R13a
                if not (self.log.done(st.label) or status == "skipped" or judged):
                    self.run_step(st)
                    if st.label == "run/sycl16/devices-trace":
                        self.handle_trace_retry()
                if self.through and st.label == self.through:
                    self.rerun_section(section)
                    self.evaluate_after_section(section)
                    self.say(f"stopped after {self.through}; run --resume to go on")
                    return 0
            if section:
                self.rerun_section(section)
                self.evaluate_after_section(section)
            for st in STEPS:
                reason = self.skip_reason(st)
                last = self.log.last(st.label)
                if reason and (
                    not last or (last.get("status") == "not run" and last.get("reason") != reason)
                ):
                    self.log.add(
                        label=st.label, mark=st.mark, how=st.how, status="not run", reason=reason
                    )
            return 0
        except StopCondition as exc:
            self.say(f"STOP: {exc}")
            self.log.add(label="stop", status="stop", reason=str(exc))
            return 3
        except BoxGone as exc:
            self.say(str(exc))
            return exc.code
        finally:
            self.save_state()
            write_log_sidecar(self.out, self.clock)


def write_log_sidecar(out: Path, clock: Callable[[], dt.datetime] = utc_now) -> None:
    path = out / "commands.jsonl"
    if not path.exists():
        return
    data = path.read_bytes()
    write_sidecar(
        out,
        path.name,
        {
            "file": path.name,
            "sha256": sha256_bytes(data),
            "bytes": len(data),
            "command": "the record of scripts/bench_engine.py (every command sent, its mark and exit)",
            "llama_cpp_version": LLAMA_VERSION,
            "commit": COMMIT,
            "date": utc_date(clock()),
            "machine": "dev_qube",
            "rerun": "none",
        },
    )


# --- results: correctness, the rule, the report -----------------------------------------------


def outputs_by_step(out: Path) -> dict[str, dict[str, Any]]:
    """The latest attempt of every step: its files by part, with sidecars."""
    found: dict[str, dict[str, Any]] = {}
    if not out.exists():
        return found
    for sc in sorted(out.glob("*" + SIDECAR_SUFFIX)):
        meta = json.loads(sc.read_text(encoding="utf-8"))
        label = meta.get("step")
        if not label:
            continue
        attempt = meta.get("attempt", 1)
        entry = found.setdefault(label, {"attempt": 0, "files": {}})
        name = meta["file"]
        part = name.split(".", 1)[1] if "." in name else name
        part = re.sub(r"^a\d+\.", "", part)
        if attempt > entry["attempt"]:
            entry["attempt"] = attempt
            entry["files"] = {}
        if attempt == entry["attempt"]:
            entry["files"][part] = {"name": name, "meta": meta}
    return found


def attempts_by_step(out: Path) -> dict[str, dict[int, dict[str, Any]]]:
    """Every attempt of every step: its files by part, with sidecars (A12b, A12c)."""
    found: dict[str, dict[int, dict[str, Any]]] = {}
    if not out.exists():
        return found
    for sc in sorted(out.glob("*" + SIDECAR_SUFFIX)):
        meta = json.loads(sc.read_text(encoding="utf-8"))
        label = meta.get("step")
        if not label:
            continue
        attempt = meta.get("attempt", 1)
        name = meta["file"]
        part = re.sub(r"^a\d+\.", "", name.split(".", 1)[1] if "." in name else name)
        entry = found.setdefault(label, {}).setdefault(attempt, {"attempt": attempt, "files": {}})
        entry["files"][part] = {"name": name, "meta": meta}
    return found


def _meta(entry: dict[str, Any]) -> dict[str, Any]:
    return next(iter(entry["files"].values()))["meta"] if entry.get("files") else {}


def verbosity_of(entry: dict[str, Any]) -> int:
    """A12e: 4 where the attempt's command carries -lv 4 or --lv 4, else the default 3."""
    return 4 if re.search(r"(?:^|\s)--?lv 4(?:\s|$)", str(_meta(entry).get("command", ""))) else 3


def ran_on(label: str, entry: dict[str, Any]) -> str | None:
    """The backend an attempt ran on: from the label, or for @FAV@ steps from the command."""
    backend = step(label).backend if label in STEP_BY_LABEL else None
    if backend:
        return backend
    m = re.search(r"/bin/(cpu|vulkan|sycl16|sycl32)/", str(_meta(entry).get("command", "")))
    return m.group(1) if m else None


GPU_RUN_KINDS = ("ppl", "serve", "swap", "kap", "router", "vision", "deep-alt")


def gpu_runs(out: Path) -> list[dict[str, Any]]:
    """R4 and A12: every attempt of a GPU perplexity or server run, its device line and loads."""
    runs = []
    for label, attempts in sorted(attempts_by_step(out).items()):
        kind = label.rsplit("/", 1)[-1]
        if not label.startswith("run/") or not (kind in GPU_RUN_KINDS or kind.startswith("kld")):
            continue
        for attempt, entry in sorted(attempts.items()):
            backend = ran_on(label, entry)
            if backend not in GPU_BACKENDS:
                continue
            log = _read(out, entry, "stderr.txt")
            ok, why = log_device_valid(log)
            runs.append(
                {
                    "label": label,
                    "attempt": attempt,
                    "backend": backend,
                    "verbosity": verbosity_of(entry),
                    "valid": ok,
                    "why": why,
                    "loads": parse_loads(log),
                    "file": entry["files"].get("stderr.txt", {}).get("name", ""),
                }
            )
    return runs


def device_verdict(out: Path, entry: dict[str, Any] | None) -> tuple[bool, str]:
    return log_device_valid(_read(out, entry, "stderr.txt")) if entry else (True, "no run")


def _read(out: Path, entry: dict[str, Any] | None, *parts: str) -> str:
    if not entry:
        return ""
    for part in parts:
        if part in entry["files"]:
            return (out / entry["files"][part]["name"]).read_text(
                encoding="utf-8", errors="replace"
            )
    return ""


def bench_cells(out: Path, steps: dict[str, dict[str, Any]], label: str) -> list[dict[str, Any]]:
    text = _read(out, steps.get(label), "json", "txt")
    if not text:
        return []
    try:
        cells = parse_llama_bench(text)
    except ParseError:
        return []
    name = steps[label]["files"].get("json", steps[label]["files"].get("txt"))["name"]
    for cell in cells:
        cell["file"] = name
    return cells


def serve_result(out: Path, steps: dict[str, dict[str, Any]], label: str) -> dict[str, Any] | None:
    text = _read(out, steps.get(label), "json", "txt")
    if not text:
        return None
    try:
        res = json.loads(text)
    except json.JSONDecodeError:
        return None
    res["raw_file"] = steps[label]["files"].get("json", steps[label]["files"].get("txt"))["name"]
    return res


def ppl_result(out: Path, steps: dict[str, dict[str, Any]], label: str) -> dict[str, Any] | None:
    text = _read(out, steps.get(label), "txt", "json") + _read(out, steps.get(label), "stderr.txt")
    parsed = parse_perplexity(text)
    if not parsed:
        return None
    files = steps[label]["files"]
    name = (files.get("txt") or files.get("json") or files.get("stderr.txt"))["name"]
    return {
        "ppl": parsed[0],
        "err": parsed[1],
        "raw_file": name,
        "estimate_file": estimate_file(out, steps[label]),
    }


def estimate_file(out: Path, entry: dict[str, Any] | None) -> str | None:
    """A14b: the file in which the final estimate and its error stand (the step's stderr at the
    tag; the chunk values stand in its stdout)."""
    if not entry:
        return None
    for part in ("stderr.txt", "txt", "json"):
        if part in entry["files"] and PPL_RE.search(_read(out, entry, part)):
            return entry["files"][part]["name"]
    return None


def ppl_files(r: dict[str, Any] | None) -> str:
    """A14b: chunk values (stdout) beside the final estimate and its error (stderr)."""
    if not r:
        return "n/a"
    chunks = r.get("raw_file") or r.get("file")
    estimate = r.get("estimate_file")
    if estimate and estimate != chunks:
        return f"chunk values `{chunks}`; final estimate and error `{estimate}`"
    return f"`{chunks}`"


def ppl_attempts(out: Path) -> list[dict[str, Any]]:
    """A13a: every attempt of every perplexity step, counted or reported only."""
    latest = outputs_by_step(out)
    found = []
    for label, attempts in sorted(attempts_by_step(out).items()):
        if not label.startswith("run/") or not label.rsplit("/", 1)[-1].startswith("ppl"):
            continue
        st = STEP_BY_LABEL.get(label)
        if st is None:
            continue
        for attempt, entry in sorted(attempts.items()):
            text = _read(out, entry, "txt", "json")
            log = _read(out, entry, "stderr.txt")
            parsed = parse_perplexity(text + log)
            gpu = st.backend in GPU_BACKENDS
            valid = log_device_valid(log)[0] if gpu else True
            counted = (
                label not in REPORT_ONLY
                and not st.review
                and attempt == latest.get(label, {}).get("attempt")
                and valid
            )
            files = entry["files"]
            raw = (files.get("txt") or files.get("json") or files.get("stderr.txt"))["name"]
            found.append(
                {
                    "label": label,
                    "attempt": attempt,
                    "backend": st.backend,
                    "model": st.model,
                    "verbosity": verbosity_of(entry),
                    "fa": flash_attention_state(log),
                    "ppl": parsed,
                    "chunks": parse_chunks(text + log),
                    "errors": error_lines(log),
                    "exit": _meta(entry).get("exit"),
                    "loads": parse_loads(log),
                    "valid": valid,
                    "counted": counted,
                    "file": raw,
                    "estimate_file": estimate_file(out, entry),
                }
            )
    return found


def reported_only(label: str) -> bool:
    """A13b and A14: steps counted for nothing."""
    return label in REPORT_ONLY or (label in STEP_BY_LABEL and step(label).review)


def perplexity_sections(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    runs = ppl_attempts(out)
    if not runs:
        return []
    lines = ["## Perplexity attempts (D47, A13a)", ""]
    lines.append(
        "Every attempt of every perplexity step: the flash-attention state its log names (the "
        "logs at verbosity 3 name none), its final estimate, and whether the correctness check "
        "counts it. The steps of A13b are reported only and counted for nothing."
    )
    lines.append("")
    rows = []
    for r in runs:
        est = (
            f"{_fmt(r['ppl'][0], 4)} ± {_fmt(r['ppl'][1], 4)}" if r["ppl"] else "no final estimate"
        )
        rows.append(
            [
                r["label"],
                r["attempt"],
                r["verbosity"],
                r["fa"],
                est,
                "yes" if r["counted"] else ("reported only" if reported_only(r["label"]) else "no"),
                ppl_files(r),
            ]
        )
    lines += _table(
        ["step", "attempt", "verbosity", "flash attention", "perplexity", "counted", "raw files"],
        rows,
    )
    lines.append("")
    cpu = {
        r["model"]: r
        for r in runs
        if r["backend"] == "cpu" and r["counted"] and r["label"].endswith("/ppl")
    }
    for r in runs:
        if r["ppl"]:
            continue
        ref = cpu.get(r["model"])
        offload = [f"{x['offloaded']}/{x['layers']}" for x in r["loads"] if x["offloaded"]]
        lines += [f"### {r['label']} attempt {r['attempt']}: no final estimate", ""]
        lines.append(
            f"The run completed (exit code {r['exit']}) and returned values that are not finite: "
            "the tool printed no final estimate. "
            + (f"Layers offloaded: {', '.join(offload)}. " if offload else "")
            + (
                "The tool's error line: " + "; ".join(f"`{e}`" for e in r["errors"]) + "."
                if r["errors"]
                else "The log has no error line."
            )
        )
        lines.append("")
        theirs = dict(r["chunks"])
        mine = dict(ref["chunks"]) if ref else {}
        chunk_rows = [
            [n, _fmt(theirs.get(n), 4), _fmt(mine.get(n), 4)]
            for n in sorted(set(theirs) | set(mine))
        ]
        lines += _table(
            [
                "chunk",
                f"{r['backend']} (`{r['file']}`)",
                f"cpu (`{ref['file']}`)" if ref else "cpu",
            ],
            chunk_rows,
        )
        lines.append("")
    variants = [r for r in runs if r["label"] in REPORT_ONLY]
    if variants:
        lines += ["## Perplexity variants, reported only (A13b)", ""]
        lines.append(
            "Each beside the CPU value of the same model; the difference is in percent of the CPU "
            "value. Counted neither for D47 nor for the rule of spec §8."
        )
        lines.append("")
        rows = []
        for r in variants:
            ref = cpu.get(r["model"])
            delta = (
                100.0 * (r["ppl"][0] - ref["ppl"][0]) / ref["ppl"][0]
                if r["ppl"] and ref and ref["ppl"]
                else None
            )
            change = STEP_BY_LABEL[r["label"]].command.split(" -c 512 --chunks 16 ", 1)[-1]
            rows.append(
                [
                    r["label"],
                    r["attempt"],
                    f"`{change}`",
                    r["fa"],
                    "valid" if r["valid"] else "not valid (R4)",
                    f"{_fmt(r['ppl'][0], 4)} ± {_fmt(r['ppl'][1], 4)}"
                    if r["ppl"]
                    else "no final estimate",
                    f"{_fmt(ref['ppl'][0], 4)}" if ref and ref["ppl"] else "n/a",
                    _fmt(delta, 3),
                    ppl_files(r),
                ]
            )
        lines += _table(
            [
                "step",
                "attempt",
                "flags",
                "flash attention",
                "device line",
                "perplexity",
                "CPU value",
                "difference (percent)",
                "raw files",
            ],
            rows,
        )
        lines.append("")
    return lines


def sycl_device_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    """R13a: every attempt of run/sycl16/devices and of its trace, and what the trace names."""
    labels = ("run/sycl16/devices", "run/sycl16/devices-trace")
    attempts = attempts_by_step(out)
    if not any(label in attempts for label in labels):
        return []
    lines = ["## The SYCL leg's device runs (R13a)", ""]
    rows = []
    trace = ""
    for label in labels:
        for attempt, entry in sorted(attempts.get(label, {}).items()):
            text = _read(out, entry, "txt") + _read(out, entry, "stderr.txt")
            if label == labels[1]:
                trace += text
            names = ", ".join(f"`{f['name']}`" for _part, f in sorted(entry["files"].items()))
            rows.append(
                [
                    label,
                    attempt,
                    _meta(entry).get("exit"),
                    "not judged (the trace)"
                    if label == labels[1]
                    else ("yes" if names_arc(text) else "no"),
                    names,
                ]
            )
    lines += _table(["step", "attempt", "exit code", "names the Intel Arc iGPU", "raw files"], rows)
    lines.append("")
    versions = _read(out, steps.get("probe/l0-versions"), "txt").strip()
    if versions:
        lines.append(
            "Level Zero on the box (`probe/l0-versions`): "
            + "; ".join(f"`{line}`" for line in versions.splitlines())
            + "."
        )
        lines.append("")
    if trace:
        missing = parse_trace_missing(trace)
        lines.append(
            "Libraries the trace names as not found: "
            + (", ".join(f"`{name}`" for name in missing) if missing else "none")
            + "."
        )
        lines.append("")
        undefined = undefined_symbols(trace)
        if undefined:
            lines.append(
                "Symbols the dynamic loader's trace names as undefined, per library (the first "
                "five of each in the trace's order):"
            )
            lines.append("")
            for lib, names in undefined.items():
                lines.append(
                    f"- `{lib}`: {len(names)}, among them "
                    + ", ".join(f"`{name}`" for name in names[:5])
                )
            lines.append("")
    return lines


def serve_runs(out: Path, steps: dict[str, dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Driver serve results: the latest attempt of each serve and kap step, and every attempt
    of the support checks, named with the backend each ran on (A12c)."""
    runs: list[tuple[str, dict[str, Any]]] = []
    for label in sorted(steps):
        if re.fullmatch(r"run/[a-z0-9]+/[a-z-]+/(serve|kap)", label):
            res = serve_result(out, steps, label)
            if res:
                runs.append((label, res))
    every = attempts_by_step(out)
    for label in sorted(every):
        if not re.fullmatch(r"run/support(-sycl)?/(vision|deep-alt)", label):
            continue
        for attempt, entry in sorted(every[label].items()):
            res = serve_result(out, {label: entry}, label)
            if res:
                backend = ran_on(label, entry) or "unknown"
                runs.append((f"{label} (attempt {attempt}, {backend})", res))
    return runs


def support_section(out: Path) -> list[str]:
    """The row's support check per manifest candidate: every attempt of the vision and deep-alt
    checks, the backend it ran on, the device line on a GPU backend (R4), and its answers."""
    every = attempts_by_step(out)
    rows = []
    for label in sorted(every):
        if not re.fullmatch(r"run/support(-sycl)?/(vision|deep-alt)", label):
            continue
        for attempt, entry in sorted(every[label].items()):
            res = serve_result(out, {label: entry}, label)
            backend = ran_on(label, entry) or "unknown"
            device = "not judged (cpu)"
            if backend in GPU_BACKENDS:
                ok, why = log_device_valid(_read(out, entry, "stderr.txt"))
                device = "valid" if ok else f"not valid: {why}"
            raw = f"`{res['raw_file']}`" if res else "n/a"
            answers = answers_of(res)
            if not answers:
                rows.append([label, attempt, backend, device, "n/a", "no answer", "n/a", raw])
            for answer in answers:
                rows.append(
                    [
                        label,
                        attempt,
                        backend,
                        device,
                        answer.get("id"),
                        repr(str(answer.get("content", ""))[:80]),
                        answer.get("why") or ("pass" if answer.get("pass") else "fail"),
                        raw,
                    ]
                )
    if not rows:
        return []
    lines = ["## Support checks of the manifest candidates (text only, no mmproj)", ""]
    lines += _table(
        ["step", "attempt", "backend", "device line", "prompt", "answer", "verdict", "raw file"],
        rows,
    )
    lines.append("")
    return lines


# --- A14: the review's cells, reported only ----------------------------------------------------

KLD_MODELS = ("fast", "dense", "moe", "deep-alt")


def _box_meta(out: Path, entry: dict[str, Any] | None) -> dict[str, Any]:
    """The driver's meta file of an attempt (argv, env_set, kld_base, rc, background)."""
    try:
        return json.loads(_read(out, entry, "meta.json") or "{}")
    except json.JSONDecodeError:
        return {}


def _pm(value: Any, digits: int, unit: str = "") -> str:
    if isinstance(value, tuple):
        return f"{value[0]:.{digits}f} ± {value[1]:.{digits}f}{unit}"
    if isinstance(value, float):
        return f"{value:.{digits}f}{unit}"
    return "n/a"


def _in_list_order(labels: Iterable[str]) -> list[str]:
    return sorted((x for x in labels if x in STEP_BY_LABEL), key=lambda x: STEP_BY_LABEL[x].index)


def kld_bases(out: Path) -> dict[str, dict[str, Any]]:
    """A14e1: per model the latest ppl-base attempt, its final estimate and its base file."""
    latest = outputs_by_step(out)
    found = {}
    for model in KLD_MODELS:
        label = f"run/cpu/{model}/ppl-base"
        entry = latest.get(label)
        if not entry:
            continue
        text = _read(out, entry, "txt", "json") + _read(out, entry, "stderr.txt")
        parsed = parse_perplexity(text)
        files = entry["files"]
        found[model] = {
            "label": label,
            "attempt": entry["attempt"],
            "ppl": parsed,
            "raw_file": (files.get("txt") or files.get("json") or files.get("stderr.txt"))["name"],
            "estimate_file": estimate_file(out, entry),
            "n_seq": parse_n_seq(_read(out, entry, "stderr.txt")),
            "base": _box_meta(out, entry).get("kld_base") or {},
            "exit": _meta(entry).get("exit"),
        }
    return found


def kld_attempts(out: Path) -> list[dict[str, Any]]:
    """A14e: every attempt of every KL-divergence cell."""
    bases = kld_bases(out)
    every = attempts_by_step(out)
    found = []
    for label in _in_list_order(every):
        st = step(label)
        if not (st.review and st.kind.startswith("kld")):
            continue
        for attempt, entry in sorted(every[label].items()):
            text = _read(out, entry, "txt", "json")
            log = _read(out, entry, "stderr.txt")
            box = _box_meta(out, entry)
            device = "not judged (cpu)"
            if st.backend in GPU_BACKENDS:
                ok, why = log_device_valid(log)
                device = "valid" if ok else f"not valid: {why}"
            written = (bases.get(st.model) or {}).get("base", {}).get("sha256")
            read = (box.get("kld_base") or {}).get("sha256")
            files = entry["files"]
            found.append(
                {
                    "label": label,
                    "attempt": attempt,
                    "model": st.model,
                    "backend": st.backend,
                    "device": device,
                    "n_seq": parse_n_seq(log),
                    "fa": flash_attention_state(log),
                    "env": box.get("env_set") or {},
                    "stats": parse_kl_divergence(text),
                    "base_read": (
                        "as written" if read and read == written else ("differs" if read else "n/a")
                    ),
                    "exit": _meta(entry).get("exit"),
                    "errors": error_lines(log),
                    "loads": parse_loads(log),
                    "last_row": next(
                        (
                            ln.strip()
                            for ln in reversed(text.splitlines())
                            if re.match(r"\s*\d+\s+\S", ln)
                        ),
                        None,
                    ),
                    "file": (files.get("txt") or files.get("json") or {}).get("name", ""),
                }
            )
    return found


def fstab_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    entry = steps.get("probe/fstab")
    if not entry:
        return []
    text = _read(out, entry, "txt")
    name = next(iter(entry["files"].values()))["name"]
    named = [
        ln
        for ln in text.splitlines()
        if not ln.lstrip().startswith("#")
        and re.search(r"symbiont-bench|symbiont--bench|/srv/symbiont-bench", ln)
    ]
    lines = ["## /etc/fstab (A14d)", ""]
    lines.append(
        f"`probe/fstab` (`cat /etc/fstab`, exit {_meta(entry).get('exit', 0)}), `{name}`: "
        + (
            "no entry names the volume symbiont-bench or `/srv/symbiont-bench`."
            if not named
            else "entries naming the volume or its mount point: "
            + "; ".join(f"`{ln}`" for ln in named)
            + "."
        )
    )
    lines += ["", "```", text.strip(), "```", ""]
    return lines


def kld_section(out: Path) -> list[str]:
    bases = kld_bases(out)
    cells = kld_attempts(out)
    if not bases and not cells:
        return []
    steps = outputs_by_step(out)
    lines = ["## KL divergence against the CPU's log-probabilities (A14e), reported only", ""]
    lines.append(
        "Each `run/cpu/<model>/ppl-base` is the model's CPU perplexity step as it ran, plus "
        "`--kl-divergence-base`; its base file stays on the volume and is never fetched, its size "
        "and sha256 stand in the step's meta file. Each cell reads that file with "
        "`--kl-divergence` (tokens and chunk count from it). `run/cpu/fast/kld-self` is the "
        "null of the method. Counted neither for D47 nor for the rule of spec §8; no verdict."
    )
    lines.append("")
    rows = []
    for model, b in bases.items():
        ref = ppl_result(out, steps, f"run/cpu/{model}/ppl")
        rows.append(
            [
                b["label"],
                b["attempt"],
                b["n_seq"] if b["n_seq"] is not None else "not named",
                f"{_fmt(b['ppl'][0], 4)} ± {_fmt(b['ppl'][1], 4)}"
                if b["ppl"]
                else "no final estimate",
                ppl_files(b) if b["ppl"] else f"`{b['raw_file']}`",
                f"{_fmt(ref['ppl'], 4)} ± {_fmt(ref['err'], 4)}" if ref else "n/a (no such step)",
                ppl_files(ref) if ref else "n/a",
                b["base"].get("bytes", "n/a"),
                f"`{b['base']['sha256']}`" if b["base"].get("sha256") else "n/a",
            ]
        )
    if rows:
        lines += _table(
            [
                "base step",
                "attempt",
                "sequences per batch",
                "final estimate",
                "raw files",
                "committed run/cpu/<model>/ppl",
                "its raw files",
                "base file bytes",
                "base file sha256",
            ],
            rows,
        )
        lines.append("")
    rows = []
    for c in cells:
        st = c["stats"]
        if st is None:
            values = ["no statistics block"] + ["n/a"] * 9
        else:
            values = [
                _pm(st.get("mean_ppl_q"), 6),
                _pm(st.get("mean_ppl_base"), 6),
                _pm(st.get("cor_ln_ppl"), 2, "%"),
                _pm(st.get("mean_ln_ratio"), 6),
                _pm(st.get("mean_kld"), 6),
                _pm(st.get("max_kld"), 6),
                _pm(st.get("p999_kld"), 6),
                _pm(st.get("median_kld"), 6),
                _pm(st.get("rms_dp"), 3, " %"),
                _pm(st.get("same_top_p"), 3, " %"),
            ]
        rows.append(
            [
                c["label"],
                c["attempt"],
                c["device"],
                c["n_seq"] if c["n_seq"] is not None else "not named",
                c["fa"],
                ", ".join(f"{k}={v}" for k, v in c["env"].items()) or "none",
                *values,
                c["base_read"],
                f"`{c['file']}`",
            ]
        )
    if rows:
        lines += _table(
            [
                "cell",
                "attempt",
                "device line",
                "sequences per batch",
                "flash attention",
                "set by env",
                "Mean PPL(Q)",
                "Mean PPL(base)",
                "Cor(ln(PPL(Q)), ln(PPL(base)))",
                "Mean ln(PPL(Q)/PPL(base))",
                "Mean KLD",
                "Maximum KLD",
                "99.9% KLD",
                "Median KLD",
                "RMS Δp",
                "Same top p",
                "base file as read",
                "raw file",
            ],
            rows,
        )
        lines.append("")
    for c in cells:
        if c["stats"] is not None and c["stats"].get("finite"):
            continue
        what = "no statistics block" if c["stats"] is None else "values that are not finite"
        offload = [f"{x['offloaded']}/{x['layers']}" for x in c["loads"] if x["offloaded"]]
        lines += [f"### {c['label']} attempt {c['attempt']}: {what}", ""]
        lines.append(
            f"Exit code {c['exit']}; "
            + (f"layers offloaded: {', '.join(offload)}; " if offload else "")
            + (f"the chunk table's last row: `{c['last_row']}`; " if c["last_row"] else "")
            + (
                "the tool's error line: " + "; ".join(f"`{e}`" for e in c["errors"]) + "."
                if c["errors"]
                else "the log has no error line."
            )
        )
        lines.append("")
    return lines


def _depth0(cells: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {f"{c['test']}{c['n_prompt'] or c['n_gen']}": c for c in cells if c.get("n_depth") == 0}


def _device_value(text: str, key: str) -> str | None:
    m = re.search(rf"ggml_vulkan: 0 = .*?\b{re.escape(key)}: (\S+)", text)
    return f"{key}: {m.group(1)}" if m else None


def f32_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    label = "run/vulkan/fast/bench-f32"
    cells = bench_cells(out, steps, label)
    if label not in steps:
        return []
    ref = _depth0(bench_cells(out, steps, "run/vulkan/fast/bench-fa0"))
    mine = _depth0(cells)
    log = _read(out, steps.get(label), "stderr.txt")
    ref_log = _read(out, steps.get("run/vulkan/fast/bench-fa0"), "stderr.txt")
    env = _box_meta(out, steps.get(label)).get("env_set") or {}
    lines = ["## Vulkan with the device's 16-bit floats off (A14e4), reported only", ""]
    lines.append(
        f"`{label}` ran with {', '.join(f'`{k}={v}`' for k, v in env.items()) or 'no variable named in its meta file'}"
        f" (`ggml/src/ggml-vulkan/ggml-vulkan.cpp` lines 4526 to 4528 at the tag); its device line "
        f"reads `{_device_value(log, 'fp16') or 'no fp16 value'}`, the one of "
        f"`run/vulkan/fast/bench-fa0` `{_device_value(ref_log, 'fp16') or 'no fp16 value'}`."
    )
    lines.append("")
    rows = []
    for test in ("pp512", "tg128"):
        a, b = mine.get(test), ref.get(test)
        rows.append(
            [
                test,
                f"{_fmt(a['avg_ts'])} ± {_fmt(a['stddev_ts'])}" if a else "n/a",
                gpu_cell_valid(a, "vulkan")[1] if a else "n/a",
                f"`{a['file']}`" if a else "n/a",
                f"{_fmt(b['avg_ts'])} ± {_fmt(b['stddev_ts'])}" if b else "n/a",
                f"`{b['file']}`" if b else "n/a",
            ]
        )
    lines += _table(
        [
            "test (depth 0, flash attention off)",
            "fp16 off: tok/s",
            "device rule",
            "raw file",
            "run/vulkan/fast/bench-fa0: tok/s",
            "raw file",
        ],
        rows,
    )
    lines.append("")
    return lines


def t14_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    rows = []
    for model in ("dense", "moe", "ctl-moe", "ctl-dense", "deep-alt"):
        mine = _depth0(bench_cells(out, steps, f"run/cpu/{model}/bench-t14"))
        ref = _depth0(bench_cells(out, steps, f"run/cpu/{model}/bench-fa1"))
        for test in ("pp512", "tg128"):
            a, b = mine.get(test), ref.get(test)
            if not a and not b:
                continue
            change = (
                100.0 * (a["avg_ts"] - b["avg_ts"]) / b["avg_ts"]
                if a and b and b["avg_ts"]
                else None
            )
            rows.append(
                [
                    f"{model} ({MODELS[model].quant})",
                    test,
                    f"{_fmt(a['avg_ts'])} ± {_fmt(a['stddev_ts'])}" if a else "n/a",
                    a.get("n_threads") if a else "n/a",
                    f"`{a['file']}`" if a else "n/a",
                    f"{_fmt(b['avg_ts'])} ± {_fmt(b['stddev_ts'])}" if b else "n/a",
                    b.get("n_threads") if b else "n/a",
                    f"`{b['file']}`" if b else "n/a",
                    _fmt(change, 1),
                ]
            )
    label = "run/vulkan/moe/bench-ngl0"
    if not rows and label not in steps:
        return []
    lines = ["## The CPU at 14 threads (A14g), reported only", ""]
    lines.append(
        "Flash attention on, depth 0, beside the same model's `bench-fa1` cell at the tool's "
        "default thread count; the change is in percent of the default cell."
    )
    lines.append("")
    lines += _table(
        [
            "model",
            "test",
            "14 threads: tok/s",
            "n_threads",
            "raw file",
            "default: tok/s",
            "n_threads",
            "raw file",
            "change (percent)",
        ],
        rows,
    )
    lines.append("")
    if label in steps:
        cells = bench_cells(out, steps, label)
        cpu = _depth0(bench_cells(out, steps, "run/cpu/moe/bench-t14"))
        log = _read(out, steps.get(label), "stderr.txt")
        lines += ["### One engine binary both ways: `run/vulkan/moe/bench-ngl0`", ""]
        lines.append(
            "The Vulkan archive's `llama-bench` with the arguments of `run/cpu/moe/bench-t14` "
            "plus `-ngl 0`; under no device rule. Its cells beside the CPU archive's:"
        )
        lines.append("")
        rows = []
        for c in cells:
            test = f"{c['test']}{c['n_prompt'] or c['n_gen']}"
            other = cpu.get(test)
            rows.append(
                [
                    test,
                    f"{_fmt(c['avg_ts'])} ± {_fmt(c['stddev_ts'])}",
                    c.get("backends"),
                    c.get("gpu_info") or "none",
                    c.get("devices") or "none",
                    c.get("n_gpu_layers"),
                    c.get("n_threads"),
                    f"`{c['file']}`",
                    f"{_fmt(other['avg_ts'])} ± {_fmt(other['stddev_ts'])}" if other else "n/a",
                    f"`{other['file']}`" if other else "n/a",
                ]
            )
        lines += _table(
            [
                "test",
                "tok/s",
                "backends",
                "gpu_info",
                "devices",
                "n_gpu_layers",
                "n_threads",
                "raw file",
                "CPU archive: tok/s",
                "raw file",
            ],
            rows,
        )
        lines.append("")
        said = [
            ln
            for ln in log.splitlines()
            if re.search(r"device|ggml_vulkan|load_backend|offload|layers", ln, re.IGNORECASE)
        ]
        name = steps[label]["files"].get("stderr.txt", {}).get("name", "")
        lines.append(
            f"What its log (`{name}`) says about devices and offloaded layers"
            + (":" if said else ": nothing; it names neither.")
        )
        lines.append("")
        if said:
            lines += ["```", *said, "```", ""]
        if said and not any(re.search(r"offload", ln, re.IGNORECASE) for ln in said):
            lines.append("The log names no count of offloaded layers.")
            lines.append("")
    return lines


def devnone_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    """A15c: the Vulkan archive's llama-bench with no device, beside the CPU archive and -ngl 0."""
    labels = [f"run/vulkan/{m}/bench-devnone" for m in ("moe", "fast")]
    if not any(label in steps for label in labels):
        return []
    lines = ["## The Vulkan archive with no device (A15c), reported only", ""]
    lines.append(
        "The Vulkan archive's `llama-bench` with `-dev none`, flash attention on, depth 0, "
        "14 threads (`tools/llama-bench/llama-bench.cpp` lines 144 to 158 and 678 to 686 at the "
        "tag); under no device rule. Beside it the CPU archive at 14 threads (`run/cpu/moe/"
        "bench-t14`; for Fast the 14-thread row of `run/cpu/fast/threads` with flash attention "
        "on) and `run/vulkan/moe/bench-ngl0`."
    )
    lines.append("")
    rows = []
    for label in labels:
        model = label.split("/")[2]
        if model == "fast":
            cpu = _depth0(
                [
                    c
                    for c in bench_cells(out, steps, "run/cpu/fast/threads")
                    if c.get("flash_attn") and c.get("n_threads") == 14
                ]
            )
        else:
            cpu = _depth0(bench_cells(out, steps, f"run/cpu/{model}/bench-t14"))
        ngl0 = _depth0(bench_cells(out, steps, f"run/vulkan/{model}/bench-ngl0"))
        cells = bench_cells(out, steps, label)
        if not cells:
            rows.append([f"{model} ({MODELS[model].quant})", "n/a"] + ["n/a"] * 11)
            continue
        for c in cells:
            test = f"{c['test']}{c['n_prompt'] or c['n_gen']}"
            a, b = cpu.get(test), ngl0.get(test)
            rows.append(
                [
                    f"{model} ({MODELS[model].quant})",
                    test,
                    f"{_fmt(c['avg_ts'])} ± {_fmt(c['stddev_ts'])}",
                    c.get("backends"),
                    c.get("gpu_info") or "none",
                    c.get("devices") or "none",
                    c.get("n_gpu_layers"),
                    c.get("n_threads"),
                    f"`{c['file']}`",
                    f"{_fmt(a['avg_ts'])} ± {_fmt(a['stddev_ts'])}" if a else "n/a",
                    f"`{a['file']}`" if a else "n/a",
                    f"{_fmt(b['avg_ts'])} ± {_fmt(b['stddev_ts'])}" if b else "n/a (no such step)",
                    f"`{b['file']}`" if b else "n/a",
                ]
            )
    lines += _table(
        [
            "model",
            "test",
            "no device: tok/s",
            "backends",
            "gpu_info",
            "devices",
            "n_gpu_layers",
            "n_threads",
            "raw file",
            "CPU archive, 14 threads: tok/s",
            "raw file",
            "bench-ngl0: tok/s",
            "raw file",
        ],
        rows,
    )
    lines.append("")
    for label in labels:
        if label not in steps:
            continue
        log = _read(out, steps.get(label), "stderr.txt")
        said = [
            ln
            for ln in log.splitlines()
            if re.search(r"device|ggml_vulkan|load_backend|offload|layers", ln, re.IGNORECASE)
        ]
        name = steps[label]["files"].get("stderr.txt", {}).get("name", "")
        lines.append(
            f"What the log of `{label}` (`{name}`) says about devices"
            + (":" if said else ": nothing; it names none.")
        )
        lines.append("")
        if said:
            lines += ["```", *said, "```", ""]
    return lines


def deep_alt_section(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    labels = [
        "run/cpu/deep-alt/bench-fa1",
        "run/vulkan/deep-alt/bench-fa0",
        "run/vulkan/deep-alt/bench-fa1",
    ]
    if not any(x in steps for x in labels + ["run/cpu/deep-alt/kap", "run/vulkan/deep-alt/kap"]):
        return []
    m = MODELS["deep-alt"]
    lines = ["## The other Deep candidate as one more control (A14f), reported only", ""]
    lines.append(
        f"`{m.repo}` `{m.file}` ({m.quant}). Its CPU cell at 14 threads stands in the section "
        "before, its KL-divergence cells in the section on KL divergence, its starts and memory "
        "in the sections on serves. No verdict."
    )
    lines.append("")
    rows = []
    for label in labels:
        backend = step(label).backend
        for c in bench_cells(out, steps, label):
            rows.append(
                [
                    backend,
                    "on" if c.get("flash_attn") else "off",
                    f"{c['test']}{c['n_prompt'] or c['n_gen']}",
                    f"{_fmt(c['avg_ts'])} ± {_fmt(c['stddev_ts'])}",
                    (c.get("gpu_info") if backend != "cpu" else c.get("cpu_info")) or "n/a",
                    c.get("n_gpu_layers"),
                    c.get("n_threads"),
                    "valid" if backend == "cpu" else gpu_cell_valid(c, backend)[1],
                    f"`{c['file']}`",
                ]
            )
    if rows:
        lines += _table(
            [
                "backend",
                "flash attention",
                "test (depth 0)",
                "tok/s (mean ± sd)",
                "device",
                "n_gpu_layers",
                "n_threads",
                "device rule",
                "raw file",
            ],
            rows,
        )
        lines.append("")
    rows = []
    for backend in ("cpu", "vulkan"):
        label = f"run/{backend}/deep-alt/kap"
        res = serve_result(out, steps, label)
        if not res:
            continue
        answers = answers_of(res)
        device = "not judged (cpu)"
        if backend in GPU_BACKENDS:
            ok, why = log_device_valid(_read(out, steps.get(label), "stderr.txt"))
            device = "valid" if ok else f"not valid: {why}"
        rows.append(
            [
                label,
                device,
                f"{sum(1 for a in answers if a.get('pass'))} of {len(answers)}",
                ", ".join(str(a.get("id")) for a in answers if not a.get("pass")) or "none",
                f"`{res['raw_file']}`",
            ]
        )
    if rows:
        lines += _table(
            ["step", "device line", "answers the judge passes", "prompts missed", "raw file"],
            rows,
        )
        lines.append("")
    return lines


def review_sections(out: Path, steps: dict[str, dict[str, Any]]) -> list[str]:
    """A14 (d) to (g) and A15c: reported only."""
    return (
        fstab_section(out, steps)
        + kld_section(out)
        + f32_section(out, steps)
        + t14_section(out, steps)
        + devnone_section(out, steps)
        + deep_alt_section(out, steps)
    )


def reruns_section(out: Path) -> list[str]:
    """Both runs of a step rerun after background activity (the plan's "What else runs")."""
    rows: list[list[Any]] = []
    elsewhere: list[str] = []
    for label, attempts in sorted(attempts_by_step(out).items()):
        for _n, entry in sorted(attempts.items()):
            for f in entry["files"].values():
                rerun = f["meta"].get("rerun")
                if not isinstance(rerun, dict) or "rerun_file" not in rerun:
                    continue
                second = rerun["rerun_file"]
                try:
                    one = parse_llama_bench((out / f["name"]).read_text(encoding="utf-8"))
                    two = parse_llama_bench((out / second).read_text(encoding="utf-8"))
                except (ParseError, OSError):
                    elsewhere.append(f"`{label}`")
                    continue
                within = rerun.get("within_first_spread")
                within = {True: "yes", False: "no"}.get(within, str(within))
                bg_two = _background(read_sidecar(out, second))
                for x, y in zip(one, two, strict=False):
                    rows.append(
                        [
                            label,
                            "on" if x.get("flash_attn") else "off",
                            x.get("n_depth"),
                            f"{x['test']}{x['n_prompt'] or x['n_gen']}",
                            f"{_fmt(x['avg_ts'])} ± {_fmt(x['stddev_ts'])}",
                            _background(f["meta"]),
                            f"`{f['name']}`",
                            f"{_fmt(y['avg_ts'])} ± {_fmt(y['stddev_ts'])}",
                            bg_two,
                            f"`{second}`",
                            within,
                        ]
                    )
    if not rows and not elsewhere:
        return []
    lines = ["## Reruns after background activity", ""]
    lines.append(
        "A step whose run saw background activity ran once more at the end of its section, as its "
        "next attempt. The tables of rates use the later attempt; both stand here. The last column "
        "is the sidecar's `rerun` field: whether every cell of the rerun lies within one standard "
        "deviation of the first run's cell."
    )
    lines.append("")
    if rows:
        lines += _table(
            [
                "step",
                "flash attention",
                "depth",
                "test",
                "first run: tok/s",
                "its background",
                "raw file",
                "rerun: tok/s",
                "its background",
                "raw file",
                "every cell within the first's spread",
            ],
            rows,
        )
        lines.append("")
    if elsewhere:
        lines.append(
            "Rerun the same way, with both attempts in the tables of perplexity attempts and of "
            f"KL divergence: {', '.join(elsewhere)}."
        )
        lines.append("")
    return lines


def answers_of(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    return list((result or {}).get("answers") or [])


def correctness(
    backend: str,
    cpu_ppl: dict[str, Any] | None,
    ppl: dict[str, Any] | None,
    cpu_answers: list[dict[str, Any]],
    answers: list[dict[str, Any]],
    with_ppl: bool = True,
) -> dict[str, Any]:
    """D47, A5: pass, fail, not decided, or incomplete."""
    cpu_missed = [a["id"] for a in cpu_answers if not a.get("pass")]
    passed = sum(1 for a in answers if a.get("pass"))
    verdict: dict[str, Any] = {"answers_pass": passed, "answers_total": len(answers)}
    if with_ppl and ppl and cpu_ppl and backend != "cpu":
        verdict["ppl_delta_pct"] = 100.0 * (ppl["ppl"] - cpu_ppl["ppl"]) / cpu_ppl["ppl"]
    if cpu_missed:
        verdict.update(
            verdict="not decided", reason=f"the CPU reference missed prompt(s) {cpu_missed}"
        )
        return verdict
    if len(answers) < len(PROMPTS):
        verdict.update(verdict="incomplete", reason="fewer than ten answers")
        return verdict
    if with_ppl and backend != "cpu":
        if not ppl or not cpu_ppl:
            verdict.update(verdict="incomplete", reason="a perplexity value is missing")
            return verdict
        if abs(ppl["ppl"] - cpu_ppl["ppl"]) > PPL_TOLERANCE * cpu_ppl["ppl"]:
            verdict.update(verdict="fail", reason="perplexity outside 1 percent of the CPU value")
            return verdict
    if with_ppl and backend == "cpu" and not ppl:
        verdict.update(verdict="incomplete", reason="the perplexity value is missing")
        return verdict
    if passed < len(PROMPTS):
        verdict.update(verdict="fail", reason=f"{passed} of {len(PROMPTS)} answers pass")
        return verdict
    verdict.update(
        verdict="pass",
        reason="perplexity within 1 percent and 10 of 10" if with_ppl else "10 of 10",
    )
    return verdict


def correctness_table(out: Path) -> dict[tuple[str, str], dict[str, Any]]:
    steps = outputs_by_step(out)
    table = {}
    for model in BENCHMARKED + CONTROLS:
        with_ppl = model in BENCHMARKED
        kind = "serve" if with_ppl else "kap"
        cpu_ppl = ppl_result(out, steps, f"run/cpu/{model}/ppl")
        cpu_ans = answers_of(serve_result(out, steps, f"run/cpu/{model}/{kind}"))
        for backend in BACKENDS:
            res = serve_result(out, steps, f"run/{backend}/{model}/{kind}")
            if res is None:
                continue
            ppl = ppl_result(out, steps, f"run/{backend}/{model}/ppl")
            verdict = correctness(backend, cpu_ppl, ppl, cpu_ans, answers_of(res), with_ppl)
            verdict["files"] = [f"`{res['raw_file']}`"] + ([ppl_files(ppl)] if ppl else [])
            if backend in GPU_BACKENDS:
                checked = [f"run/{backend}/{model}/{kind}"]
                checked += [f"run/{backend}/{model}/ppl"] if with_ppl else []
                for label in checked:
                    ok, why = device_verdict(out, steps.get(label))
                    if not ok:
                        attempt = steps[label]["attempt"]
                        verdict.update(
                            verdict="not valid", reason=f"R4: {label} attempt {attempt}: {why}"
                        )
                        break
            table[(backend, model)] = verdict
    return table


def sycl16_failed(out: Path) -> list[str]:
    """Handoff item 5 and A13d: the models on which SYCL FP16 failed correctness, a perplexity
    run that ended without a final estimate counted as a failed check on that model."""
    steps = outputs_by_step(out)
    verdicts = correctness_table(out)
    failed = []
    for model in BENCHMARKED:
        label = f"run/sycl16/{model}/ppl"
        no_estimate = label in steps and ppl_result(out, steps, label) is None
        if verdicts.get(("sycl16", model), {}).get("verdict") == "fail" or no_estimate:
            failed.append(model)
    return failed


def best_tg(cells: list[dict[str, Any]], depth: int = 0) -> dict[str, Any] | None:
    tg = [c for c in cells if c["test"] == "tg" and c.get("n_depth") == depth]
    return max(tg, key=lambda c: c["avg_ts"]) if tg else None


def fast_cells(
    out: Path, steps: dict[str, dict[str, Any]], backend: str, include_threads: bool
) -> list[dict[str, Any]]:
    labels = [f"run/{backend}/fast/bench-fa0", f"run/{backend}/fast/bench-fa1"]
    if include_threads and backend == "cpu":
        labels.append("run/cpu/fast/threads")
    cells = []
    for label in labels:
        cells += bench_cells(out, steps, label)
    return cells


def favoured_backend(out: Path) -> tuple[str | None, dict[str, Any]]:
    """Spec §8 as read in A6: candidates correct on every benchmarked model run; tg128 on Fast."""
    steps = outputs_by_step(out)
    verdicts = correctness_table(out)
    detail: dict[str, Any] = {"candidates": [], "tg128": {}}
    for backend in BACKENDS:
        models = [m for m in BENCHMARKED if (backend, m) in verdicts]
        if not models or any(verdicts[(backend, m)]["verdict"] != "pass" for m in models):
            continue
        cell = best_tg(fast_cells(out, steps, backend, include_threads=True))
        if cell is None:
            continue
        detail["candidates"].append(backend)
        detail["tg128"][backend] = cell
    if not detail["candidates"]:
        return None, detail
    top = max(detail["candidates"], key=lambda b: detail["tg128"][b]["avg_ts"])
    if "vulkan" in detail["candidates"] and top != "vulkan":
        vk = detail["tg128"]["vulkan"]["avg_ts"]
        diff = (detail["tg128"][top]["avg_ts"] - vk) / vk
        detail["difference_pct"] = 100.0 * diff
        if diff < RULE_MARGIN:
            top = "vulkan"
    return top, detail


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in rows:
        lines.append("| " + " | ".join(_cell(x) for x in row) + " |")
    return lines


def _background(meta: dict[str, Any]) -> str:
    bg = meta.get("background") or {}
    items = list(bg.get("units") or []) + [p.get("comm", "?") for p in bg.get("processes") or []]
    return ", ".join(items) if items else "none"


def report_text(out: Path) -> str:
    steps = outputs_by_step(out)
    verdicts = correctness_table(out)
    lines = [
        "# Engine benchmark on the K9 (T02)",
        "",
        "Generated by `scripts/bench_engine.py --report` from the files under "
        "`docs/benchmarks/2026-11-k9/` only. Every number below is a reading of the raw file "
        "named beside it, with its sidecar. Reported, not asserted, except where the T02 row's "
        f"acceptance names it. llama.cpp {LLAMA_VERSION}, commit `{COMMIT}`.",
        "",
    ]
    labels = []
    for backend in BACKENDS:
        entry = steps.get(f"probe/version-{backend}")
        version = parse_version(_read(out, entry, "txt", "stderr.txt")) if entry else None
        if version:
            name = next(iter(entry["files"].values()))["name"]
            labels.append(
                f"- {backend}: `version: {version['label']} (build {version['build']}, commit "
                f"{version['commit']})`, `{name}`"
            )
    if labels:
        lines += [
            "## The build that ran (A11)",
            "",
            *labels,
            "",
            "The label ends in `-dev`: the archives are the release workflow's build `b12359` of "
            "the tag's commit, built without `-DLLAMA_BUILD_IS_DEV=OFF` (`docs/release.md` lines 43 "
            "to 45 at the tag). Reported for T04, not decided.",
            "",
        ]
    versions = _read(out, steps.get("probe/versions"), "txt")
    if versions:
        lines += ["## Versions on the box", "", "```", versions.strip(), "```", ""]
    lines += ["## Rates at prompt 512 and generation 128", ""]
    rows = []
    for backend in BACKENDS:
        for model in BENCHMARKED + CONTROLS:
            for fa in ("fa0", "fa1"):
                for cell in bench_cells(out, steps, f"run/{backend}/{model}/bench-{fa}"):
                    device = cell.get("gpu_info") if backend != "cpu" else cell.get("cpu_info")
                    meta = steps[f"run/{backend}/{model}/bench-{fa}"]["files"]
                    meta = next(iter(meta.values()))["meta"]
                    valid = "valid" if backend == "cpu" else gpu_cell_valid(cell, backend)[1]
                    rows.append(
                        [
                            backend,
                            f"{model} ({MODELS[model].quant})",
                            "on" if fa == "fa1" else "off",
                            cell.get("n_depth"),
                            f"{cell['test']}{cell['n_prompt'] or cell['n_gen']}",
                            f"{_fmt(cell['avg_ts'])} ± {_fmt(cell['stddev_ts'])}",
                            device or "n/a",
                            cell.get("n_gpu_layers"),
                            cell.get("n_threads"),
                            valid,
                            _background(meta),
                            f"`{cell['file']}`",
                        ]
                    )
    lines += (
        _table(
            [
                "backend",
                "model (quantisation)",
                "flash attention",
                "depth",
                "test",
                "tok/s (mean ± sd)",
                "device",
                "n_gpu_layers",
                "n_threads",
                "device rule",
                "background",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No rates yet."]
    )
    lines.append("")
    lines += reruns_section(out)
    threads = bench_cells(out, steps, "run/cpu/fast/threads")
    if threads:
        lines += ["## CPU threads on the Fast tier (R7)", ""]
        lines += _table(
            ["test", "flash attention", "n_threads", "tok/s (mean ± sd)", "raw file"],
            [
                [
                    f"{c['test']}{c['n_prompt'] or c['n_gen']}",
                    "on" if c["flash_attn"] else "off",
                    c["n_threads"],
                    f"{_fmt(c['avg_ts'])} ± {_fmt(c['stddev_ts'])}",
                    f"`{c['file']}`",
                ]
                for c in threads
            ],
        )
        lines.append("")
    lines += ["## Correctness (D47)", ""]
    rows = []
    for (backend, model), v in sorted(verdicts.items()):
        ppl = ppl_result(out, steps, f"run/{backend}/{model}/ppl")
        rows.append(
            [
                backend,
                f"{model} ({MODELS[model].quant})",
                f"{_fmt(ppl['ppl'], 4)} ± {_fmt(ppl['err'], 4)}" if ppl else "n/a",
                _fmt(v.get("ppl_delta_pct"), 3),
                f"{v['answers_pass']} of {v['answers_total']}",
                v["verdict"],
                v["reason"],
                "; ".join(v["files"]),
            ]
        )
    lines += (
        _table(
            [
                "backend",
                "model",
                "perplexity",
                "difference to CPU (percent)",
                "answers",
                "verdict",
                "why",
                "raw files",
            ],
            rows,
        )
        if rows
        else ["No correctness results yet."]
    )
    lines.append("")
    misses = []
    for (backend, model), v in sorted(verdicts.items()):
        if v["verdict"] == "not decided":
            kind = "serve" if model in BENCHMARKED else "kap"
            cpu = {
                a["id"]: a for a in answers_of(serve_result(out, steps, f"run/cpu/{model}/{kind}"))
            }
            mine = {
                a["id"]: a
                for a in answers_of(serve_result(out, steps, f"run/{backend}/{model}/{kind}"))
            }
            for pid, a in cpu.items():
                if not a.get("pass"):
                    misses.append(
                        [
                            model,
                            pid,
                            backend,
                            (mine.get(pid) or {}).get("content", ""),
                            a.get("content", ""),
                        ]
                    )
    if misses:
        lines += [
            "Prompts the CPU reference missed (A5): each backend's raw answer beside the CPU's.",
            "",
        ]
        lines += _table(["model", "prompt", "backend", "answer", "CPU answer"], misses)
        lines.append("")
    lines += perplexity_sections(out, steps)
    lines += sycl_device_section(out, steps)
    lines += ["## GPU runs: device line, verbosity, offload and buffers (R4, A12)", ""]
    runs = gpu_runs(out)
    lines += [
        "At the tag, `llama-server` and `llama-perplexity` print the library's info lines, "
        "among them the `using device` line, only at verbosity 4 (`-lv 4`); the default is 3. "
        "From A12 on, every GPU perplexity and server run carries `-lv 4`; `llama-bench` "
        "(judged by its JSON) and every CPU step ran at the default 3. An attempt whose log "
        "names no Intel Arc device is not valid and its values are not counted; a load with "
        "fewer layers offloaded than the model has is named as a partial offload, not judged "
        "further. Buffer sizes in MiB as the log prints them; the device total is the sum of the "
        "model, KV and compute buffers on the GPU device (host buffers left out), the input "
        "of min_vram in the manifest proposal.",
        "",
    ]
    by_backend: dict[str, dict[int, list[str]]] = {}
    for run in runs:
        by_backend.setdefault(run["backend"], {}).setdefault(run["verbosity"], []).append(
            f"{run['label']} attempt {run['attempt']}"
        )
    for backend, levels in sorted(by_backend.items()):
        parts = [f"verbosity {lv}: {len(names)} run(s)" for lv, names in sorted(levels.items())]
        low = levels.get(3, [])
        lines.append(
            f"- {backend}: " + "; ".join(parts) + (f" (at 3: {', '.join(low)})" if low else "")
        )
    if by_backend:
        lines.append("")
    rows = []
    for run in runs:

        def sizes(load: dict[str, Any], kind: str) -> str:
            found = [b for b in load["buffers"] if b["kind"] == kind]
            return ", ".join(f"{b['buffer']} {b['mib']:.2f}" for b in found) or "n/a"

        for load in run["loads"] or [
            {"load": "", "offloaded": None, "layers": None, "buffers": []}
        ]:
            off = "n/a"
            if load["offloaded"] is not None:
                off = f"{load['offloaded']}/{load['layers']}"
                if load["offloaded"] < load["layers"]:
                    off += " (partial offload)"
            rows.append(
                [
                    run["label"],
                    run["attempt"],
                    run["verbosity"],
                    "valid" if run["valid"] else f"not valid: {run['why']}; not counted",
                    load["load"] or "",
                    off,
                    sizes(load, "model"),
                    sizes(load, "KV"),
                    sizes(load, "compute"),
                    _fmt(device_total_mib(load)),
                    f"`{run['file']}`",
                ]
            )
    lines += (
        _table(
            [
                "step",
                "attempt",
                "verbosity",
                "device line",
                "load",
                "layers offloaded",
                "model buffers",
                "KV buffers",
                "compute buffers",
                "device total (MiB)",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No GPU perplexity or server runs yet."]
    )
    lines.append("")
    lines += ["## Starts, first inference and caches (R6)", ""]
    rows = []
    for label, res in serve_runs(out, steps):
        for start in (res or {}).get("starts", []):
            rows.append(
                [
                    label,
                    start.get("kind"),
                    _fmt((start.get("residency_before") or {}).get("share"), 3),
                    _fmt(start.get("start_to_health_s")),
                    _fmt(start.get("start_to_first_token_s")),
                    _fmt(start.get("health_to_first_token_s")),
                    _fmt(start.get("health_to_second_token_s")),
                    start.get("cache_bytes_after"),
                    f"`{res['raw_file']}`",
                ]
            )
    lines += (
        _table(
            [
                "step",
                "start",
                "page-cache share before",
                "start to health (s)",
                "start to first token (s)",
                "health to first token (s)",
                "second request (s)",
                "cache bytes after",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No starts yet."]
    )
    lines.append("")
    lines += ["## Swaps in router mode (G4, G5)", ""]
    rows = []
    for backend in BACKENDS:
        res = serve_result(out, steps, f"run/{backend}/swap")
        for load in (res or {}).get("loads", []):
            rows.append(
                [
                    backend,
                    load.get("model"),
                    load.get("kind"),
                    _fmt(load.get("request_to_first_token_s")),
                    f"`{res['raw_file']}`",
                ]
            )
    lines += (
        _table(["backend", "model", "page cache", "request to first token (s)", "raw file"], rows)
        if rows
        else ["No swaps yet."]
    )
    lines.append("")
    lines += ["## Memory per serve (R9)", ""]
    rows = []
    for label, res in serve_runs(out, steps):
        mem = (res or {}).get("memory")
        if not mem:
            continue
        before = mem.get("before", {}).get("MemAvailable")
        lowest = min(
            x.get("MemAvailable", before or 0)
            for x in (mem.get("after_load", {}), mem.get("after_answers", {}))
        )
        rows.append(
            [
                label,
                before,
                lowest,
                (before - lowest) if before and lowest else "n/a",
                mem.get("server", {}).get("VmHWM"),
                f"`{res['raw_file']}`",
            ]
        )
    lines += (
        _table(
            [
                "step",
                "MemAvailable before",
                "lowest MemAvailable after",
                "drop",
                "VmHWM",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No memory records yet."]
    )
    lines.append("")
    lines += support_section(out)
    for label in ("run/support/router", "run/support-sycl/router"):
        res = serve_result(out, steps, label)
        if res:
            backend = ran_on(label, steps[label]) or "unknown"
            lines += [
                f"## Router check ({label}, on {backend})",
                "",
                "```",
                json.dumps(res.get("summary", res), indent=1)[:6000],
                "```",
                "",
            ]
    lines += ["## V2: the reference build's models (D46)", ""]
    rows = []
    for model in CONTROLS + ("fast", "dense"):
        key, value = REF_RATES[model]
        dl = serve_result(out, steps, f"dl/{model}")
        size = (dl or {}).get("size")
        ref_size = REF_SIZES.get(model)
        for backend in ("cpu", "vulkan", "sycl16"):
            cells = []
            for fa in ("fa0", "fa1"):
                cells += bench_cells(out, steps, f"run/{backend}/{model}/bench-{fa}")
            cell = best_tg(cells)
            if cell is None:
                continue
            rows.append(
                [
                    model,
                    backend,
                    f"{_fmt(cell['avg_ts'])} ± {_fmt(cell['stddev_ts'])}",
                    f"{key}: {value}",
                    size or "n/a",
                    ref_size or "n/a",
                    (size - ref_size) if size and ref_size else "n/a",
                    f"`{cell['file']}`",
                ]
            )
    lines += (
        _table(
            [
                "model",
                "backend",
                "tg128 at depth 0 (best flash-attention setting)",
                "reference build",
                "file bytes",
                "reference build bytes",
                "difference in bytes",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No V2 rates yet."]
    )
    lines.append("")
    fav, detail = favoured_backend(out)
    lines += ["## The rule of spec §8 as read in A6 (the proposal is the decision log's)", ""]
    lines.append(
        f"Candidates (correct on every benchmarked model run): {', '.join(detail['candidates']) or 'none'}."
    )
    for backend, cell in detail["tg128"].items():
        lines.append(
            f"- {backend}: tg128 {_fmt(cell['avg_ts'])} ± {_fmt(cell['stddev_ts'])} tok/s, "
            f"flash attention {'on' if cell['flash_attn'] else 'off'}, {cell.get('n_threads')} threads, `{cell['file']}`"
        )
    if "difference_pct" in detail:
        lines.append(
            f"- difference to Vulkan: {_fmt(detail['difference_pct'], 1)} percent of the Vulkan value"
        )
    lines.append(f"- favoured by the rule: {fav or 'none'}")
    lines.append("")
    lines += review_sections(out, steps)
    lines += ["## Downloads (acceptance 5)", ""]
    rows = []
    for label in sorted(steps):
        if not label.startswith("dl/"):
            continue
        res = serve_result(out, steps, label)
        if not res:
            continue
        rows.append(
            [
                res.get("repo") or res.get("dataset") or "PyPI",
                res.get("file"),
                res.get("size"),
                res.get("sha256_expected"),
                res.get("sha256"),
                res.get("licence") or "n/a",
                res.get("client"),
                f"`{res['raw_file']}`",
            ]
        )
    lines += (
        _table(
            [
                "repository",
                "file",
                "bytes",
                "published sha256",
                "sha256 on the box",
                "licence",
                "client",
                "raw file",
            ],
            rows,
        )
        if rows
        else ["No downloads yet."]
    )
    lines.append("")
    archives = archive_summary(out, steps)
    if archives:
        lines += ["## Engine archives (acceptance 5)", ""]
        lines += _table(
            [
                "asset",
                "bytes",
                "sha256 in the qube",
                "sha256 on the box",
                "attestation exit",
                "commit, workflow, trigger named",
                "raw files",
            ],
            archives,
        )
        lines.append("")
    latest: dict[str, dict[str, Any]] = {}
    for e in CommandLog(out / "commands.jsonl", utc_now).entries:
        if e.get("label") in STEP_BY_LABEL:
            latest[e["label"]] = e
    notrun = [  # a step's latest record decides, so a later attempt or reason replaces it
        [label, e.get("reason", "")] for label, e in latest.items() if e.get("status") == "not run"
    ]
    if notrun:
        lines += ["## Steps not run", ""] + _table(["step", "reason"], notrun) + [""]
    text = "\n".join(lines).rstrip() + "\n"
    return text.replace("—", "-")


def archive_summary(out: Path, steps: dict[str, dict[str, Any]]) -> list[list[Any]]:
    qube = _read(out, steps.get("qube/sha-archives"), "txt")
    box = _read(out, steps.get("probe/sha-archives"), "txt")
    if not qube:
        return []
    qmap = {ln.split()[1]: ln.split()[0] for ln in qube.splitlines() if ln.strip()}
    bmap = {
        PurePosixPath(ln.split()[1]).name: ln.split()[0] for ln in box.splitlines() if ln.strip()
    }
    rows = []
    for backend, (name, size, _published) in ARCHIVES.items():
        entry = steps.get(f"qube/attest-{backend}")
        att = parse_attestation(_read(out, entry, "json", "txt"))
        exit_code = None
        files = []
        if entry:
            meta = next(iter(entry["files"].values()))["meta"]
            exit_code = meta.get("exit")
            files = [f["name"] for f in entry["files"].values()]
        named = ", ".join(f"{k} {v}" for k, v in sorted(att.items())) or "n/a"
        rows.append(
            [
                name,
                size,
                qmap.get(name, "n/a"),
                bmap.get(name, "n/a"),
                exit_code,
                named,
                ", ".join(f"`{f}`" for f in files),
            ]
        )
    return rows


def write_report(out: Path, target: Path) -> int:
    missing = missing_sidecars(out) if out.exists() else []
    if missing:
        print(f"report: refused, raw files without a sidecar: {missing}")
        return 3
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report_text(out), encoding="utf-8")
    return 0


def pr_commands(out: Path) -> list[str]:
    """Every on-box command with its mark and exit code, for the PR body (acceptance 7)."""
    rows = []
    for e in CommandLog(out / "commands.jsonl", utc_now).entries:
        if e.get("label") in (None, "stop"):
            continue
        st = STEP_BY_LABEL.get(e["label"])
        on_box = st is not None and st.how not in ("local",)
        rows.append(
            [
                e["label"],
                e.get("mark", ""),
                "box" if on_box else "qube",
                e.get("status", ""),
                e.get("exit", ""),
                f"`{e.get('command', '')}`",
            ]
        )
    return _table(["step", "mark", "where", "status", "exit", "command"], rows)


def redact_again(out: Path, fetched: Path, login: str | None, host: str | None) -> int:
    """Apply the current rule again to the fetched originals (R12d)."""
    count = 0
    for sc in sorted(out.glob("*" + SIDECAR_SUFFIX)):
        meta = json.loads(sc.read_text(encoding="utf-8"))
        original = meta.get("fetched_original")
        if not original or not (fetched / original).exists():
            continue
        home = str(Path.home()) if meta.get("machine") == "dev_qube" else None
        # bytes, as on fetch: a text read would turn apt's carriage returns into line breaks
        raw = (fetched / original).read_bytes().decode("utf-8", "replace")
        part = original.rsplit("/", 1)[-1]
        if meta.get("step", "").startswith("qube/attest-") and part == "stdout":
            meta["original_sha256"] = sha256_bytes(raw.encode("utf-8"))
            meta["omitted"] = (
                "attestation.bundle (kept with the fetched original, outside the clone)"
            )
        text, counts = redact(shape_output(meta.get("step", ""), part, raw), login, host, home)
        data = text.encode("utf-8")
        (out / meta["file"]).write_bytes(data)
        meta.update(sha256=sha256_bytes(data), bytes=len(data), redactions=counts)
        write_sidecar(out, meta["file"], meta)
        count += 1
    return count


def print_residuals(
    out: Path, login: str | None, host: str | None, say: Callable[[str], None] = print
) -> dict[str, int]:
    """R16b: the hits and their counts to the terminal only; nothing is written."""
    totals = {"login": 0, "host": 0}
    for path in raw_files(out):
        text = path.read_text(encoding="utf-8", errors="replace")
        for kind, lineno, line in residual_hits(text, {"login": login or "", "host": host or ""}):
            totals[kind] += 1
            say(f"{path.name}:{lineno}: {kind}: {line.strip()[:200]}")
    say(f"residual hits: login {totals['login']}, host {totals['host']}")
    lines, other = key_tail_lines(out)
    for name, lineno, line in other:
        say(f"{name}:{lineno}: api_keys without the placeholder: {line.strip()[:200]}")
    say(f"api_keys lines: {lines}, without the placeholder: {len(other)} (A12f)")
    return totals


def key_tail_lines(out: Path) -> tuple[int, list[tuple[str, int, str]]]:
    """A12f: every 'api_keys:' line of the raw files, and those not ending in the placeholder."""
    count, other = 0, []
    for path in raw_files(out):
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "api_keys:" not in line:
                continue
            count += 1
            if not (line.rstrip().endswith("api_keys: ****" + KEY_TAIL) or "keys loaded" in line):
                other.append((path.name, lineno, line))
    return count, other


# --- the box side -----------------------------------------------------------------------------

MAINTENANCE_UNITS = (
    "apt-daily",
    "apt-daily-upgrade",
    "unattended-upgrades",
    "dpkg-db-backup",
    "fwupd-refresh",
    "man-db",
    "logrotate",
    "motd-news",
    "e2scrub",
    "fstrim",
    "snapd",
)


def box_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="bench_engine.py box")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("exec")
    p.add_argument("--run", required=True)
    p.add_argument("argv", nargs=argparse.REMAINDER)
    p = sub.add_parser("fetch")
    p.add_argument("--repo")
    p.add_argument("--dataset")
    p.add_argument("--url")
    p.add_argument("--rev")
    p.add_argument("--file", required=True)
    p.add_argument("--size", type=int, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--dest", required=True)
    p = sub.add_parser("unwheel")
    p.add_argument("--dest", required=True)
    p.add_argument("wheels")
    p = sub.add_parser("make-key")
    p.add_argument("path")
    for name in ("serve", "swap", "router"):
        p = sub.add_parser(name)
        p.add_argument("--server", required=True)
        p.add_argument("--ctx", type=int, default=8192)
        p.add_argument("--key-file", required=True)
        p.add_argument("--ngl", type=int)
        p.add_argument("--lv", type=int, help="llama-server -lv (A12: 4 prints the device line)")
        if name == "serve":
            p.add_argument("--model", required=True)
            p.add_argument("--cold", action="store_true")
            p.add_argument("--prompts", default="all")
        elif name == "swap":
            p.add_argument("--fast", required=True)
            p.add_argument("--dense", required=True)
        else:
            p.add_argument("--chat", required=True)
            p.add_argument("--embed", required=True)
            p.add_argument("--rerank", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "exec":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        return box_exec(Path(args.run), command)
    if args.cmd == "fetch":
        res = box_fetch(args)
        print(json.dumps(res, indent=1, sort_keys=True))
        return 0 if res.get("ok") else 3
    if args.cmd == "unwheel":
        res = box_unwheel(Path(args.dest), Path(args.wheels))
        print(json.dumps(res, indent=1, sort_keys=True))
        return 0
    if args.cmd == "make-key":
        return box_make_key(Path(args.path))
    key = Path(args.key_file).read_text().split()[0]
    result = {"serve": box_serve, "swap": box_swap, "router": box_router}[args.cmd](args, key)
    text = json.dumps(result, indent=1, sort_keys=True)
    if key in text:
        raise RuntimeError("refusing to write a result that holds the API key")
    print(text)
    return 0


def box_make_key(path: Path) -> int:
    if path.exists():
        print("key file exists, mode 0600")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(secrets.token_urlsafe(32) + "\n")
    print("key file written, mode 0600")
    return 0


# -- exec and the background monitor --


def _proc_stat(pid: int) -> tuple[str, int, int] | None:
    try:
        raw = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    comm = raw[raw.index("(") + 1 : raw.rindex(")")]
    rest = raw[raw.rindex(")") + 2 :].split()
    ppid = int(rest[1])
    ticks = int(rest[11]) + int(rest[12])
    return comm, ppid, ticks


def _all_pids() -> list[int]:
    return [int(p) for p in os.listdir("/proc") if p.isdigit()]


def descendants(root: int, table: dict[int, tuple[str, int, int]]) -> set[int]:
    tree = {root}
    changed = True
    while changed:
        changed = False
        for pid, (_comm, ppid, _t) in table.items():
            if ppid in tree and pid not in tree:
                tree.add(pid)
                changed = True
    return tree


class Monitor:
    """Samples /proc every 5 s: load average and processes outside the run's tree."""

    def __init__(self, interval: float = 5.0) -> None:
        self.interval = interval
        self.child: int | None = None
        self.stop = threading.Event()
        self.loads: list[float] = []
        self.busy: dict[str, float] = {}
        self.peak: dict[str, float] = {}
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100

    def loop(self) -> None:
        last: dict[int, int] = {}
        while not self.stop.wait(self.interval):
            table = {}
            for pid in _all_pids():
                st = _proc_stat(pid)
                if st:
                    table[pid] = st
            own = descendants(os.getpid(), table)
            with contextlib.suppress(OSError):
                self.loads.append(float(Path("/proc/loadavg").read_text().split()[0]))
            for pid, (comm, ppid, ticks) in table.items():
                prev = last.get(pid)
                last[pid] = ticks
                if prev is None or pid in own or ppid == 2 or pid == 2:
                    continue
                share = (ticks - prev) / self.hz / self.interval
                if share > 0.05:
                    self.busy[comm] = self.busy.get(comm, 0.0) + self.interval
                    self.peak[comm] = max(self.peak.get(comm, 0.0), share)

    def summary(self) -> dict[str, Any]:
        processes = [
            {"comm": comm, "seconds": round(sec, 1), "peak_cpu_share": round(self.peak[comm], 2)}
            for comm, sec in sorted(self.busy.items())
            if sec > 10.0
        ]
        return {
            "processes": processes,
            "loadavg_min": min(self.loads) if self.loads else None,
            "loadavg_max": max(self.loads) if self.loads else None,
            "known": "the orchestrator's poll, one ssh login per minute",
        }


def journal_units(since: float, until: float) -> dict[str, Any]:
    argv = [
        "journalctl",
        "-q",
        "--no-pager",
        "-o",
        "json",
        f"--since=@{int(since)}",
        f"--until=@{int(until) + 1}",
        "_PID=1",
    ]
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"readable": False, "error": type(exc).__name__}
    if res.returncode != 0 and not res.stdout:
        return {"readable": False, "error": res.stderr.strip()[:200]}
    units: set[str] = set()
    for line in res.stdout.splitlines():
        with contextlib.suppress(json.JSONDecodeError):
            entry = json.loads(line)
            unit = entry.get("UNIT") or ""
            message = str(entry.get("MESSAGE") or "")
            if unit and message.startswith(("Starting", "Started", "Finished")):
                units.add(unit)
    maintenance = sorted(u for u in units if u.split(".")[0].split("@")[0] in MAINTENANCE_UNITS)
    return {"readable": True, "maintenance": maintenance, "other": sorted(units - set(maintenance))}


def exec_notes(argv: list[str]) -> dict[str, Any]:
    """A14e: what the meta file names beyond argv: the variables an `env` prefix sets, and the size
    and sha256 of the KL-divergence base file the command writes or reads."""
    notes: dict[str, Any] = {}
    if argv[:1] == ["env"]:
        env_set = {}
        for arg in argv[1:]:
            if "=" not in arg or arg.startswith("-"):
                break
            name, value = arg.split("=", 1)
            env_set[name] = value
        notes["env_set"] = env_set
    if "--kl-divergence-base" in argv[:-1]:
        path = Path(argv[argv.index("--kl-divergence-base") + 1])
        base: dict[str, Any] = {"path": str(path)}
        if path.is_file():
            base.update(bytes=path.stat().st_size, sha256=sha256_file(path))
        else:
            base["missing"] = True
        notes["kld_base"] = base
    return notes


def box_exec(run: Path, argv: list[str]) -> int:
    run.mkdir(parents=True, exist_ok=False)
    started = time.time()
    meta: dict[str, Any] = {
        "started": dt.datetime.fromtimestamp(started, dt.UTC).isoformat(timespec="seconds"),
        "argv": argv,
        "env": {
            k: os.environ.get(k)
            for k in (
                "HOME",
                "XDG_CACHE_HOME",
                "LD_LIBRARY_PATH",
                "ONEAPI_DEVICE_SELECTOR",
                "SYCL_CACHE_PERSISTENT",
            )
        },
        "gids": sorted(os.getgroups()),
        "euid_is_root": os.geteuid() == 0,
    }
    with contextlib.suppress(ImportError, KeyError):
        import grp

        meta["render_and_video"] = {
            g: grp.getgrnam(g).gr_gid in os.getgroups() for g in ("render", "video")
        }
    monitor = Monitor()
    monitor.thread.start()
    env = dict(os.environ)
    env["BENCH_RUN_DIR"] = str(run)
    with (run / "stdout").open("wb") as out, (run / "stderr").open("wb") as err:
        try:
            proc = subprocess.Popen(argv, stdout=out, stderr=err, env=env, start_new_session=True)
            rc = proc.wait()
        except OSError as exc:
            err.write(f"exec failed: {exc}\n".encode())
            rc = 127
    finished = time.time()
    monitor.stop.set()
    monitor.thread.join(timeout=10)
    background = monitor.summary()
    background["journal"] = journal_units(started, finished)
    background["units"] = background["journal"].get("maintenance", [])
    meta.update(
        finished=dt.datetime.fromtimestamp(finished, dt.UTC).isoformat(timespec="seconds"),
        duration_s=round(finished - started, 1),
        rc=rc,
        background=background,
        **exec_notes(argv),
    )
    (run / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    tmp = run / "rc.tmp"
    tmp.write_text(f"{rc}\n")
    tmp.replace(run / "rc")
    return 0


# -- fetch and unwheel --


def hf_url(kind: str, name: str, rev: str, file: str) -> str:
    prefix = "datasets/" if kind == "dataset" else ""
    return f"https://huggingface.co/{prefix}{name}/resolve/{rev}/{file}"


def curl_argv(url: str, part: Path) -> list[str]:
    return [
        "curl",
        "-fL",
        "-sS",
        "--retry",
        "5",
        "--retry-delay",
        "15",
        "-C",
        "-",
        "-o",
        str(part),
        url,
    ]


def urllib_download(
    url: str, part: Path, opener: Callable[..., Any] = urllib.request.urlopen
) -> int:
    """R14: continue a partial file with a Range header; returns the HTTP status."""
    have = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "bench-engine"}
    if have:
        headers["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=headers)  # noqa: S310 - fixed https URLs or the run's loopback server
    with opener(req, timeout=120) as resp:  # noqa: S310 - fixed https URLs of the download table
        status = getattr(resp, "status", 200)
        mode = "ab" if have and status == 206 else "wb"
        with part.open(mode) as handle:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                handle.write(chunk)
    return status


def card_licence(text: str) -> str | None:
    m = re.match(r"---\n(.*?)\n---", text, flags=re.S)
    if not m:
        return None
    lic = re.search(r"^license:\s*['\"]?([\w.+-]+)", m.group(1), flags=re.M)
    return lic.group(1).lower() if lic else None


def wheel_licence(path: Path) -> str | None:
    with (
        contextlib.suppress(zipfile.BadZipFile, OSError, KeyError),
        zipfile.ZipFile(path) as archive,
    ):
        for name in archive.namelist():
            if name.endswith(".dist-info/METADATA"):
                text = archive.read(name).decode("utf-8", "replace")
                for key in ("License-Expression", "License"):
                    m = re.search(rf"^{key}: (.+)$", text, flags=re.M)
                    if m:
                        return m.group(1).strip()
    return None


def verify_file(path: Path, size: int, sha256: str) -> dict[str, Any]:
    actual_size = path.stat().st_size if path.exists() else -1
    digest = sha256_file(path) if actual_size == size else None
    return {"size": actual_size, "sha256": digest, "ok": actual_size == size and digest == sha256}


def box_fetch(
    args: argparse.Namespace,
    opener: Callable[..., Any] = urllib.request.urlopen,
    which: Callable[[str], str | None] = shutil.which,
    run_cmd: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    if args.url:
        url, origin = args.url, {"index": "PyPI"}
    elif args.repo:
        url, origin = (
            hf_url("model", args.repo, args.rev, args.file),
            {"repo": args.repo, "rev": args.rev},
        )
    else:
        url, origin = (
            hf_url("dataset", args.dataset, args.rev, args.file),
            {"dataset": args.dataset, "rev": args.rev},
        )
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    final = dest / args.file
    part = dest / (args.file + ".part")
    start = time.monotonic()
    result: dict[str, Any] = {
        **origin,
        "url": url,
        "file": args.file,
        "size_expected": args.size,
        "sha256_expected": args.sha256,
    }
    if final.exists() or (part.exists() and part.stat().st_size == args.size):
        result["client"] = "none (the file was already complete)"
    elif which("curl"):
        result["client"] = "curl"
        res = run_cmd(curl_argv(url, part), capture_output=True, text=True, check=False)
        if res.returncode != 0:
            result.update(
                ok=False, error=f"curl exited {res.returncode}: {res.stderr.strip()[-300:]}"
            )
            return result
    else:
        result["client"] = "urllib with a Range header"
        try:
            result["http_status"] = urllib_download(url, part, opener)
        except (urllib.error.URLError, OSError) as exc:
            result.update(ok=False, error=f"urllib: {exc}")
            return result
    target = final if final.exists() else part
    check = verify_file(target, args.size, args.sha256)
    result.update(
        size=check["size"], sha256=check["sha256"], seconds=round(time.monotonic() - start, 1)
    )
    if result["seconds"] and check["size"] > 0 and target is part:
        result["bytes_per_second"] = round(check["size"] / result["seconds"])
    if not check["ok"]:
        result.update(ok=False, error="size or sha256 does not match the published value")
        return result
    if target is part:
        part.replace(final)
    if args.repo:
        try:
            with opener(
                urllib.request.Request(  # noqa: S310 - fixed https URLs or the run's loopback server
                    hf_url("model", args.repo, args.rev, "README.md"),
                    headers={"User-Agent": "bench-engine"},
                ),
                timeout=60,
            ) as r:  # noqa: S310
                result["licence"] = card_licence(r.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, OSError) as exc:
            result.update(ok=False, error=f"the card could not be read: {exc}")
            return result
        result["licence_ok"] = result["licence"] in ("apache-2.0", "mit")
        if not result["licence_ok"]:
            result.update(
                ok=False, error=f"licence {result['licence']!r} is neither Apache-2.0 nor MIT"
            )
            return result
    elif args.url and args.file.endswith(".whl"):
        result["licence"] = wheel_licence(final)
    result["ok"] = True
    return result


def box_unwheel(dest: Path, wheels: Path) -> dict[str, Any]:
    lib = dest / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    root = lib.resolve()
    written: dict[str, str] = {}
    refused: list[str] = []
    licences: dict[str, str | None] = {}
    for wheel in sorted(wheels.glob("*.whl")):
        licences[wheel.name] = wheel_licence(wheel)
        with zipfile.ZipFile(wheel) as archive:
            for info in archive.infolist():
                name = info.filename
                parts = PurePosixPath(name).parts
                if ".." in parts or name.startswith("/"):
                    refused.append(name)
                    continue
                if (
                    not re.search(r"\.data/data/lib/", name)
                    or info.is_dir()
                    or ".so" not in parts[-1]
                ):
                    continue
                target = (lib / parts[-1]).resolve()
                if target.parent != root:
                    refused.append(name)
                    continue
                data = archive.read(info)
                if stat.S_ISLNK(info.external_attr >> 16):
                    link = PurePosixPath(data.decode("utf-8", "replace")).name
                    if not target.exists() and not target.is_symlink():
                        os.symlink(link, target)
                    written[parts[-1]] = wheel.name
                    continue
                if target.exists() and target.read_bytes() != data:
                    refused.append(name)
                    continue
                target.write_bytes(data)
                target.chmod(0o755)
                written[parts[-1]] = wheel.name
    return {
        "lib": str(lib),
        "libraries": len(written),
        "names": sorted(written),
        "refused": refused,
        "licences": licences,
    }


# -- llama-server --


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http(
    method: str, url: str, body: Any = None, key: str | None = None, timeout: float = 900.0
) -> tuple[int | None, bytes, float]:
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)  # noqa: S310 - fixed https URLs or the run's loopback server
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - loopback server of the run
            return resp.status, resp.read(), time.monotonic() - start
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), time.monotonic() - start
    except (urllib.error.URLError, OSError) as exc:
        return None, str(exc).encode(), time.monotonic() - start


def chat_body(prompt: str, model: str | None = None, stream: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "seed": 42,
        "max_tokens": 256,
        "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "stream": stream,
    }
    if model:
        body["model"] = model
    return body


def stream_first_token(
    url: str, body: dict[str, Any], key: str, timeout: float = 3600.0
) -> dict[str, Any]:
    req = urllib.request.Request(  # noqa: S310 - fixed https URLs or the run's loopback server
        url,
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    start = time.monotonic()
    first = None
    content: list[str] = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - loopback server of the run
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                with contextlib.suppress(json.JSONDecodeError):
                    obj = json.loads(payload)
                    delta = ((obj.get("choices") or [{}])[0] or {}).get("delta") or {}
                    piece = delta.get("content") or delta.get("reasoning_content")
                    if piece and first is None:
                        first = time.monotonic()
                    if delta.get("content"):
                        content.append(delta["content"])
    except (urllib.error.URLError, OSError) as exc:
        return {"error": str(exc), "started": start}
    return {"started": start, "first": first, "content": "".join(content)}


def wait_health(
    port: int, proc: subprocess.Popen[bytes], key: str | None = None, timeout: float = 3600.0
) -> float | None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc.poll() is not None:
            return None
        status, _body, _t = http("GET", f"http://127.0.0.1:{port}/health", key=key, timeout=5)
        if status == 200:
            return time.monotonic()
        time.sleep(0.5)
    return None


def stop_server(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def mincore_residency(path: str, chunk: int = 1 << 30) -> dict[str, Any]:
    """Resident bytes of a file in the page cache: mmap without touching it, then mincore(2)."""
    import ctypes
    import mmap

    size = os.path.getsize(path)
    page = mmap.PAGESIZE
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mincore.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p)
    resident = 0
    with open(path, "rb") as handle:
        offset = 0
        while offset < size:
            length = min(chunk, size - offset)
            mapped = mmap.mmap(handle.fileno(), length, access=mmap.ACCESS_COPY, offset=offset)
            try:
                anchor = ctypes.c_char.from_buffer(mapped)
                pages = (length + page - 1) // page
                vec = (ctypes.c_ubyte * pages)()
                rc = libc.mincore(ctypes.addressof(anchor), length, vec)
                del anchor
                if rc != 0:
                    raise OSError(ctypes.get_errno(), "mincore failed")
                resident += sum(1 for b in vec if b & 1) * page
            finally:
                mapped.close()
            offset += length
    resident = min(resident, size)
    return {
        "res": resident,
        "size": size,
        "share": resident / size if size else None,
        "method": "mincore",
    }


def residency(path: str) -> dict[str, Any]:
    """The share of a model file in the page cache (mincore; fincore where that fails)."""
    try:
        return mincore_residency(path)
    except (OSError, ValueError, AttributeError) as first:
        try:
            res = subprocess.run(
                ["fincore", "--bytes", "--json", "--output", "RES,SIZE", path],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"error": f"mincore: {first}; fincore: {type(exc).__name__}"}
        parsed = parse_fincore(res.stdout)
        if not parsed:
            return {"error": f"mincore: {first}; fincore: {res.stderr.strip()[:200]}"}
        parsed["share"] = parsed["res"] / parsed["size"] if parsed["size"] else None
        parsed["method"] = "fincore"
        return parsed


def meminfo() -> dict[str, int]:
    info = parse_meminfo(Path("/proc/meminfo").read_text())
    return {k: info[k] for k in ("MemTotal", "MemAvailable", "Shmem", "SwapFree") if k in info}


def proc_memory(pid: int) -> dict[str, int]:
    try:
        return parse_status(Path(f"/proc/{pid}/status").read_text())
    except OSError:
        return {}


def cache_bytes() -> int:
    root = Path(os.environ.get("XDG_CACHE_HOME") or f"{BENCH}/home/.cache")
    total = 0
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            with contextlib.suppress(OSError):
                total += os.path.getsize(os.path.join(dirpath, name))
    return total


def run_log_text() -> str:
    path = Path(os.environ.get("BENCH_RUN_DIR", ".")) / "stderr"
    return path.read_text(errors="replace") if path.exists() else ""


def server_argv(args: argparse.Namespace, port: int, extra: list[str]) -> list[str]:
    argv = [
        args.server,
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key-file",
        args.key_file,
        *extra,
    ]
    if args.ngl is not None:
        argv += ["-ngl", str(args.ngl)]
    if getattr(args, "lv", None) is not None:
        argv += ["-lv", str(args.lv)]
    return argv


def one_start(
    args: argparse.Namespace, key: str, kind: str, model: str
) -> tuple[dict[str, Any], subprocess.Popen[bytes] | None, int]:
    port = free_port()
    record: dict[str, Any] = {
        "kind": kind,
        "residency_before": residency(model),
        "memory_before": meminfo(),
    }
    sys.stderr.write(f"=== bench_engine: start {kind} of {Path(model).name} ===\n")
    sys.stderr.flush()
    t0 = time.monotonic()
    proc = subprocess.Popen(
        server_argv(args, port, ["-m", model, "-c", str(args.ctx), "--reasoning-budget", "0"]),
        stdout=sys.stderr,
        stderr=sys.stderr,
        start_new_session=True,
    )
    healthy = wait_health(port, proc, key)
    if healthy is None:
        record["error"] = "the server did not become healthy"
        stop_server(proc)
        return record, None, port
    record["start_to_health_s"] = round(healthy - t0, 3)
    record["memory_after_load"] = meminfo()
    record["server_after_load"] = proc_memory(proc.pid)
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    first = stream_first_token(url, chat_body(PROMPTS[0][1], stream=True), key)
    if first.get("first"):
        record["start_to_first_token_s"] = round(first["first"] - t0, 3)
        record["health_to_first_token_s"] = round(first["first"] - first["started"], 3)
    second = stream_first_token(url, chat_body(PROMPTS[0][1], stream=True), key)
    if second.get("first"):
        record["health_to_second_token_s"] = round(second["first"] - second["started"], 3)
    record["first_answer"] = first.get("content")
    return record, proc, port


def ask(port: int, key: str, ids: Iterable[int], model: str | None = None) -> list[dict[str, Any]]:
    answers = []
    for pid in ids:
        _pid, prompt, expected = prompt_by_id(pid)
        status, body, elapsed = http(
            "POST", f"http://127.0.0.1:{port}/v1/chat/completions", chat_body(prompt, model), key
        )
        content, reasoning, raw = None, "", None
        with contextlib.suppress(json.JSONDecodeError, UnicodeDecodeError):
            raw = json.loads(body.decode())
            message = (raw.get("choices") or [{}])[0].get("message") or {}
            content = message.get("content")
            reasoning = message.get("reasoning_content") or ""
        ok, why = judge(content, expected)
        answers.append(
            {
                "id": pid,
                "status": status,
                "content": content,
                "reasoning_chars": len(reasoning),
                "pass": ok,
                "why": why,
                "elapsed_s": round(elapsed, 3),
                "timings": parse_server_timings(raw) if raw else None,
                "raw": raw,
            }
        )
    return answers


def box_serve(args: argparse.Namespace, key: str) -> dict[str, Any]:
    ids = (
        [p[0] for p in PROMPTS]
        if args.prompts == "all"
        else [int(x) for x in args.prompts.split(",")]
    )
    result: dict[str, Any] = {
        "model": Path(args.model).name,
        "ctx": args.ctx,
        "starts": [],
        "answers": [],
    }
    log_offset = len(run_log_text())
    kind = "cold" if args.cold else "single"
    record, proc, port = one_start(args, key, kind, args.model)
    record["cache_bytes_after"] = cache_bytes()
    memory: dict[str, Any] = {
        "before": record["memory_before"],
        "after_load": record.get("memory_after_load", {}),
    }
    if proc is not None:
        result["answers"] = ask(port, key, ids)
        memory["after_answers"] = meminfo()
        memory["server"] = proc_memory(proc.pid)
        stop_server(proc)
    result["starts"].append(record)
    if args.cold and proc is not None:
        warm, proc2, _port = one_start(args, key, "warm", args.model)
        warm["cache_bytes_after"] = cache_bytes()
        if proc2 is not None:
            stop_server(proc2)
        result["starts"].append(warm)
    result["memory"] = memory
    log = run_log_text()[log_offset:]
    result["devices"] = parse_device_lines(log)
    result["summary"] = {
        "pass": sum(1 for a in result["answers"] if a["pass"]),
        "total": len(result["answers"]),
    }
    return result


def preset_ini(sections: dict[str, dict[str, Any]], shared: dict[str, Any]) -> str:
    lines = ["version = 1", "", "[*]"]
    lines += [f"{k} = {v}" for k, v in shared.items()]
    for name, options in sections.items():
        lines += ["", f"[{name}]"]
        lines += [
            f"{k} = {str(v).lower() if isinstance(v, bool) else v}" for k, v in options.items()
        ]
    return "\n".join(lines) + "\n"


def start_router(
    args: argparse.Namespace, ini: Path, extra: list[str], key: str
) -> tuple[subprocess.Popen[bytes], int, float | None, float]:
    port = free_port()
    t0 = time.monotonic()
    proc = subprocess.Popen(
        server_argv(args, port, ["--models-preset", str(ini), *extra]),
        stdout=sys.stderr,
        stderr=sys.stderr,
        start_new_session=True,
    )
    return proc, port, wait_health(port, proc, key), t0


def timed_first_token(port: int, key: str, model: str) -> dict[str, Any]:
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    res = stream_first_token(url, chat_body(PROMPTS[0][1], model, stream=True), key)
    out = {"model": model}
    if res.get("first"):
        out["request_to_first_token_s"] = round(res["first"] - res["started"], 3)
    else:
        out["error"] = res.get("error", "no token")
    return out


def models_states(port: int, key: str) -> Any:
    status, body, _t = http("GET", f"http://127.0.0.1:{port}/models", key=key)
    with contextlib.suppress(json.JSONDecodeError, UnicodeDecodeError):
        data = json.loads(body.decode())
        items = data.get("data", data) if isinstance(data, dict) else data
        return [
            {
                "id": m.get("id") or m.get("name"),
                "status": (m.get("status") or {}).get("value", m.get("status")),
            }
            for m in items
            if isinstance(m, dict)
        ]
    return {"status": status}


def box_swap(args: argparse.Namespace, key: str) -> dict[str, Any]:
    run = Path(os.environ.get("BENCH_RUN_DIR", "."))
    shared = {"c": args.ctx, "reasoning-budget": 0}
    if args.ngl is not None:
        shared["n-gpu-layers"] = args.ngl
    if getattr(args, "lv", None) is not None:
        shared["log-verbosity"] = args.lv
    ini = run / "preset-swap.ini"
    ini.write_text(
        preset_ini({"fast": {"model": args.fast}, "dense": {"model": args.dense}}, shared)
    )
    log_offset = len(run_log_text())
    proc, port, healthy, t0 = start_router(args, ini, ["--models-max", "1"], key)
    result: dict[str, Any] = {"preset": ini.read_text(), "models_max": 1, "loads": []}
    if healthy is None:
        result["error"] = "the router did not become healthy"
        stop_server(proc)
        return result
    result["router_start_to_health_s"] = round(healthy - t0, 3)
    for model, path, kind in (
        ("fast", args.fast, "cold"),
        ("dense", args.dense, "cold"),
        ("fast", args.fast, "warm"),
        ("dense", args.dense, "warm"),
    ):
        before = residency(path)
        load = timed_first_token(port, key, model)
        load.update(kind=kind, residency_before=before, states_after=models_states(port, key))
        result["loads"].append(load)
    stop_server(proc)
    result["devices"] = parse_device_lines(run_log_text()[log_offset:])
    return result


def process_tree(root: int) -> set[int]:
    table = {}
    for pid in _all_pids():
        st = _proc_stat(pid)
        if st:
            table[pid] = st
    return descendants(root, table)


def sockets_of(root: int) -> list[dict[str, Any]]:
    try:
        res = subprocess.run(
            ["ss", "-ltnpH"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [{"error": type(exc).__name__}]
    return parse_ss(res.stdout, process_tree(root))


def key_checks(
    port: int, key: str, wrong: str, routes: list[tuple[str, str, Any]], with_key: bool = True
) -> list[dict[str, Any]]:
    out = []
    for method, path, body in routes:
        row: dict[str, Any] = {"method": method, "route": path}
        for label, k in (("no_key", None), ("wrong_key", wrong)) + (
            (("key", key),) if with_key else ()
        ):
            status, payload, elapsed = http(
                method, f"http://127.0.0.1:{port}{path}", body, k, timeout=1800
            )
            row[label] = status
            if label == "key":
                row["elapsed_s"] = round(elapsed, 3)
                row["excerpt"] = payload[:300].decode("utf-8", "replace")
        out.append(row)
    return out


def router_routes() -> list[tuple[str, str, Any]]:
    docs = [
        "Paris is the capital of France.",
        "Berlin is a city in Germany.",
        "Bananas are yellow.",
    ]
    return [
        ("GET", "/v1/models", None),
        ("GET", "/models", None),
        ("GET", "/props?model=chat", None),
        ("POST", "/v1/chat/completions", chat_body(PROMPTS[0][1], "chat")),
        ("POST", "/v1/embeddings", {"model": "embed", "input": "the capital of France"}),
        (
            "POST",
            "/v1/rerank",
            {"model": "rerank", "query": "What is the capital of France?", "documents": docs},
        ),
        ("POST", "/models/unload", {"model": "chat"}),
        ("POST", "/models/load", {"model": "chat"}),
    ]


def wrong_key(key: str) -> str:
    """A random key for the per-port checks of R3, never the run's key."""
    wrong = secrets.token_urlsafe(32)
    while wrong == key:
        wrong = secrets.token_urlsafe(32)
    return wrong


def box_router(args: argparse.Namespace, key: str) -> dict[str, Any]:
    run = Path(os.environ.get("BENCH_RUN_DIR", "."))
    wrong = wrong_key(key)
    shared: dict[str, Any] = {"c": args.ctx}
    if args.ngl is not None:
        shared["n-gpu-layers"] = args.ngl
    if getattr(args, "lv", None) is not None:
        shared["log-verbosity"] = args.lv
    sections = {
        "chat": {"model": args.chat, "reasoning-budget": 0, "load-on-startup": True},
        "embed": {"model": args.embed, "embedding": True, "load-on-startup": True},
        "rerank": {"model": args.rerank, "rerank": True, "load-on-startup": True},
    }
    ini = run / "preset-router.ini"
    ini.write_text(preset_ini(sections, shared))
    result: dict[str, Any] = {"preset": ini.read_text()}
    log_offset = len(run_log_text())
    proc, port, healthy, t0 = start_router(args, ini, ["--models-max", "3"], key)
    one: dict[str, Any] = {"models_max": 3}
    if healthy is None:
        one["error"] = "the router did not become healthy"
    else:
        one["start_to_health_s"] = round(healthy - t0, 3)
        time.sleep(5)
        status, _b, _t = http("GET", f"http://127.0.0.1:{port}/health")
        one["health_without_key"] = status
        one["states_at_start"] = models_states(port, key)
        one["routes"] = key_checks(port, key, wrong, router_routes())
        one["states_after"] = models_states(port, key)
        one["sockets"] = sockets_of(proc.pid)
        instance_ports = sorted(
            {s["port"] for s in one["sockets"] if s.get("pid") != proc.pid and "port" in s}
        )
        one["instance_ports"] = [
            {
                "port": p,
                "checks": key_checks(
                    p,
                    key,
                    wrong,
                    [
                        ("GET", "/v1/models", None),
                        ("POST", "/v1/chat/completions", chat_body(PROMPTS[0][1])),
                    ],
                    with_key=False,
                ),
            }
            for p in instance_ports
        ]
        status_of = {r["route"]: r.get("key") for r in one["routes"]}
        one["serves_all_three"] = all(
            status_of.get(r) == 200
            for r in ("/v1/chat/completions", "/v1/embeddings", "/v1/rerank")
        )
    stop_server(proc)
    result["one_instance"] = one
    # --models-max 2: which model is unloaded
    lazy = {name: {**opts, "load-on-startup": False} for name, opts in sections.items()}
    ini2 = run / "preset-router-lazy.ini"
    ini2.write_text(preset_ini(lazy, shared))
    proc, port, healthy, _t0 = start_router(args, ini2, ["--models-max", "2"], key)
    evict: dict[str, Any] = {"models_max": 2, "sequence": []}
    if healthy is not None:
        for name, route, body in (
            ("chat", "/v1/chat/completions", chat_body(PROMPTS[0][1], "chat")),
            ("embed", "/v1/embeddings", {"model": "embed", "input": "hello"}),
            ("rerank", "/v1/rerank", {"model": "rerank", "query": "q", "documents": ["a", "b"]}),
        ):
            status, _b, elapsed = http(
                "POST", f"http://127.0.0.1:{port}{route}", body, key, timeout=1800
            )
            evict["sequence"].append(
                {
                    "model": name,
                    "status": status,
                    "elapsed_s": round(elapsed, 3),
                    "states_after": models_states(port, key),
                }
            )
    stop_server(proc)
    result["models_max_2"] = evict
    # --sleep-idle-seconds 30
    proc, port, healthy, _t0 = start_router(
        args, ini2, ["--models-max", "3", "--sleep-idle-seconds", "30"], key
    )
    idle: dict[str, Any] = {"sleep_idle_seconds": 30}
    if healthy is not None:
        idle["first"] = timed_first_token(port, key, "chat")
        time.sleep(45)
        status, body, _t = http("GET", f"http://127.0.0.1:{port}/props?model=chat", key=key)
        with contextlib.suppress(json.JSONDecodeError, UnicodeDecodeError):
            idle["is_sleeping_after_45s"] = json.loads(body.decode()).get("is_sleeping")
        idle["props_status"] = status
        idle["states_after_45s"] = models_states(port, key)
        idle["after_sleep"] = timed_first_token(port, key, "chat")
    stop_server(proc)
    result["sleep_idle"] = idle
    if not one.get("serves_all_three"):
        result["three_instances"] = three_instances(args, key, wrong)
    result["devices"] = parse_device_lines(run_log_text()[log_offset:])
    result["summary"] = {
        "serves_all_three": one.get("serves_all_three"),
        "routes": one.get("routes"),
        "sockets": one.get("sockets"),
        "instance_ports": one.get("instance_ports"),
        "models_max_2": evict,
        "sleep_idle": {k: v for k, v in idle.items() if k != "states_after_45s"},
    }
    return result


def three_instances(args: argparse.Namespace, key: str, wrong: str) -> list[dict[str, Any]]:
    out = []
    for name, model, extra, route, body in (
        (
            "chat",
            args.chat,
            ["--reasoning-budget", "0"],
            "/v1/chat/completions",
            chat_body(PROMPTS[0][1]),
        ),
        (
            "embed",
            args.embed,
            ["--embedding"],
            "/v1/embeddings",
            {"input": "the capital of France"},
        ),
        (
            "rerank",
            args.rerank,
            ["--rerank"],
            "/v1/rerank",
            {
                "query": "What is the capital of France?",
                "documents": ["Paris is the capital of France.", "Bananas."],
            },
        ),
    ):
        port = free_port()
        proc = subprocess.Popen(
            server_argv(args, port, ["-m", model, "-c", str(args.ctx), *extra]),
            stdout=sys.stderr,
            stderr=sys.stderr,
            start_new_session=True,
        )
        healthy = wait_health(port, proc, key)
        row: dict[str, Any] = {"name": name, "healthy": healthy is not None}
        if healthy is not None:
            row["checks"] = key_checks(
                port, key, wrong, [("GET", "/v1/models", None), ("POST", route, body)]
            )
        stop_server(proc)
        out.append(row)
    return out


# --- main -------------------------------------------------------------------------------------


def main(
    argv: list[str] | None = None,
    runner: Runner | None = None,
    print_fn: Callable[[str], None] = print,
) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["box"]:
        return box_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", help="the SSH alias of the box (no default)")
    parser.add_argument("--out", type=Path, default=Path(DEFAULT_OUT))
    parser.add_argument(
        "--list", action="store_true", help="print the committed step list and exit"
    )
    parser.add_argument("--only", metavar="LABEL", help="run one step of the list")
    parser.add_argument("--resume", action="store_true", help="go on from the record and the box")
    parser.add_argument("--report", action="store_true", help="write the report from --out only")
    parser.add_argument("--residuals", action="store_true", help="print the residual hits (R12d)")
    parser.add_argument("--redact-again", action="store_true", help="apply the rule again (R12d)")
    parser.add_argument("--through", metavar="LABEL", help="stop after this step (the split point)")
    parser.add_argument(
        "--fav",
        choices=("vulkan",),
        help="with --only run/support/vision or deep-alt: run it on this backend (A13c)",
    )
    args = parser.parse_args(argv)
    out = args.out if args.out.is_absolute() else REPO / args.out
    if args.list:
        for line in list_lines():
            print_fn(line)
        return 0
    if args.report:
        code = write_report(out, REPO / REPORT)
        if code == 0:
            for line in pr_commands(out):
                print_fn(line)
        return code
    if args.residuals or args.redact_again:
        state = Path(FETCHED).expanduser() / "state.json"
        values = json.loads(state.read_text()).get("values", {}) if state.exists() else {}
        if args.redact_again:
            print_fn(
                f"redacted again: {redact_again(out, Path(FETCHED).expanduser(), values.get('USER'), values.get('HOST'))} files"
            )
        print_residuals(out, values.get("USER"), values.get("HOST"), print_fn)
        return 0
    if not args.host:
        print_fn("bench_engine: --host is required for a run")
        return 2
    for label in (args.only, args.through):
        if label and label not in STEP_BY_LABEL:
            print_fn(f"bench_engine: unknown label {label}")
            return 2
    if args.fav and args.only not in ("run/support/vision", "run/support/deep-alt"):
        print_fn("bench_engine: --fav goes with --only run/support/vision or deep-alt")
        return 2
    bench = Bench(
        args.host,
        out,
        runner or SubprocessRunner(),
        say=print_fn,
        resume=args.resume,
        through=args.through,
        fav=args.fav,
    )
    try:
        return bench.run(only=args.only)
    except UsageError as exc:
        print_fn(f"bench_engine: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
