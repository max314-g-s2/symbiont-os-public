# [The reference build] Security & Logging Guide v1.0

> **Where this comes from.** The security and logging guide of the reference build, the hand-built system that
> SymbiontOS re-implements as an installer. The original carries the date February 2026.
>
> **What this file is.** A publication-safe version of that guide, made by redaction and one reduction. The
> reference build's earlier name is gone: in the title it reads "[The reference build]", elsewhere `<name>`. A user
> name reads `<user>`, the mail address of the audit key `<mail>`, one address in an example command `<address>`,
> and the hardware address inside the name of one interface `<hardware address>`. Every em-dash of the original is
> replaced by a comma or a colon (docs/spec.md section 11). One thing was removed: the third sentence of the
> closing line. No other statement was removed and no other word was changed. The counts stand in the list at the
> end.
>
> **What it is not.** The reference build is trusted and not tested. Every number, every command and every claim
> below is the reference build's own statement. It says how the logs of the reference build were collected, read
> and repaired by hand; it does not say how SymbiontOS logs. What this repository has measured stands in
> docs/reference.md with its locator; what was captured from the reference build on 2026-11-18 stands in
> docs/reference-build.md.

**How to collect, import, decrypt, and verify every log the \<name\> system produces. How to reset broken HMAC chains and troubleshoot security components.**

**Companion to:** \<name\> Implementation Guide v4.1, Integration Guide v6.0, Update Guide v4.1, Operations Manual v1.0
**System:** GMKtec NucBox K9, Ubuntu Server 24.04 LTS, Qubes OS 4.2 Client
**Version:** 1.0 (February 2026)

---

# Overview: What Gets Logged and Where

The \<name\> system produces seven categories of security logs across the host machine. Some logs are automatically deleted after 7 days (pcap files) or 30 days (sealed GPG files). For long-term forensic compliance, all logs must be regularly imported to the Qubes PC.

| Log Category | Location on Mini PC | Format | Auto-Delete | Import Priority |
|---|---|---|---|---|
| HMAC-chained audit log | `/var/log/audit/audit_chain.log` | JSON lines (plaintext) | No | **Critical** |
| GPG-sealed audit snapshots | `/var/log/audit/sealed/*.gpg` | GPG-encrypted | 30 days | **Critical** |
| Packet captures | `/var/log/pcap/*.pcap` / `*.pcap.gz` | pcap (binary) | 7 days | High |
| USB forensic events | `/var/log/usb-forensic.log` | Plaintext | Monthly rotation | High |
| NVMe tamper alerts | `/var/log/nvme-tamper-alerts.log` | Plaintext | No | High |
| Unbound DNS query log | `/var/log/unbound/unbound.log` | Plaintext | Logrotate | Medium |
| DNS tunneling detection | Cron output in syslog | Syslog | Logrotate | Medium |

**The single most important log** is the HMAC-chained audit log. It cryptographically chains every security event (air-gap toggles, USB insertions, NVMe checks, log sealings) into an unbreakable sequence. If anyone tampers with any entry, the chain breaks and the tampering is immediately detectable.

**The GPG-sealed snapshots** are encrypted copies of the audit log taken hourly. They can only be decrypted on the Qubes vault, even root on the mini PC cannot read them. This provides confidentiality on top of the HMAC chain's integrity.

---

# 1. Regular Log Import Schedule

Perform this import weekly (or before each pcap auto-deletion cycle). The entire procedure takes approximately 5–10 minutes.

## 1.1: Prepare the Qubes PC

Create a storage location in an appropriate qube. For maximum security, use a dedicated qube with no internet access:

```bash
# In the storage qube (or any qube with SSH access to 10.10.10.1):
mkdir -p ~/<name>-logs/audit-sealed
mkdir -p ~/<name>-logs/audit-plaintext
mkdir -p ~/<name>-logs/pcap
mkdir -p ~/<name>-logs/usb
mkdir -p ~/<name>-logs/nvme
mkdir -p ~/<name>-logs/dns
```

## 1.2: Import GPG-Sealed Audit Logs

