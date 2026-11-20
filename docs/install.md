# Installing Ubuntu Server on the box

Draft written in T01. T01b followed it on the real box on 2026-11-18; its findings stand at the end of this file as items for T12, and the text between here and there is unchanged. Screenshots arrive in T12.

This guide takes you from an empty box to Ubuntu Server 24.04.5 with an encrypted disk, ready for the Symbiont Companion. It takes about 30 minutes, most of it waiting. You type on the box itself only during this install and, until the Companion sets up remote unlocking, at each start of the box.

The installer shows one screen at a time. Each section below is one screen, in the order they appear. The screen titles are given as we expect them; where the real installer words a title differently, the title is marked "wording to be confirmed in T01b", and you go by the position of the screen, not by its exact title.

## 1. Before you start

You need:

- the box (a mini PC or any UEFI x86_64 computer with two Ethernet ports);
- a USB keyboard and a screen for the box, for this install only;
- a USB stick of at least 8 GB holding the official Ubuntu Server 24.04.5 ISO image from ubuntu.com, written to the stick with a tool such as Fedora Media Writer (choose "Select .iso file");
- an Ethernet cable from your router to the box;
- a second Ethernet cable, for the Fedora computer, which you plug in after the install (section 18).

Everything on the box's disk is erased during the install. Copy off anything you want to keep first.

Choose the disk encryption passphrase now (section 10) and write it on paper. Use at least 20 characters; a sentence of five or six unrelated words works well. Without it nobody, including you, can read the disk again.

## 2. Start the box from the USB stick

Screen title (wording to be confirmed in T01b): the boot menu with "Try or Install Ubuntu Server".

