# Parser fixtures of T02 (`scripts/bench_engine.py`)

Synthetic in commit 1 of T02, replaced in commit 3 by captured real outputs of the runs on the K9 (handoff T02, "Files touched"; CLAUDE.md: fixtures are replaced only by captured real outputs named in the handoff). `kl_divergence.txt` came with the review's answer A14 (A14e), captured, never synthetic. The tests read invariants from these files.

| file | parser | source step | source file under `docs/benchmarks/2026-11-k9/` | sha256 of the source file | what was taken |
|---|---|---|---|---|---|
| `llama_bench.json` | `parse_llama_bench` | `run/vulkan/fast/bench-fa1`, attempt 1, 2026-11-19 | `2026-11-19_run-vulkan-fast-bench-fa1.json` | `568a3a8046fe573d174b8d93c7345356757e3692f4f9b971f87bf68b0616ce6b` | the whole file, the tool's stdout (identical bytes) |
| `perplexity.txt` | `parse_perplexity` | `run/cpu/fast/ppl`, attempt 1, 2026-11-19 | `2026-11-19_run-cpu-fast-ppl.stderr.txt` | `72057d98f19c895b98616f5f3a71c29413818946cc1b7145a299ca588c1eda51` | the whole file, the tool's stderr (identical bytes) |
| `server_completion.json` | `parse_server_timings` | `run/vulkan/fast/serve`, attempt 1, 2026-11-19 | `2026-11-19_run-vulkan-fast-serve.json` | `9e7b677c3599b92f5a61ae079ccc1e448495af2b1b39c669779a7b7a70ebe19c` | the raw response to prompt 1 (`answers[0].raw`), written as JSON with sorted keys and an indent of 2 |
| `kl_divergence.txt` | `parse_kl_divergence` | `run/vulkan/fast/kld-b512`, attempt 1, 2026-11-19 | `2026-11-19_run-vulkan-fast-kld-b512.txt` | `2bd190c587794c1e8a756a7b0c87b4286ff2318ee0ec89a5cb27d22f7676eb2b` | the whole file, the tool's stdout (identical bytes) |

`perplexity.txt` is the step's stderr, not its stdout as the plan named: at llama.cpp `b1b770d9` the tool writes its chunk values to stdout and its `Final estimate:` line to stderr, after the unfinished `ETA` progress line on the same physical line. The stdout holds no final estimate. `test_parse_perplexity_fixture` reads the estimate wherever it stands on its line.

Redaction review: the four source files were written through the redaction on fetch (R12); their sidecars record no redaction, and the residual search of R12d ran over every raw file before commit 3 and again before the commit that added `kl_divergence.txt`.
