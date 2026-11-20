"""scripts/bench_engine.py: the T02 engine benchmark.

No test touches the network, `ssh` or a subprocess: the orchestrator's runner is injected
(``FakeBox``, after the pattern of ``FakeSSH`` in test_capture_reference_build.py), and the box
side's download is given a fake ``urlopen`` and a fake command runner. Test data uses the example
names of docs/install.md section 12 (the login ``installer``, the host name ``symbiont``) and
``/home/someone`` for a home directory of the dev qube. The parser fixtures under
``fixtures/bench/`` are read for invariants only, so their replacement by captured outputs in
commit 3 of T02 changes no test.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up
    spec.loader.exec_module(module)
    return module


bench = _load("bench_engine", REPO / "scripts" / "bench_engine.py")
capture = _load("capture_reference_build", REPO / "scripts" / "capture_reference_build.py")

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "bench"
LOGIN = "installer"
HOST = "symbiont"
ALIAS = "symbiont-box"
VALUES = {
    "USER": LOGIN,
    "HOST": HOST,
    "VG": "ubuntu-vg",
    "CORES": "14",
    "CPUS": "18",
    "FAV": "vulkan",
}
Result = bench.Result


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def global_ipv4() -> str:
    return ".".join(["93", "184", "216", "34"])


def link_local_ipv6() -> str:
    return "fe80::" + ":".join(["1c2b", "3cff", "fe4d", "5e6f"]) + "%" + "eth0"


def a_mac() -> str:
    return ":".join(["52", "54", "00", "12", "34", "56"])


PROBE_OUTPUT = {
    "probe/id": f"uid=1000({LOGIN}) gid=1000({LOGIN}) groups=1000({LOGIN}),4(adm),27(sudo)\n",
    "probe/hostname": f"{HOST}\n",
    "probe/dri": "crw-rw----+ 1 root render 226, 128 Nov 19 10:00 renderD128\n",
    "probe/uname": "6.8.0-149-generic\n",
    "probe/os-release": 'VERSION="24.04.5 LTS (Noble Numbat)"\n',
    "probe/root-vg": json.dumps(
        {
            "report": [
                {
                    "lv": [
                        {"vg_name": "ubuntu-vg", "lv_name": "ubuntu-lv", "lv_size": "107374182400"}
                    ]
                }
            ]
        }
    ),
    "probe/vgs": json.dumps(
        {
            "report": [
                {
                    "vg": [
                        {
                            "vg_name": "ubuntu-vg",
                            "vg_size": "996906369024",
                            "vg_free": "889532186624",
                        }
                    ]
                }
            ]
        }
    ),
    "probe/lvs": json.dumps(
        {
            "report": [
                {
                    "lv": [
                        {"vg_name": "ubuntu-vg", "lv_name": "ubuntu-lv", "lv_size": "107374182400"}
                    ]
                }
            ]
        }
    ),
    "probe/free": "Mem: 101000000000 2000000000 99000000000\n",
    "probe/lscpu": (
        "Model name: Intel(R) Core(TM) Ultra 5 125H\nCPU(s): 18\n"
        "Core(s) per socket: 14\nSocket(s): 1\n"
    ),
    "probe/lspci": (
        "00:02.0 VGA compatible controller [0300]: Intel Corporation "
        "Meteor Lake-P [Intel Arc Graphics] [8086:7d55]\n"
    ),
}


class FakeBox:
    """Answers the orchestrator's argv lists; records every call."""

    def __init__(
        self, outputs: dict | None = None, unit_stdout: bytes = b"", unit_meta: dict | None = None
    ):
        self.calls: list[tuple[list[str], str | None]] = []
        self.outputs = outputs or {}
        self.unit_stdout = unit_stdout
        self.unit_meta = unit_meta or {"background": {"processes": [], "units": []}}
        self.down = 0  # answer 255 this many times

    def run(self, argv, timeout, stdin=None, cwd=None):
        self.calls.append((list(argv), cwd))
        if argv[0] == "ssh":
            if self.down:
                self.down -= 1
                return Result(255, b"", b"ssh: connect to host: timed out")
            return self.ssh(argv[-1])
        if argv[0] == "scp":
            return Result(0)
        return self.outputs.get(tuple(argv), Result(0, b"", b""))

    def ssh(self, command: str) -> Result:
        for key, value in self.outputs.items():
            if isinstance(key, str) and command == key:
                return value if isinstance(value, Result) else Result(0, value.encode())
        if "systemd-run" in command:
            return Result(0)
        if command.startswith("cat ") and command.endswith(
            "/rc 2>/dev/null; systemctl is-active " + command.split()[-1]
        ):
            return Result(3, b"0\ninactive\n")
        if command.startswith("cat ") and command.endswith("/stdout"):
            return Result(0, self.unit_stdout)
        if command.startswith("cat ") and command.endswith("/stderr"):
            return Result(0, b"")
        if command.startswith("cat ") and command.endswith("/meta.json"):
            return Result(0, json.dumps(self.unit_meta).encode())
        return Result(0, b"")

    def ssh_commands(self) -> list[str]:
        return [argv[-1] for argv, _cwd in self.calls if argv[0] == "ssh"]


def probe_outputs() -> dict:
    return {
        bench.expand(bench.step(label).command): text for label, text in PROBE_OUTPUT.items()
    } | {"true": ""}


def new_bench(tmp: Path, box: FakeBox, **kwargs):
    out = tmp / "out"
    return bench.Bench(
        ALIAS,
        out,
        box,
        fetched=tmp / "fetched",
        qube=tmp / "qube",
        say=lambda _line: None,
        sleep=lambda _s: None,
        home="/home/someone",
        **kwargs,
    )


def write(out: Path, label: str, part: str, data: str, attempt: int = 1, **meta) -> str:
    st = bench.step(label)
    name = bench.output_name("2026-11-19", st, part, attempt)
    bench.write_output(
        out,
        name,
        data.encode(),
        {
            "step": label,
            "attempt": attempt,
            "command": st.command,
            "machine": "reference_box",
            "date": "2026-11-19",
            **meta,
        },
    )
    return name


def serve_json(passing: int = 10, contents: dict | None = None) -> str:
    answers = []
    for pid, _prompt, _exp in bench.PROMPTS:
        content = (contents or {}).get(pid, "ok")
        answers.append({"id": pid, "pass": pid <= passing, "content": content})
    return json.dumps({"answers": answers, "starts": [], "memory": {}})


def bench_json(
    backend: str, tg: float, pp: float = 400.0, depth=(0, 4096), threads: int = 4
) -> str:
    cells = []
    for d in depth:
        for test, (np_, ng) in (("pp", (512, 0)), ("tg", (0, 128))):
            value = pp if test == "pp" else tg
            cells.append(
                {
                    "backends": bench.BACKEND_NAME[backend],
                    "gpu_info": "" if backend == "cpu" else "Intel(R) Arc(tm) Graphics (MTL)",
                    "cpu_info": "Intel(R) Core(TM) Ultra 5 125H",
                    "n_gpu_layers": 99,
                    "n_threads": threads,
                    "flash_attn": True,
                    "n_prompt": np_,
                    "n_gen": ng,
                    "n_depth": d,
                    "avg_ts": value,
                    "stddev_ts": value * 0.01,
                    "samples_ts": [value],
                }
            )
    return json.dumps(cells)


ARC_LINE = (
    "0.00.734.120 I llama  llama_model_load_from_file_impl: using device Vulkan0 "
    "(Intel(R) Arc(tm) Graphics (MTL)) (0000:00:02.0) - 64873 MiB free\n"
)


def ppl_text(value: float) -> str:
    return f"[1]5.0,[2]5.1\nFinal estimate: PPL = {value:.4f} +/- 0.05000\n"


def kld_text(kld: str = "0.012345", same: str = "93.210") -> str:
    """Shaped by the format strings of tools/perplexity/perplexity.cpp lines 1892 to 1982 at the
    tag; the values are made up."""
    return (
        "chunk             PPL               ln(PPL(Q)/PPL(base))          KL Divergence"
        "              Δp RMS            Same top p\n"
        "   1       5.0000 ±    0.4000       0.00100 ±    0.00200       0.01000 ±    0.00100"
        "     3.000 ±  0.200 %    93.000 ±  1.500 %\n"
        "\n"
        "====== Perplexity statistics ======\n"
        "Mean PPL(Q)                   :   7.169400 ±   0.282300\n"
        "Mean PPL(base)                :   7.156600 ±   0.281980\n"
        "Cor(ln(PPL(Q)), ln(PPL(base))):  99.42%\n"
        "Mean ln(PPL(Q)/PPL(base))     :   0.001787 ±   0.000985\n"
        "Mean PPL(Q)/PPL(base)         :   1.001789 ±   0.000987\n"
        "Mean PPL(Q)-PPL(base)         :   0.012800 ±   0.007061\n"
        "\n"
        "====== KL divergence statistics ======\n"
        f"Mean    KLD: {float(kld):10.6f} ±   0.000456\n"
        "Maximum KLD:   1.234567\n"
        "99.9%   KLD:   0.456789\n"
        "99.0%   KLD:   0.123456\n"
        "Median  KLD:   0.004321\n"
        "\n"
        "====== Token probability statistics ======\n"
        "Mean    Δp: -0.012 ± 0.034 %\n"
        "RMS Δp    :  3.456 ± 0.078 %\n"
        f"Same top p: {float(same):6.3f} ± 0.389 %\n"
    )


