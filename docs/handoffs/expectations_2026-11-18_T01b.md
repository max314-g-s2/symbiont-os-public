# Expectations: T01b, written by the T01 companion thread on 2026-11-18

For the next companion thread only. A code session does not open this file (CLAUDE.md "Method"; `.claude/settings.json` denies it). Everything here was written before the drive was swapped, to check against, never to assert.

## State

`main` at `1391241` (PR #3, T01; PR #1 Session 0; PR #2 the method documents) plus the docs pull request that adds this file. Normative documents, in order: docs/STATUS.md, docs/decision_log.md (D38 to D41, the closing packet of the T01 companion thread, C7, C9, O6 to O8), docs/spec.md, docs/TASKS.md (T01b, T02), docs/qc_checklist.md. Numbers in force, each with its tag and locator in docs/reference.md: `tests_at_main` 215; `k9_nics_measured` 2 x Realtek RTL8125 with `r8169`; `k9_drive_symbiont` Samsung 990 Pro 1 TB [assumed]; `ubuntu_24045_iso` 4,080,486,400 bytes; `subiquity_guided_lvm_sizing` root volume 100 GiB; `r8169_no_identify`; `python_dev` 3.14.10; `dev_link_keeper`. Standing concerns: C7 (answered by this task), C9 (the power socket), C1. Open inputs: O6 (the root commit's address), O7 (the archive copies), O8 (how the wizard confirms cable roles).

## First job of the next thread

1. Read this file, the handoff, docs/dev_link.md, docs/install.md and docs/STATUS.md; state the next step in two lines and whether it fits spec §7.1; ask Max which of the handoff's items 1 are already done.
2. Lead Max through the handoff's items in order, every command in the chat as a numbered block with its expected output and the real user and address; take every output back.
3. Write the docs pull request named in the handoff's "Records", with the look below, and in it the T02 handoff, expectations and kick-off prompt. The install runs for a while: that is the time to prepare the T02 handoff.

## The look: what the task exists to produce

| quantity | expected | derivation (inputs with locators) | what a deviation would mean |
|---|---|---|---|
| free space in the volume group (`vgs`, D29) | 889,536,380,928 bytes (828.45 GiB), within 0.1 GiB | a disk of 1,000,204,886,016 bytes (the size the old 1 TB drive reports, docs/reference-build.md "Versions and hardware"; assumed equal for the 990 Pro 1 TB); 1 MiB lead-in; EFI partition 1075 MiB and /boot 2048 MiB, root volume 100 GiB (row `subiquity_guided_lvm_sizing`); LUKS2 header 16 MiB and LVM extents of 4 MiB with 1 MiB of metadata (assumed defaults) | a root volume other than 100 GiB: the installer's sizing differs from the source read; a few MiB: the assumed defaults; no free space: the layout was not the guided LVM one, and D29's premise fails for this install |
| disk layout (`lsblk`) | one NVMe of 931.5G, model string of the 990 Pro; partitions vfat (EFI), ext4 (/boot), crypto_LUKS; inside it LVM with one volume of 100G mounted at / | docs/install.md sections 10 and 11; the row above | no crypto_LUKS: the encryption box was not ticked (reinstall, the product requires it) |
| operating system and kernel | Ubuntu 24.04.5 LTS; kernel 6.8.0 (the GA series) | by a press report on the 24.04.5 release, the server image defaults to the GA kernel and the desktop image to the HWE kernel (The Register, 2026-09-14, opened 2026-11-18); the GA kernel of 24.04 is the 6.8 series; docs/install.md section 2 takes the default entry of the boot menu | kernel 7.0: the image installs the HWE kernel after all, or another boot entry was used; either way T02 must know, because row `ubuntu_24045_stack` describes the HWE stack that only phase 01 installs |
| Python on the box | 3.12.3 | Ubuntu 24.04's `python3`; row `python_box` [assumed] 3.12 | another 3.12 patch level is fine; anything else moves CI's pin |
| link-local address on the LAN port (C7) | none while the port is empty; an `fe80::` address within seconds of plugging the dev-link cable in; the qube's multicast ping gets an answer from it | docs/install.md section 7 sets both ports to DHCP, so both are brought up; the kernel assigns the link-local address when the carrier comes | no address with the cable in: the installer left the port out of netplan, and D31's first contact has nothing to answer; docs/install.md section 7 or the preflight must then change (T03) |
| `ethtool -p` on an Ethernet port (O8) | "Cannot identify NIC: Operation not supported", exit status not 0 | row `r8169_no_identify`: the driver has no `set_phys_id` at kernel tags v6.17 and v7.0; not checked for 6.8, where the driver is older | the port blinks: the Ubuntu kernel carries something the mainline source does not, and O8 closes without a design change |
| the installer's Wi-Fi path (D40) | a wireless interface is listed and can be given a network name and a password; it gets an address; the mirror test passes | a Subiquity bug report (Launchpad 2039091) treats Wi-Fi interfaces as part of the network screen; the adapter's driver is in the kernel (the reference build used it) | not listed, or no address: D40's requirement cannot be met without a terminal on this adapter and goes back to Max; one user report with the 24.04.3 server image describes a stall at DNS, so a partial result is possible and is recorded as it is |
| `wpasupplicant` after the cabled install | not installed | the cabled install configures no Wi-Fi | installed: the installer adds it whenever an adapter was seen; harmless, recorded |
| duration of the install | to be measured against the guide's "about 30 minutes" and "10 to 20 minutes" | docs/install.md, intro and section 16, both unmarked estimates | far off: the guide's numbers change in T12 |
| wait for the network at boot | possibly up to two minutes while the LAN port has no DHCP server | not derived; a known behaviour of `systemd-networkd-wait-online` with a configured port that gets no address | a long wait is a finding for phase 02 (T03), not a fault of the install |

Expected shape of the other outputs, not asserted: the screen titles of docs/install.md mostly as written, with small differences in wording; the "Installer update available" screen appears when the box is online.

A result that matches an estimate to more digits than the estimate deserves is a warning. The first row is exact only if every assumed default holds; agreement to the byte would confirm them all at once.

## Mechanics the next thread needs

- After the swap the box has no `10.10.10.1`: the dev link's ping fails by design until phase 02. The box is reached at the DHCP address of its WAN port, which Max reads on the box's screen; a reservation on the router keeps it stable.
- The keeper of docs/dev_link.md keeps the qube's side configured; after a restart of the qube the adapter is attached from dom0 (block 2 there).
- The power socket of the box is corroded (C9): power can cut when the cable is turned. The handoff's item 3 cleans it; if a cut happens after the install, the box waits at the passphrase prompt on its own screen.
- Max's login names, the box's addresses and his Wi-Fi network's name never enter a committed file; the thread uses them in the chat only.
- The dev venv still runs on Python 3.14.10 until D39 is applied; the thread's own reruns and CI are on 3.12.

## Sharpened before the run (by the T01b companion thread; written on 2026-11-18 at 05:21:25 UTC, before the first measurement came back; kept outside the repository until Max had reported)

Sources: the thread's clones of canonical/subiquity (branch `ubuntu/noble` at `d007ed5`; the tag `24.04.5`, read afterwards, differs from it in no file cited here) and of torvalds/linux (tags v6.8, v6.9 and v7.0; mainline, not Ubuntu's tree).

