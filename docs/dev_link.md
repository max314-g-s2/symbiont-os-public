# The development link (D32, D41)

For the developer and the companion threads. This is not user documentation: the stranger of spec §1 never needs it.

The dev qube `a10_SymbiontOS` reaches the box over a USB-C Ethernet adapter that sys-usb hands to the qube (row `dev_link` of `docs/reference.md`). The adapter carries `10.10.10.2/24` and no gateway, so the box never becomes the qube's default route (D32). A keeper puts the address back whenever the adapter loses it (D41).

## Why a keeper

On 2026-11-18 the first T01 session stopped because the box did not answer: the adapter in the qube was down and had no address. The box had lost power for a moment (C9). The Qubes attachment of the adapter survived the cut, its configuration did not. What happens inside the qube at that moment was not looked at; the keeper does not depend on it.

## The keeper

`/rw/config/symbiont-devlink.sh` in the qube, owned by root; `/rw/config` survives restarts of the qube. sha256 of the file as installed on 2026-11-18: `1e19ac6be2a239faff4c06673bdc79877d613dd31a3054245ef65a4c468d876e` (row `dev_link_keeper`).

```bash
#!/bin/bash
# SymbiontOS dev link keeper (D32): keeps the static address on the USB Ethernet adapter that
# leads to the box. No gateway on purpose: the box must never become this qube's default route.
# The adapter loses its configuration when the box loses power; this loop puts it back.
ADDR=10.10.10.2/24
SYS=${SYS:-/sys/class/net}

find_iface() {
  local d
  for d in "$SYS"/*; do
    if [ "$(basename "$(readlink -f "$d/device/subsystem" 2>/dev/null)")" = usb ]; then
      basename "$d"
      return 0
    fi
  done
  return 1
}

while true; do
  if IFACE=$(find_iface); then
    ip link set "$IFACE" up
    if ! ip -o -4 addr show dev "$IFACE" | grep -qF "inet $ADDR "; then
      if ip addr replace "$ADDR" dev "$IFACE"; then
        logger -t symbiont-devlink "configured $IFACE with $ADDR"
      fi
    fi
  fi
  sleep 3
done
```

Two lines at the end of `/rw/config/rc.local` start it at every boot of the qube:

```bash
# SymbiontOS dev link keeper: puts the address back whenever the adapter loses it.
systemd-run --quiet --unit=symbiont-devlink -p Restart=always -p RestartSec=5 /bin/bash /rw/config/symbiont-devlink.sh 2>/dev/null || true
```

