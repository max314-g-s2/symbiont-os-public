# Check before the push: T04 (the T04 companion thread, 2026-11-20)

A block for Max, not a prompt for a session. He runs it in the dev qube when the session says that its last commit is ready, before every push of `task/T04`. It prints names, counts, paths and line numbers, never a value. A result other than `RESULT: clean`, a Python error included, is a stop: nothing is pushed, and the output goes to the thread. A value that the check finds has to leave every commit of the branch, not only the last one, which is possible as long as nothing is pushed.

It searches every object that is new on the branch (`git rev-list --objects main..HEAD`: every version of every file, and every commit message without its signature), the paths, every changed, staged or untracked file, the drafted body of the pull request (which `gh pr create` publishes and which lies outside the clone) and, for the Wi-Fi network's name, keys and private key blocks, the unredacted originals outside the clone. It holds the hash of the commit the session named as its last one, so that a commit made after the check cannot pass unseen; the base as a hash and not as a branch name, so that a local `main` that has moved cannot hide a commit; and, from the second push on, the head that is already on the remote, which has to be an ancestor, so that a rewrite stops. Commit messages matter twice: a squash merge copies them into the message of the commit on `main`.

By value: the login; the host name; the router-side address as dotted, as `/proc/net/route` prints it, hexadecimal, decimal, reverse or dashed, and inside an IPv6 address; every address of the router-side /24, dotted and as `/proc/net/route` prints it; the name of the key file; the name of the Wi-Fi network; the fingerprint of the installed system's host key.

By shape, unless `main` already holds the same token: a key (40 or more characters of the URL-safe base64 alphabet with both cases, two or more digits and 20 or more different characters, neither hexadecimal nor a completion id); a key fingerprint; an SSH public key; a private key block; a hardware address outside the documentation range of RFC 7042; a routed IPv6 address outside 2001:db8::/32; a pair of addresses in the notation of `/proc/net/route` outside the kept ranges; and, in files outside `docs/runs/` and `docs/benchmarks/`, a dotted address outside the kept ranges (D73, qc section H). Kept: loopback, unspecified, multicast, link-local, netmasks, the three documentation ranges, the default subnets that `main` names in `installer/symbiont_install/defaults.py`, and every /24 of which `main` already holds an address. The engine's own log stamp (`%d.%02d.%03d.%03d` before the level letter, `common/log.cpp` lines 126 to 133 at the pin) is not an address. Inside the run folders a dotted address is left to the driver's redaction on fetch, except the router-side /24, which is searched everywhere.

The block below is the third version, the one he ran before the second push, with the values taken out: each `<...>` stood for a value that is in the chat only, and for the path of the drafted body in his qube. The sha256 of the block as it stands here, from its `cd` line to its closing `PY` line with the final newline, is `450794317a99f00b4f78c6f8db13b9d3be9352586364b462d7a851cfb20b8c45` (16333 bytes). A thread that gives it again fills the values from what Max gives it and tests the block on a throwaway repository first, once with planted values and once without. The block tests itself in three ways. Its first line reads the whole block from the heredoc and runs it only if its digest is the one of the text the thread tested, so that a block that arrived changed stops instead of searching less; the digest belongs to the filled block and is a placeholder here. The control line proves that every pattern finds its own value and none finds a neighbour. The line after it compares the patterns that search by shape with the ones the thread tested, which holds for this copy as well (tried with one quantifier changed: the control still passes, this line says NO).

Given three times on 2026-11-20, each time complete in one message, and run twice. The first version, at about 15:45 UTC, did not read the body of the pull request and held neither the commit's hash nor the first line's digest; it was never run. Erratum of the thread: the body is published with the pull request and was outside what that version searched. The second, at about 22:30 UTC, after the session named its last commit and the path of the drafted body, ran at `5a0d475`: 185 new objects (127 blobs, 11 commits, 47 trees), 92 originals, the body of 41073 bytes, `RESULT: clean`. It took the base as the branch name `main` and the thread's expected output named 12 commits from the session's sentence where git counts 11; one read-only command (`git rev-parse main origin/main` and `git rev-list --count b6a85c3..HEAD`) showed the base to be `b6a85c3` before the push. Erratum of the thread: an expected output states as exact only what the thread measured. The third, at 23:00 UTC, for the two review fixes, ran at `ff398f9`: 195 new objects (130 blobs, 13 commits, 52 trees), 2 commits since the pushed head, `RESULT: clean`, every line as predicted from the thread's stand-in for the two commits. The thread ran the same block in its own clone on each pushed head and on the squash commit `66da33d`, its message of 241 lines included: clean each time.

