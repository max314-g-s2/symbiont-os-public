# Test fixtures

Command outputs that the `hw.py` parsers and the phase 00 tests run against.

**Provenance.** Every fixture here was written in Session 0 from knowledge of the tool's output
format, not captured from a machine. The K9 fixtures model the reference box (GMKtec NucBox K9,
Core Ultra 5 125H, 96 GB, two Intel I226-V ports, a MediaTek MT7921AU USB Wi-Fi adapter, a 2 TB
NVMe with Ubuntu's guided "LVM + LUKS" layout) as it should look right after a fresh Ubuntu Server
24.04.5 install. The NVIDIA and AMD fixtures are synthetic.

**No real identifiers.** MAC addresses use the RFC 7042 documentation range
(`00:00:5e:00:53:xx`), IPv4 addresses use 192.0.2.0/24 (RFC 5737), and there are no serial numbers
or UUIDs. Real captures must be redacted the same way before they are committed.

## TODO(S3): validate on the box

Run these on the freshly installed box and diff the format (not the values) against the fixture.
Each command is exactly what `hw.py` runs, apart from `LC_ALL=C`, which the runner adds.

| Fixture | Capture command | Uncertain points |
|---------|-----------------|------------------|
| `lspci_nn_k9.txt` | `lspci -nn` | Only `8086:7d55` (iGPU), `8086:125c` (I226-V) and `144d:a808` (970 EVO Plus) are known IDs. The other device IDs, names and revisions are approximate. Buses `aa`/`ab` follow from the interface names `enp170s0`/`enp171s0`; the root ports `1c.0`/`1c.1` are a guess. |
| `sys_class_net_k9.txt` | `ls -l /sys/class/net` | Root-port path segments; the USB path of the Wi-Fi adapter. `docker0` and `virbr0` are included to test exclusion (they exist only on a re-run). `bonding_masters` appears only when the bonding module is loaded. |
| `sys_class_net_k9_attrs.json` | `for i in /sys/class/net/*/; do n=$(basename "$i"); echo "$n type=$(cat "$i/type") op=$(cat "$i/operstate") carrier=$(cat "$i/carrier" 2>&1) speed=$(cat "$i/speed" 2>&1) drv=$(basename "$(readlink -f "$i/device/driver")") sub=$(basename "$(readlink -f "$i/device/subsystem")") wireless=$(test -e "$i/wireless" && echo 1)"; done` | Speed of a down port (`-1` assumed); carrier read error on a down port. |
| `free_b_k9.txt` | `free -b` | Column widths; MemTotal of the 96 GB box (iGPU and firmware reservations). |
| `lsblk_k9_luks.json` | `lsblk -J -b -o NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,TRAN,RM,RO` | The crypt device name (`dm_crypt-0`); `[null]` vs `[]` for unmounted devices on util-linux 2.39; whether partitions report `tran`; the size of the guided root LV (assumed 100 GiB). |
| `lsblk_plain.json` | same | Synthetic unencrypted layout. |
| `vgs_k9.json` | `vgs --reportformat json --units b --nosuffix -o vg_name,vg_size,vg_free` | Whitespace and whether a `log` member appears. |
| `vulkaninfo_summary_k9.txt` | `vulkaninfo --summary` (after phase 01 installs `vulkan-tools` and `mesa-vulkan-drivers`) | Tab or spaces before the device keys; the versions shipped with the 24.04.5 HWE Mesa; the device name string. |
| `vulkaninfo_summary_llvmpipe.txt` | same, on a machine without a GPU | As above. |
| `os_release_ubuntu_24_04_5.txt` | `cat /etc/os-release` | `VERSION` string of the .5 point release. |
| `cpuinfo_k9.txt` | `cat /proc/cpuinfo` | Trimmed to 2 of the 18 logical CPUs; microcode and frequency values invented. |
| `proc_net_route_k9.txt` | `cat /proc/net/route` | WAN on DHCP from a router at 192.0.2.1 (substitute for the real gateway). |
| `ubuntu_sources.txt` | `cat /etc/apt/sources.list.d/ubuntu.sources` | The installer may write a country mirror. |

`os_release_fedora.txt` is a non-Ubuntu example for the rejection test and needs no capture.

## Other files

- `compose/selftest.yml.tmpl` and `dummy_values.json`: the self-test that `scripts/check-compose.py`
  renders and validates with `docker compose config` in CI, so the step is proven to work
  before the real Vault and Studio templates arrive in S6.
