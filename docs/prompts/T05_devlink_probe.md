# Probe from the dev link: T05 (the T05 companion thread, 2026-11-21)

A block for Max, not a prompt for a session. He runs it in the dev qube at step 6 of the T05 handoff's run, when the session asks for the probe from the dev link, and gives its output to the session and to the thread. It answers acceptance item 6 of the handoff: from the dev link no port of the engine answers on a bridge's gateway address. It prints verdicts and one `RESULT` line. Its output names only the default addresses of `defaults.py` and the adapter's name, which docs/dev_link.md already holds, so it can enter the run folder as Max reports it.

What it does, in this order. It finds the interface that holds the dev link's address 10.10.10.2/24 (D32). Control 1, the link: a TCP connection to the box's LAN address on port 22. Then, for each of the two gateway addresses (the first hosts of the two default subnets): it adds a host route to that one address over the box's LAN address with `sudo -n ip route add`, asks the kernel which route is in effect for the address (`ip route get`) and makes no attempt where it is not that route; control 2, the route: port 22 on the gateway address over that route; then the engine's three ports, each with a limit of 3 s. At the end, and after a signal as well, it removes its routes and compares the qube's IPv4 routes with the ones before the block.

Why control 2. The box's sshd listens on every address (`docs/runs/2026-11-20_T04/probe-host-listeners.txt` line 1), and the base chain of phase 02 admits everything that arrives from the LAN. Port 22 on a bridge's gateway address therefore answers over the same route as the engine's ports, once the bridge holds its address: same address, same route, another port. Where it answers and the engine's ports do not, the silence belongs to the ports. Control 1 alone would show only that the link is up.

Why the route is checked before every attempt. The qube has no route to the two addresses (D32), and its default route leads to Max's router; 192.168.100.1 is an address that many cable modems hold. A route that was not added, or is not the one in effect, must not send the probe there and let it report silence, or a stranger's answer.

The `RESULT` lines:

- `RESULT: pass`: no port of the engine answered, and all three controls did. Acceptance item 6 holds.
- `RESULT: FAIL`: a port of the engine answered from the dev link; the line names it. Acceptance item 6 does not hold: the hole of status line 6 of the T03 thread's packet is open.
- `RESULT: NO ANSWER, BUT NO CONTROL EITHER`: no port answered, and port 22 on that gateway address did not answer over the same route either. The box then refuses the address from the LAN as a whole; the acceptance holds by its letter, and what shows that the engine's ports were refused is the rule's counter on the box, which the session reads.
- `RESULT: NOT SHOWN`: a line beginning with "problem:" says why (the dev link is down, the box does not answer on its LAN address, a route could not be added or is not in effect, another route to the address exists in the qube, the block was interrupted). Nothing is concluded; the output goes to the thread.
- `RESULT: STOP`: the block arrived changed. Its first line reads the whole block and runs it only if its digest is the one of the text the thread tested.

What it needs: bash, `python3`, iproute2 with JSON output and `sudo` without a password, which is the state of a Qubes AppVM. What it leaves: nothing; the last lines say how many of its routes it removed and whether the qube's routes are as before. A route that an interrupted earlier run left is adopted and removed.

What it does not show: that a socket is bound on a bridge's address at all (the probes from inside the VMs show that, acceptance item 5); anything over UDP or IPv6; the router's side, where the base chain admits SSH and the box's own DHCP replies only; a host that takes its address from the box's DHCP server, since the qube holds a static one (D32).

The sha256 of the block as it stands here, from its first line to its closing `PY` line with the final newline, is `96ef3a23dacd8839a597f83250d9927144775a1e850f229101abb0a7eaabecfc` (6538 bytes). It carries no value that is in the chat only.

Tested before it was given, in the thread's workspace on 2026-11-21 (network namespaces with stand-in listeners, the base ruleset as phase 02's template renders it at `883c0cb`, forwarding on and reverse-path filtering strict; not the box and not the qube): `docs/runs/2026-11-21_T05/thread/devlink_probe/transcript.txt`, with the topology and the runner beside it.

