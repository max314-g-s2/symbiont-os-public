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

Families of phases 01 to 03 (T03): `sysctl/`, `tmpfiles/`, `apt/` (phase 01); `netplan/`,
`systemd-networkd/`, `systemd/`, `dnsmasq/`, `unbound/`, `resolv/`, `nftables/`, `cloud-init/`
(phase 02); `dropbear/`, `initramfs/`, `cryptsetup/` (phase 03). Each is rendered and checked in
`installer/tests/test_t03_templates.py`; the tools' own checks run on the box before a file is
activated. Family of phases 04 and 05 (T04): `engine/` (the router's unit, the plain server's
unit for the embedding and reranker models, the proxy's socket and service, the start helper
`wait-health`, the preset INI, the key file); each is rendered and checked in
`installer/tests/test_t04_templates.py`, and phase 04 runs `systemd-analyze verify
--recursive-errors=one` on the units in a scratch directory before it installs them. Families of
phase 06 (T05): `libvirt/` (the Vault's isolated network, the Studio's NAT network, the domain
XML of both VMs), `kvm/` (the bridges' part of the ruleset, the bridge sockets; the bridge proxies
reuse `engine/proxy.service.tmpl`), `vm/` (the NoCloud seed inside each VM's disk, the VMs' SSH
drop-in and sudoers line); each is rendered and checked in `installer/tests/test_t05_templates.py`,
the XML with `xmllint`, and on the box `virt-xml-validate`, `nft -c -f` and `systemd-analyze
verify` run before a file is activated. Families of phases 07 and 08 (T06): `stack/` (the two
compose files `compose-vault.yml.tmpl` and `compose-studio.yml.tmpl`, nginx's configuration with
its SearXNG server for the Studio, nginx's users file, Open WebUI's and SearXNG's environment
files, SearXNG's settings, the two retrieval paragraphs and the system prompt, the last three
rendered without a header because they are texts for Open WebUI's API) and `portforward/` (the
socket and the proxy of each published port, D83); each is rendered and checked in
`installer/tests/test_t06_templates.py`; `scripts/check-compose.py` renders the two compose files
through `symbiont_install.stacks` and CI runs `docker compose config` on them.