1. Plug the router cable into one of the box's Ethernet ports. Either port works.
2. Plug the USB stick, the keyboard and the screen into the box.
3. Switch the box on and press the boot-menu key of your box while it starts (on many mini PCs this is F7, F10, F11 or F12; the box's manual names it; the key for the reference box is to be confirmed in T01b).
4. Choose the USB stick in the boot menu.
5. At the menu with "Try or Install Ubuntu Server", press Enter.

The installer starts after a minute.

## 3. Language

Screen title (wording to be confirmed in T01b): "Welcome!", with a list of languages.

Choose your language with the arrow keys and press Enter. The rest of this guide uses the English wording.

## 4. Installer update

Screen title (wording to be confirmed in T01b): "Installer update available".

This screen appears only when the box is online and a newer installer exists. Choose "Continue without updating" and press Enter. If the screen does not appear, go on to the next section.

## 5. Keyboard

Screen title (wording to be confirmed in T01b): "Keyboard configuration".

Choose the layout of your keyboard (for most US keyboards: English (US)), then "Done".

## 6. Type of installation

Screen title (wording to be confirmed in T01b): "Choose the type of installation".

1. Choose "Ubuntu Server" (not "Ubuntu Server (minimized)").
2. Leave "Search for third-party drivers" unticked; the Companion installs what your hardware needs later.
3. Choose "Done".

## 7. Network

Screen title (wording to be confirmed in T01b): "Network configuration".

The screen lists the box's network ports: two Ethernet entries, one per port, each with a name chosen by the system. Both must be enabled and set to get their address automatically (DHCP), because the Companion finds the box later through the second port.

1. The port with the router cable shows an address after a few seconds (four numbers separated by dots). That port is ready.
2. The port without a cable shows no address, or "disabled", or "not connected". This is expected and fine: nothing is plugged into it yet.
3. For each of the two Ethernet entries, check that IPv4 is set to "Automatic (DHCP)". If an entry says "disabled" or shows another method: select the entry, press Enter, choose "Edit IPv4", choose "Automatic (DHCP)", then "Save".
4. Do not set up Wi-Fi, a bond or a VLAN.
5. Choose "Done".

## 8. Proxy

Screen title (wording to be confirmed in T01b): "Proxy configuration".

Leave the field empty and choose "Done".

## 9. Ubuntu archive mirror

Screen title (wording to be confirmed in T01b): "Ubuntu archive mirror configuration".

Keep the address the installer proposes. It tests the mirror over the router connection; wait until the test reports success, then choose "Done". If the box has no internet connection, the installer says so; you can continue, and the Companion's connection test later reports the missing connection.

## 10. Storage: guided layout and encryption

Screen title (wording to be confirmed in T01b): "Guided storage configuration".

1. Choose "Use an entire disk" and select the disk that will hold SymbiontOS. Everything on it is erased.
2. Leave "Set up this disk as an LVM group" ticked.
3. Tick "Encrypt the LVM group with LUKS".
4. Type the passphrase you wrote down (section 1) into "Passphrase" and again into "Confirm passphrase".
5. If the screen offers to create a recovery key as well, leave it unticked (wording and behaviour to be confirmed in T01b).
6. Choose "Done".

## 11. Storage: summary and confirmation

Screen title (wording to be confirmed in T01b): "Storage configuration", followed by the dialog "Confirm destructive action".

The summary lists the new layout: a small boot partition, the encrypted LVM group and, in it, the root volume. On a large disk the root volume uses only part of the group and the rest is shown as free space. Leave it so: SymbiontOS grows the root volume itself during its install (D29).

1. Choose "Done".
2. The dialog "Confirm destructive action" warns that the disk will be formatted. Choose "Continue".

## 12. Profile

Screen title (wording to be confirmed in T01b): "Profile configuration" (also seen as "Profile setup").

Fill in:

- "Your name": any name, for example your own.
- "Your server's name": a short name in lowercase letters, digits and hyphens, for example `symbiont`.
- "Pick a username": a short lowercase name for the Ubuntu login, for example `installer`.
- "Choose a password" and "Confirm your password": a password of at least 12 characters, written down with the passphrase.

These Ubuntu credentials are only for the install: the Companion asks for them once, to connect to the box and install SymbiontOS. The Companion's wizard then asks for the appliance username and password, which you use every day for Vault, Studio and the Symbiont Console.

Choose "Done".

## 13. Ubuntu Pro

Screen title (wording to be confirmed in T01b): "Upgrade to Ubuntu Pro".

Choose "Skip for now", then "Continue".

## 14. SSH

Screen title (wording to be confirmed in T01b): "SSH configuration" (also seen as "SSH Setup").

1. Tick "Install OpenSSH server". The Companion talks to the box through it.
2. Keep "Allow password authentication over SSH" ticked, so the Companion can log in with the Ubuntu username and password of section 12.
3. Do not import an SSH key.
4. Choose "Done".

## 15. Featured server snaps

Screen title (wording to be confirmed in T01b): "Featured server snaps".

Select nothing and choose "Done".

## 16. Installation

Screen title (wording to be confirmed in T01b): "Installing system", then "Installation complete!".

The installer copies the system and, when the box is online, downloads security updates. This takes 10 to 20 minutes. Wait until the title changes to "Installation complete!" and the option "Reboot Now" appears.

## 17. Reboot and remove the USB stick

1. Choose "Reboot Now".
2. When the screen asks you to remove the installation medium, pull out the USB stick and press Enter.

## 18. Cabling

The box has two Ethernet ports:

- one goes to your router (the cable you used for the install);
- the other goes to your Fedora computer, with the second cable.

Plug in the Fedora cable now. It does not matter which port is which: when the Companion's wizard asks about the cables, it makes each port's light blink and asks you which cable is in the blinking port.

## 19. First boot: the encryption passphrase

Screen title (wording to be confirmed in T01b): the prompt "Please unlock disk" followed by the name of the encrypted volume.

At every start the box waits for the disk passphrase before it boots:

1. Type the passphrase of section 10 on the box's keyboard and press Enter. Nothing appears on the screen while you type; that is normal.
2. The box finishes starting and shows a login prompt with the server's name. You do not need to log in on the box.

Keep the keyboard and the screen attached for now. When the Companion has installed SymbiontOS, its installer phase 03 sets up remote unlocking (D16): from then on you enter the passphrase in the Companion's unlock dialog, and the box needs no keyboard or screen.

## 20. Next: the Symbiont Companion

The box is ready. Install the Symbiont Companion on your Fedora computer and add the server: the Companion finds the box over the cable, asks for the Ubuntu username and password of section 12, runs a connection test and then leads you through its wizard. The Companion's own guide is written in T12.

## Findings of T01b (2026-11-18): items for T12

This section is a record for the developers and leaves the guide with T12. T01b installed Ubuntu Server 24.04.5 on the reference box with this guide (installer version 24.04.5, row `k9_installer_version` of `docs/reference.md`). Three screens were photographed (the network screen before and after the edit of section 7, the storage summary of section 11); for the others the thread read the installer's source at the tag of the same version. What was neither photographed nor reported is said so below, and stays open.

### Stumbles

1. **Section 7, the port without a cable (it carries D31).** The entry reads "disabled autoconfiguration failed", and the installer then leaves that port out of the installed system's network configuration (row `subiquity_port_without_address`). The guide calls the state "expected and fine" and makes the edit conditional. T12: the edit ("Edit IPv4", "Automatic (DHCP)", "Save") becomes a fixed step for the port without a cable, with the words of the screen: before the edit "disabled autoconfiguration failed", after it "not connected" and "DHCPv4" with a spinner (photos). With the edit done the port carried its link-local address as soon as a cable was in (row `k9_fresh_lan_link_local`).
2. **Section 19, the first boots are slow.** With the second port on DHCP and no cable in it, the boot waits two minutes for the network (row `k9_fresh_boot_wait`). T12: say so. T03: phase 02 ends the wait.
3. **Section 10, two disks are offered.** The installer lists the USB stick as a disk as well (photo of the storage summary). T12: name what identifies the right disk, its model and its size.
4. **Section 10, the subtitle.** Under its title the screen reads "Configure a guided storage layout, or create a custom one:", and that line is what was read as the screen's name in T01b. T12: quote it.
5. **Section 3, the title.** The language screen is not titled "Welcome!": its title is a row of five greetings with "Welcome!" as the third (source; not read on the box).
6. **Section 4, a second place.** The check for an installer update runs twice, after the language screen and again after the mirror screen (source), so "Installer update available" can appear after section 9 when the network came up only in the network screen. In the Wi-Fi boot of T01b it did not appear there. T12: one sentence in section 9.
7. **Section 14, a box that cannot be changed.** "Allow password authentication over SSH" is ticked and locked while no key is imported (source; not reported from the box). T12: reword "Keep ... ticked".
8. **Section 16, a title in between.** "Updating system" stands between "Installing system" and "Installation complete!" while security updates are applied (source; not reported from the box). The installed kernel was newer than the installer's own (row `k9_fresh_os`), so updates were applied.
9. **Sections 1 and 2, the stick.** T01b booted the image from a Ventoy stick, not from a stick written with Fedora Media Writer, so the guide's own way of writing the stick was not exercised. The boot-menu key of the reference box and the entries of Ubuntu's boot menu were not recorded. T12 or Gate 3 records them. A server install takes the GA kernel by default (rows `ubuntu_server_kernel_default` and `k9_fresh_os`).
10. **Section 7, the Wi-Fi branch (D40).** With the wireless adapter in, the screen lists a third entry of type `wlan` (photo). Its form takes the network's name and password, and its own notice reads "Only open or WPA2/PSK networks are supported at this time." (source). T12 writes the branch and states that limit. Result of the test: row `k9_installer_wifi`.
11. **The durations.** Measured afterwards from the installer's own journal (row `k9_install_minutes`; `docs/sync_addenda/2026-11-18_T02_block9.md`): 13 min 48 s for the live session, from the stick's boot to the saved logs; 5 min 50 s from the confirmation of the storage layout to the end; about 1 min 20 s of waiting at the screen of section 16, where the guide says "10 to 20 minutes". The guide's "about 30 minutes" for the whole stands against about 14. One install on an NVMe drive, by a person who knew the screens. T12 corrects both figures.
12. **Not recorded.** The wording of the passphrase prompt (section 19), of the recovery-key option (section 10; the source reads "Also create a recovery key") and of the request to remove the installation medium (section 17).
13. **Section 18, the blinking light (added by the T02 thread on 2026-11-19).** The guide says the wizard "makes each port's light blink". It will not: the cable roles are found by function and confirmed as text (D55). T12 rewrites the sentence.

### Screen titles

| section | title in this guide | title in the installer's source, tag 24.04.5 | read on the box in T01b |
|---|---|---|---|
| 2 | the boot menu with "Try or Install Ubuntu Server" | not part of the installer's source | not recorded |
| 3 | "Welcome!" | five greetings in a row, "Welcome!" the third | not recorded |
| 4 | "Installer update available" | the same | not recorded |
| 5 | "Keyboard configuration" | the same | not recorded |
| 6 | "Choose the type of installation" | the same | not recorded |
| 7 | "Network configuration" | the same | yes (photos) |
| 8 | "Proxy configuration" | the same | not recorded |
| 9 | "Ubuntu archive mirror configuration" | the same | not recorded |
| 10 | "Guided storage configuration" | the same, with the subtitle of stumble 4 | the subtitle, by Max's report |
| 11 | "Storage configuration", then "Confirm destructive action" | the same | the first: yes (photo); the dialog: not recorded |
| 12 | "Profile configuration" (also seen as "Profile setup") | "Profile configuration"; "Profile setup" does not occur | not recorded |
| 13 | "Upgrade to Ubuntu Pro" | the same | not recorded |
| 14 | "SSH configuration" (also seen as "SSH Setup") | "SSH configuration"; "SSH Setup" does not occur | not recorded |
| 15 | "Featured server snaps" | the same | not recorded |
| 16 | "Installing system", then "Installation complete!" | the same, with "Updating system" in between | not recorded |
| 19 | the prompt "Please unlock disk" | not part of the installer's source | not recorded |

## Findings of T03 (2026-11-20): items for T10 and T12

A record for the developers, like the section above. T03 ran phases 01 to 03 on the reference box and rebooted it once; Max unlocked the disk over SSH from the dev qube (`docs/sync_addenda/2026-11-20_T03_max_inputs.md`).

1. **Section 19, the slow first boots end with phase 02.** After phases 02 and 03 the boot no longer waits for the network: 2.094 s of userspace where the fresh box had 2 min 7.3 s (rows `t03_boot_after_02` and `k9_fresh_boot_wait`). T12: stumble 2 of the section above applies to the boots before the Companion's install only.
2. **The passphrase over SSH.** The prompt reads `Please unlock disk dm_crypt-0:` and shows nothing while typing; the answer to the right passphrase is `cryptsetup: dm_crypt-0 set up successfully`. The wording of the prompt on the box's own screen is still not recorded (stumble 12).
3. **Three wrong entries close the connection, not the door.** After the third wrong passphrase the connection ends with `maximum number of tries exceeded`; a new connection gets a new prompt (row `cryptroot_unlock_tries`). T10: the unlock dialog reconnects and says so. T12: one sentence in the guide.
4. **One address, two host keys.** Before the unlock the initramfs answers on the LAN address and port 22 with its own host key, afterwards the installed system with another. An SSH client that knows one of them warns of a changed host on the other. T10: the Companion pins both and tells the two states apart by the key (spec §7.1 feature 4.3, 5b). T12: the guide never sends the user to a terminal for this.
5. **What made three entries fail is not reported.** Max's first three entries of the passphrase over SSH were refused and the fourth, on a new connection, was accepted. Whether the cause was the keyboard layout of the terminal or a typing error is not known; if it was the layout, the guide and the dialog need a sentence. Open with Max.
6. **The Wi-Fi branch (D40).** The network of the test is of the mode WPA/WPA2-Personal; the Ubuntu installer joined it in T01b and phase 02 in T03 (rows `k9_installer_wifi` and `t03_wifi_uplink`). A boot with Wi-Fi as the only uplink was not run.