The sealed `.gpg` files are owned by `audit-sealer` on the mini PC (not readable by `<user>`). You need sudo to copy them to `/tmp` first.

```bash
# Step 1: Copy sealed files to /tmp on the server (readable by <user>)
ssh <user>@10.10.10.1 "sudo bash -c 'cp /var/log/audit/sealed/audit_chain_*.gpg /tmp/ 2>/dev/null && chmod 644 /tmp/audit_chain_*.gpg'"

# Step 2: Pull the files to your Qubes qube
scp <user>@10.10.10.1:/tmp/audit_chain_*.gpg ~/<name>-logs/audit-sealed/

# Step 3: Clean up the temporary copies on the server
ssh <user>@10.10.10.1 "sudo rm -f /tmp/audit_chain_*.gpg"
```

## 1.3: Import the Current (Unsealed) Audit Log

This captures any events since the last hourly seal:

```bash
scp <user>@10.10.10.1:/var/log/audit/audit_chain.log \
    ~/<name>-logs/audit-plaintext/audit_chain_$(date +%Y%m%d).log
```

## 1.4: Import Packet Captures

Pcap files older than 1 day are compressed (`.pcap.gz`). Files older than 7 days are deleted. Import before the 7-day window closes.

```bash
# Import all pcap files (both compressed and uncompressed)
scp <user>@10.10.10.1:/var/log/pcap/*.pcap ~/<name>-logs/pcap/ 2>/dev/null
scp <user>@10.10.10.1:/var/log/pcap/*.pcap.gz ~/<name>-logs/pcap/ 2>/dev/null
```

## 1.5: Import USB Forensic Log

```bash
scp <user>@10.10.10.1:/var/log/usb-forensic.log \
    ~/<name>-logs/usb/usb-forensic_$(date +%Y%m%d).log
```

## 1.6: Import NVMe Tamper Alerts

```bash
scp <user>@10.10.10.1:/var/log/nvme-tamper-alerts.log \
    ~/<name>-logs/nvme/nvme-tamper-alerts_$(date +%Y%m%d).log 2>/dev/null
```

This file only exists if tamper alerts have been triggered. If the `scp` returns "No such file," that means no alerts have occurred, this is normal and good.

## 1.7: Import Unbound DNS Query Log

```bash
scp <user>@10.10.10.1:/var/log/unbound/unbound.log \
    ~/<name>-logs/dns/unbound_$(date +%Y%m%d).log
```

---

# 2. How to Decrypt and Read Each Log Type

## 2.1: Decrypting GPG-Sealed Audit Logs

The sealed `.gpg` files can **only** be decrypted in the Qubes vault qube where the private key lives. The mini PC cannot decrypt them, this is by design.

**Step 1: Transfer the `.gpg` files to the vault qube:**

From the qube where you downloaded the files, use Qubes inter-VM copy:

```bash
qvm-copy ~/<name>-logs/audit-sealed/
# Select your vault qube as the destination
```

**Step 2: In the vault qube, decrypt:**

```bash
cd ~/QubesIncoming/<source-qube>/audit-sealed/

# Decrypt a single file
gpg --output decrypted.log --decrypt audit_chain_20260225-120000.log.gpg
# GPG automatically uses the correct private key

# Decrypt all files
for f in audit_chain_*.gpg; do
    gpg --output "${f%.gpg}" --decrypt "$f"
done
```

If you use Split GPG, the vault qube will prompt for authorization. Approve it.

If GPG selects the wrong key, specify the audit key explicitly:

```bash
gpg --decrypt --try-secret-key <YOUR_AUDIT_KEY_FINGERPRINT> audit_chain_*.gpg
```

Find the fingerprint with:

```bash
gpg --list-keys "<mail>"
# The 40-character hex string on the pub line
```

**Step 3: Read the decrypted log:**

The decrypted file is JSON lines format, one JSON object per line:

```bash
# Pretty-print the log
cat decrypted.log | python3 -m json.tool --no-ensure-ascii

# Show just events and timestamps
cat decrypted.log | python3 -c "
import json, sys
for line in sys.stdin:
    e = json.loads(line)
    print(f\"{e['timestamp']}  {e['event']}\")
"
```

