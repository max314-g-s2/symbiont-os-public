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

## After the run (filled by the reviewing thread, copied into the closing packet)

- The look: <measured against expected, with the command and date of each measured value>.
- Errata on these expectations: <each wrong expectation, what it rested on, and what is right>.