- S1. Free space in the volume group: 889532186624 bytes of 996906369024, 4 MiB under the table's 889536380928. The installer keeps 1 MiB free at the end of a GPT disk, and the physical volume then loses one extent of 4 MiB (`subiquity/models/filesystem.py` lines 485 to 486, 637, 798 to 801, 1197 and 1525 to 1528). Partitions of 1075 MiB, 2048 MiB and 950744 MiB; the encrypted device 950728 MiB; the root volume 100 GiB.
- S2. C7: a port without a global address when the network screen opens is marked "disabled autoconfiguration failed" and is left out of the installed system's netplan (`subiquitycore/controllers/network.py` lines 217 to 234; `render_config` in `subiquitycore/models/network.py`). The LAN port gets its link-local address only if the edit of docs/install.md section 7 is done by hand.
- S3. The installer's Wi-Fi path: the wireless interface is listed only after the installer has put `wpasupplicant` from the image into its live session (`subiquity/server/controllers/network.py` lines 229 to 237 and 331 to 341); the form's fields are "Network Name:" and "Password:" and its notice reads "Only open or WPA2/PSK networks are supported at this time."; the package goes to the target whenever that step succeeded, configured or not (lines 250 to 251); "Installer update available" can come after the mirror screen.
- S4. O8: no `set_phys_id` at v6.8 either (`r8169_main.c` line 2040 onward); at v6.8 the driver registers LED devices only for chips below `RTL_GIGA_MAC_VER_61` (lines 5359 to 5362), so none for the RTL8125; `rtl8125_init_leds` is there at v6.9 (line 5509) and at v7.0 (line 5794). On the GA kernel: `ethtool -p` refused, and no LED entry for the two ports under `/sys/class/leds`.
- S5. D31 by hand from the qube: the qube's own input chain may drop the box's answers to the multicast ping (connection state invalid, ahead of the ICMPv6 accept). Not verified at that time; the measurement block carries the check (the neighbour table, the counter of the drop rule).
- S6. Screens: the titles as in docs/install.md except the language screen; "Updating system" between "Installing system" and "Installation complete!"; "Allow password authentication over SSH" ticked and locked while no key is imported; the recovery-key option "Also create a recovery key"; the confirm dialog's buttons "No" and "Continue".
- S7. The passphrase prompt: "Please unlock disk dm_crypt-0:" (from memory, no source opened).
- S8. The installed netplan: `/etc/netplan/50-cloud-init.yaml`, written by cloud-init from the installer's network file.