Each entry contains: `timestamp` (ISO 8601), `event` (description), `prev_hmac` (link to previous entry), `hmac` (integrity hash of this entry), and optionally `data` (JSON metadata).

## 2.2: Verifying the HMAC Chain in a Decrypted Log

After decrypting, you can verify the chain integrity without the HMAC key (structure check) or with the key (cryptographic check).

**Structure check (no key needed):** Verify that each entry's `prev_hmac` matches the previous entry's `hmac`:

```bash
python3 -c "
import json, sys

prev_hmac = '0' * 64  # Genesis value
for i, line in enumerate(open('decrypted.log'), 1):
    e = json.loads(line)
    if e['prev_hmac'] != prev_hmac:
        print(f'CHAIN BROKEN at entry {i}: prev_hmac mismatch')
        print(f'  Expected: {prev_hmac[:32]}...')
        print(f'  Got:      {e[\"prev_hmac\"][:32]}...')
        sys.exit(1)
    prev_hmac = e['hmac']
print(f'Structure check passed ({i} entries)')
"
```

**Cryptographic check (requires the HMAC key):** If you have a copy of `/etc/airgap/hmac.key`, you can run the full verification:

```bash
# Copy the HMAC key from the mini PC (one-time setup)
# The file is owned by root with 600 permissions, so copy via sudo + /tmp:
ssh <user>@10.10.10.1 "sudo cp /etc/airgap/hmac.key /tmp/hmac.key && sudo chmod 644 /tmp/hmac.key"
scp <user>@10.10.10.1:/tmp/hmac.key ~/<name>-hmac.key
ssh <user>@10.10.10.1 "sudo rm /tmp/hmac.key"

# Then verify with the key
python3 -c "
import hmac, hashlib, json, sys

key = open('$HOME/<name>-hmac.key', 'rb').read().strip()
prev = '0' * 64
for i, line in enumerate(open('decrypted.log'), 1):
    e = json.loads(line)
    body = f\"{e['timestamp']}|{e['event']}|{e['prev_hmac']}\"
    expected = hmac.new(key, body.encode(), hashlib.sha256).hexdigest()
    if expected != e['hmac']:
        print(f'HMAC MISMATCH at entry {i}')
        sys.exit(1)
    if e['prev_hmac'] != prev:
        print(f'CHAIN BROKEN at entry {i}')
        sys.exit(1)
    prev = e['hmac']
print(f'Full cryptographic verification passed ({i} entries)')
"
```

## 2.3: Reading the Plaintext Audit Log

The current (unsealed) audit log at `/var/log/audit/audit_chain.log` is plain JSON lines, no decryption needed.

```bash
# On the mini PC:
sudo cat /var/log/audit/audit_chain.log | python3 -m json.tool

# Or show a summary:
sudo cat /var/log/audit/audit_chain.log | python3 -c "
import json, sys
for line in sys.stdin:
    e = json.loads(line)
    print(f\"{e['timestamp']}  {e['event']}\")
"
```

## 2.4: Reading Packet Captures (pcap)

pcap files require `tcpdump` or Wireshark to read.

**From the command line:**

```bash
# Read a pcap file (first decompress if .gz)
gunzip capture_enp171s0_2026-02-25_14-00.pcap.gz

# Show packet summaries
tcpdump -r capture_enp171s0_2026-02-25_14-00.pcap -n | head -50

# Filter by protocol
tcpdump -r capture_enp171s0_2026-02-25_14-00.pcap -n 'port 443'

# Filter by destination IP
tcpdump -r capture_enp171s0_2026-02-25_14-00.pcap -n 'dst host <address>'

# Show only DNS queries
tcpdump -r capture_enp171s0_2026-02-25_14-00.pcap -n 'port 53'

# Verify no traffic during air-gapped session (check WAN interface capture)
tcpdump -r capture_enp171s0_2026-02-25_14-00.pcap -n -c 1
# Expected during air-gap: "0 packets captured"
```

**With Wireshark (GUI):** Open the pcap file in Wireshark for full graphical analysis, protocol dissection, and conversation tracking.

## 2.5: Reading USB Forensic Logs

