# The T03 companion thread's own measurements (D64)

What the thread that accompanied T03 measured outside the box, on 2026-11-20, kept here because reference rows and decisions cite it. None of it ran on the box, and nothing here is a validation of the box: these are consistency checks of mechanisms, made before the session's plan was approved or before a decision was written, and the session's run folder one level up holds what the box then did.

Where it ran: the thread's workspace, a Linux container with the userland of Ubuntu 24.04.5 (the box's release) and the package lists of that day, kernel `6.18.44`, without IPv6 and without dummy devices. Network experiments ran in network namespaces of their own on veth and tap interfaces. Package versions stand in the transcript's header and in its section headings.

| File | What it is |
|---|---|
| `workspace_transcript.txt` | the outputs, in fourteen sections; sections 1 to 6 before the plan, 7 to 9 for round 2 of the plan review, 10 and 11 for O12 (D68), 12 for the bridge's gateway address seen from the LAN, 13 for the fetch of the pinned engine archives by their release URL, 14 for the headers of the two small models |
| `scripts/*.sh.txt` | the scripts of sections 1 to 3, 7 and 8 as they ran |
| `scripts/read_gguf_meta.py.txt` | section 14: reads a GGUF file's metadata from its first bytes, fetched by a range request |
| `packages_read.sha256` | the sha256 of the five noble package archives that were unpacked and read, not installed (dropbear-initramfs, dropbear-bin, cryptsetup-initramfs, initramfs-tools, initramfs-tools-core); the line numbers the documents cite are those of these archives |
| `o12/units/` | the unit files of section 11: a stand-in for the engine in a network namespace of its own, the socket unit in the host's namespace, the proxy that joins the engine's namespace; `engine.service.d/wait.conf` is the drop-in of cases (b) and (h), written inside the instance during the run and put here from the transcript's commands |
| `o12/engine_standin.py.txt` | the stand-in: a "router" on 127.0.0.1:8081 that checks a key and an "instance" on a port the kernel picks that checks nothing; it is not `llama-server` |
| `o12/wait_port.py.txt` | the start condition of case (b): waits until a port accepts a connection |
| `o12/run_private_systemd.sh.txt` | how the private systemd 255.4 instance of section 11 was started: its own PID, mount and network namespaces and an overlay root |
| `o12/lan_reaches_bridge_address.sh.txt` | section 12: a host on the LAN and a socket on a bridge's gateway address of the box, with and without the socket bound to the bridge device |

Conventions of this folder:

- Scripts and Python files carry the suffix `.txt`: they are records of what ran, not tools of the repository, and the repository's linters do not read them. Their absolute paths are the workspace's.
- Five hardware addresses in the transcript, those of throwaway tap and veth interfaces of the workspace, are masked as `<mac>`. Addresses are the default LAN subnet, loopback, the default Vault bridge's gateway and the documentation ranges.
- The key in the unit experiment was the placeholder `example-not-a-secret`.

What the transcript does not show: anything run with `llama-server` (the two pinned archives were fetched and hashed in section 13, and the workspace's permission system refused to execute the binary), anything with the sandbox directives the engine's units will carry, the box's kernel, a LAN that holds only an IPv6 link-local address. The sections say so where it matters.

One incident of the workspace, recorded as erratum (g) of the thread's closing packet: a first attempt at section 11 started the private systemd instance without a root of its own, and its boot units emptied the workspace's `/tmp`, where the unpacked package sources lay. The archives' sha256 above and the versions in the documents identify what was read. The link to the session's commit-signing helper lay there as well; the thread put it back before it committed the packet.