## After the run (filled by the reviewing thread, copied into the closing packet)

- The look, measured on 2026-11-18 over SSH from the dev qube unless said otherwise; the command of each value stands in its row of `docs/reference.md`:
  - free space in the volume group: 889532186624 bytes (row `k9_fresh_vg_free`): inside the band of 0.1 GiB, 4 MiB under the table's value, and S1 to the byte.
  - disk layout: as expected (row `k9_fresh_disk_layout`); the model string is `Samsung SSD 990 PRO 1TB`.
  - operating system and kernel: Ubuntu 24.04.5 LTS on `6.8.0-149-generic`: as expected (row `k9_fresh_os`).
  - Python on the box: 3.12.3: as expected (row `python_box`).
  - link-local address on the LAN port: none while the port was empty; an `fe80::` address at the first reading after the cable was in; a login over SSH to that address from the qube works (row `k9_fresh_lan_link_local`). The qube's multicast ping showed 0 of 3 answers: the box answers, the qube's own firewall drops the answers (row `dev_qube_ip6_input`, O9).
  - `ethtool -p`: "Cannot identify NIC: Operation not supported", exit status 255: as expected (row `k9_fresh_identify`).
  - the installer's Wi-Fi path: listed, name and password taken, address, mirror test passed: as expected (row `k9_installer_wifi`: one photo and Max's report; the times and the network's security mode not recorded).
  - `wpasupplicant` after the cabled install: not installed (row `k9_fresh_wpasupplicant`): as expected.
  - duration of the install: not measured (row `k9_install_minutes` stays a stub).
  - wait for the network at boot: 2 min 0.165 s (row `k9_fresh_boot_wait`): as expected.
  - shapes: three screens photographed; the titles stand in the new section of docs/install.md; "Installer update available" did not come after the mirror screen in the Wi-Fi boot, and whether it came in the cabled install was not reported.
- The sharpening, line by line: S1 to the byte. S2: the marking seen on the screen before the edit (photos), and with the edit done the port came up with its address; the case of a port left as the installer proposes was not run on the box and rests on the source. S3: the interface listed (photo) and the form used (Max's report); `wpasupplicant` absent after the cabled install, during which the adapter was out. S4: both halves measured (rows `k9_fresh_identify` and `k9_fresh_leds`). S5: measured (row `dev_qube_ip6_input`). S6: two titles seen as predicted, on the photos of the network screen and of the storage summary; the rest not observed. S7: not observed. S8: the content as predicted, both ports with `dhcp4: true` (row `k9_fresh_netplan`); the file's name was not read.
- Errata on these expectations. Two rows of the table were wrong. The free space was derived without the 1 MiB the installer keeps free at the end of a GPT disk, which made it 4 MiB too high, still inside its own band. "The qube's multicast ping gets an answer from it" took no account of the qube's own firewall, which drops that answer; the box does answer (neighbour table, unicast ping, login). Not wrong and not measured: "within seconds" (one reading after the cable was in, no time taken) and the duration of the install. Left open by the table and settled since: `ethtool -p` on the 6.8 series (S4, then the box). The sharpening: no line failed; S6 is observed for two titles only and S7 not at all.