The USB forensic log is plaintext with one line per event:

```bash
cat ~/<name>-logs/usb/usb-forensic_20260225.log
```

Each line contains: timestamp, hostname, `usb-forensic:` tag, and device details including `ACTION` (add/remove), `VID` (vendor ID), `PID` (product ID), `SERIAL`, `VENDOR`, `DEVICE`, and `DEVPATH`.

**To check for unauthorized USB devices during a specific time window:**

```bash
grep "ACTION=add" usb-forensic_20260225.log | awk -F'T' '{print $1, $2}' | sort
```

**To cross-reference with USBGuard blocks:**

```bash
ssh <user>@10.10.10.1 "sudo ausearch -k usb_mount --interpret --start 02/25/2026 08:00:00"
```

## 2.6: Reading NVMe Tamper Alerts

The tamper alert log is plaintext:

```bash
cat ~/<name>-logs/nvme/nvme-tamper-alerts_20260225.log
```

Each line contains: ISO timestamp, severity (`CRITICAL` or `WARNING`), and a description. `CRITICAL` alerts indicate possible physical tampering (serial number change, unsafe shutdown increase, power-on hours decrease). `WARNING` alerts indicate unexpected but non-conclusive changes (firmware update, power cycle increase above threshold).

## 2.7: Reading Unbound DNS Query Logs

Unbound logs show every DNS query processed by the system:

```bash
# Show all queries
cat ~/<name>-logs/dns/unbound_20260225.log

# Filter for a specific domain
grep "google.com" unbound_20260225.log

# Show queries during a specific hour
grep "2026-02-25 14:" unbound_20260225.log
```

Each line contains: timestamp, client IP, query type (A, AAAA, etc.), domain name, and response status.

---

# 3. Resetting a Broken HMAC Chain

The HMAC chain can break in three scenarios: concurrent writes during boot without file locking (fixed in the current logger, but possible if the logger was modified), manual editing of the log file, or corruption from disk errors.

## 3.1: Diagnosing the Break

```bash
sudo python3 /opt/audit-logger/logger.py verify
```

If broken, the output identifies the exact entry number where the chain fails. Examine the entries around the break:

```bash
# Show entries around the break point (replace N with the reported entry number)
sudo head -N /var/log/audit/audit_chain.log | tail -5 | python3 -m json.tool
```

**If multiple consecutive entries share the same `prev_hmac`:** This was a concurrency issue (boot-time race condition). The `fcntl` locking fix should prevent recurrence.

**If a single entry has mismatched HMAC values:** The log was modified after writing, or disk corruption occurred.

## 3.2: Full Chain Reset Procedure

This procedure archives the broken chain and starts fresh. The archived chain is preserved for forensic reference.

```bash
# Step 1: Archive the broken chain
sudo cp /var/log/audit/audit_chain.log \
    /var/log/audit/audit_chain_broken_$(date +%Y%m%d_%H%M%S).log

# Step 2: Empty the log file (do NOT delete it, other processes may have handles)
sudo truncate -s 0 /var/log/audit/audit_chain.log

# Step 3: DELETE the state file
# CRITICAL: You MUST use `rm -f`, NOT `truncate -s 0`.
# An empty (zero-byte) state file causes load_last_hmac() to return ""
# instead of GENESIS_IV ("0" * 64), which immediately breaks entry 1.
# Deleting the file causes it to not exist, which correctly returns GENESIS_IV.
sudo rm -f /var/lib/audit-logger/last_hmac

# Step 4: Write a new genesis entry
sudo python3 /opt/audit-logger/logger.py log \
    "CHAIN REINIT: broken chain archived at audit_chain_broken_$(date +%Y%m%d)*.log. Reason: <describe reason>"

# Step 5: Verify the new chain is clean
sudo python3 /opt/audit-logger/logger.py verify
# Expected: "Chain verified OK (1 entries)"
```

## 3.3: What NOT to Do

**Do not `truncate -s 0` the state file.** This is the single most important warning in this guide. The state file at `/var/lib/audit-logger/last_hmac` stores the HMAC of the most recent entry. The logger checks if the file *exists*, if it does not exist, it uses the genesis value (`"0" * 64`). If the file exists but is empty, the logger reads an empty string, which is not the genesis value, and the first entry of the new chain will have an incorrect `prev_hmac`.

