# Symbiont Companion

The desktop app on the Fedora host (Workstation, or Fedora in a Qubes AppVM): add a server,
test the connection, run the install wizard and the installer over SSH, unlock the disk at
boot, open the Console, Vault and Studio, and manage the sealing key. The function list for
v0.1 is fixed in Plan Section 4.3; Linux only in v0.1 (D13).

Tauri 2. Scaffolded in S10, packaged as RPM and AppImage in S11. Planned layout:

- `src-tauri/src/ssh.rs`: SSH and SFTP via `russh`, host key pinning, unlock dialog
- `src-tauri/src/install.rs`: upload, run `symbiont-install`, parse the JSON-lines progress,
  resume after a disconnect
- `src-tauri/src/keys.rs`: sealing keypair, public key upload, decryption of sealed snapshots
- `src/`: React and TypeScript UI
