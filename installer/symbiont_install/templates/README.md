# templates/

Every file the installer writes on the box is rendered from a template in this directory
(Plan Section 6, rule 2). Templates arrive with the phase that needs them.

Conventions:

- File names end in `.tmpl`, e.g. `dnsmasq/symbiont.conf.tmpl`. Compose templates live in
  `compose/` as `*.yml.tmpl`; `scripts/check-compose.py` renders each one with
  `installer/tests/fixtures/dummy_values.json` and validates it with `docker compose config` in
  CI, so every key a compose template uses needs a dummy value there.
- Placeholders are `{{ dotted.key }}` and nothing else: no loops, no conditionals. Python decides
  what to render (`symbiont_install.templates`). A missing key is an error. A `$` is left alone,
  because nginx, compose, systemd and shell syntax all use it.
- The renderer prepends a provenance header in the file type's comment syntax, naming the
  template and the installer version.
- Values are never machine literals: they come from `config.json`, detection (`hardware.json`) or
  `defaults.py`. Secrets are rendered only into files with mode 600.

Planned template families: `netplan/`, `systemd-networkd/`, `dnsmasq/`, `unbound/`, `nftables/`,
`systemd/` (units), `compose/` (Vault, Studio), `cloud-init/`, `libvirt/` (networks and domain
XML), `nginx/`, `searxng/`.