**Do not delete the log file.** Use `truncate -s 0` for the log file (not the state file). Other processes (the sealing timer, the toggle script) may have open file handles to the log. Deleting and recreating it can cause those handles to write to the old (now-deleted) inode.

**Do not edit individual entries.** Any modification to any entry breaks the chain at that point and all subsequent entries.

## 3.4: Importing the Broken Chain to Qubes Before Reset

Before resetting, import the broken chain to Qubes for forensic analysis:

```bash
scp <user>@10.10.10.1:/var/log/audit/audit_chain.log \
    ~/<name>-logs/audit-plaintext/audit_chain_broken_$(date +%Y%m%d).log
```

---

# 4. Troubleshooting Security Components

## 4.1: GPG Sealing Timer Not Running

**Symptom:** No new `.gpg` files in `/var/log/audit/sealed/`.

```bash
# Check the timer
systemctl list-timers <name>-seal-logs.timer --no-pager

# If the timer is not listed, enable it
sudo systemctl enable --now <name>-seal-logs.timer

# Test manually
sudo /usr/local/bin/<name>-seal-logs.sh
```

**If sealing hangs:** The GPG ownertrust is missing. The script waits for interactive confirmation that never arrives. Fix:

```bash
KEYFP=$(sudo -u audit-sealer gpg --list-keys --with-colons "<mail>" \
  | awk -F: '/^fpr:/{print $10; exit}')
echo "${KEYFP}:6:" | sudo -u audit-sealer gpg --import-ownertrust

# Verify trust level
sudo -u audit-sealer gpg --list-keys "<mail>"
# Must show [ultimate]
```

**If the encryption subkey has expired:** See Section 5 (Subkey Rotation).

## 4.2: GPG Public Key Lost on Mini PC

If the audit-sealer's keyring is corrupted or the key is missing:

```bash
# Check
sudo -u audit-sealer gpg --list-keys "<mail>"
# If "No public key" or no output:
```

Re-import from the Qubes vault:

```bash
# On Qubes vault:
gpg --armor --export "<mail>" > ~/<name>-audit-pubkey.asc
# Transfer to mini PC via qvm-copy + scp

# On mini PC:
cp /home/<user>/<name>-audit-pubkey.asc /tmp/
sudo -u audit-sealer gpg --import /tmp/<name>-audit-pubkey.asc
rm /tmp/<name>-audit-pubkey.asc

# Set ownertrust
KEYFP=$(sudo -u audit-sealer gpg --list-keys --with-colons "<mail>" \
  | awk -F: '/^fpr:/{print $10; exit}')
echo "${KEYFP}:6:" | sudo -u audit-sealer gpg --import-ownertrust

rm /home/<user>/<name>-audit-pubkey.asc
```

## 4.3: USBGuard Blocking Everything

If USBGuard blocks all USB devices including your keyboard:

```bash
# SSH in from Qubes (keyboard not needed)
ssh <user>@10.10.10.1

# List blocked devices
sudo usbguard list-devices

# Allow all currently blocked devices
sudo usbguard list-devices | grep 'block' | awk '{print $1}' | while read id; do
    sudo usbguard allow-device "$id" --permanent
done

# Or regenerate the policy from scratch
sudo systemctl stop usbguard
sudo usbguard generate-policy > /tmp/usbguard-rules.conf
sudo install -m 0600 /tmp/usbguard-rules.conf /etc/usbguard/rules.conf
sudo systemctl start usbguard
```

## 4.4: NVMe Tamper Check False Positives

After expected events (routine reboot, power loss, firmware update), the tamper check will report alerts. Review them and update the baseline if legitimate:

```bash
# Run the check
sudo /usr/local/sbin/nvme-tamper-check.sh

# If all alerts match known activity, update the baseline
NVME_DEV=$(ls /dev/nvme?n1 | head -1)
sudo sh -c "smartctl --json -a '$NVME_DEV' > /etc/nvme-tamper/baseline.json"
sudo sh -c "sha256sum /etc/nvme-tamper/baseline.json > /etc/nvme-tamper/baseline.json.sha256"
```

