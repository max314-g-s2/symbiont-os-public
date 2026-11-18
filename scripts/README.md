# scripts/

Developer helpers. Nothing here changes the box; `capture_reference_build.py` only reads from it.

| Script | Purpose | Status |
|--------|---------|--------|
| `secret-scan.sh` | gitleaks over the full git history; run before every push | S0 |
| `check-compose.py` | render every compose template with dummy values and run `docker compose config` (CI) | S0 |
| `capture_reference_build.py` | read-only capture of the reference build over SSH into an archive outside the clone, redacted, with manifest; `--list` prints the committed item list; `--compare-fixtures` compares real outputs with the Session 0 fixtures | T01 |
| `release.sh` | build the release tarball and signed checksums | S15 |
| `gen-diagram` | regenerate the architecture diagram for the README | S12 |