Tested before it was given, in the thread's workspace (git 2.43.0, Python 3.13.18), with the values in:

- A throwaway repository with benign neighbours of every pattern (longer words that hold the login and the host name, the LAN subnet, documentation addresses in both notations, slices such as `[1::2]`, engine log lines, completion ids, the initramfs's fingerprint, package versions): `RESULT: clean`.
- The same repository with 31 planted items: each value in each notation, in a file version that a later commit corrects, in a commit message, in a path, in a changed, a staged and an untracked file, in the originals and in the body of the pull request; a key, a fingerprint, a public key, a private key block, a hardware address, two IPv6 addresses, a route pair and a dotted address. Every item is reported, `RESULT: STOP`, and none of the planted values stands in the output.
- A repository on the wrong branch, at another commit than the one named, without default subnets on `main`, without originals and without the body: the five problems are named. A branch that does not continue the pushed head: named as a rewrite.
- A stand-in for the session's two review fixes on top of `5a0d475` in the thread's clone, with the `.gitleaksignore` text as given: clean, with the counts the real head then showed.
- The block with one character changed on the way: its first line says NO and nothing runs.
- The block pasted into an interactive shell on a pseudo-terminal with history expansion on (bash 5.2.21): it runs unchanged; the exclamation marks of its patterns stand inside the heredoc.
- A branch that commits every one of the 1295 files of `main` at `b6a85c3` again with one more line (1193 new blobs): `RESULT: clean`. Nothing that `main` already holds trips the check when a commit rewrites the file.
- The ranges of the eleven pull requests so far, each with `main` set to its base. Clean: #2, #4, #5, #6, #7 (T02, 1120 objects), #8, #9, #11. On #10 (T03) it reports finding F1 by value in the four versions of `installer/tests/test_dev_install.py` that D67 names and in the message of `f574c8b`, and by shape; beside that, what T03 newly brought in and the review accepted: the initramfs's fingerprints (28 lines), the private ranges in the resolver's template, the redaction tests' own addresses and one hardware address. On #3 (T01) two lines, synthetic hardware addresses and one IPv6 address in an early version of a test. On #1 (Session 0) seven lines and the problem of a base without default subnets. The check would have stopped F1 before the push; it would also have stopped on what T03 legitimately introduced, which the thread would have had to judge from the paths and line numbers.

What it does not find, and cannot: what CI's gitleaks finds by its own rules (the two findings of D74 were a hash beside the word "key", which is no shape of this check); UUIDs and disk identifiers; identifiers of 32 hexadecimal digits (machine id, boot id); a dotted address inside the run folders that lies outside the router-side /24; the admin password of the dev config and the disk passphrase, which the thread does not hold by design. The thread's scan of the pull request by shape, after the push, stays.

```
cd ~/symbiont-os && python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "<the first 16 characters of the sha256 of the lines between this one and the closing PY, values filled in>"; print("the block arrived unchanged:", "yes" if ok else "NO"); exec(compile(s, "check", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import hashlib, ipaddress, os, pathlib, re, subprocess, sys
BRANCH, BASE, HEAD_EXPECTED = "task/T04", "b6a85c3d577727b1119a3f8dbca983b621b3a05f", "ff398f9fe9b6d73e8d30b9de10b0ed47a27cc783"
PUSHED = "5a0d4752320fd28bddb4f8cc21f4e48ea254e625"
PR_BODY, PR_BODY_REQUIRED = pathlib.Path("<path of the drafted body of the pull request, as the session named it>"), False
home = pathlib.Path(os.path.expanduser("~"))
archive = home / "symbiont-archive" / "t04-fetched"
LOGIN, HOST, ADDR, KEYFILE, SSID = "<login>", "<host name>", "<router-side address>", "<name of the key file>", "<name of the Wi-Fi network>"
SYSTEM_FP = "<fingerprint of the installed system's host key: the 43 characters after SHA256:>"
o = [int(x) for x in ADDR.split(".")]
net = "%d.%d.%d" % tuple(o[:3])
ROUTE_HEX = "%02X%02X%02X%02X" % (o[3], o[2], o[1], o[0])
NOHEX = (rb"(?<![0-9A-Fa-f])", rb"(?![0-9A-Fa-f])")
def word(s, flags=0):
    return re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(s.encode()) + rb"(?![A-Za-z0-9_])", flags)
def hexword(h):
    return re.compile(NOHEX[0] + h.encode() + NOHEX[1], re.I)
value_pats = {
    "login": word(LOGIN),
    "host name": word(HOST, re.I),
    "router-side address, dotted": re.compile(rb"(?<![0-9.])" + re.escape(ADDR.encode()) + rb"(?![0-9])"),
    "router-side address, as /proc/net/route prints it": hexword(ROUTE_HEX),
    "router-side address, hexadecimal": hexword("(?:0x)?%02x%02x%02x%02x" % tuple(o)),
    "router-side address, decimal": word(str(int(ipaddress.IPv4Address(ADDR)))),
    "router-side address, reverse or dashed": re.compile(
        (r"%d\.%d\.%d\.%d\.in-addr|(?<![0-9])(?<![0-9]-)%d-%d-%d-%d(?![0-9])(?!-[0-9])" % (o[3], o[2], o[1], o[0], *o)).encode(), re.I
    ),
    "router-side address, inside an IPv6 address": hexword("0{0,3}%x:0{0,3}%x" % (o[0] << 8 | o[1], o[2] << 8 | o[3])),
    "router-side network, dotted": re.compile(rb"(?<![0-9.])" + re.escape(net.encode()) + rb"\.[0-9]{1,3}(?![0-9])(?!/8)"),
    "router-side network, as /proc/net/route prints it": hexword("[0-9A-Fa-f]{2}" + ROUTE_HEX[2:]),
    "key file name": re.compile(re.escape(KEYFILE.encode())),
    "Wi-Fi name": word(SSID),
    "host key of the installed system": re.compile(re.escape(SYSTEM_FP.encode())),
}
KEY = "the shape of a key"
FPR = "a key fingerprint"
PUB = "an SSH public key"
PRIV = "a private key block"
MACN = "a hardware address outside the documentation range"
V6N = "an IPv6 address outside the documentation range"
RTN = "an address in the notation of /proc/net/route outside the kept ranges"
V4N = "an address outside the kept ranges, in a file outside the run folders"
TOKEN = re.compile(rb"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{40,}(?![A-Za-z0-9_-])")
CHAT_ID = re.compile(rb"chatcmpl-[A-Za-z0-9]{32}")
HEXONLY = re.compile(rb"[0-9A-Fa-f]+")
FPRINT = re.compile(rb"SHA256:([A-Za-z0-9+/]{43})(?![A-Za-z0-9+/])")
PUBKEY = re.compile(rb"AAAA[BCE][0-9A-Za-z+/]{60,}")
PRIVKEY = re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE" + rb" KEY-----")
MAC = re.compile(rb"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
V6 = re.compile(rb"(?<![\w.+~:-])\[?((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?:%[\w.-]+)?\]?(?:/\d{1,3})?(?![\w.+~:-])")
ROUTE = re.compile(rb"(?<![0-9A-Fa-f])(?=([0-9A-Fa-f]{8})(?:\t|\\t)([0-9A-Fa-f]{8})(?![0-9A-Fa-f]))")
V4 = re.compile(rb"(?<![\w.+~-])(\d{1,3}(?:\.\d{1,3}){3})(?:/\d{1,2})?(?![\w.+~-]|\.)(?! [IWED] )")
DOC4 = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
DOC6 = ipaddress.ip_network("2001:db8::/32")
ROUTED6 = [ipaddress.IPv6Network((first << 112, bits)) for first, bits in ((0x2000, 3), (0xFC00, 7), (0xFE80, 10))]
RUN_FOLDERS = ("docs/runs/", "docs/benchmarks/")
SIGNATURE = re.compile(rb"^gpgsig(?:-sha256)? .*\n(?: .*\n)*", re.M)
TESTED = "c6090eff7c82cd45"
intact = hashlib.sha256(b"\n".join(x.pattern for x in (TOKEN, CHAT_ID, HEXONLY, FPRINT, PUBKEY, PRIVKEY, MAC, V6, ROUTE, V4, SIGNATURE))).hexdigest()[:16] == TESTED
def git(*args, data=None, check=True):
    return subprocess.run(["git", *args], input=data, capture_output=True, check=check).stdout
defaults_text = git("show", BASE + ":installer/symbiont_install/defaults.py", check=False)
DEFAULT_NETS = [ipaddress.ip_network(m.decode()) for m in re.findall(rb'"(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})"', defaults_text)]
def kept4(a):
    v = int(a)
    mask = bool(v & 0x80000000) and (v | (v - 1)) == 0xFFFFFFFF
    return a.is_loopback or a.is_unspecified or a.is_multicast or a.is_link_local or mask or any(a in n for n in DOC4 + DEFAULT_NETS)
def kept6(a):
    if not any(a in n for n in ROUTED6):
        return True
    low = int(a) & 0xFFFFFFFFFFFFFFFF
    return a in DOC6 or low >> 8 == 0x02005EFFFE0053 or (a.is_link_local and low < 0x10000)
def shapes(data, handwritten):
    found = []
    for m in TOKEN.finditer(data):
        t = m.group(0)
        if (not HEXONLY.fullmatch(t) and not CHAT_ID.fullmatch(t) and re.search(rb"[A-Z]", t) and re.search(rb"[a-z]", t)
                and len(re.findall(rb"[0-9]", t)) >= 2 and len(set(t)) >= 20):
            found.append((KEY, t, m.start(), None))
    found += [(FPR, m.group(1), m.start(), None) for m in FPRINT.finditer(data) if len(set(m.group(1))) >= 20]
    found += [(PUB, m.group(0), m.start(), None) for m in PUBKEY.finditer(data)]
    found += [(PRIV, m.group(0), m.start(), None) for m in PRIVKEY.finditer(data)]
    for m in MAC.finditer(data):
        t = m.group(0).lower()
        if t not in (b"ff:ff:ff:ff:ff:ff", b"00:00:00:00:00:00") and not t.startswith(b"00:00:5e:00:53:"):
            found.append((MACN, t, m.start(), None))
    for m in V6.finditer(data):
        try:
            a = ipaddress.IPv6Address(m.group(1).decode())
        except ValueError:
            continue
        if not kept6(a):
            found.append((V6N, a.compressed.encode(), m.start(), None))
    for m in ROUTE.finditer(data):
        for t in (m.group(1), m.group(2)):
            a = ipaddress.IPv4Address(bytes(reversed(bytes.fromhex(t.decode()))))
            if not kept4(a):
                found.append((RTN, t.upper(), m.start(), int(a) >> 8))
    if handwritten:
        for m in V4.finditer(data):
            try:
                a = ipaddress.IPv4Address(m.group(1).decode())
            except ValueError:
                continue
            if not kept4(a):
                found.append((V4N, m.group(1), m.start(), int(a) >> 8))
    return found
def read_objects(shas):
    out = git("cat-file", "--batch", data=("\n".join(shas) + "\n").encode()) if shas else b""
    pos = 0
    for sha in shas:
        nl = out.index(b"\n", pos)
        head = out[pos:nl].split()
        size = int(head[2])
        yield sha, head[1].decode(), out[nl + 1 : nl + 1 + size]
        pos = nl + 1 + size + 1
main_holds, main_nets = set(), set()
main_blobs = [e.split(b"\t", 1)[0].split()[2].decode() for e in git("ls-tree", "-r", "-z", BASE).split(b"\0") if e and e.split()[1] == b"blob"]
for _, _, body in read_objects(main_blobs):
    for name, tok, _, net24 in shapes(body, True):
        main_holds.add((name, tok))
        main_nets.update(() if net24 is None else (net24,))
hits = []
def shown(name):
    return name if not any(p.search(os.fsencode(name)) for p in value_pats.values()) else "<name withheld>"
def scan(data, where, values=True, shape_names=None, handwritten=True, only=None):
    if values:
        for name, pat in value_pats.items():
            n = len(pat.findall(data)) if not only or name in only else 0
            if n:
                hits.append(f"  hit: {name} x{n} in {where}")
    if shape_names is None or shape_names:
        seen = {}
        for name, tok, start, net24 in shapes(data, handwritten):
            if (name, tok) not in main_holds and net24 not in main_nets and (shape_names is None or name in shape_names):
                seen.setdefault(name, []).append(data.count(b"\n", 0, start) + 1)
        for name, lines in seen.items():
            hits.append(f"  hit: {name} x{len(lines)} in {where}, first at line {lines[0]}")
branch = git("branch", "--show-current").decode().strip()
head = git("rev-parse", "HEAD").decode().strip()
base_shown = BASE[:7] if re.fullmatch(r"[0-9a-f]{40}", BASE) else BASE
ahead = int(git("rev-list", "--count", BASE + "..HEAD").decode())
base_ok = git("merge-base", BASE, "HEAD").strip() == git("rev-parse", BASE).strip()
since = int(git("rev-list", "--count", PUSHED + "..HEAD").decode()) if PUSHED else None
pushed_ok = not PUSHED or subprocess.run(["git", "merge-base", "--is-ancestor", PUSHED, "HEAD"]).returncode == 0
lines = git("rev-list", "--objects", BASE + "..HEAD").decode("utf-8", "surrogateescape").splitlines()
paths = dict((line.partition(" ")[0], line.partition(" ")[2]) for line in lines)
kinds = {}
for sha, typ, body in read_objects(list(paths)):
    path = paths[sha]
    kinds[typ] = kinds.get(typ, 0) + 1
    if path:
        scan(os.fsencode(path), "the path of object " + sha[:7], shape_names=())
    if typ == "commit":
        header, _, message = body.partition(b"\n\n")
        body = SIGNATURE.sub(b"", header + b"\n") + b"\n" + message
    if typ in ("blob", "commit"):
        scan(body, typ + " " + sha[:7] + ((" " + shown(path)) if path else ""), handwritten=not path.startswith(RUN_FOLDERS))
since_text = f", {since} of them since the pushed head {PUSHED[:7]}" if PUSHED else ""
print(f"branch {branch} at {head[:7]}, {ahead} commits ahead of {base_shown}{since_text}; objects new on the branch: {len(paths)} {dict(sorted(kinds.items()))}")
print(f"read for the allowances: {len(main_blobs)} files of {base_shown}, {len(DEFAULT_NETS)} default subnets, {len(main_holds)} tokens and {len(main_nets)} networks that {base_shown} already holds")
names = set(git("ls-files", "-m", "-o", "--exclude-standard", "-z").split(b"\0"))
names |= set(git("diff", "--cached", "--name-only", "-z").split(b"\0"))
names.discard(b"")
files = [p for p in (pathlib.Path(os.fsdecode(n)) for n in sorted(names)) if p.is_file()]
for p in files:
    scan(os.fsencode(str(p)), "the name of an uncommitted file", shape_names=())
    scan(p.read_bytes(), "uncommitted file " + shown(str(p)), handwritten=not str(p).startswith(RUN_FOLDERS))
print(f"uncommitted files (changed, staged or untracked): {len(files)}")
afiles = sorted(p for p in archive.rglob("*") if p.is_file()) if archive.is_dir() else []
for p in afiles:
    scan(p.read_bytes(), "archive file " + shown(str(p.relative_to(archive))), shape_names=(KEY, PRIV), only={"Wi-Fi name"})
print(f"archive files: {len(afiles)} (the Wi-Fi name, keys and private key blocks only; the originals hold the login and the addresses by design)")
pr_text = PR_BODY.read_bytes() if PR_BODY.is_file() else None
if pr_text is not None:
    scan(pr_text, "the pull request's body")
not_found = "not found" if PR_BODY_REQUIRED else "no draft at the earlier path (not required for this push; the thread reads the published body)"
print("the pull request's body:", not_found if pr_text is None else f"{len(pr_text)} bytes read")
sample_key = bytes(range(48, 58)) + bytes(range(65, 91)) + b"-_" + bytes(range(97, 102))
route = ROUTE_HEX.encode()
far = ("%d.%d.%d.%d" % (o[0] + 1, o[1], o[2], o[3])).encode()
far_route = ("%02X%02X%02X%02X" % (o[3], o[2], o[1], o[0] + 1)).encode()
far_mac = ":".join("%02x" % b for b in (0x52, 0x54, 0, 0x12, 0x34, 0x56)).encode()
own = {
    "login": b"x " + LOGIN.encode() + b"/y",
    "host name": b"host=" + HOST.swapcase().encode() + b".",
    "router-side address, dotted": b" " + ADDR.encode() + b":22",
    "router-side address, as /proc/net/route prints it": b"eth0\\t" + route + b"\\t",
    "router-side address, hexadecimal": b" 0x" + ("%02x%02x%02x%02x" % tuple(o)).encode() + b" ",
    "router-side address, decimal": b"=" + str(int(ipaddress.IPv4Address(ADDR))).encode() + b";",
    "router-side address, reverse or dashed": b"ip-" + ADDR.replace(".", "-").encode() + b".x",
    "router-side address, inside an IPv6 address": b"::ffff:" + ("%x:%x" % (o[0] << 8 | o[1], o[2] << 8 | o[3])).encode() + b" ",
    "router-side network, dotted": b"via " + net.encode() + b".1 dev",
    "router-side network, as /proc/net/route prints it": b"\t01" + route[2:].lower() + b"\t",
    "key file name": b"~/.ssh/" + KEYFILE.encode() + b".pub",
    "Wi-Fi name": b'ssid="' + SSID.encode() + b'"',
    "host key of the installed system": b"SHA256:" + SYSTEM_FP.encode(),
}
def names_of(text, handwritten=True):
    return sorted({name for name, *_ in shapes(text, handwritten)})
control = (
    all(value_pats[k].search(v) for k, v in own.items())
    and not value_pats["login"].search(b"un" + LOGIN.encode() + b"nted " + LOGIN.encode() + b"_x")
    and not value_pats["router-side address, dotted"].search(b"1" + ADDR.encode() + b" " + ADDR.encode() + b"0")
    and not value_pats["router-side network, dotted"].search(net.encode() + b".0/8 1" + net.encode() + b".7")
    and not value_pats["router-side address, as /proc/net/route prints it"].search(b"ab" + route + b"cd")
    and not value_pats["Wi-Fi name"].search(SSID.encode() + b"lity " + SSID.upper().encode() + b" " + SSID.lower().encode())
    and names_of(b"Bearer " + sample_key + b"\n") == [KEY]
    and names_of(b"SHA256:" + SYSTEM_FP.encode() + b" x") == sorted([FPR, KEY])
    and PUB in names_of(b"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + sample_key.replace(b"-", b"+").replace(b"_", b"/") + b" c")
    and names_of(b"-----BEGIN OPENSSH PRIVATE" + b" KEY-----") == [PRIV]
    and names_of(b"link/ether " + far_mac + b" brd ff:ff:ff:ff:ff:ff") == [MACN]
    and names_of(b"inet6 fe80::" + b"5054:ff:fe12:3456/64 scope link") == [V6N]
    and names_of(b"eth0\t00000000\t" + far_route + b"\t0003") == [RTN]
    and names_of(b'"eth0\\t' + far_route + b'\\t00000000\\t0001"') == [RTN]
    and names_of(b"nameserver " + far + b"\n") == [V4N]
    and names_of(b"nameserver " + far + b"\n", handwritten=False) == []
    and names_of(
        b"chatcmpl-" + sample_key[:32] + b" " + b"a1" * 32
        + b" example-not-a-secret-key-0000000000000000000 zeCommandListAppendLaunchKernelWithArguments SHA256:" + b"examplekey0" * 3 + b"0000000000"
        + b" 00:00:5e:00:53:01 00:00:00:00:00:00 [::1]:8082 [::]:22 ff02::1 2001:db8::7 fe80::200:5eff:fe00:5301 fe80:: x[1::2] y[::2]"
        + b" eth0\t00000000\t010200C0\t0003 127.0.0.1:8081 0.0.0.0 255.255.255.0 192.0.2.7"
        + b" 198.51.100.75 203.0.113.9 169.254.1.1 1.3.275.0-1build1 7.0.0-43.43~24.04.1 0.05.183.193 <ipv4> 1.27.110.155 I srv"
    ) == []
)
print("control (every pattern finds its own value, and none finds a neighbour):", "ok" if control else "FAILED")
print("the patterns are the ones the thread tested:", "yes" if intact else "NO")
problems = []
if branch != BRANCH:
    problems.append("the branch is not " + BRANCH)
if ahead < 1:
    problems.append("no commit ahead of " + base_shown)
if not head.startswith(HEAD_EXPECTED):
    problems.append("the head is not " + HEAD_EXPECTED[:7] + ", the commit the session named")
if PUSHED and not pushed_ok:
    problems.append("the pushed head " + PUSHED[:7] + " is not an ancestor of the head: the branch was rewritten")
if PUSHED and pushed_ok and since < 1:
    problems.append("no commit since the pushed head " + PUSHED[:7])
if pr_text is None and PR_BODY_REQUIRED:
    problems.append("the pull request's body is not where the session said")
if not base_ok:
    problems.append("the branch does not start at " + base_shown)
if not DEFAULT_NETS:
    problems.append("no default subnet read from " + base_shown)
if not afiles:
    problems.append("no archive files found")
if not control:
    problems.append("the control failed")
if not intact:
    problems.append("a pattern arrived changed: copy the block again")
for h in hits:
    print(h)
for p in problems:
    print("  problem:", p)
print("RESULT:", "STOP" if hits or problems else "clean")
sys.exit(1 if hits or problems else 0)
PY
```