The older block in `rc.local` (it waits 30 seconds after the qube's start for the adapter and sets the address once) stays; the keeper makes it redundant, not wrong.

Proven by Max on 2026-11-18: with the address removed by hand (`sudo ip addr del 10.10.10.2/24 dev enu1`) it was back after 5 seconds, and the journal of the unit carried the line `configured enu1 with 10.10.10.2/24`. The loop's logic was tested by the T01 companion thread against a fake interface tree before it was handed over; a real power cut at the box has not been observed with the keeper in place.

## Commands

Each block is followed by its expected output. `<ssh user>` is the login on the box and `<box address>` its address; the companion thread gives the blocks in the chat with the real values.

1. Qube: is the link up?

```bash
systemctl is-active symbiont-devlink; ip -br addr show enu1; ip route get 10.10.10.1; ping -c 3 -W 2 10.10.10.1 | tail -2
```

Expected: `active`; `enu1 UP 10.10.10.2/24 fe80::...`; `10.10.10.1 dev enu1 src 10.10.10.2 ...`; `3 packets transmitted, 3 received`. The ping answers only while the box holds `10.10.10.1` on its LAN port: the reference build does, a fresh Ubuntu does not until phase 02 has run.

2. dom0, only when `enu1` does not exist, which is the state after a restart of the qube:

```
qvm-usb attach a10_SymbiontOS sys-usb:5-2; qvm-usb
```

Expected: the adapter's row names `a10_SymbiontOS` under USED BY. If its device id is not `5-2`, use the one listed. The keeper then configures the adapter within seconds.

3. Qube, only when block 1 does not say `active`:

```bash
sudo systemd-run --quiet --unit=symbiont-devlink -p Restart=always -p RestartSec=5 /bin/bash /rw/config/symbiont-devlink.sh; sleep 4; systemctl is-active symbiont-devlink; ip -br addr show enu1
```

Expected: `active`, then the address on `enu1`. If the keeper already runs, the first command prints `Failed to start transient service unit: Unit symbiont-devlink.service was already loaded or has a fragment file.`; that message is harmless.

4. Qube: does the box take a login without a prompt, with `sudo -n`?

```bash
ssh -o BatchMode=yes -o ConnectTimeout=5 <ssh user>@<box address> 'sudo -n true && echo SUDO_OK'
```

Expected: `SUDO_OK`. `Connection timed out` points back to block 1; `Permission denied` to the key; `a password is required` to the sudo arrangement of the task at hand.

5. Qube: the outages the keeper has repaired.

```bash
sudo journalctl -t symbiont-devlink --no-pager | tail -20
```

Expected: one line per repair, ending in `configured enu1 with 10.10.10.2/24`.

## The fresh box (since T01b)

Since T01b the box runs a fresh Ubuntu Server and is reached as `ssh symbiont-box` (row `box_ssh_alias` of `docs/reference.md`): an entry in the qube's SSH configuration that holds the box's router-side address, the login and the key of the dev link. The alias is the only name of the box in the repository. `sudo -n` works through the drop-in `/etc/sudoers.d/90-symbiont-dev`, a development convenience that does not survive the wiped-drive install of Gate 2. `<dev-link key>` and `<link-local address>` stand for values the thread gives in the chat.

6. Qube: does the fresh box take a login through the alias, with `sudo -n`?

```bash
ssh -o BatchMode=yes -o ConnectTimeout=5 symbiont-box 'sudo -n true && echo SUDO_OK; uname -r'
```

Expected: `SUDO_OK` and the kernel's version. No connection: the box is off, or it waits at the passphrase prompt on its own screen. Every start and every power cut (C9) leaves it there until the passphrase is typed at its keyboard.

7. Qube: is the box on the dev link? IPv6 link-local (D31) needs no router.

```bash
ping -6 -c 3 -W 2 ff02::1%enu1 | tail -2; ip -6 neigh show dev enu1
```

Expected, as measured in T01b (row `dev_qube_ip6_input`): the ping reports `0 received` although the box answers, because the qube's own firewall drops the answers; the neighbour table lists the box's `fe80::` address with its hardware address. A ping to that address is answered: `ping -6 -c 3 <link-local address>%enu1`.

8. Qube: a login over the dev link.

```bash
ssh -o BatchMode=yes -o IdentitiesOnly=yes -i <dev-link key> -o HostKeyAlias=<box address> <ssh user>@<link-local address>%enu1 'echo LINK_LOCAL_LOGIN_OK'
```

Expected: `LINK_LOCAL_LOGIN_OK`. The zone suffix `%enu1` belongs in the destination; inside `-o HostName=` ssh reads the percent sign as a token and fails. `HostKeyAlias` names the address under which the host key was recorded at the first login, so the same key is accepted on this path.

9. Qube: when did the Ubuntu installer do what? Read-only; it is the source for row `k9_install_minutes`.

```bash
ssh -o BatchMode=yes symbiont-box 'sudo -n bash -s' <<'EOS'
cd /var/log/installer || exit 1
j=installer-journal.txt
[ -f "$j" ] || { echo "no $j"; exit 1; }
ts='^[A-Z][a-z]{2} [ 0-9][0-9] [0-9]{2}:[0-9]{2}:[0-9]{2} '
ev=' subiquity_event(\.[0-9]+)?\[[0-9]+\]: '
echo "journal: $(grep -m1 -E "$ts" "$j" | cut -c1-15) to $(grep -E "$ts" "$j" | tail -1 | cut -c1-15)"
echo "events: $(grep -c -E "$ev" "$j")"
grep -E "$ev"' *(configuring apt|installing system|final system configuration|downloading and installing security updates)$' "$j" | sed -E "s/^(.{15}) .*$ev */\1  /"
EOS
```

Expected: a line `journal: <first time> to <last time>`, a line `events: <count>`, then eight lines, each a time and the name of a step; each of the four steps appears twice, at its start and at its finish. The journal's first line is the start of the installer's session; its last line is the moment the installer saved its logs, right after the install was complete and before "Reboot Now" was pressed. The install itself ran from the first `configuring apt` to the second `final system configuration`.

The pattern follows the installer's server at tag `24.04.5`: it sends its events to the journal, not to its debug log (`subiquity/server/server.py` lines 357 to 441); the step names are the descriptions in `subiquity/server/controllers/install.py` (lines 182, 308, 715 to 717 and 810); the journal is saved into the installed system by `subiquity/server/controllers/shutdown.py` (lines 71 to 75 and 100 to 127). The block was tested against sample lines of that shape, and Max ran it on the box on 2026-11-18 after the merge of PR #6: ten lines of the expected shape, 156 events (`docs/sync_addenda/2026-11-18_T02_block9.md`; row `k9_install_minutes` of `docs/reference.md`). `events: 0` would mean the journal names the events otherwise; nothing is changed either way.

A first version of this block, merged with the T01b closing packet, searched the server's debug log and found nothing there on 2026-11-18: erratum E-h in the quick-add section of the T01b thread in `docs/decision_log.md`.

## Since T03: the LAN address and the unlock

Phase 02 gives the box the first host address of the LAN subnet on its LAN port, and phase 03 puts dropbear into the initramfs on the same address. The qube's SSH configuration holds two more entries for it; `<ssh user>`, `<box address>` and `<dev-link key>` are the values of the blocks above, given by the thread in the chat.

```
Host symbiont-box-lan
    HostName 10.10.10.1
    User <ssh user>
    IdentityFile <dev-link key>
    IdentitiesOnly yes
    HostKeyAlias <box address>

Host symbiont-box-unlock
    HostName 10.10.10.1
    Port 22
    User root
    IdentityFile <dev-link key>
    IdentitiesOnly yes
    HostKeyAlias symbiont-box-unlock
```

`HostKeyAlias` of the first entry names the entry under which the qube already knows the box's host key, so the same key is accepted on the new address. The second entry has a name of its own, because the initramfs answers on the same address and port with another host key.

10. Qube: the box over its LAN address.

```bash
ssh -o BatchMode=yes -o ConnectTimeout=5 symbiont-box-lan 'sudo -n true && echo SUDO_OK; uname -r'
```

Expected: `SUDO_OK` and the kernel's version. No connection: block 1 first; then the box may be waiting for its passphrase (block 11).

11. Qube: unlock the disk after a reboot or a power cut. The passphrase is typed in this terminal and nowhere else.

```bash
ssh -t symbiont-box-unlock cryptroot-unlock
```

Expected: at the first connection ssh shows the initramfs's host key; its fingerprint is the one phase 03 reported (`docs/runs/2026-11-20_T03/wait-unlock.txt` for this install). Then `Please unlock disk dm_crypt-0:`; nothing is shown while typing. After the right passphrase: `cryptsetup: dm_crypt-0 set up successfully`, and the connection closes by itself. After three wrong entries the connection closes with `maximum number of tries exceeded`; connect again, the prompt comes back (row `cryptroot_unlock_tries` of `docs/reference.md`). `PTY allocation request failed`: press Ctrl-C and type nothing, the passphrase would be shown. About a minute later block 10 answers.

12. What a connection to `symbiont-box-unlock` shows once the system is up: `WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!`. That is the installed system's sshd answering on the same address and port; nothing is wrong and nothing needs removing. Use `symbiont-box-lan`.

## Limits

- After a restart of the qube the adapter has to be attached from dom0 (block 2). Qubes R4.3 can attach an assigned device by itself; that was not tried here.
- From T01b until phase 02 has run, the box has no IPv4 address on its LAN port. It is then reached over the router at the DHCP address of its WAN port (D32), or over IPv6 link-local on the dev link (D31).
- To remove the keeper: delete its two lines from `/rw/config/rc.local` and the script; `sudo systemctl stop symbiont-devlink` stops it at once.