- The base ruleset alone: 6 of 6 ports answered, `RESULT: FAIL`. This is the measurement of row `bridge_address_from_lan` again, now with phase 02's ruleset loaded.
- With a part that drops the engine's ports from every interface but `lo` and the two bridges: 6 without an answer, controls answered, `RESULT: pass`. The same with a part that rejects by TCP reset (6 refused) and by an ICMP message (6 unreachable).
- With a part that drops a bridge's address from the LAN as a whole: `RESULT: NO ANSWER, BUT NO CONTROL EITHER`.
- Nothing listening on port 22 of the box; the dev link without its address; another route to a gateway address in the qube; `sudo` refusing; a route reported as added and not in effect while a "modem" on the default route holds 192.168.100.1 and listens on 8081 and 22: `RESULT: NOT SHOWN` each time, no attempt on an address without its route, and no route left.
- A route left by an earlier run: adopted, used and removed. The signals INT, TERM and HUP five seconds into the attempts: the routes removed, `RESULT: NOT SHOWN`.
- One character of the block changed on the way: its first line says NO and nothing runs.
- The block pasted into an interactive bash 5.2 on a pseudo-terminal with history expansion on: it runs unchanged.

Not tested: the qube itself (Fedora 43, Python 3.14, the qube's own firewall, which answers of an established connection pass); the box. Python 3.12 parses the block and Python 3.13 ran it.

```
python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "66cbfe7f5c508f0d"; print("the block arrived unchanged:", "yes" if ok else "NO"); exec(compile(s, "probe", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import errno, hashlib, json, signal, socket, subprocess, sys
LAN_GW, LINK_ADDR, LINK_PREFIX = "10.10.10.1", "10.10.10.2", 24
TARGETS = (("the Vault's bridge", "192.168.100.1"), ("the Studio's bridge", "192.168.200.1"))
PORTS, CONTROL_PORT, LIMIT = (8081, 8082, 8083), 22, 3.0
def run(*argv):
    return subprocess.run(argv, capture_output=True, text=True)
def ip_json(*args):
    r = run("ip", "-j", *args)
    try:
        return json.loads(r.stdout or "[]") if r.returncode == 0 else []
    except ValueError:
        return []
def link_iface():
    for link in ip_json("-4", "addr", "show"):
        for a in link.get("addr_info", []):
            if a.get("local") == LINK_ADDR and a.get("prefixlen") == LINK_PREFIX:
                return link.get("ifname")
    return None
def routes_digest():
    lines = sorted(run("ip", "-4", "route", "show", "table", "all").stdout.splitlines())
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()
def exact_route(addr):
    return ip_json("-4", "route", "show", "exact", addr + "/32")
def ours(route, iface):
    return route.get("gateway") == LAN_GW and route.get("dev") == iface
def in_effect(addr, iface):
    got = ip_json("-4", "route", "get", addr)
    return bool(got) and ours(got[0], iface)
def attempt(addr, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(LIMIT)
    try:
        s.bind((LINK_ADDR, 0))
        code = s.connect_ex((addr, port))
    except TimeoutError:
        return "no answer in %g s" % LIMIT
    except OSError as exc:
        code = exc.errno or -1
    finally:
        s.close()
    if code == 0:
        return "ANSWERED"
    if code == errno.ECONNREFUSED:
        return "refused"
    if code in (errno.EAGAIN, errno.ETIMEDOUT, errno.EINPROGRESS):
        return "no answer in %g s" % LIMIT
    return "unreachable (%s)" % errno.errorcode.get(code, code)
def stop(signum, frame):
    raise KeyboardInterrupt
for sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(sig, stop)
problems, added, adopted, results, controls = [], [], [], {}, {}
before = routes_digest()
iface = link_iface()
print("the dev link: an interface holds %s/%d: %s" % (LINK_ADDR, LINK_PREFIX, ("yes, " + iface) if iface else "NO"))
try:
    if not iface:
        problems.append("the dev link is down (block 1 of docs/dev_link.md)")
    else:
        controls["link"] = attempt(LAN_GW, CONTROL_PORT)
        print("control 1, the link (%s port %d): %s" % (LAN_GW, CONTROL_PORT, controls["link"].lower()))
        if controls["link"] != "ANSWERED":
            problems.append("the box does not answer on its LAN address: nothing can be shown")
    if not problems:
        for name, addr in TARGETS:
            found = exact_route(addr)
            if found and not all(ours(r, iface) for r in found):
                problems.append("another route to %s exists in the qube; nothing was changed for it" % addr)
                print("route to %s (%s): ANOTHER ROUTE EXISTS, not touched" % (addr, name))
                continue
            how = "left by an earlier run, adopted"
            if not found:
                r = run("sudo", "-n", "ip", "route", "add", addr + "/32", "via", LAN_GW, "dev", iface)
                how = "added" if r.returncode == 0 else "NOT ADDED (sudo or ip refused)"
            if not how.startswith("NOT"):
                added.append(addr)
                adopted += [addr] if found else []
            ok = in_effect(addr, iface)
            print("route to %s (%s) over %s on %s: %s, %s" % (addr, name, LAN_GW, iface, how, "in effect" if ok else "NOT IN EFFECT"))
            if not ok:
                problems.append("no route to %s over the dev link: no attempt was made on it" % addr)
                continue
            controls[addr] = attempt(addr, CONTROL_PORT)
            print("control 2, the route (%s port %d): %s" % (addr, CONTROL_PORT, controls[addr].lower()))
            for port in PORTS:
                results[(addr, port)] = attempt(addr, port) if in_effect(addr, iface) else "not tried (the route went away)"
                print("%s port %d (the engine, %s): %s" % (addr, port, name, results[(addr, port)]))
except KeyboardInterrupt:
    problems.append("interrupted")
finally:
    gone = 0
    for addr in added:
        run("sudo", "-n", "ip", "route", "del", addr + "/32", "via", LAN_GW, "dev", iface)
        gone += not exact_route(addr)
    same = routes_digest() == before
    as_before = "yes" if same else ("yes, but for the route an earlier run had left, which is removed too" if adopted and gone == len(added) else "NO")
    print("routes removed: %d of %d; the qube's routes are as before the block: %s" % (gone, len(added), as_before))
    if gone != len(added):
        problems.append("a route of this block is still there: sudo ip route del <address>/32")
want = len(TARGETS) * len(PORTS)
answered = sorted("%s:%d" % k for k, v in results.items() if v == "ANSWERED")
tried = [v for v in results.values() if not v.startswith("not tried")]
no_control = [a for _, a in TARGETS if controls.get(a) not in (None, "ANSWERED")]
print("the engine's ports: %d of %d tried; %d answered, %d refused, %d without an answer, %d unreachable" % (
    len(tried), want, len(answered), sum(v == "refused" for v in tried), sum(v.startswith("no answer") for v in tried),
    sum(v.startswith("unreachable") for v in tried)))
for p in problems:
    print("  problem:", p)
if answered:
    print("RESULT: FAIL (answered from the dev link: %s; acceptance 6 does not hold)" % ", ".join(answered))
    sys.exit(1)
if problems or len(tried) != want:
    print("RESULT: NOT SHOWN (see the problems; no port of the engine answered in what was tried)")
    sys.exit(2)
if no_control:
    print("RESULT: NO ANSWER, BUT NO CONTROL EITHER on %s (port %d did not answer over the same route, so the box answers nothing on that address from the LAN; the rule's counter on the box has to show that the engine's ports were refused there)" % (", ".join(no_control), CONTROL_PORT))
    sys.exit(3)
print("RESULT: pass (no port of the engine answers on a bridge's gateway address from the dev link; the link's control and both route controls answered)")
PY
```
