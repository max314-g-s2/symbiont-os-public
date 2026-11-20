# Test fixtures

Command outputs that the `hw.py` parsers and the phase 00 tests run against.

**Provenance.** The K9 fixtures are captures from the reference box (GMKtec NucBox K9, Core Ultra
5 125H, 96 GB, two Realtek RTL8125 ports on `r8169`, a Samsung 990 PRO 1 TB with Ubuntu's
guided "LVM + LUKS" layout) as T02 left it: Ubuntu Server 24.04.5 on the HWE kernel
`7.0.0-43-generic` with the Vulkan packages of D42, before phase 01 changed anything. They were
taken on 2026-11-20 (UTC) by the steps `capture/*` and `probe/vgs`, `probe/os-release` of
`scripts/dev_install.py` (T03), with the commands below; the record is
`docs/runs/2026-11-20_T03/commands.jsonl`. The NVIDIA and AMD fixtures are synthetic, and so
are the files with `synthetic` in their name (below).

**No real identifiers.** MAC addresses use the RFC 7042 documentation range
(`00:00:5e:00:53:xx`), IPv4 addresses of the box's network use 192.0.2.0/24 (RFC 5737), and
there are no serial numbers or UUIDs. Applied to the captures by `write_fixtures` of
`scripts/dev_install.py`:

- `sys_class_net_k9_attrs.json`: the attribute loop reads no address; the conversion gives each
  interface a documentation address in sorted order (lo keeps `00:00:00:00:00:00`).
- `proc_net_route_k9.txt`: every destination and gateway outside 0.0.0.0, link-local and the LAN
  subnet is moved into 192.0.2.0/24, keeping its last octet (the router and the DHCP-given DNS
  servers).
- `vulkaninfo_summary_k9.txt`: the `deviceUUID` and `driverUUID` values are zeroed and numbered.
- `ubuntu_sources.txt`: kept as captured; its mirror is under ubuntu.com (T03 plan review, A7).

| Fixture | Capture command | Notes |
|---------|-----------------|-------|
| `lspci_nn_k9.txt` | `lspci -nn` | 27 devices; the iGPU `8086:7d55`, the two RTL8125 `10ec:8125` on buses `aa` and `ab`, the 990 PRO `144d:a80c` |
| `sys_class_net_k9.txt` | `ls -l /sys/class/net` | the two ports and `lo` |
| `sys_class_net_k9_attrs.json` | `for i in /sys/class/net/*/; do n=$(basename "$i"); echo "$n type=$(cat "$i/type") flags=$(cat "$i/flags") op=$(cat "$i/operstate") carrier=$(cat "$i/carrier" 2>&1) speed=$(cat "$i/speed" 2>&1) drv=$(basename "$(readlink -f "$i/device/driver")") sub=$(basename "$(readlink -f "$i/device/subsystem")") wireless=$(test -e "$i/wireless" && echo 1)"; done`, converted to this JSON form | `flags` is the administrative state (T03); both ports up with a cable in each |
| `free_b_k9.txt` | `free -b` | MemTotal 100777136128 on the HWE kernel (row `k9_mem_total`) |
| `lsblk_k9_luks.json` | `lsblk -J -b -o NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,TRAN,RM,RO` | one NVMe; `dm_crypt-0`; the root volume of 100 GiB before phase 01 |
| `vgs_k9.json` | `sudo vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free` | equal to row `k9_state_before_t03` |
| `vulkaninfo_summary_k9.txt` | `sudo vulkaninfo --summary` (as root, as the installer runs it) | Mesa 25.2.8; GPU0 the Arc iGPU, GPU1 llvmpipe |
| `os_release_ubuntu_24_04_5.txt` | `cat /etc/os-release` | identical to the Session 0 file |
| `cpuinfo_k9.txt` | `cat /proc/cpuinfo` | all 18 logical CPUs |
| `proc_net_route_k9.txt` | `cat /proc/net/route` | the default route on the WAN port `enp171s0` |
| `ubuntu_sources.txt` | `cat /etc/apt/sources.list.d/ubuntu.sources` | the installer's country mirror and the security archive |

Synthetic files, kept because tests need entries the real box does not have; each is the Session
0 file of the same purpose under a name that says so (`git mv`, content unchanged):

- `sys_class_net_synthetic.txt` and `sys_class_net_synthetic_attrs.json`: a Docker bridge, a
  libvirt bridge, a USB Wi-Fi adapter and a port that is down (the detection tests of virtual and
  wireless interfaces; the format comparison of T01).
- `lsblk_synthetic_usb_stick.json`: the installer's USB stick with its padded model name next to
  the LUKS layout (the normalization test).
- `lsblk_plain.json`, `lspci_nn_nvidia_synthetic.txt`, `lspci_nn_amd_synthetic.txt`,
  `vulkaninfo_summary_llvmpipe.txt`: as in Session 0. `os_release_fedora.txt` is a non-Ubuntu
  example for the rejection test.

## Other files

- `compose/selftest.yml.tmpl` and `dummy_values.json`: the self-test that `scripts/check-compose.py`
  renders and validates with `docker compose config` in CI, so the step is proven to work
  before the real Vault and Studio templates arrive in S6.
- `bench/`: parser fixtures of T02; `capture/`: the fixtures of T01's capture script.
