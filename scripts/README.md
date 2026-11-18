# scripts/

Developer helpers. Nothing here runs on the box.

| Script | Purpose | Status |
|--------|---------|--------|
| `secret-scan.sh` | gitleaks over the full git history; run before every push | S0 |
| `check-compose.py` | render every compose template with dummy values and run `docker compose config` (CI) | S0 |
| `release.sh` | build the release tarball and signed checksums | S15 |
| `gen-diagram` | regenerate the architecture diagram for the README | S12 |
