# scripts/

Developer helpers. `capture_reference_build.py` only reads from a box; `bench_engine.py` writes on the box only through the steps its list marks writing (packages through apt, the scratch volume, files under `/srv/symbiont-bench`, the page-cache drop, the reboot), each named in the T02 plan; `dev_install.py` writes on the box only through the steps its list marks writing (the tree and the dev config under `/opt/symbiont`, phases 00 to 03 of `symbiont-install`, the reboot), each named in the T03 plan.

| Script | Purpose | Status |
|--------|---------|--------|
| `secret-scan.sh` | gitleaks over the full git history; run before every push | S0 |
| `check-compose.py` | render every compose template with dummy values and run `docker compose config` (CI) | S0 |
| `capture_reference_build.py` | read-only capture of the reference build over SSH into an archive outside the clone, redacted, with manifest; `--list` prints the committed item list; `--compare-fixtures` compares real outputs with the Session 0 fixtures | T01 |
| `bench_engine.py` | the T02 engine benchmark over SSH: a committed step list (`--list`), detached runs as transient units with the render group, parsers of `llama-bench`, `llama-perplexity` and `llama-server`, a sidecar per raw file under `docs/benchmarks/2026-11-k9/`, the report (`--report`), `--resume` after a cut, `--residuals` and `--redact-again` for the redaction check; the same file is the driver on the box (`box ...`) | T02 |
| `dev_install.py` | the T03 dev driver over SSH: a committed step list (`--list`) with the starting state, the fixture captures, the upload of the tree and the dev `config.json` (mode 600, password generated on the box), phases 00 to 03 detached with progress fetched, the reboot and the wait for the initramfs's host key, the Wi-Fi run and the return to the cable; outputs redacted on fetch under `docs/runs/<date>_T03/` with `commands.jsonl`; the box side (`box ...`) masks the config's secrets before output leaves the box; `qube dhcp-discover` sends one DHCPDISCOVER (Max runs it with sudo) | T03 |
| `release.sh` | build the release tarball and signed checksums | S15 |
| `gen-diagram` | regenerate the architecture diagram for the README | S12 |