The tamper check script automatically updates the baseline after a clean check (zero alerts). You only need to manually update after an alert that you have verified as legitimate.

## 4.5: Unbound DNS Log Not Rotating

If `/var/log/unbound/unbound.log` grows excessively large:

```bash
# Check if logrotate config exists
cat /etc/logrotate.d/unbound

# If missing, create it (from Integration Guide Phase 17, Step 17.8):
sudo tee /etc/logrotate.d/unbound << 'EOF'
/var/log/unbound/unbound.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    postrotate
        /usr/sbin/unbound-control log_reopen
    endscript
}
EOF

# Force immediate rotation
sudo logrotate -f /etc/logrotate.d/unbound
```

## 4.6: Packet Capture Filling Disk

If pcap files are not being cleaned up:

```bash
# Check current usage
du -sh /var/log/pcap/

# Manual cleanup
sudo find /var/log/pcap -name "*.pcap" -type f -mtime +1 -exec gzip -q {} \;
sudo find /var/log/pcap -name "*.pcap.gz" -type f -mtime +7 -delete
sudo find /var/log/pcap -name "*.pcap" -type f -mtime +7 -delete

# Verify the cleanup cron exists
cat /etc/cron.daily/pcap-cleanup
```

## 4.7: HMAC Key Lost or Corrupted

The HMAC key at `/etc/airgap/hmac.key` is used to compute chain entries. If it is lost or changed, existing entries cannot be verified and new entries will not chain correctly.

**If the key file is missing:** The system cannot log new entries or verify existing ones. This is a critical failure. If you have a backup of the key, restore it:

```bash
sudo cp /path/to/backup/hmac.key /etc/airgap/hmac.key
sudo chmod 600 /etc/airgap/hmac.key
```

**If the key file exists but verification fails on valid entries:** The key was changed. The existing chain is unverifiable with the new key. Archive the old log, reset the chain with the current key, and note the key change in the genesis entry.

**Prevention:** Back up `/etc/airgap/hmac.key` to the Qubes vault during initial deployment. Store it alongside the GPG private key.

## 4.8: tcpdump Not Capturing on WiFi

The WiFi interface (`wlan0`) uses a udev rule to start tcpdump when the adapter is plugged in. If the adapter was already plugged in during boot:

```bash
# Start manually (the udev rule only fires on plug events)
sudo systemctl start tcpdump@wlan0

# Verify
sudo systemctl status tcpdump@wlan0 --no-pager | head -3
```

If the Panda adapter was renamed back to its MAC-based name (the udev rename rule was deleted):

```bash
# Check the actual interface name
ip link show | grep wl
# If it shows wlx<hardware address> instead of wlan0, restore the rename rule:
sudo tee /etc/udev/rules.d/70-wifi-rename.rules << 'EOF'
SUBSYSTEM=="net", ACTION=="add", DRIVERS=="mt7921u", NAME="wlan0"
EOF
sudo udevadm control --reload-rules
# Unplug and replug the adapter
```

## 4.9: USB Forensic Log Cannot Be Edited or Deleted

The USB forensic log has the `+a` (append-only) attribute set at the kernel level, which prevents even root from editing or deleting it. This is intentional, it ensures forensic integrity. If you need to reset or archive the log manually (e.g., logrotate stopped working):

```bash
# Remove the append-only flag temporarily
sudo chattr -a /var/log/usb-forensic.log

# Now you can archive/rotate it
sudo cp /var/log/usb-forensic.log /var/log/usb-forensic.log.bak
sudo truncate -s 0 /var/log/usb-forensic.log

# Re-apply the append-only flag
sudo chattr +a /var/log/usb-forensic.log
```

The logrotate configuration at `/etc/logrotate.d/usb-forensic` normally handles the `chattr -a` / `chattr +a` cycle automatically in its pre/postrotate scripts. If logrotate stops working for this file, check that the configuration still contains both `chattr` commands.

---

# 5. GPG Subkey Rotation