class StepListTest(unittest.TestCase):
    def test_labels_unique_marks_known(self) -> None:
        labels = [s.label for s in bench.STEPS]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertEqual(len(labels), 239)
        for s in bench.STEPS:
            self.assertIn(s.mark, bench.MARKS, s.label)
            self.assertIn(s.how, bench.HOWS, s.label)
        self.assertNotIn("stdin", bench.HOWS)
        self.assertEqual(sum(1 for s in bench.STEPS if s.conditional), 27)
        self.assertEqual(
            [sum(1 for s in bench.STEPS if s.part == p) for p in (0, 1, 2)], [61, 40, 138]
        )

    def test_list_format(self) -> None:
        lines: list[str] = []
        self.assertEqual(bench.main(["--list"], print_fn=lines.append), 0)
        self.assertTrue(lines[0].startswith("bench_engine.py: the T02 step list."))
        step_lines = [ln for ln in lines if ln.split(" ", 1)[0] in bench.STEP_BY_LABEL]
        expect_lines = [ln for ln in lines if ln.startswith("    expect: ")]
        self.assertEqual(len(step_lines), 239)
        self.assertEqual(len(expect_lines), 239)
        for index, line in enumerate(lines):
            if line in step_lines:
                fields = line.split(None, 3)
                self.assertIn(fields[1], bench.MARKS)
                self.assertIn(fields[2], bench.HOWS)
                self.assertTrue(lines[index + 1].startswith("    expect: "), line)

    def test_writing_steps_are_named_on_the_box_list(self) -> None:
        forbidden = (
            "upgrade",
            "dist-upgrade",
            "full-upgrade",
            "--only-upgrade",
            "autoremove",
            "usermod",
            "fstab",
        )
        for s in bench.STEPS:
            command = bench.expand(s.command)
            for word in forbidden:
                self.assertNotIn(word, command.split(), f"{s.label}: {word}")
            if s.mark == "writing:bench":
                for token in re.split(r"\s+", command):
                    token = token.strip("'\"")
                    if token.startswith("/"):
                        self.assertTrue(token.startswith(bench.BENCH), f"{s.label}: {token}")
            elif s.mark == "writing:pkg":
                self.assertRegex(command, r"^(sudo -n apt-get update|apt-get install -y )")
            elif s.mark == "writing:volume":
                self.assertRegex(
                    command,
                    r"^sudo -n (lvcreate|mkfs\.ext4|mkdir -p /srv/symbiont-bench|mount|chown)",
                )
            elif s.mark == "writing:cache":
                self.assertEqual(command, "sudo -n sh -c 'sync; echo 1 > /proc/sys/vm/drop_caches'")
            elif s.mark == "writing:reboot":
                self.assertEqual(command, "sudo -n systemctl reboot")
            elif s.mark == "writing:qube":
                self.assertTrue(command.startswith("gh release download b12359"))
            elif s.mark == "writing:repo":
                self.assertEqual(s.label, "local/report")

    def test_read_only_steps_pass_the_capture_guard(self) -> None:
        for s in bench.STEPS:
            if s.mark != "read-only":
                continue
            command = bench.thread_counts(bench.expand(bench.fill(s.command, VALUES)))
            command = command.replace("<session start, epoch seconds>", "1763510400")
            # the T01 guard reads ".tar.gz" in a file name as the tar program
            problems = set(capture.guard(command.replace(".tar.gz", ".tgz")))
            if "apt-get -s " in command or "--print-uris" in command:
                self.assertLessEqual(problems, {"apt"}, s.label)
            else:
                self.assertEqual(problems, set(), f"{s.label}: {problems}")

    def test_ssh_argv_and_one_subprocess_per_step(self) -> None:
        self.assertEqual(
            bench.ssh_argv(ALIAS, "true"),
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ServerAliveInterval=15",
                "-o",
                "ServerAliveCountMax=4",
                ALIAS,
                "true",
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            b = new_bench(Path(tmp), box, through="probe/df-root")
            self.assertEqual(b.run(), 0)
            probes = [s for s in bench.STEPS if s.section == "part 0: probes"]
            self.assertEqual(len(box.ssh_commands()), len(probes))  # probe/connect is the first

    def test_unit_wrapper_runs_as_login_with_render(self) -> None:
        st = bench.step("run/vulkan/fast/bench-fa0")
        command = bench.remote_command(st, VALUES, 1)
        for part in (
            "sudo -n systemd-run",
            f"--uid={LOGIN}",
            f"--gid={LOGIN}",
            "SupplementaryGroups=render",
            "SupplementaryGroups=video",
            "-E HOME=/srv/symbiont-bench/home",
            "box exec --run",
        ):
            self.assertIn(part, command)
        self.assertNotIn("--uid=root", command)
        self.assertNotIn("LD_LIBRARY_PATH", command)
        record = bench.remote_command(st, VALUES, 1, keep=bench.IDENTITY)
        self.assertIn("--uid=@USER@", record)
        self.assertNotIn(LOGIN, record)
        sycl = bench.remote_command(bench.step("run/sycl16/fast/bench-fa0"), VALUES, 1)
        self.assertIn("-E LD_LIBRARY_PATH=/srv/symbiont-bench/oneapi/lib", sycl)

    def test_gpu_runs_carry_the_verbosity_of_a12(self) -> None:
        for st in bench.STEPS:
            tool = "llama-perplexity" in st.command or " box serve " in st.command
            tool = tool or " box swap " in st.command or " box router " in st.command
            if not tool or not st.label.startswith("run/"):
                continue
            if st.backend in bench.GPU_BACKENDS or st.label.startswith("run/support-sycl/"):
                flag = "-lv 4" if "llama-perplexity" in st.command else "--ngl 99 --lv 4"
                self.assertTrue(st.command.endswith(flag), st.label)
            else:
                self.assertNotIn("-lv", st.command, st.label)
        values = {"USER": "installer", "FAV": "vulkan"}
        router = bench.step("run/support/router")
        self.assertTrue(bench.render(router, values).endswith(" --ngl 99 --lv 4"))
        self.assertIn("/bin/vulkan/", bench.render(router, values))
        self.assertNotIn("--lv", bench.render(router, {**values, "FAV": "cpu"}))

    def test_a13_variants_differ_only_by_their_flags(self) -> None:
        variants = {
            "run/vulkan/dense/ppl-fa0": ("run/vulkan/dense/ppl", " -fa off"),
            "run/vulkan/dense/ppl-b512": ("run/vulkan/dense/ppl", " -b 512 -ub 512"),
            "run/cpu/dense/ppl-b512": ("run/cpu/dense/ppl", " -b 512 -ub 512"),
            "run/vulkan/fast/ppl-fa0": ("run/vulkan/fast/ppl", " -fa off"),
            "run/vulkan/moe/ppl-fa0": ("run/vulkan/moe/ppl", " -fa off"),
        }
        self.assertEqual(set(bench.REPORT_ONLY), set(variants))
        for label, (base, flags) in variants.items():
            st = bench.step(label)
            self.assertEqual(st.command.replace(flags, ""), bench.step(base).command, label)
            self.assertEqual((st.mark, st.how, st.part), ("writing:bench", "unit", 2), label)
            self.assertTrue(st.section.startswith("part 2, added by A13"), label)
            self.assertIn("reported only", st.expect, label)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("run/vulkan/moe/ppl-fa0")
            quiet = write(out, st.label, "stderr.txt", "0.06.057.035 I perplexity: ..\n")
            b.after_unit(st, {"files": {"stderr": quiet}})
            self.assertTrue(b.state["legs_stopped"]["vulkan"].startswith("run/vulkan/moe/ppl-fa0"))

    def test_a14_steps_as_written(self) -> None:
        # A14 (d) to (g): the thread's commands, in the order (d), (e) 1 to 4, (g), (f)
        review = [s for s in bench.STEPS if s.review and s.section.startswith("A14")]
        self.assertEqual(len(review), 39)
        sections: list[str] = []
        for st in review:
            if st.section.split(":", 1)[0] not in sections:
                sections.append(st.section.split(":", 1)[0])
        self.assertEqual(sections, ["A14d", "A14e", "A14g", "A14f"])
        order = [s.label for s in review]
        self.assertEqual(
            order[:7],
            [
                "probe/fstab",
                "vol/kld",
                "run/cpu/fast/ppl-base",
                "run/cpu/dense/ppl-base",
                "run/cpu/moe/ppl-base",
                "run/cpu/fast/kld-self",
                "run/vulkan/fast/kld",
            ],
        )
        self.assertEqual(bench.step("probe/fstab").mark, "read-only")
        for model in ("fast", "dense", "moe", "deep-alt"):
            base = bench.step(f"run/cpu/{model}/ppl-base").command
            self.assertEqual(
                base,
                f"$L(cpu)/llama-perplexity -m $m({model}) -f $W -c 512 --chunks 16 "
                f"--kl-divergence-base $B/kld/{model}.kld",
            )
            if model != "deep-alt":  # the CPU perplexity step as it ran, plus the base file
                self.assertEqual(
                    base.replace(f" --kl-divergence-base $B/kld/{model}.kld", ""),
                    bench.step(f"run/cpu/{model}/ppl").command,
                )
            plain = (
                f"$L(vulkan)/llama-perplexity -m $m({model}) -c 512 --kl-divergence-base "
                f"$B/kld/{model}.kld --kl-divergence"
            )
            cells = {"kld": "", "kld-fa0": " -fa off", "kld-b512": " -b 512 -ub 512"}
            cells["kld-fa0-b512"] = " -fa off -b 512 -ub 512"
            for kind, flags in cells.items():
                st = bench.step(f"run/vulkan/{model}/{kind}")
                self.assertEqual(st.command, plain + flags + " -ngl 99 -lv 4", st.label)
                self.assertNotIn(" -f ", st.command)
                self.assertNotIn("--chunks", st.command)
            f32 = bench.step(f"run/vulkan/{model}/kld-f32-b512").command
            self.assertEqual(
                f32,
                "env GGML_VK_DISABLE_F16=1 " + bench.step(f"run/vulkan/{model}/kld-b512").command,
            )
        self.assertEqual(
            bench.step("run/cpu/fast/kld-self").command,
            "$L(cpu)/llama-perplexity -m $m(fast) -c 512 --kl-divergence-base $B/kld/fast.kld "
            "--kl-divergence",
        )
        self.assertEqual(
            bench.step("run/vulkan/fast/bench-f32").command,
            "env GGML_VK_DISABLE_F16=1 "
            + bench.step("run/vulkan/fast/bench-fa0").command.replace("-d 0,4096", "-d 0"),
        )
        for model in ("dense", "moe", "ctl-moe", "ctl-dense", "deep-alt"):
            self.assertEqual(
                bench.step(f"run/cpu/{model}/bench-t14").command,
                f"$L(cpu)/llama-bench -m $m({model}) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 -o json",
            )
        self.assertEqual(
            bench.step("run/vulkan/moe/bench-ngl0").command,
            bench.step("run/cpu/moe/bench-t14").command.replace("$L(cpu)", "$L(vulkan)")
            + " -ngl 0",
        )
        for kind in ("bench-fa1", "kap"):
            ctl = bench.step(f"run/cpu/ctl-dense/{kind}").command
            self.assertEqual(
                bench.step(f"run/cpu/deep-alt/{kind}").command, ctl.replace("ctl-dense", "deep-alt")
            )
        for kind in ("bench-fa0", "bench-fa1", "kap"):
            ctl = bench.step(f"run/vulkan/ctl-dense/{kind}").command
            self.assertEqual(
                bench.step(f"run/vulkan/deep-alt/{kind}").command,
                ctl.replace("ctl-dense", "deep-alt"),
            )
        for st in review:
            self.assertIn(st.mark, ("read-only", "writing:bench"), st.label)
            if st.label.startswith("run/"):
                self.assertEqual(st.how, "unit", st.label)
                self.assertIsNone(st.conditional, st.label)

    def test_a15_devnone_steps_as_written(self) -> None:
        # A15c: two cells after A14f, reported only, under no device rule
        a15 = [s for s in bench.STEPS if s.section.startswith("A15")]
        self.assertEqual(
            [s.label for s in a15],
            ["run/vulkan/moe/bench-devnone", "run/vulkan/fast/bench-devnone"],
        )
        self.assertEqual({s.section.split(":", 1)[0] for s in a15}, {"A15c"})
        labels = [s.label for s in bench.STEPS]
        self.assertEqual(
            labels.index("run/vulkan/moe/bench-devnone"),
            labels.index("run/vulkan/deep-alt/kld-f32-b512") + 1,
        )
        self.assertEqual(
            labels.index("run/vulkan/fast/bench-devnone") + 1, labels.index("probe/versions-end")
        )
        for st in a15:
            model = st.label.split("/")[2]
            self.assertEqual(
                st.command,
                f"$L(vulkan)/llama-bench -m $m({model}) -p 512 -n 128 -d 0 -fa 1 -t 14 -r 3 "
                "-o json -dev none",
            )
            self.assertTrue(st.review)
            self.assertTrue(bench.reported_only(st.label))
            self.assertEqual((st.mark, st.how, st.part), ("writing:bench", "unit", 2))
            self.assertIsNone(st.conditional)
            self.assertIn(st.label, bench.NO_DEVICE_RULE)
        self.assertEqual(
            bench.step("run/vulkan/moe/bench-devnone").command,
            bench.step("run/vulkan/moe/bench-ngl0").command.replace("-ngl 0", "-dev none"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            for st in a15:
                cells = json.loads(bench_json("cpu", tg=9.0, depth=(0,), threads=14))
                for cell in cells:
                    cell.update(backends="Vulkan", devices="none", gpu_info="")
                    cell.update(build_number=12359, build_commit="b1b770d9")
                name = write(out, st.label, "json", json.dumps(cells))
                b.after_unit(st, {"files": {"stdout": name}})
            self.assertEqual(b.state["legs_stopped"], {})
            failed = {"status": "failed", "exit": 1}
            with mock.patch.object(b, "execute", return_value=failed):
                b.run_step(bench.step("run/vulkan/fast/bench-devnone"))
            self.assertEqual(b.state["legs_stopped"], {})

    def test_a14_exit_codes_stop_nothing(self) -> None:
        # A14h: a step that cannot run as written is reported; it is no stop, not even of its leg
        with tempfile.TemporaryDirectory() as tmp:
            b = new_bench(Path(tmp), FakeBox())
            failed = {"status": "failed", "exit": 1}
            for label in ("run/vulkan/dense/kld", "vol/kld", "run/cpu/fast/ppl-base"):
                with mock.patch.object(b, "execute", return_value=failed):
                    b.run_step(bench.step(label))
            self.assertEqual(b.state["legs_stopped"], {})
            with mock.patch.object(b, "execute", return_value=failed):
                b.run_step(bench.step("run/vulkan/fast/ppl"))  # outside A14: the leg stops
            self.assertIn("vulkan", b.state["legs_stopped"])

    def test_a14_device_rule(self) -> None:
        # the KLD cells fall under the device rule; bench-ngl0 under none
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("run/vulkan/moe/bench-ngl0")
            cells = json.loads(bench_json("vulkan", tg=9.0, depth=(0,)))
            for cell in cells:
                cell.update(n_gpu_layers=0, build_number=12359, build_commit="b1b770d9")
            name = write(out, st.label, "json", json.dumps(cells))
            b.after_unit(st, {"files": {"stdout": name}})
            self.assertEqual(b.state["legs_stopped"], {})
            st = bench.step("run/vulkan/fast/kld-b512")
            b.after_unit(st, {"files": {"stderr": write(out, st.label, "stderr.txt", ARC_LINE)}})
            self.assertEqual(b.state["legs_stopped"], {})
            st = bench.step("run/vulkan/fast/kld")
            quiet = write(out, st.label, "stderr.txt", "0.06.057.035 I kl_divergence: ..\n")
            b.after_unit(st, {"files": {"stderr": quiet}})
            self.assertTrue(b.state["legs_stopped"]["vulkan"].startswith("run/vulkan/fast/kld:"))

    def test_fav_option_for_the_support_checks(self) -> None:
        lines: list[str] = []
        for only in ("run/support/router", "run/vulkan/fast/ppl", None):
            argv = ["--host", ALIAS, "--fav", "vulkan"] + (["--only", only] if only else [])
            self.assertEqual(bench.main(argv, runner=FakeBox(), print_fn=lines.append), 2)
        with tempfile.TemporaryDirectory() as tmp:
            b = new_bench(Path(tmp), FakeBox(), fav="vulkan")
            b.values["USER"] = "installer"
            b.state["fav"] = "cpu"
            st = bench.step("run/support/vision")
            b.fill_fav(st)
            command = bench.render(st, b.values)
            self.assertIn("/bin/vulkan/", command)
            self.assertTrue(command.endswith(" --ngl 99 --lv 4"))
            self.assertEqual(b.state["fav"], "cpu")  # the rule's reading is not changed

    def test_placeholders_validated(self) -> None:
        self.assertEqual(bench.validate("USER", LOGIN), LOGIN)
        for bad in ("in staller", "a;b", "../x", "x/y", "'q'", ""):
            with self.assertRaises(bench.UsageError):
                bench.validate("USER", bad)
            with self.assertRaises(bench.UsageError):
                bench.validate("VG", bad)
        for bad in ("0", "999", "-1", "1x"):
            with self.assertRaises(bench.UsageError):
                bench.validate("CORES", bad)
        self.assertEqual(bench.parse_lscpu(PROBE_OUTPUT["probe/lscpu"]), (14, 18))
        self.assertEqual(bench.thread_counts("x -t 8,12,12,18 -r 3"), "x -t 8,12,18 -r 3")
        command = bench.render(bench.step("run/cpu/fast/threads"), VALUES)
        self.assertIn("-t 8,12,14,18", command)

    def test_host_required(self) -> None:
        lines: list[str] = []
        self.assertEqual(bench.main(["--only", "probe/id"], print_fn=lines.append), 2)
        self.assertIn("--host is required", lines[-1])
        self.assertEqual(bench.main(["--list"], print_fn=lambda _l: None), 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            self.assertEqual(bench.write_report(out, Path(tmp) / "report.md"), 0)

    def test_runner_sends_only_listed_commands(self) -> None:
        allowed = set()
        for st in bench.STEPS:
            if st.how in ("ssh", "unit", "sunit", "rootunit"):
                for attempt in (1, 2, 3):
                    with self._suppress():
                        allowed.add(bench.remote_command(st, VALUES, attempt))
                    allowed.add(bench.poll_command(st, attempt))
                    allowed.update(bench.fetch_commands(st, attempt).values())
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(
                probe_outputs(), unit_stdout=b"deviceName = Intel(R) Arc(tm) Graphics (MTL)\n"
            )
            b = new_bench(Path(tmp), box, through="probe/df-root")
            self.assertEqual(b.run(), 0)
            self.assertEqual(new_bench(Path(tmp), box).run(only="run/vulkaninfo"), 0)
            for command in box.ssh_commands():
                self.assertIn(command, allowed)

    @staticmethod
    def _suppress():
        import contextlib

        return contextlib.suppress(bench.UsageError, KeyError)


class ParserTest(unittest.TestCase):
    def test_parse_llama_bench_fixture(self) -> None:
        text = fixture("llama_bench.json")
        raw = json.loads(text)
        cells = bench.parse_llama_bench(text)
        self.assertEqual(len(cells), len(raw))
        for cell, entry in zip(cells, raw, strict=True):
            self.assertEqual(cell["avg_ts"], entry["avg_ts"])
            self.assertEqual(cell["stddev_ts"], entry["stddev_ts"])
            self.assertEqual(cell["n_depth"], entry["n_depth"])
            self.assertEqual(
                cell["test"], "pp" if entry["n_prompt"] and not entry["n_gen"] else "tg"
            )
            self.assertEqual(cell["gpu_info"], entry["gpu_info"])

    def test_parse_llama_bench_rejects_bad_input(self) -> None:
        for bad in ("", "[]", "not json", '[{"n_prompt": 512}]', "{}"):
            with self.assertRaises(bench.ParseError):
                bench.parse_llama_bench(bad)
        cells = bench.parse_llama_bench(
            "ggml_vulkan: found 1 device\n" + bench_json("vulkan", 20.0)
        )
        self.assertEqual(len(cells), 4)

    def test_gpu_cell_device_rule(self) -> None:
        good = json.loads(bench_json("vulkan", 20.0))[0]
        self.assertEqual(bench.gpu_cell_valid(good, "vulkan"), (True, "valid"))
        for change in (
            {"gpu_info": "llvmpipe (LLVM 19.1.1, 256 bits)"},
            {"backends": "CPU"},
            {"n_gpu_layers": 0},
        ):
            ok, _why = bench.gpu_cell_valid({**good, **change}, "vulkan")
            self.assertFalse(ok, change)
        sycl = {**good, "backends": "SYCL"}
        self.assertTrue(bench.gpu_cell_valid(sycl, "sycl16")[0])
        self.assertFalse(bench.gpu_cell_valid(sycl, "vulkan")[0])

    def test_log_device_line_rule(self) -> None:
        good = (
            "llama_model_load_from_file_impl: using device Vulkan0 "
            "(Intel(R) Arc(tm) Graphics (MTL)) (0000:00:02.0) - 47000 MiB free\n"
        )
        self.assertEqual(bench.log_device_valid(good), (True, "valid"))
        self.assertEqual(
            bench.parse_device_lines(good)[0]["name"], "Intel(R) Arc(tm) Graphics (MTL)"
        )
        bad = (
            "llama_model_load_from_file_impl: using device Vulkan0 "
            "(llvmpipe (LLVM 19.1.1, 256 bits)) (cpu) - 1000 MiB free\n"
        )
        self.assertFalse(bench.log_device_valid(bad)[0])
        self.assertFalse(bench.log_device_valid("no device line here")[0])

    def test_default_verbosity_hides_the_device_line(self) -> None:
        # A12: at the tag, library info lines need -lv 4; the default (3) prints none of them.
        default = (
            "0.05.713.696 I cmn          init: llama threadpool init, n_threads = 4\n"
            "0.06.057.035 I perplexity: tokenizing the input ..\n"
        )
        self.assertEqual(
            bench.log_device_valid(default), (False, "no 'using device' line in the log")
        )
        line = (
            "llama_model_load_from_file_impl: using device Vulkan0 "
            "(Intel(R) Arc(tm) Graphics (MTL)) (0000:00:02.0) - 64873 MiB free\n"
        )
        self.assertEqual(bench.log_device_valid("0.00.734.120 I llama  " + line)[0], True)
        self.assertEqual(bench.log_device_valid("[37021] 0.00.734.120 I llama  " + line)[0], True)

    def test_parse_loads_offload_and_buffers(self) -> None:
        serve = (
            "=== bench_engine: start cold of m.gguf ===\n"
            "0.01.1 I llama  load_tensors: offloaded 41/41 layers to GPU\n"
            "0.01.2 I llama  load_tensors:      Vulkan0 model buffer size = 19000.50 MiB\n"
            "0.01.3 I llama  load_tensors:   CPU_Mapped model buffer size =   300.25 MiB\n"
            "0.01.4 I llama  llama_kv_cache:    Vulkan0 KV buffer size =   384.00 MiB\n"
            "0.01.5 I llama  sched_reserve:    Vulkan0 compute buffer size =   500.00 MiB\n"
            "=== bench_engine: start warm of m.gguf ===\n"
            "0.00.9 I llama  load_tensors: offloaded 40/41 layers to GPU\n"
        )
        loads = bench.parse_loads(serve)
        self.assertEqual(
            [(x["load"], x["offloaded"], x["layers"]) for x in loads],
            [("cold", 41, 41), ("warm", 40, 41)],
        )
        self.assertEqual(
            [(b["buffer"], b["kind"], b["mib"]) for b in loads[0]["buffers"]],
            [
                ("Vulkan0", "model", 19000.5),
                ("CPU_Mapped", "model", 300.25),
                ("Vulkan0", "KV", 384.0),
                ("Vulkan0", "compute", 500.0),
            ],
        )
        router = (
            "0.00.1 I srv  load: spawning server instance with name=fast on port 37021\n"
            "0.00.2 I srv  load: spawning server instance with name=dense on port 46359\n"
            "[46359] 0.01.0 I llama  load_tensors: offloaded 61/61 layers to GPU\n"
            "[37021] 0.01.0 I llama  load_tensors: offloaded 41/41 layers to GPU\n"
            "[46359] 0.01.1 I llama  llama_kv_cache:    Vulkan0 KV buffer size =  1024.00 MiB\n"
        )
        loads = bench.parse_loads(router)
        self.assertEqual(
            [(x["load"], x["offloaded"]) for x in loads], [("dense", 61), ("fast", 41)]
        )
        self.assertEqual(loads[0]["buffers"][0]["mib"], 1024.0)
        self.assertEqual(bench.parse_loads("no load here\n"), [])

    def test_parse_perplexity_fixture(self) -> None:
        text = fixture("perplexity.txt")
        # at the tag the tool writes its final estimate to stderr, after the unfinished "ETA"
        # progress line on the same physical line, so it is read wherever it stands
        words = text.rsplit("Final estimate:", 1)[1].split()
        self.assertEqual(words[:2], ["PPL", "="])
        self.assertEqual(bench.parse_perplexity(text), (float(words[2]), float(words[4])))

    def test_parse_perplexity_last_estimate_and_missing(self) -> None:
        text = (
            "Final estimate: PPL = 7.0000 +/- 0.10000\nFinal estimate: PPL = 6.5000 +/- 0.20000\n"
        )
        self.assertEqual(bench.parse_perplexity(text), (6.5, 0.2))
        self.assertIsNone(bench.parse_perplexity("[1]5.0,[2]5.1\n"))

    def test_parse_server_timings_fixture(self) -> None:
        text = fixture("server_completion.json")
        raw = json.loads(text)["timings"]
        timings = bench.parse_server_timings(text)
        self.assertEqual(timings["predicted_per_second"], raw["predicted_per_second"])
        self.assertEqual(timings["prompt_per_second"], raw["prompt_per_second"])
        self.assertLessEqual(set(timings), set(bench.TIMING_FIELDS))

    def test_parse_server_timings_missing(self) -> None:
        self.assertIsNone(bench.parse_server_timings({"choices": []}))
        self.assertIsNone(bench.parse_server_timings("not json"))
        self.assertIsNone(bench.parse_server_timings({"timings": "x"}))

    def test_fincore_parse(self) -> None:
        self.assertEqual(
            bench.parse_fincore('{"fincore": [{"res": 1024, "size": 4096}]}'),
            {"res": 1024, "size": 4096},
        )
        self.assertIsNone(bench.parse_fincore("fincore: cannot open"))

    def test_mincore_residency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.gguf"
            path.write_bytes(os.urandom(3 * 4096 + 100))
            res = bench.mincore_residency(str(path), chunk=8192)
            self.assertEqual(res["size"], 3 * 4096 + 100)
            self.assertEqual(res["method"], "mincore")
            self.assertGreaterEqual(res["res"], 0)
            self.assertLessEqual(res["res"], res["size"])
            self.assertTrue(0.0 <= res["share"] <= 1.0)
            self.assertEqual(bench.residency(str(path))["method"], "mincore")

    def test_meminfo_and_status_parse(self) -> None:
        info = bench.parse_meminfo(
            "MemTotal:       98000000 kB\nMemAvailable:   90000000 kB\nHugePages_Total:       0\n"
        )
        self.assertEqual(info["MemTotal"], 98000000 * 1024)
        self.assertEqual(info["HugePages_Total"], 0)
        status = bench.parse_status("Name:\tllama-server\nVmHWM:\t  2048 kB\nVmRSS:\t  1024 kB\n")
        self.assertEqual(status, {"VmRSS": 1024 * 1024, "VmHWM": 2048 * 1024})

    def test_ss_parse_restricted_to_run_pids(self) -> None:
        text = (
            "LISTEN 0      512        127.0.0.1:41000      0.0.0.0:*    "
            'users:(("llama-server",pid=100,fd=3))\n'
            "LISTEN 0      512        127.0.0.1:41001      0.0.0.0:*    "
            'users:(("llama-server",pid=101,fd=5))\n'
            "LISTEN 0      4096             *:22               *:*    "
            'users:(("sshd",pid=900,fd=3))\n'
        )
        rows = bench.parse_ss(text, {100, 101})
        self.assertEqual([(r["port"], r["pid"]) for r in rows], [(41000, 100), (41001, 101)])
        self.assertEqual(rows[0]["address"], "127.0.0.1")


class SidecarTest(unittest.TestCase):
    def test_sidecar_fields_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(out, "run/cpu/fast/ppl", "txt", "Final estimate: PPL = 6.0 +/- 0.1\n")
            name = "2026-11-19_run-cpu-fast-ppl.txt"
            sidecar = bench.read_sidecar(out, name)
            for key in bench.SIDECAR_REQUIRED:
                self.assertTrue(sidecar.get(key), key)
            self.assertEqual(
                sidecar["sha256"], hashlib.sha256((out / name).read_bytes()).hexdigest()
            )
            self.assertEqual(sidecar["commit"], "b1b770d90d94cad9e9ea5b993bdbc383a522fb28")
            self.assertEqual(sidecar["machine"], "reference_box")
            self.assertFalse(any(k.startswith("residual") for k in sidecar))
            self.assertEqual(bench.missing_sidecars(out), [])

    def test_sidecar_date_is_utc(self) -> None:
        moment = dt.datetime(2026, 11, 18, 23, 30, tzinfo=dt.timezone(dt.timedelta(hours=-5)))
        self.assertEqual(bench.utc_date(moment), "2026-11-19")

    def test_output_writer_refuses_overwrite_and_always_writes_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            meta = {
                "step": "probe/uname",
                "command": "uname -r",
                "machine": "reference_box",
                "date": "2026-11-19",
            }
            bench.write_output(out, "a.txt", b"x", meta)
            self.assertTrue((out / ("a.txt" + bench.SIDECAR_SUFFIX)).exists())
            with self.assertRaises(FileExistsError):
                bench.write_output(out, "a.txt", b"y", meta)
            with self.assertRaises(ValueError):
                bench.write_output(out, "b.txt", b"y", {"step": "probe/uname"})
            self.assertFalse((out / "b.txt").exists())


class RedactionTest(unittest.TestCase):
    def test_redaction_login_host_addresses_macs(self) -> None:
        redacted_lines = [
            f"uid=1000({LOGIN}) gid=1000({LOGIN}) groups=1000({LOGIN}),4(adm)",
            f"PWD=/home/{LOGIN}/work",
            f"ssh {LOGIN}@{HOST} true",
            f"sudo -n systemd-run --uid={LOGIN} --gid={LOGIN} true",
            f"sudo -n chown {LOGIN}: /srv/symbiont-bench",
            f"drwxr-xr-x 2 {LOGIN} {LOGIN} 4096 Nov 19 10:00 runs",
            f"2026-11-19T10:00:00+0000 {HOST} sudo[1234]: {LOGIN} : "
            "TTY=pts/0 ; USER=root ; COMMAND=/usr/bin/true",
            f"pam_unix(sudo:session): session opened for user root(uid=0) by {LOGIN}(uid=1000)",
            f"systemd[1]: Started session-3.scope - Session 3 of User {LOGIN}.",
            f" {LOGIN} @ session #3: sshd[1234]",
        ]
        kept_lines = [
            "/var/log/installer",
            "the Ubuntu installer saved its logs",
            "ubuntu-installer-journal",
            "/srv/symbiont-bench/runs",
            "symbiont-bench-run-cpu-a1.service",
            "ssh symbiont-box true",
            "mesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5 libvulkan1 1.3.275.0",
            "started at 22:10:05",
            "using device Vulkan0 (Intel(R) Arc(tm) Graphics (MTL)) (0000:00:02.0) - 4700 MiB free",
            "ggml_backend_vk::buffer_type::alloc",
            "f4ffe03c9139e6a905a5d346f77d9fabdd179367c3280dfd005d1e75ca5ed8c8",
        ]
        addr_lines = [
            f"inet {global_ipv4()}/24 brd scope global",
            f"inet6 {link_local_ipv6()} scope link",
            f"link/ether {a_mac()} brd ff:ff:ff:ff:ff:ff",
            "listening on http://127.0.0.1:41000",
        ]
        text = "\n".join(redacted_lines + kept_lines + addr_lines) + "\n"
        out, counts = bench.redact(text, LOGIN, HOST)
        lines = out.splitlines()
        for line in lines[: len(redacted_lines)]:
            self.assertNotRegex(line, rf"\b{LOGIN}\b(?!\.service)", line)
            self.assertNotIn(f"@{HOST}", line)
            self.assertNotRegex(line, rf"\s{HOST}\s")
        self.assertIn("by <login>(uid=1000)", out)
        self.assertIn("of User <login>.", out)
        self.assertIn("2 <login> <login> 4096", out)
        for line in kept_lines:
            self.assertIn(line, out)
        self.assertNotIn(global_ipv4(), out)
        self.assertNotIn("fe80::", out)
        self.assertNotIn(a_mac(), out)
        self.assertIn("inet <ipv4> brd", out)
        self.assertIn("inet6 <ipv6> scope link", out)
        self.assertIn("ff:ff:ff:ff:ff:ff", out)
        self.assertIn("127.0.0.1:41000", out)
        self.assertGreaterEqual(counts.get("ipv4", 0), 1)
        self.assertEqual(counts.get("ipv6"), 1)
        self.assertEqual(counts.get("mac"), 1)
        # R12d and R16b: the residual search reports to the terminal, writes nothing
        with tempfile.TemporaryDirectory() as tmp:
            outdir = Path(tmp)
            (outdir / "x.txt").write_text(out)
            before = sorted(p.name for p in outdir.iterdir())
            printed: list[str] = []
            totals = bench.print_residuals(outdir, LOGIN, HOST, printed.append)
            self.assertEqual(sorted(p.name for p in outdir.iterdir()), before)
            self.assertEqual(totals, {"login": 3, "host": 0})
            hits = [ln for ln in printed if ": login: " in ln]
            self.assertEqual(len(hits), 3)

    def test_redaction_keeps_log_times_and_conformance_versions(self) -> None:
        # A14a: lines as the box printed them (run/cpu/ctl-moe/kap, run/cpu/swap,
        # run/cpu/fast/ppl, run/vulkaninfo); each time field and version parses as an IPv4
        # address, except where a comment says otherwise
        kept_lines = [
            # the time field at the start of a line
            "0.13.199.190 I slot get_availabl: id  0 | task -1 | selected slot by LCP "
            "similarity, f_sim_best = 0.111 (> 0.100 thold), f_keep = 0.111",
            # after a "[<pid>] " prefix at the start of a line (router mode)
            "[54787] 0.18.117.181 I srv  server_run_i: model loaded",
            "[54787] 0.18.117.191 I srv  server_on_li: listening on http://127.0.0.1:54787",
            # directly after "ETA ": the line as printed (its time field does not parse), and the
            # same line with the time field's last two groups changed so that it parses
            "0.51.082.100 I perplexity: 39.25 seconds per pass - ETA 2.48.505.981 I Final "
            "estimate: PPL = 7.1566 +/- 0.28198",
            "0.51.082.100 I perplexity: 39.25 seconds per pass - ETA 2.48.205.181 I Final "
            "estimate: PPL = 7.1566 +/- 0.28198",
            # vulkaninfo's conformanceVersion lines
            "\tconformanceVersion = 1.4.0.0",
            "\tconformanceVersion = 1.3.1.1",
        ]
        for line in kept_lines[:2] + kept_lines[4:]:
            parsed = [bench._address(m.group("addr")) for m in bench.IPV4_RE.finditer(line)]
            self.assertTrue(any(a and not a.is_loopback for a in parsed), line)
        replaced_lines = [
            # an address in running text is still replaced
            f"the box answered from {global_ipv4()} at 10:00",
            # a time-shaped token in another position is an address like any other
            "peer 1.23.100.200 I said",
            f"0.13.199.190 I srv  log: peer {global_ipv4()} I ok",
            # a conformanceVersion line with more after the value is not the form
            "\tconformanceVersion = 1.4.0.0 and more",
        ]
        text = "\n".join(kept_lines + replaced_lines) + "\n"
        out, counts = bench.redact(text, LOGIN, HOST)
        lines = out.splitlines()
        self.assertEqual(lines[: len(kept_lines)], kept_lines)
        self.assertEqual(
            lines[len(kept_lines) :],
            [
                "the box answered from <ipv4> at 10:00",
                "peer <ipv4> I said",
                "0.13.199.190 I srv  log: peer <ipv4> I ok",
                "\tconformanceVersion = <ipv4> and more",
            ],
        )
        self.assertEqual(counts.get("ipv4"), 4)

    def test_redaction_disk_ids(self) -> None:
        # A15a: the three forms, with made-up values; device names, mount points, comment lines
        # and vulkaninfo's UUID lines stay
        dm = "LVM-" + "example0" * 8
        part = "12345678-abcd-4ef0-8123-0123456789ab"
        fat = "1A2B-3C4D"
        fstab = (
            "# device; this may be used with UUID= as a more robust way to name devices\n"
            "# / was on /dev/ubuntu-vg/ubuntu-lv during curtin installation\n"
            f"/dev/disk/by-id/dm-uuid-{dm} / ext4 defaults 0 1\n"
            "# /boot was on /dev/nvme0n1p2 during curtin installation\n"
            f"/dev/disk/by-uuid/{part} /boot ext4 defaults 0 1\n"
            f"/dev/disk/by-uuid/{fat} /boot/efi vfat defaults 0 1\n"
            f"UUID={part} /data ext4 defaults 0 2\n"
            "/swap.img\tnone\tswap\tsw\t0\t0\n"
        )
        text, counts = bench.redact(fstab, "installer", "symbiont")
        for value in (dm, part, fat):
            self.assertNotIn(value, text)
        self.assertIn("/dev/disk/by-id/dm-uuid-<id> / ext4 defaults 0 1\n", text)
        self.assertIn("/dev/disk/by-uuid/<uuid> /boot ext4 defaults 0 1\n", text)
        self.assertIn("/dev/disk/by-uuid/<uuid> /boot/efi vfat defaults 0 1\n", text)
        self.assertIn("UUID=<uuid> /data ext4 defaults 0 2\n", text)
        self.assertIn("may be used with UUID= as a more robust way", text)
        self.assertIn("# /boot was on /dev/nvme0n1p2 during curtin installation\n", text)
        self.assertIn("/swap.img\tnone\tswap\tsw\t0\t0\n", text)
        self.assertEqual(counts, {"disk_id": 4})
        vulkan = (
            f"\tdeviceUUID         = {part.replace('-', '')}\n"
            f"\tdriverUUID         = {part}\n"
            f"\tdeviceUUID={part}\n"
        )
        self.assertEqual(bench.redact(vulkan, "installer", "symbiont"), (vulkan, {}))

    def test_redact_again_from_the_originals(self) -> None:
        # R12d with A14a: the current rule applied to the fetched original, bytes kept as fetched
        original = (
            "(Reading database ... \r(Reading database ... 5%\r\n"
            "[54787] 0.18.117.181 I srv  server_run_i: model loaded\n"
            f"peer {global_ipv4()}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            out, fetched = Path(tmp) / "out", Path(tmp) / "fetched"
            out.mkdir()
            (fetched / "run-cpu-swap" / "1").mkdir(parents=True)
            (fetched / "run-cpu-swap" / "1" / "stderr").write_bytes(original.encode())
            name = write(
                out,
                "run/cpu/swap",
                "stderr.txt",
                "old form\n",
                fetched_original="run-cpu-swap/1/stderr",
            )
            self.assertEqual(bench.redact_again(out, fetched, LOGIN, HOST), 1)
            data = (out / name).read_bytes()
            self.assertEqual(
                data.decode(),
                original.replace(global_ipv4(), "<ipv4>"),
            )
            meta = bench.read_sidecar(out, name)
            self.assertEqual(meta["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual((meta["bytes"], meta["redactions"]), (len(data), {"ipv4": 1}))

    def test_key_tail_redacted(self) -> None:
        # A12f: a made-up key's last four characters, as llama-server prints them at -lv 4
        log = (
            "0.00.011.1 T srv  start: api_keys: ****Zq7x\n"
            "[37021] 0.00.012.2 T srv  start: api_keys: ****Zq7x\n"
            "0.00.013.3 T srv  start: api_keys: 2 keys loaded\n"
        )
        text, counts = bench.redact(log, "installer", "symbiont")
        self.assertNotIn("Zq7x", text)
        self.assertEqual(text.count("api_keys: ****<key-tail>\n"), 2)
        self.assertIn("api_keys: 2 keys loaded", text)
        self.assertEqual(counts.get("key_tail"), 2)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(out, "run/vulkan/swap", "stderr.txt", text)
            self.assertEqual(bench.key_tail_lines(out), (3, []))
            write(out, "run/vulkan/fast/serve", "stderr.txt", log)
            count, other = bench.key_tail_lines(out)
            self.assertEqual((count, len(other)), (6, 2))

    def test_exec_notes(self) -> None:
        # A14e: the base file's size and sha256 and an env prefix's variables in the meta file
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "fast.kld"
            base.write_bytes(b"_logits_" + bytes(100))
            argv = ["env", "GGML_VK_DISABLE_F16=1", "/b/llama-perplexity", "-m", "/m.gguf"]
            argv += ["-c", "512", "--kl-divergence-base", str(base), "--kl-divergence"]
            notes = bench.exec_notes(argv)
            self.assertEqual(notes["env_set"], {"GGML_VK_DISABLE_F16": "1"})
            self.assertEqual(
                notes["kld_base"],
                {
                    "path": str(base),
                    "bytes": 108,
                    "sha256": hashlib.sha256(base.read_bytes()).hexdigest(),
                },
            )
            gone = bench.exec_notes(["/b/llama-perplexity", "--kl-divergence-base", tmp + "/x"])
            self.assertEqual(gone, {"kld_base": {"path": tmp + "/x", "missing": True}})
            self.assertEqual(bench.exec_notes(["/b/llama-bench", "-m", "/m.gguf"]), {})

    def test_api_key_never_written(self) -> None:
        key = "example-not-a-secret-key"
        self.assertNotEqual(bench.wrong_key(key), key)
        with tempfile.TemporaryDirectory() as tmp:
            keyfile = Path(tmp) / "api-key"
            keyfile.write_text(key + "\n")
            original = bench.box_serve
            try:
                bench.box_serve = lambda args, k: {"echo": k}
                with self.assertRaises(RuntimeError):
                    bench.box_main(
                        ["serve", "--server", "s", "--model", "m", "--key-file", str(keyfile)]
                    )
                bench.box_serve = lambda args, k: {"answers": []}
                buffer = io.StringIO()
                stdout, sys.stdout = sys.stdout, buffer
                try:
                    self.assertEqual(
                        bench.box_main(
                            ["serve", "--server", "s", "--model", "m", "--key-file", str(keyfile)]
                        ),
                        0,
                    )
                finally:
                    sys.stdout = stdout
                self.assertNotIn(key, buffer.getvalue())
            finally:
                bench.box_serve = original

    def test_hostname_never_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            b = new_bench(Path(tmp), box)
            self.assertEqual(b.run(only="probe/id"), 0)
            self.assertEqual(new_bench(Path(tmp), box).run(only="probe/hostname"), 0)
            out = Path(tmp) / "out"
            self.assertFalse([p for p in out.iterdir() if "hostname" in p.name])
            id_file = [p for p in out.iterdir() if p.name.endswith("probe-id.txt")][0]
            self.assertNotIn(f"({LOGIN})", id_file.read_text())  # learned before it is written
            self.assertIn("uid=1000(<login>)", id_file.read_text())
            log = (out / "commands.jsonl").read_text()
            entry = [json.loads(ln) for ln in log.splitlines() if '"probe/hostname"' in ln][-1]
            self.assertEqual(entry["files"], {})
            self.assertEqual(entry["exit"], 0)
            for path in out.iterdir():
                self.assertNotRegex(path.read_text(), rf"\b{HOST}\b(?!-)", path.name)
            state = json.loads((Path(tmp) / "fetched" / "state.json").read_text())
            self.assertEqual(state["values"]["HOST"], HOST)
            command = new_bench(Path(tmp), box).record_command(bench.step("vol/chown"), 1)
            self.assertIn("@USER@", command)

    def test_local_outputs_carry_no_qube_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            qube = Path(tmp) / "qube"
            qube.mkdir()
            names = [bench.ARCHIVES[b][0] for b in bench.BACKENDS]
            for name in names:
                (qube / name).write_bytes(b"x")
            box = FakeBox(probe_outputs())
            argv = ("sha256sum", *sorted(names))
            box.outputs[argv] = Result(
                0,
                "".join(
                    f"abc  /home/someone/symbiont-archive/llama-b12359/{n}\n" for n in names
                ).encode(),
            )
            b = new_bench(Path(tmp), box)
            self.assertEqual(b.run(only="qube/sha-archives"), 0)
            local = [c for c in box.calls if c[0][0] == "sha256sum"][0]
            self.assertEqual(local[1], str(qube))
            self.assertEqual(local[0][1:], sorted(names))
            written = [
                p for p in (Path(tmp) / "out").iterdir() if p.name.endswith("qube-sha-archives.txt")
            ][0]
            text = written.read_text()
            self.assertNotIn("/home/someone", text)
            self.assertIn("~/symbiont-archive/llama-b12359/", text)


class JudgeTest(unittest.TestCase):
    ANSWERS = {
        1: "Paris",
        2: "56",
        3: "Au",
        4: "366",
        5: "Jupiter.",
        6: "100",
        7: "**Shakespeare**",
        8: "12",
        9: "Dog",
        10: "1945",
    }

    def test_judge_accepts_expected_answers(self) -> None:
        for pid, _prompt, expected in bench.PROMPTS:
            self.assertEqual(bench.judge(self.ANSWERS[pid], expected), (True, "pass"), pid)
        self.assertTrue(bench.judge("The capital of France is Paris.", bench.PROMPTS[0][2])[0])

    def test_judge_rejects_wrong_empty_long(self) -> None:
        self.assertEqual(bench.judge("Lyon", r"\bparis\b"), (False, "expected content missing"))
        self.assertEqual(bench.judge("", r"\bparis\b"), (False, "no final answer"))
        self.assertEqual(bench.judge(None, r"\bparis\b"), (False, "no final answer"))
        self.assertFalse(bench.judge("paris " * 60, r"\bparis\b")[0])
        self.assertFalse(bench.judge("560", r"\b56\b")[0])
        self.assertFalse(bench.judge("1944", r"\b1945\b")[0])

    def test_judge_ignores_reasoning(self) -> None:
        # Only message.content is judged: the reasoning text is never passed in.
        message = {"content": "Paris", "reasoning_content": "Lyon? No."}
        self.assertTrue(bench.judge(message["content"], r"\bparis\b")[0])
        message = {"content": "", "reasoning_content": "The answer is Paris."}
        self.assertEqual(bench.judge(message["content"], r"\bparis\b"), (False, "no final answer"))


class ReportTest(unittest.TestCase):
    def build(self, out: Path, vulkan_ppl: float = 6.05, sycl_tg: float | None = None) -> None:
        write(
            out,
            "probe/versions",
            "txt",
            "7.0.0-43-generic\nmesa-vulkan-drivers 25.2.8-0ubuntu0.24.04.5\n",
        )
        write(out, "run/cpu/fast/bench-fa0", "json", bench_json("cpu", 5.0))
        write(out, "run/cpu/fast/bench-fa1", "json", bench_json("cpu", 5.5))
        write(out, "run/vulkan/fast/bench-fa0", "json", bench_json("vulkan", 20.0))
        write(out, "run/vulkan/fast/bench-fa1", "json", fixture("llama_bench.json"))
        for model in ("fast", "dense"):
            write(out, f"run/cpu/{model}/ppl", "txt", ppl_text(6.0))
            write(out, f"run/vulkan/{model}/ppl", "txt", ppl_text(vulkan_ppl))
            write(out, f"run/cpu/{model}/serve", "json", serve_json())
            write(out, f"run/vulkan/{model}/serve", "json", serve_json())
            for kind in ("ppl", "serve"):
                write(out, f"run/vulkan/{model}/{kind}", "stderr.txt", ARC_LINE)
        if sycl_tg is not None:
            write(out, "run/sycl16/fast/bench-fa0", "json", bench_json("sycl16", sycl_tg))
            for model in ("fast", "dense"):
                write(out, f"run/sycl16/{model}/ppl", "txt", ppl_text(6.01))
                write(out, f"run/sycl16/{model}/serve", "json", serve_json())
                for kind in ("ppl", "serve"):
                    write(out, f"run/sycl16/{model}/{kind}", "stderr.txt", ARC_LINE)

    def test_report_from_fixtures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            text = bench.report_text(out)
            self.assertNotIn("—", text)
            fixture_cells = json.loads(fixture("llama_bench.json"))
            for cell in fixture_cells:
                self.assertIn(f"{cell['avg_ts']:.2f} ± {cell['stddev_ts']:.2f}", text)
            self.assertIn("fast (Q4_K_M)", text)
            self.assertIn("2026-11-19_run-vulkan-fast-bench-fa1.json", text)
            self.assertRegex(
                text,
                r"\| vulkan \| fast \(Q4_K_M\) \| 6\.0500 ± 0\.0500 \| 0\.833 "
                r"\| 10 of 10 \| pass \|",
            )
            # every table row has as many cells as its header (no pipe inside a cell)
            blocks = re.split(r"\n\n", text)
            for block in blocks:
                rows = [ln for ln in block.splitlines() if ln.startswith("|")]
                if rows:
                    header = len(rows[0].split("|"))
                    for row in rows:
                        self.assertEqual(len(row.split("|")), header, row)

    def test_attempt_without_device_line_is_not_counted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            label = "run/vulkan/fast/ppl"
            old = bench.step(label).command.replace(" -lv 4", "")  # as attempt 1 on the box ran
            write(out, label, "txt", ppl_text(9.0), attempt=2, command=old)
            write(
                out, label, "stderr.txt", "0.06.057.035 I perplexity: ..\n", attempt=2, command=old
            )
            verdict = bench.correctness_table(out)[("vulkan", "fast")]
            self.assertEqual(verdict["verdict"], "not valid")
            self.assertIn("R4: run/vulkan/fast/ppl attempt 2", verdict["reason"])
            write(out, label, "txt", ppl_text(6.05), attempt=3, command=bench.step(label).command)
            write(out, label, "stderr.txt", ARC_LINE, attempt=3, command=bench.step(label).command)
            self.assertEqual(bench.correctness_table(out)[("vulkan", "fast")]["verdict"], "pass")
            text = bench.report_text(out)
            self.assertRegex(
                text, r"\| run/vulkan/fast/ppl \| 2 \| 3 \| not valid: no 'using device' line"
            )
            self.assertRegex(text, r"\| run/vulkan/fast/ppl \| 3 \| 4 \| valid \|")
            self.assertIn("vulkan: verbosity 3:", text)

    def test_device_total_per_load(self) -> None:
        load = bench.parse_loads(
            "0.01.1 I llama  load_tensors: offloaded 41/41 layers to GPU\n"
            "0.01.2 I llama  load_tensors:      Vulkan0 model buffer size = 19307.78 MiB\n"
            "0.01.3 I llama  load_tensors:  Vulkan_Host model buffer size =   272.81 MiB\n"
            "0.01.4 I llama  llama_kv_cache:    Vulkan0 KV buffer size =   160.00 MiB\n"
            "0.01.5 I llama  sched_reserve:    Vulkan0 compute buffer size =    84.02 MiB\n"
            "0.01.6 I llama  sched_reserve: Vulkan_Host compute buffer size =    24.04 MiB\n"
        )[0]
        self.assertAlmostEqual(bench.device_total_mib(load), 19551.80)
        self.assertIsNone(bench.device_total_mib({"buffers": []}))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            log = (
                "0.01.2 I llama  load_tensors:      Vulkan0 model buffer size =  1000.00 MiB\n"
                "0.01.4 I llama  llama_kv_cache:    Vulkan0 KV buffer size =   100.50 MiB\n"
                + ARC_LINE
            )
            write(out, "run/vulkan/fast/ppl", "stderr.txt", log, attempt=2)
            write(out, "run/vulkan/fast/ppl", "txt", ppl_text(6.05), attempt=2)
            text = bench.report_text(out)
            self.assertIn("| device total (MiB) | raw file |", text)
            self.assertIn(
                "| n/a | 1100.50 | `2026-11-19_run-vulkan-fast-ppl.a2.stderr.txt` |", text
            )

    def test_support_attempts_named_with_their_backend(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            st = bench.step("run/support/vision")
            res = json.dumps({"answers": [], "starts": [{"kind": "single"}], "memory": {}})
            for attempt, fav in ((1, "cpu"), (2, "vulkan")):
                command = bench.render(st, {"USER": "installer", "FAV": fav}, keep=("USER",))
                write(out, st.label, "json", res, attempt=attempt, command=command)
            text = bench.report_text(out)
            self.assertIn("run/support/vision (attempt 1, cpu)", text)
            self.assertIn("run/support/vision (attempt 2, vulkan)", text)
            self.assertIn(
                "| run/support/vision | 1 | cpu | not judged (cpu) | n/a | no answer |", text
            )
            res = json.dumps(
                {"answers": [{"id": 1, "content": "Paris", "pass": True, "why": "pass"}]}
            )
            for attempt, fav in ((3, "cpu"), (4, "vulkan")):
                command = bench.render(st, {"USER": "installer", "FAV": fav}, keep=("USER",))
                write(out, st.label, "json", res, attempt=attempt, command=command)
            write(out, st.label, "stderr.txt", ARC_LINE, attempt=4, command=command)
            text = bench.report_text(out)
            self.assertIn(
                "## Support checks of the manifest candidates (text only, no mmproj)", text
            )
            self.assertIn(
                "| run/support/vision | 3 | cpu | not judged (cpu) | 1 | 'Paris' | pass |", text
            )
            self.assertIn("| run/support/vision | 4 | vulkan | valid | 1 | 'Paris' | pass |", text)
            self.assertIn("| run/support/vision | 2 | vulkan | not valid: no 'using device'", text)

    def test_variants_are_counted_for_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            before = bench.correctness_table(out)[("vulkan", "fast")]["verdict"]
            fav = bench.favoured_backend(out)[0]
            label = "run/vulkan/fast/ppl-fa0"
            write(out, label, "txt", ppl_text(9.0), command=bench.step(label).command)
            log = "0.05.8 I llama_context: flash_attn            = disabled\n" + ARC_LINE
            write(out, label, "stderr.txt", log, command=bench.step(label).command)
            self.assertEqual(bench.correctness_table(out)[("vulkan", "fast")]["verdict"], before)
            self.assertEqual(bench.favoured_backend(out)[0], fav)
            text = bench.report_text(out)
            self.assertIn("## Perplexity variants, reported only (A13b)", text)
            self.assertRegex(
                text,
                r"\| run/vulkan/fast/ppl-fa0 \| 1 \| `-fa off -ngl 99 -lv 4` \| requested "
                r"disabled \| valid \| 9\.0000 ± 0\.0500 \| 6\.0000 \| 50\.000 \|",
            )
            self.assertRegex(
                text,
                r"\| run/vulkan/fast/ppl-fa0 \| 1 \| 4 \| requested disabled .*"
                r"\| reported only \|",
            )

    def test_run_without_final_estimate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(
                out,
                "run/cpu/dense/ppl",
                "txt",
                "[1]666.7345,[2]1316.2657,\nFinal estimate: PPL = 1316.2657 +/- 9.00000\n",
            )
            label = "run/vulkan/dense/ppl"
            write(out, label, "txt", "4.40 minutes\n[1]22401.2931,[2]nan,\n", exit=0)
            log = (
                "0.00.705.300 I load_tensors: offloaded 61/61 layers to GPU\n"
                "0.06.475.175 I llama_context: flash_attn            = auto\n"
                "0.07.000.652 I resolve_fused_ops: Flash Attention enabled\n"
                "1.14.697.733 I perplexity: 66.20 seconds per pass - ETA 5.55.631.131 E Unexpected "
                "negative standard deviation of log(prob)\n" + ARC_LINE
            )
            write(out, label, "stderr.txt", log, exit=0)
            self.assertEqual(bench.flash_attention_state(log), "requested auto, enabled")
            self.assertEqual(bench.flash_attention_state("nothing"), "not named in the log")
            text = bench.report_text(out)
            self.assertIn("### run/vulkan/dense/ppl attempt 1: no final estimate", text)
            self.assertIn(
                "The run completed (exit code 0) and returned values that are not finite", text
            )
            self.assertIn("Layers offloaded: 61/61.", text)
            self.assertIn("`Unexpected negative standard deviation of log(prob)`", text)
            self.assertIn("| 1 | 22401.2931 | 666.7345 |", text)
            self.assertIn("| 2 | nan | 1316.2657 |", text)
            self.assertIn(
                "| no final estimate | yes |", text
            )  # the counted attempt, read as incomplete

    def test_perplexity_names_the_estimate_file(self) -> None:
        # A14b: at the tag the chunk values stand in stdout, the final estimate and its error in
        # stderr; the report names both files beside the value
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            label = "run/cpu/fast/ppl"
            chunks = write(out, label, "txt", "[1]5.0000,[2]6.0000,\n", attempt=2)
            estimate = write(
                out,
                label,
                "stderr.txt",
                "0.51.082.100 I perplexity: 39.25 seconds per pass - ETA 2.48.505.981 I Final "
                "estimate: PPL = 6.0000 +/- 0.05000\n",
                attempt=2,
            )
            res = bench.ppl_result(out, bench.outputs_by_step(out), label)
            self.assertEqual((res["raw_file"], res["estimate_file"]), (chunks, estimate))
            pair = f"chunk values `{chunks}`; final estimate and error `{estimate}`"
            text = bench.report_text(out)
            self.assertRegex(
                text, rf"\| run/cpu/fast/ppl \| 2 \| 3 \| .* \| yes \| {re.escape(pair)} \|"
            )
            self.assertRegex(
                text, rf"\| cpu \| fast \(Q4_K_M\) \| 6\.0000 ± 0\.0500 \| .*{re.escape(pair)} \|"
            )
            # where stdout holds the estimate too, the one file is named once
            self.assertEqual(
                bench.ppl_files({"raw_file": "a.txt", "estimate_file": "a.txt"}), "`a.txt`"
            )

    def test_parse_kl_divergence(self) -> None:
        found = bench.parse_kl_divergence(kld_text())
        self.assertEqual(found["mean_ppl_q"], (7.1694, 0.2823))
        self.assertEqual(found["mean_ppl_base"], (7.1566, 0.28198))
        self.assertEqual(found["cor_ln_ppl"], 99.42)
        self.assertEqual(found["mean_ln_ratio"], (0.001787, 0.000985))
        self.assertEqual(found["mean_kld"], (0.012345, 0.000456))
        self.assertEqual(found["max_kld"], 1.234567)
        self.assertEqual(found["p999_kld"], 0.456789)
        self.assertEqual(found["median_kld"], 0.004321)
        self.assertEqual(found["rms_dp"], (3.456, 0.078))
        self.assertEqual(found["same_top_p"], (93.21, 0.389))
        self.assertTrue(found["finite"])
        self.assertIsNone(bench.parse_kl_divergence("   1       nan ±       nan\n\n"))
        odd = bench.parse_kl_divergence(kld_text().replace("  0.012345 ±", "       nan ±"))
        self.assertFalse(odd["finite"])
        self.assertEqual(
            bench.parse_n_seq(
                "0.00.1 I kl_divergence: computing over 16 chunks, n_ctx=512, batch_size=2048, "
                "n_seq=4\n"
            ),
            4,
        )
        self.assertIsNone(bench.parse_n_seq("nothing"))

    def test_parse_kl_divergence_fixture(self) -> None:
        text = fixture("kl_divergence.txt")
        # an independent read: every "name: value" line of the statistics blocks
        lines = {
            " ".join(ln.split(":", 1)[0].split()): ln.split(":", 1)[1]
            for ln in text.splitlines()
            if ":" in ln
        }

        def nums(name: str) -> tuple[float, ...]:
            return tuple(float(x.replace("%", "")) for x in lines[name].split("±"))

        found = bench.parse_kl_divergence(text)
        self.assertEqual(found["mean_ppl_q"], nums("Mean PPL(Q)"))
        self.assertEqual(found["mean_ppl_base"], nums("Mean PPL(base)"))
        self.assertEqual(found["cor_ln_ppl"], nums("Cor(ln(PPL(Q)), ln(PPL(base)))")[0])
        self.assertEqual(found["mean_ln_ratio"], nums("Mean ln(PPL(Q)/PPL(base))"))
        self.assertEqual(found["mean_kld"], nums("Mean KLD"))
        self.assertEqual(found["max_kld"], nums("Maximum KLD")[0])
        self.assertEqual(found["p999_kld"], nums("99.9% KLD")[0])
        self.assertEqual(found["median_kld"], nums("Median KLD")[0])
        self.assertEqual(found["rms_dp"], nums("RMS Δp"))
        self.assertEqual(found["same_top_p"], nums("Same top p"))
        self.assertTrue(found["finite"])

    def test_a14_steps_count_for_nothing(self) -> None:
        # A14: the new cells change no verdict, no reading of the rule and no counted value
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            before = (bench.correctness_table(out), bench.favoured_backend(out))
            write(out, "run/cpu/fast/ppl-base", "stderr.txt", ppl_text(9.0))
            write(out, "run/vulkan/fast/kld", "txt", kld_text())
            write(out, "run/vulkan/fast/kld", "stderr.txt", ARC_LINE)
            write(out, "run/vulkan/fast/bench-f32", "json", bench_json("vulkan", tg=99.0))
            write(out, "run/cpu/dense/bench-t14", "json", bench_json("cpu", tg=99.0))
            write(out, "run/vulkan/deep-alt/kap", "json", serve_json(passing=3))
            self.assertEqual((bench.correctness_table(out), bench.favoured_backend(out)), before)
            runs = {r["label"]: r for r in bench.ppl_attempts(out)}
            self.assertFalse(runs["run/cpu/fast/ppl-base"]["counted"])
            self.assertTrue(bench.reported_only("run/cpu/fast/ppl-base"))
            self.assertRegex(
                bench.report_text(out), r"\| run/cpu/fast/ppl-base \| 1 \| .* \| reported only \|"
            )

    def test_a14_report_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            write(
                out,
                "probe/fstab",
                "txt",
                "# /srv/symbiont-bench in a comment\n/swap.img none swap sw 0 0\n",
            )
            base_meta = json.dumps(
                {"kld_base": {"path": "/b/kld/fast.kld", "bytes": 2048, "sha256": "ab" * 32}}
            )
            write(out, "run/cpu/fast/ppl-base", "txt", "[1]5.0000,[2]6.0000,\n")
            est = write(
                out,
                "run/cpu/fast/ppl-base",
                "stderr.txt",
                "0.00.1 I perplexity: calculating perplexity over 16 chunks, n_ctx=512, "
                "batch_size=2048, n_seq=4\n0.51.0 I perplexity: 39.25 seconds per pass - ETA "
                "2.48.505.981 I Final estimate: PPL = 6.0000 +/- 0.05000\n",
            )
            write(out, "run/cpu/fast/ppl-base", "meta.json", base_meta)
            seq = (
                "0.00.2 I kl_divergence: computing over 16 chunks, n_ctx=512, batch_size=512, "
                "n_seq=1\n"
            )
            for label, text, log, env in (
                ("run/cpu/fast/kld-self", kld_text("0.000000", "100.000"), seq, {}),
                ("run/vulkan/fast/kld-b512", kld_text(), seq + ARC_LINE, {}),
                (
                    "run/vulkan/fast/kld-f32-b512",
                    kld_text().replace("  0.012345 ±", "       nan ±"),
                    seq + ARC_LINE,
                    {"GGML_VK_DISABLE_F16": "1"},
                ),
                (
                    "run/vulkan/dense/kld",
                    "   5       nan ±       nan\n",
                    ARC_LINE + "1.14.6 E kl_divergence: something went wrong\n",
                    {},
                ),
            ):
                write(out, label, "txt", text, exit=0)
                write(out, label, "stderr.txt", log, exit=0)
                box = {"kld_base": {"sha256": "ab" * 32}, "env_set": env}
                write(out, label, "meta.json", json.dumps(box))
            write(
                out,
                "run/vulkan/fast/bench-f32",
                "json",
                bench_json("vulkan", tg=12.0, depth=(0,)),
            )
            write(
                out,
                "run/vulkan/fast/bench-f32",
                "stderr.txt",
                "ggml_vulkan: 0 = Intel(R) Arc(tm) Graphics (MTL) (Intel open-source Mesa driver) "
                "| uma: 1 | rebar: 1 | fp16: 0 | bf16: 0\n",
            )
            write(
                out,
                "run/vulkan/fast/bench-f32",
                "meta.json",
                json.dumps({"env_set": {"GGML_VK_DISABLE_F16": "1"}}),
            )
            write(
                out,
                "run/cpu/moe/bench-t14",
                "json",
                bench_json("cpu", tg=11.0, depth=(0,), threads=14),
            )
            write(out, "run/cpu/moe/bench-fa1", "json", bench_json("cpu", tg=10.0, depth=(0,)))
            ngl0 = json.loads(bench_json("vulkan", tg=10.5, depth=(0,), threads=14))
            for cell in ngl0:
                cell["n_gpu_layers"] = 0
            write(out, "run/vulkan/moe/bench-ngl0", "json", json.dumps(ngl0))
            write(
                out,
                "run/vulkan/moe/bench-ngl0",
                "stderr.txt",
                "ggml_vulkan: Found 1 Vulkan devices:\nload_backend: loaded Vulkan backend\n",
            )
            write(
                out,
                "run/vulkan/deep-alt/bench-fa1",
                "json",
                bench_json("vulkan", tg=3.0, depth=(0,)),
            )
            write(out, "run/vulkan/deep-alt/kap", "json", serve_json(passing=9))
            write(out, "run/vulkan/deep-alt/kap", "stderr.txt", ARC_LINE)
            text = bench.report_text(out)
            self.assertIn("no entry names the volume symbiont-bench", text)
            self.assertRegex(
                text,
                r"\| run/cpu/fast/ppl-base \| 1 \| 4 \| 6\.0000 ± 0\.0500 \| chunk values .*"
                rf"final estimate and error `{re.escape(est)}` \| 6\.0000 ± 0\.0500 \| .* "
                rf"\| 2048 \| `{'ab' * 32}` \|",
            )
            self.assertRegex(
                text,
                r"\| run/vulkan/fast/kld-b512 \| 1 \| valid \| 1 \| not named in the log \| none "
                r"\| 7\.169400 ± 0\.282300 \| 7\.156600 ± 0\.281980 \| 99\.42% \| 0\.001787 ± "
                r"0\.000985 \| 0\.012345 ± 0\.000456 \| 1\.234567 \| 0\.456789 \| 0\.004321 \| "
                r"3\.456 ± 0\.078 % \| 93\.210 ± 0\.389 % \| as written \|",
            )
            self.assertRegex(text, r"\| run/cpu/fast/kld-self \| 1 \| not judged \(cpu\) \|")
            self.assertIn("| GGML_VK_DISABLE_F16=1 | 7.169400", text)
            self.assertIn(
                "### run/vulkan/fast/kld-f32-b512 attempt 1: values that are not finite", text
            )
            self.assertIn("### run/vulkan/dense/kld attempt 1: no statistics block", text)
            self.assertIn("the chunk table's last row: `5       nan ±       nan`", text)
            self.assertIn("reads `fp16: 0`", text)
            self.assertIn("`GGML_VK_DISABLE_F16=1`", text)
            self.assertRegex(
                text,
                r"\| moe \(MXFP4\) \| tg128 \| 11\.00 ± 0\.11 \| 14 \| .* "
                r"\| 10\.00 ± 0\.10 \| 4 \| .* \| 10\.0 \|",
            )
            self.assertRegex(text, r"\| tg128 \| 10\.50 ± 0\.10 \| Vulkan \| .* \| 0 \| 14 \|")
            self.assertIn("ggml_vulkan: Found 1 Vulkan devices:", text)
            self.assertIn("The log names no count of offloaded layers.", text)
            self.assertRegex(text, r"\| vulkan \| on \| tg128 \| 3\.00 ± 0\.03 \| .* \| valid \|")
            self.assertIn("| run/vulkan/deep-alt/kap | valid | 9 of 10 | 10 |", text)
            self.assertNotIn("—", text)
            for block in re.split(r"\n\n", text):
                rows = [ln for ln in block.splitlines() if ln.startswith("|")]
                for row in rows:
                    self.assertEqual(len(row.split("|")), len(rows[0].split("|")), row)

    def test_a15_devnone_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            devnone = json.loads(bench_json("cpu", tg=8.0, depth=(0,), threads=14))
            for cell in devnone:
                cell.update(backends="Vulkan", devices="none")
            log = (
                "ggml_vulkan: Found 1 Vulkan devices:\n"
                "load_backend: loaded Vulkan backend from /srv/symbiont-bench/bin/vulkan/x.so\n"
                "build: 12359 (b1b770d9) with GNU 13.3.0 for Linux x86_64\n"
            )
            for model in ("moe", "fast"):
                write(out, f"run/vulkan/{model}/bench-devnone", "json", json.dumps(devnone))
                write(out, f"run/vulkan/{model}/bench-devnone", "stderr.txt", log)
            write(
                out,
                "run/cpu/moe/bench-t14",
                "json",
                bench_json("cpu", tg=11.0, depth=(0,), threads=14),
            )
            ngl0 = json.loads(bench_json("vulkan", tg=0.5, depth=(0,), threads=14))
            write(out, "run/vulkan/moe/bench-ngl0", "json", json.dumps(ngl0))
            sweep = json.loads(bench_json("cpu", tg=12.0, depth=(0,), threads=14))
            off = [dict(c, flash_attn=False, avg_ts=c["avg_ts"] / 2) for c in sweep]
            other = [dict(c, n_threads=8, avg_ts=c["avg_ts"] / 3) for c in sweep]
            write(out, "run/cpu/fast/threads", "json", json.dumps(sweep + off + other))
            text = bench.report_text(out)
            self.assertIn("## The Vulkan archive with no device (A15c), reported only", text)
            self.assertRegex(
                text,
                r"\| moe \(MXFP4\) \| tg128 \| 8\.00 ± 0\.08 \| Vulkan \| .* \| none \| "
                r".* \| 14 \| .* \| 11\.00 ± 0\.11 \| .* \| 0\.50 ± 0\.01 \| .* \|",
            )
            self.assertRegex(
                text,
                r"\| fast \(Q4_K_M\) \| tg128 \| 8\.00 ± 0\.08 \| .* \| 12\.00 ± 0\.12 \| "
                r".* \| n/a \(no such step\) \| n/a \|",
            )
            self.assertIn("What the log of `run/vulkan/fast/bench-devnone`", text)
            self.assertIn("ggml_vulkan: Found 1 Vulkan devices:", text)
            self.assertNotIn("build: 12359", text.split("(A15c)", 1)[1].split("\n## ", 1)[0])
            self.assertNotIn("—", text)

    def test_reruns_section_shows_both_runs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            label = "run/vulkan/moe/bench-ngl0"
            first = bench.output_name("2026-11-19", bench.step(label), "json", 1)
            second = bench.output_name("2026-11-19", bench.step(label), "json", 2)
            write(
                out,
                label,
                "json",
                bench_json("vulkan", tg=10.5, depth=(0,), threads=14),
                background={"units": ["fwupd-refresh.service"], "processes": []},
                rerun={"rerun_file": second, "within_first_spread": False},
            )
            write(
                out,
                label,
                "json",
                bench_json("vulkan", tg=11.5, depth=(0,), threads=14),
                attempt=2,
                rerun={"rerun_of": first, "within_first_spread": False},
            )
            ppl = "run/vulkan/moe/kld-f32-b512"
            ppl2 = bench.output_name("2026-11-19", bench.step(ppl), "txt", 2)
            write(
                out,
                ppl,
                "txt",
                "[1]5.0,\n",
                rerun={"rerun_file": ppl2, "within_first_spread": "not applicable"},
            )
            write(out, ppl, "txt", "[1]5.0,\n", attempt=2)
            text = bench.report_text(out)
            self.assertIn("## Reruns after background activity", text)
            self.assertRegex(
                text,
                rf"\| {label} \| on \| 0 \| tg128 \| 10\.50 ± 0\.\d+ \| fwupd-refresh\.service \| "
                rf"`{re.escape(first)}` \| 11\.50 ± 0\.\d+ \| none \| "
                rf"`{re.escape(second)}` \| no \|",
            )
            self.assertIn("KL divergence: `run/vulkan/moe/kld-f32-b512`.", text)
            self.assertNotIn("—", text)

    def test_fp32_trigger_counts_a_missing_estimate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out, sycl_tg=21.0)
            self.assertEqual(bench.sycl16_failed(out), [])
            write(out, "run/sycl16/dense/ppl", "txt", "[1]5.0,[2]nan,\n", attempt=2)
            write(out, "run/sycl16/dense/ppl", "stderr.txt", ARC_LINE, attempt=2)
            self.assertEqual(bench.sycl16_failed(out), ["dense"])

    def test_sycl_device_runs_in_the_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out)
            self.assertNotIn("## The SYCL leg's device runs (R13a)", bench.report_text(out))
            write(out, "probe/l0-versions", "txt", "libze1 1.16.1-1build1\n")
            write(out, "run/sycl16/devices", "stderr.txt", "Build with Macros:\n", exit=-11)
            label = "run/sycl16/devices-trace"
            trace = (
                "  4242:\tfind library=libze_loader.so.1 [0]; searching\n"
                "  4242:\t/lib/x86_64-linux-gnu/libze_loader.so.1: error: symbol lookup error: "
                "undefined symbol: zeInitDrivers (fatal)\n"
                "  4242:\t/lib/x86_64-linux-gnu/libze_loader.so.1: error: symbol lookup error: "
                "undefined symbol: zeInitDrivers (fatal)\n"
                "  4242:\t/lib/x86_64-linux-gnu/libze_intel_gpu.so.1: error: symbol lookup "
                "error: undefined symbol: zesGetDriverExpProcAddrTable (fatal)\n"
            )
            write(out, label, "stderr.txt", trace, exit=-11)
            write(
                out, "run/sycl16/devices", "stderr.txt", "Build with Macros:\n", attempt=2, exit=-11
            )
            self.assertEqual(
                bench.undefined_symbols(trace),
                {
                    "/lib/x86_64-linux-gnu/libze_loader.so.1": ["zeInitDrivers"],
                    "/lib/x86_64-linux-gnu/libze_intel_gpu.so.1": ["zesGetDriverExpProcAddrTable"],
                },
            )
            text = bench.report_text(out)
            self.assertIn("## The SYCL leg's device runs (R13a)", text)
            self.assertIn("| run/sycl16/devices | 1 | -11 | no |", text)
            self.assertIn("| run/sycl16/devices | 2 | -11 | no |", text)
            self.assertIn("| run/sycl16/devices-trace | 1 | -11 | not judged (the trace) |", text)
            self.assertIn(
                "Level Zero on the box (`probe/l0-versions`): `libze1 1.16.1-1build1`.", text
            )
            self.assertIn("Libraries the trace names as not found: none.", text)
            self.assertIn(
                "- `/lib/x86_64-linux-gnu/libze_loader.so.1`: 1, among them `zeInitDrivers`", text
            )

    def test_correctness_rule(self) -> None:
        def answers(n):
            return [{"id": p[0], "pass": p[0] <= n} for p in bench.PROMPTS]

        cpu = {"ppl": 6.0}
        self.assertEqual(
            bench.correctness("vulkan", cpu, {"ppl": 6.054}, answers(10), answers(10))["verdict"],
            "pass",
        )
        self.assertEqual(
            bench.correctness("vulkan", cpu, {"ppl": 6.09}, answers(10), answers(10))["verdict"],
            "fail",
        )
        self.assertEqual(
            bench.correctness("vulkan", cpu, {"ppl": 6.0}, answers(10), answers(9))["verdict"],
            "fail",
        )
        self.assertEqual(
            bench.correctness("vulkan", cpu, {"ppl": 6.0}, answers(9), answers(10))["verdict"],
            "not decided",
        )
        self.assertEqual(
            bench.correctness("cpu", cpu, cpu, answers(10), answers(10))["verdict"], "pass"
        )
        self.assertEqual(
            bench.correctness("vulkan", cpu, None, answers(10), answers(10))["verdict"],
            "incomplete",
        )
        self.assertEqual(
            bench.correctness("vulkan", None, None, answers(10), answers(10), with_ppl=False)[
                "verdict"
            ],
            "pass",
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(out, "run/cpu/fast/ppl", "txt", ppl_text(6.0))
            write(out, "run/vulkan/fast/ppl", "txt", ppl_text(6.0))
            write(out, "run/cpu/fast/serve", "json", serve_json(9, {10: "1944"}))
            write(out, "run/vulkan/fast/serve", "json", serve_json(9, {10: "1946"}))
            for kind in ("ppl", "serve"):
                write(out, f"run/vulkan/fast/{kind}", "stderr.txt", ARC_LINE)
            text = bench.report_text(out)
            self.assertIn("not decided", text)
            self.assertIn("| fast | 10 | vulkan | 1946 | 1944 |", text)

    def test_backend_rule_reading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out, sycl_tg=21.0)
            fav, detail = bench.favoured_backend(out)
            self.assertEqual(sorted(detail["candidates"]), ["cpu", "sycl16", "vulkan"])
            best_vk = max(
                c["avg_ts"]
                for c in json.loads(fixture("llama_bench.json"))
                + json.loads(bench_json("vulkan", 20.0))
                if c["n_gen"] and c["n_depth"] == 0
            )
            self.assertEqual(detail["tg128"]["vulkan"]["avg_ts"], best_vk)
            expected = "sycl16" if (21.0 - best_vk) / best_vk >= 0.10 else "vulkan"
            self.assertEqual(fav, expected)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out, sycl_tg=50.0)
            fav, detail = bench.favoured_backend(out)
            self.assertEqual(fav, "sycl16")
            self.assertGreater(detail["difference_pct"], 10.0)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.build(out, vulkan_ppl=7.0)
            fav, detail = bench.favoured_backend(out)
            self.assertNotIn("vulkan", detail["candidates"])
            self.assertEqual(fav, "cpu")

    def test_v2_size_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(
                out,
                "dl/ctl-moe",
                "json",
                json.dumps(
                    {"ok": True, "size": 18556686240, "repo": "ggml-org/Qwen3-30B-A3B-GGUF"}
                ),
            )
            write(
                out, "run/vulkan/ctl-moe/bench-fa1", "json", bench_json("vulkan", 25.0, depth=(0,))
            )
            text = bench.report_text(out)
            self.assertIn("ref_build_tps_moe_30b_a3b: 18 to 22 tok/s", text)
            self.assertIn("| 18556686240 | 18556699314 | -13074 |", text)

    def test_report_refuses_missing_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            (out / "orphan.txt").write_text("x")
            target = Path(tmp) / "report.md"
            self.assertEqual(bench.write_report(out, target), 3)
            self.assertFalse(target.exists())


class OrchestratorTest(unittest.TestCase):
    def test_resume_skips_done_steps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            self.assertEqual(new_bench(Path(tmp), box, through="probe/df-root").run(), 0)
            first = len(box.calls)
            self.assertEqual(
                new_bench(Path(tmp), box, through="probe/df-root", resume=True).run(), 0
            )
            self.assertEqual(box.ssh_commands()[first:], ["true"])  # only probe/connect, attempt 2

    def test_lost_connection_is_not_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            box.outputs["id"] = Result(255, b"", b"Connection reset")
            self.assertEqual(new_bench(Path(tmp), box, through="probe/df-root").run(), 5)
            out = Path(tmp) / "out"
            entry = [json.loads(ln) for ln in (out / "commands.jsonl").read_text().splitlines()][-1]
            self.assertEqual((entry["label"], entry["status"]), ("probe/id", "lost"))
            self.assertFalse([p for p in out.iterdir() if "probe-id" in p.name])

    def test_finished_unit_is_fetched_with_sidecars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(
                probe_outputs(), unit_stdout=b"deviceName = Intel(R) Arc(tm) Graphics (MTL)\n"
            )
            moment = dt.datetime(2026, 11, 19, 12, 0, tzinfo=dt.UTC)
            b = new_bench(Path(tmp), box, clock=lambda: moment)
            b.values.update(VALUES)
            self.assertEqual(b.run(only="run/vulkaninfo"), 0)
            out = Path(tmp) / "out"
            names = sorted(p.name for p in out.iterdir())
            self.assertEqual(names[0][:11], "2026-11-19_")
            for raw in bench.raw_files(out):
                self.assertTrue((out / (raw.name + bench.SIDECAR_SUFFIX)).exists(), raw.name)
            entry = new_bench(Path(tmp), box).log.last("run/vulkaninfo")
            self.assertEqual(entry["status"], "done")
            self.assertIn("stdout", entry["files"])
            started = [c for c in box.ssh_commands() if "systemd-run" in c]
            self.assertEqual(len(started), 1)

    def test_reboot_sent_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            b = new_bench(Path(tmp), box)
            for st in bench.STEPS:
                if st.label == "box/reboot":
                    break
                b.log.add(label=st.label, mark=st.mark, how=st.how, attempt=1, status="done")
            b.values.update(VALUES)
            b.save_state()
            self.assertEqual(b.run(), 4)
            reboots = [c for c in box.ssh_commands() if c == "sudo -n systemctl reboot"]
            self.assertEqual(len(reboots), 1)
            box.down = 1
            self.assertEqual(
                new_bench(Path(tmp), box, resume=True, through="probe/uname-hwe").run(), 4
            )
            box.outputs["uname -r"] = "7.0.0-43-generic\n"
            self.assertEqual(
                new_bench(Path(tmp), box, resume=True, through="probe/uname-hwe").run(), 0
            )
            reboots = [c for c in box.ssh_commands() if c == "sudo -n systemctl reboot"]
            self.assertEqual(len(reboots), 1)

    def test_checksum_mismatch_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = {"ok": False, "error": "size or sha256 does not match the published value"}
            box = FakeBox(probe_outputs(), unit_stdout=json.dumps(result).encode())
            b = new_bench(Path(tmp), box)
            b.values.update(VALUES)
            self.assertEqual(b.run(only="dl/fast"), 3)

    def test_attestation_exit_status_is_the_stop(self) -> None:
        name = bench.ARCHIVES["cpu"][0]
        argv = (
            "gh",
            "attestation",
            "verify",
            name,
            "--repo",
            "ggml-org/llama.cpp",
            "--format",
            "json",
        )
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            box.outputs[argv] = Result(1, b"", b"verification failed")
            self.assertEqual(new_bench(Path(tmp), box).run(only="qube/attest-cpu"), 3)
        with tempfile.TemporaryDirectory() as tmp:
            box = FakeBox(probe_outputs())
            named = [
                {
                    "verificationResult": {
                        "signature": {
                            "certificate": {
                                "sourceRepositoryDigest": "0" * 40,
                                "buildSignerURI": "release-publish.yml",
                                "githubWorkflowTrigger": "workflow_run",
                            }
                        }
                    }
                }
            ]
            box.outputs[argv] = Result(0, json.dumps(named).encode())
            self.assertEqual(new_bench(Path(tmp), box).run(only="qube/attest-cpu"), 0)
            out = Path(tmp) / "out"
            sidecar = [
                json.loads(p.read_text()) for p in out.glob("*attest-cpu*" + bench.SIDECAR_SUFFIX)
            ][0]
            self.assertEqual(sidecar["attestation"]["exit"], 0)
            self.assertEqual(sidecar["attestation"]["commit"], "0" * 40)
            self.assertEqual(sidecar["attestation"]["trigger"], "workflow_run")
            self.assertIn("workflow", sidecar["attestation"])

    def test_build_rule_a11(self) -> None:
        printed = "version: 1.0.0-dev (build 12359, commit b1b770d90)"
        version = bench.parse_version(printed + "\nbuilt with GNU 11.4.0 for Linux x86_64\n")
        self.assertEqual(version, {"label": "1.0.0-dev", "build": "12359", "commit": "b1b770d90"})
        self.assertTrue(bench.build_matches(version["build"], version["commit"]))
        self.assertFalse(bench.build_matches(12360, "b1b770d90"))
        self.assertFalse(bench.build_matches(12359, "2d8a325"))
        self.assertFalse(bench.build_matches(12359, "b1b770"))  # shorter than 7
        self.assertFalse(bench.build_matches(12359, "B1B770D9"))
        other = bench.parse_version("version: 9.9.9 (build 12359, commit b1b770d90d94)")
        self.assertTrue(bench.build_matches(other["build"], other["commit"]))  # label not judged
        with tempfile.TemporaryDirectory() as tmp:
            b = new_bench(Path(tmp), FakeBox())
            for label in ("probe/version-cpu", "probe/version-vulkan", "probe/version-sycl16"):
                b.learn(bench.step(label), {"exit": 0, "stdout": b"", "stderr": printed.encode()})
            self.assertEqual(b.state["build_labels"]["probe/version-cpu"], "1.0.0-dev")
            with self.assertRaises(bench.StopCondition):
                b.learn(
                    bench.step("probe/version-sycl32"),
                    {"exit": 0, "stdout": b"version: 1.0.0-dev (build 12360, commit 2d8a325)\n"},
                )
            out = Path(tmp) / "out"
            cell = json.loads(bench_json("cpu", 5.0))[0]
            good = json.dumps([{**cell, "build_number": 12359, "build_commit": "b1b770d90"}])
            bad = json.dumps([{**cell, "build_number": 12359, "build_commit": "2d8a325"}])
            st = bench.step("run/cpu/fast/bench-fa0")
            b.after_unit(st, {"files": {"stdout": write(out, st.label, "json", good)}})
            bad_name = write(out, st.label, "json", bad, attempt=2)
            with self.assertRaises(bench.StopCondition):
                b.after_unit(st, {"files": {"stdout": bad_name}})

    def test_version_probe_must_name_the_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("probe/version-cpu")
            b.learn(
                st,
                {
                    "exit": 0,
                    "stdout": b"",
                    "stderr": b"version: 1.0.0-dev (build 12359, commit b1b770d90)\n"
                    b"built with GNU\n",
                },
            )
            missing = b"llama-server: error while loading shared libraries: libgomp.so.1\n"
            with self.assertRaises(bench.StopCondition):
                b.learn(st, {"exit": 127, "stdout": b"", "stderr": missing})
            b.log.add(label=st.label, status="done", attempt=3)
            with self.assertRaises(bench.StopCondition):
                b.learn(st, {"exit": 0, "stdout": b"version: 1 (x)\n"})
            self.assertFalse(b.log.done(st.label))  # a stopped step runs again on --resume
            with self.assertRaises(bench.StopCondition):
                b.learn(
                    bench.step("probe/version-vulkan"), {"exit": 0, "stdout": b"version: 1 (x)\n"}
                )
            sim = (
                "Inst libgomp1 (14.2.0-4ubuntu2~24.04.1 Ubuntu:24.04/noble-updates [amd64])\n"
                "Remv x [1]\n"
            )
            with self.assertRaises(bench.StopCondition):
                b.learn(bench.step("pkg/sim-gomp"), {"stdout": sim.encode()})

    def test_attestation_extract_drops_the_bundle(self) -> None:
        raw = [
            {
                "attestation": {
                    "bundle": {
                        "verificationMaterial": {
                            "tlogEntries": [{"logId": {"keyId": "example-not-a-secret-base64="}}]
                        }
                    }
                },
                "verificationResult": {
                    "signature": {"certificate": {"sourceRepositoryDigest": "0" * 40}},
                    "statement": {
                        "subject": [{"name": "a.tar.gz", "digest": {"sha256": "1" * 64}}]
                    },
                    "verifiedTimestamps": [{"timestamp": "2026-11-13T04:21:05-06:00"}],
                },
            }
        ]
        text = bench.attestation_extract(json.dumps(raw))
        self.assertNotIn("keyId", text)
        self.assertNotIn("bundle", text)
        kept = json.loads(text)[0]["verificationResult"]
        self.assertEqual(kept["signature"]["certificate"]["sourceRepositoryDigest"], "0" * 40)
        self.assertEqual(kept["statement"]["subject"][0]["name"], "a.tar.gz")
        self.assertEqual(kept["verifiedTimestamps"][0]["timestamp"], "2026-11-13T10:21:05+00:00")
        self.assertEqual(bench.attestation_extract("not json"), "not json")

    def test_remv_in_simulation_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            b = new_bench(Path(tmp), FakeBox())
            sim = (
                "Inst linux-image-7.0.0-43-generic "
                "(7.0.0-43.43~24.04.1 Ubuntu:24.04/noble-updates [amd64])\n"
            )
            b.learn(bench.step("pkg/sim-hwe"), {"stdout": sim.encode()})
            self.assertEqual(
                b.state["apt"]["pkg/sim-hwe"]["new"][0]["package"], "linux-image-7.0.0-43-generic"
            )
            upgrade = (
                "Inst linux-firmware [20240318.git3b128b60-0ubuntu2.1] "
                "(20240318.git3b128b60-0ubuntu2.9 Ubuntu:24.04/noble-updates [all])\n"
            )
            b.learn(bench.step("pkg/sim-hwe"), {"stdout": upgrade.encode()})
            self.assertEqual(
                b.state["apt"]["pkg/sim-hwe"]["upgrades"][0]["old"],
                "20240318.git3b128b60-0ubuntu2.1",
            )
            with self.assertRaises(bench.StopCondition):
                b.learn(
                    bench.step("pkg/sim-hwe"),
                    {"stdout": (sim + "Remv old-package [1.0]\n").encode()},
                )

    def test_leg_stop_lifted_by_a_valid_later_attempt(self) -> None:
        # A12: the attempt that names the Arc device lifts the stop its own first attempt caused.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("run/vulkan/fast/ppl")
            b.log.add(label=st.label, attempt=1, status="done")
            quiet = write(out, st.label, "stderr.txt", "0.06.057.035 I perplexity: ..\n")
            b.after_unit(st, {"files": {"stderr": quiet}})
            reason = b.state["legs_stopped"]["vulkan"]
            self.assertTrue(reason.startswith("run/vulkan/fast/ppl:"))
            later = bench.step("run/vulkan/fast/serve")
            self.assertTrue(b.skip_reason(later))
            b.after_unit(st, {"files": {"stderr": quiet}})  # attempt 1 again: still stopped
            self.assertIn("vulkan", b.state["legs_stopped"])
            b.log.add(label=st.label, attempt=2, status="done")
            named = write(
                out,
                st.label,
                "stderr.txt",
                "0.00.734.120 I llama  llama_model_load_from_file_impl: using device Vulkan0 "
                "(Intel(R) Arc(tm) Graphics (MTL)) (0000:00:02.0) - 64873 MiB free\n",
                attempt=2,
            )
            b.state["fav"] = "cpu"
            b.after_unit(st, {"files": {"stderr": named}})
            self.assertNotIn("vulkan", b.state["legs_stopped"])
            self.assertEqual(b.state["lifted"]["vulkan"], {"reason": reason, "by": st.label})
            self.assertNotIn("fav", b.state)
            self.assertIsNone(b.skip_reason(later))
            other = bench.step("run/vulkan/dense/ppl")  # a stop caused by another step stays
            b.log.add(label=other.label, attempt=1, status="done")
            b.after_unit(other, {"files": {"stderr": write(out, other.label, "stderr.txt", "")}})
            b.log.add(label=st.label, attempt=3, status="done")
            b.after_unit(st, {"files": {"stderr": named}})
            self.assertIn("vulkan", b.state["legs_stopped"])

    def test_support_on_a_gpu_backend_is_judged_by_the_device_rule(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("run/support/vision")
            empty = write(out, st.label, "stderr.txt", "0.00.002.379 I srv  initializing\n")
            b.values["FAV"] = "cpu"
            b.after_unit(st, {"files": {"stderr": empty}})
            self.assertEqual(b.state["legs_stopped"], {})
            b.values["FAV"] = "vulkan"
            b.after_unit(st, {"files": {"stderr": empty}})
            self.assertTrue(b.state["legs_stopped"]["vulkan"].startswith("run/support/vision:"))

    def test_sycl_trace_and_conditional_wheels_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            trace = bench.step("run/sycl16/devices-trace")
            wheels = ["dl/oneapi-opencl-rt", "dl/oneapi-cmplr-lic-rt", "dl/oneapi-dpcpp-cpp-rt"]
            self.assertTrue(b.skip_reason(trace))
            for label in wheels:
                self.assertTrue(b.skip_reason(bench.step(label)))
            devices = write(out, "run/sycl16/devices", "txt", "Available devices:\n")
            b.after_unit(bench.step("run/sycl16/devices"), {"files": {"stdout": devices}})
            self.assertIsNone(b.skip_reason(trace))
            self.assertNotIn("sycl16", b.state["legs_stopped"])
            traced = write(
                out,
                "run/sycl16/devices-trace",
                "txt",
                "libur_adapter_level_zero.so.0: cannot open shared object file: "
                "No such file or directory\n",
            )
            b.after_unit(trace, {"files": {"stdout": traced}})
            for label in wheels:
                self.assertIsNone(b.skip_reason(bench.step(label)))
            calls: list[str] = []
            b.run_step = lambda st: calls.append(st.label)
            retry = write(out, "run/sycl16/devices", "txt", "Available devices:\n", attempt=2)
            b.execute = lambda st: (
                calls.append(st.label) or {"status": "done", "files": {"stdout": retry}}
            )
            b.handle_trace_retry()
            self.assertEqual(calls[:3], wheels)
            self.assertEqual(calls.count("run/sycl16/devices"), 1)
            self.assertIn("sycl16", b.state["legs_stopped"])
            b.handle_trace_retry()
            self.assertEqual(calls.count("run/sycl16/devices"), 1)

    def test_sycl_devices_crash_leads_to_the_trace(self) -> None:
        """R13a: a devices run that names no Arc device, a crash included, leads to the trace;
        the exit code of the two runs stops no leg."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox())
            st = bench.step("run/sycl16/devices")
            crash = write(out, st.label, "stderr.txt", "Build with Macros:\n  GGML_SYCL_F16: yes\n")
            b.execute = lambda _st: {"status": "failed", "exit": -11, "files": {"stderr": crash}}
            b.run_step(st)
            self.assertNotIn("sycl16", b.state["legs_stopped"])
            self.assertIn("trace", b.state["triggers"])
            trace = bench.step("run/sycl16/devices-trace")
            self.assertIsNone(b.skip_reason(trace))
            traced = write(
                out, trace.label, "stderr.txt", "  4242:\tfind library=libze_loader.so.1 [0]\n"
            )
            b.execute = lambda _st: {"status": "failed", "exit": -11, "files": {"stderr": traced}}
            b.run_step(trace)
            self.assertNotIn("sycl16", b.state["legs_stopped"])
            self.assertTrue(b.state["trace_retry"])
            self.assertEqual(b.state["trace_missing"], [])
            b.execute = lambda _st: {"status": "failed", "exit": 1, "files": {}}
            b.run_step(bench.step("run/vulkan/devices"))  # no trace on Vulkan: its leg stops
            self.assertEqual(b.state["legs_stopped"]["vulkan"], "run/vulkan/devices exited 1")

    def test_resume_reads_the_old_devices_stop_as_the_trace_trigger(self) -> None:
        labels = ["run/sycl16/devices", "run/sycl16/devices-trace", "run/sycl16/fast/bench-fa0"]
        old = "run/sycl16/devices exited -11"
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(bench, "STEPS", [bench.step(x) for x in labels]),
        ):
            out = Path(tmp) / "out"
            b = new_bench(Path(tmp), FakeBox(), resume=True)
            crash = write(out, labels[0], "stderr.txt", "Build with Macros:\n", exit=-11)
            b.log.add(label=labels[0], attempt=1, status="failed", exit=-11)
            for label in labels[1:]:
                b.log.add(
                    label=label, status="not run", reason=f"not run: leg sycl16 stopped ({old})"
                )
            b.state["legs_stopped"]["sycl16"] = old
            ran: list[tuple[str, int]] = []

            def execute(st):
                attempt = b.log.attempts(st.label) + 1
                ran.append((st.label, attempt))
                b.log.add(label=st.label, attempt=attempt, status="failed", exit=-11)
                return {"status": "failed", "exit": -11, "files": {"stderr": crash}}

            b.execute = execute
            b.connect = b.remount = lambda: None
            self.assertEqual(b.run(), 0)
            # devices is not run again before the trace; the trace is attempt 1; devices once more
            self.assertEqual(ran, [(labels[1], 1), (labels[0], 2)])
            self.assertEqual(b.state["corrected"], {"sycl16": old})
            now = "no Intel Arc device after the trace and A2's two ways"
            self.assertEqual(b.state["legs_stopped"]["sycl16"], now)
            self.assertEqual(
                b.log.last(labels[2])["reason"], f"not run: leg sycl16 stopped ({now})"
            )
            b.correct_devices_stop()  # another reason is left as it is
            self.assertEqual(b.state["legs_stopped"]["sycl16"], now)

    def test_not_run_records_count_no_attempt_and_the_latest_decides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            log = bench.CommandLog(out / "commands.jsonl", bench.utc_now)
            label = "run/sycl16/fast/ppl"
            log.add(label=label, status="not run", reason="not run: leg sycl16 stopped (x)")
            log.add(label="run/sycl16/moe/ppl", status="not run", reason="skipped: y")
            self.assertEqual(log.attempts(label), 0)
            self.assertIn("| run/sycl16/fast/ppl |", bench.report_text(out))
            log.add(label=label, attempt=1, status="done")
            self.assertEqual(log.attempts(label), 1)
            text = bench.report_text(out)
            self.assertNotIn("| run/sycl16/fast/ppl |", text)
            self.assertIn("| run/sycl16/moe/ppl | skipped: y |", text)


class BoxSideTest(unittest.TestCase):
    def test_unwheel_extracts_lib_members_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wheels = Path(tmp) / "wheels"
            wheels.mkdir()
            with zipfile.ZipFile(wheels / "pkg-1.0-py3-none-any.whl", "w") as archive:
                archive.writestr("pkg-1.0.data/data/lib/libfoo.so.1", b"\x7fELF foo")
                archive.writestr("pkg-1.0.data/data/lib/pkgconfig/foo.pc", b"x")
                archive.writestr(
                    "pkg-1.0.dist-info/METADATA", "Name: pkg\nLicense: Example License\n"
                )
                archive.writestr("../evil.so", b"x")
                archive.writestr("pkg-1.0.data/data/lib/../../../evil2.so", b"x")
            dest = Path(tmp) / "oneapi"
            res = bench.box_unwheel(dest, wheels)
            self.assertEqual(res["names"], ["libfoo.so.1"])
            self.assertEqual(len(res["refused"]), 2)
            self.assertEqual(res["licences"], {"pkg-1.0-py3-none-any.whl": "Example License"})
            self.assertEqual(sorted(p.name for p in (dest / "lib").iterdir()), ["libfoo.so.1"])
            self.assertFalse((Path(tmp) / "evil.so").exists())

    def test_router_preset_ini(self) -> None:
        text = bench.preset_ini(
            {
                "chat": {"model": "/srv/symbiont-bench/models/a.gguf", "load-on-startup": True},
                "embed": {"model": "/srv/symbiont-bench/models/e.gguf", "embedding": True},
            },
            {"c": 8192, "n-gpu-layers": 99},
        )
        self.assertTrue(text.startswith("version = 1\n\n[*]\nc = 8192\nn-gpu-layers = 99\n"))
        self.assertIn(
            "[chat]\nmodel = /srv/symbiont-bench/models/a.gguf\nload-on-startup = true\n", text
        )
        self.assertIn(
            "[embed]\nmodel = /srv/symbiont-bench/models/e.gguf\nembedding = true\n", text
        )

    def fetch_args(self, dest: Path, data: bytes) -> SimpleNamespace:
        return SimpleNamespace(
            url=None,
            repo="ggml-org/Example-GGUF",
            dataset=None,
            rev="0" * 40,
            file="m.gguf",
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            dest=str(dest),
        )

    @staticmethod
    def card_opener(seen: list):
        class Response(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(req, timeout=None):
            seen.append(req)
            return Response(b"---\nlicense: apache-2.0\n---\n# card\n")

        return opener

    def test_fetch_resumes_and_verifies_whole_file(self) -> None:
        data = b"0123456789" * 100
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "m.gguf.part").write_bytes(data[:300])
            commands: list[list[str]] = []

            def run_cmd(argv, **kwargs):
                commands.append(argv)
                with open(argv[argv.index("-o") + 1], "ab") as handle:
                    handle.write(data[300:])
                return SimpleNamespace(returncode=0, stderr="")

            seen: list = []
            res = bench.box_fetch(
                self.fetch_args(dest, data),
                opener=self.card_opener(seen),
                which=lambda _n: "/usr/bin/curl",
                run_cmd=run_cmd,
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["client"], "curl")
            self.assertIn("-C", commands[0])
            self.assertEqual(commands[0][commands[0].index("-C") + 1], "-")
            self.assertEqual(res["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(res["licence"], "apache-2.0")
            self.assertTrue((dest / "m.gguf").exists())
            self.assertFalse((dest / "m.gguf.part").exists())
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)

            def bad(argv, **kwargs):
                Path(argv[argv.index("-o") + 1]).write_bytes(b"wrong")
                return SimpleNamespace(returncode=0, stderr="")

            res = bench.box_fetch(
                self.fetch_args(dest, data),
                opener=self.card_opener([]),
                which=lambda _n: "/usr/bin/curl",
                run_cmd=bad,
            )
            self.assertFalse(res["ok"])
            self.assertFalse((dest / "m.gguf").exists())

    def test_fetch_falls_back_to_urllib_with_range(self) -> None:
        data = b"abcdefghij" * 50
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            (dest / "m.gguf.part").write_bytes(data[:120])
            requests: list = []

            class Response(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

            def opener(req, timeout=None):
                requests.append(req)
                if req.full_url.endswith("README.md"):
                    response = Response(b"---\nlicense: mit\n---\n")
                    response.status = 200
                    return response
                response = Response(data[120:])
                response.status = 206
                return response

            res = bench.box_fetch(
                self.fetch_args(dest, data),
                opener=opener,
                which=lambda _n: None,
                run_cmd=lambda *a, **k: self.fail("no subprocess"),
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["client"], "urllib with a Range header")
            self.assertEqual(requests[0].get_header("Range"), "bytes=120-")
            self.assertEqual((dest / "m.gguf").read_bytes(), data)

    def test_driver_passes_the_verbosity(self) -> None:
        args = argparse.Namespace(
            server="/srv/symbiont-bench/bin/vulkan/llama-server", key_file="k", ngl=99, lv=4
        )
        argv = bench.server_argv(args, 8080, ["-m", "x.gguf"])
        self.assertEqual(argv[-4:], ["-ngl", "99", "-lv", "4"])
        argv = bench.server_argv(argparse.Namespace(**{**vars(args), "lv": None}), 8080, [])
        self.assertNotIn("-lv", argv)

    def test_make_key_mode_0600(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run" / "api-key"
            buffer = io.StringIO()
            stdout, sys.stdout = sys.stdout, buffer
            try:
                self.assertEqual(bench.box_make_key(path), 0)
                self.assertEqual(bench.box_make_key(path), 0)
            finally:
                sys.stdout = stdout
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            key = path.read_text().strip()
            self.assertGreaterEqual(len(key), 32)
            self.assertNotIn(key, buffer.getvalue())
            self.assertIn("key file written, mode 0600", buffer.getvalue())

    def test_background_summary(self) -> None:
        table = {
            1: ("systemd", 0, 0),
            10: ("python3", 1, 0),
            11: ("llama-bench", 10, 0),
            12: ("kworker", 2, 0),
            20: ("unattended-upgr", 1, 0),
        }
        self.assertEqual(bench.descendants(10, table), {10, 11})
        monitor = bench.Monitor()
        monitor.busy = {"unattended-upgr": 25.0, "sshd": 5.0}
        monitor.peak = {"unattended-upgr": 0.9, "sshd": 0.2}
        monitor.loads = [0.5, 3.0]
        summary = monitor.summary()
        self.assertEqual([p["comm"] for p in summary["processes"]], ["unattended-upgr"])
        self.assertEqual((summary["loadavg_min"], summary["loadavg_max"]), (0.5, 3.0))
        self.assertIn("ssh login per minute", summary["known"])


if __name__ == "__main__":
    unittest.main()