The cv25519 encryption subkey expires after 2 years from deployment. **Rotate BEFORE expiry.** Set a calendar reminder for 23 months from deployment (approximately January 2028).

Between the moment the subkey expires and the moment you import the renewed key, the sealing timer will fail silently, GPG refuses to encrypt for an expired subkey.

## 5.1: Generate a New Subkey (Qubes Vault)

```bash
# In the vault qube:
KEYFP=$(gpg --list-keys --with-colons "<mail>" \
  | awk -F: '/^fpr:/{print $10; exit}')

gpg --batch --passphrase '' --pinentry-mode loopback \
  --quick-add-key "$KEYFP" cv25519 encr 2y

# Export the updated public key
gpg --armor --export "<mail>" > ~/<name>-audit-pubkey-renewed.asc

# Transfer to mini PC
qvm-copy ~/<name>-audit-pubkey-renewed.asc
# Then from the networked qube:
scp ~/QubesIncoming/vault/<name>-audit-pubkey-renewed.asc <user>@10.10.10.1:~/
```

## 5.2: Import the Renewed Key (Mini PC)

```bash
cp /home/<user>/<name>-audit-pubkey-renewed.asc /tmp/
sudo -u audit-sealer gpg --import /tmp/<name>-audit-pubkey-renewed.asc
rm /tmp/<name>-audit-pubkey-renewed.asc
rm /home/<user>/<name>-audit-pubkey-renewed.asc
```

GPG automatically uses the newest valid encryption subkey for future sealing operations. Old sealed files remain decryptable, the old private subkey persists in the vault keyring.

## 5.3: Verify the Rotation

```bash
# Check that the new subkey appears
sudo -u audit-sealer gpg --list-keys --with-subkey-fingerprints "<mail>"
# Expected: two sub lines, the old (expired or expiring) and the new one

# Test sealing
sudo /usr/local/bin/<name>-seal-logs.sh
# Expected: "Sealed: ..." with no errors
```

---

# 6. Complete Log Import Script

For convenience, here is a single script that imports all logs from the mini PC to the Qubes PC. Save it in your Qubes qube and run it weekly.

```bash
#!/bin/bash
# <name>-log-import.sh, Import all <name> logs to Qubes PC
# Run from a Qubes qube with SSH access to 10.10.10.1
# Usage: bash <name>-log-import.sh

set -euo pipefail

HOST="<user>@10.10.10.1"
DATE=$(date +%Y%m%d)
BASE="$HOME/<name>-logs"

mkdir -p "$BASE"/{audit-sealed,audit-plaintext,pcap,usb,nvme,dns}

echo "=== Importing GPG-sealed audit logs ==="
ssh "$HOST" "sudo bash -c 'cp /var/log/audit/sealed/audit_chain_*.gpg /tmp/ 2>/dev/null && chmod 644 /tmp/audit_chain_*.gpg'" 2>/dev/null || true
scp "$HOST":/tmp/audit_chain_*.gpg "$BASE/audit-sealed/" 2>/dev/null || echo "  No new sealed logs"
ssh "$HOST" "sudo rm -f /tmp/audit_chain_*.gpg" 2>/dev/null || true

echo "=== Importing current audit log ==="
scp "$HOST":/var/log/audit/audit_chain.log "$BASE/audit-plaintext/audit_chain_${DATE}.log" 2>/dev/null || echo "  Failed"

echo "=== Importing packet captures ==="
scp "$HOST":/var/log/pcap/*.pcap "$BASE/pcap/" 2>/dev/null || true
scp "$HOST":/var/log/pcap/*.pcap.gz "$BASE/pcap/" 2>/dev/null || true
echo "  $(ls "$BASE/pcap/" 2>/dev/null | wc -l) files total"

echo "=== Importing USB forensic log ==="
scp "$HOST":/var/log/usb-forensic.log "$BASE/usb/usb-forensic_${DATE}.log" 2>/dev/null || echo "  No USB log"

echo "=== Importing NVMe tamper alerts ==="
scp "$HOST":/var/log/nvme-tamper-alerts.log "$BASE/nvme/nvme-tamper-alerts_${DATE}.log" 2>/dev/null || echo "  No alerts (good)"

echo "=== Importing Unbound DNS log ==="
scp "$HOST":/var/log/unbound/unbound.log "$BASE/dns/unbound_${DATE}.log" 2>/dev/null || echo "  Failed"

echo ""
echo "=== Import complete ==="
echo "Sealed audit logs: $(ls "$BASE/audit-sealed/"*.gpg 2>/dev/null | wc -l) files"
echo "Pcap files: $(ls "$BASE/pcap/" 2>/dev/null | wc -l) files"
echo ""
echo "To decrypt sealed logs, transfer .gpg files to your vault qube and run:"
echo "  gpg --output decrypted.log --decrypt audit_chain_*.gpg"
```

---

# 7. Security Component Reference

## 7.1: Service Status Commands

| Component | Check Command |
|-----------|--------------|
| HMAC audit chain | `sudo python3 /opt/audit-logger/logger.py verify` |
| GPG sealing timer | `systemctl list-timers <name>-seal-logs.timer` |
| Unbound DNS | `sudo systemctl status unbound` |
| tcpdump (WAN) | `sudo systemctl status tcpdump@enp171s0` |
| tcpdump (LAN) | `sudo systemctl status tcpdump@enp170s0` |
| tcpdump (WiFi) | `sudo systemctl status tcpdump@wlan0` |
| USBGuard | `sudo systemctl status usbguard` |
| NVMe tamper | `sudo /usr/local/sbin/nvme-tamper-check.sh` |
| AppArmor (Ollama) | `sudo aa-status \| grep docker-ollama-ipex` |
| Knowledge watchdog (insecure) | SSH to VM: `sudo systemctl status knowledge-watcher` |
| Knowledge watchdog (secure) | SSH to VM: `sudo systemctl status knowledge-watcher` |
| Ollama nftables restriction | `sudo nft list table inet ollama_restrict` |
| Air-gap toggle | `sudo llm-toggle verify` (only after `offline`) |

## 7.2: Log Retention Policies

| Log | On Mini PC | Recommended Qubes Import |
|-----|-----------|-------------------------|
| HMAC audit chain | Indefinite (grows continuously) | Weekly |
| GPG-sealed snapshots | 30 days (auto-deleted) | Weekly (before 30-day window) |
| Packet captures | 7 days (auto-deleted) | Weekly (before 7-day window) |
| USB forensic log | Monthly rotation, 12 months retention | Monthly |
| NVMe tamper alerts | Indefinite | Monthly |
| Unbound DNS log | Daily rotation, 7 days retention | Weekly |

## 7.3: File Permissions Reference

| Path | Owner | Permissions | Notes |
|------|-------|------------|-------|
| `/etc/airgap/hmac.key` | root:root | 600 | HMAC signing key, backup to vault |
| `/var/log/audit/audit_chain.log` | root:root | 644 + ACL | audit-sealer has read via ACL |
| `/var/log/audit/sealed/` | audit-sealer | 750 | Only audit-sealer can write |
| `/var/log/usb-forensic.log` | root:adm | 640 + `+a` attr | Append-only flag prevents deletion |
| `/var/log/pcap/` | root:root | 755 | tcpdump runs as root |
| `/etc/nvme-tamper/baseline.json` | root:root | 644 | Readable for monitoring |
| `/var/lib/audit-logger/last_hmac` | root:root | 644 | HMAC chain state, delete to reset, never truncate |

---

*Your data never leaves your physical control. Your logs prove it.*

---

## What was redacted and reduced in this file

- the earlier name of the reference build, in the title, as "[The reference build]": 1
- the earlier name, in the name of a product or a document, as `<name>`: 4
- the earlier name, inside a name or a path, as `<name>`: 40
- user names, as `<user>`: 23
- mail addresses, as `<mail>`: 9
- addresses in a command, as `<address>`: 1
- hardware addresses, inside the name of an interface, as `<hardware address>`: 1
- em-dashes replaced by a comma or a colon: 17
- credentials, host names of a machine, WAN addresses, key fingerprints: none
- reductions: the third sentence of the closing line: 1
