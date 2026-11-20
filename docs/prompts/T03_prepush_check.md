# Check before the push: T03 (the T03 companion thread, 2026-11-20)

A block for Max, not a prompt for a session. Before `git push -u origin task/T03` he ran it in the dev qube; it prints names and counts, never a value. It reads the Wi-Fi values from the file that only he holds and searches every object that is new on the branch (`git rev-list --objects main..HEAD`), every changed, staged or untracked file and, for the Wi-Fi values, the unredacted originals outside the clone. The control line proves that every pattern finds its own value. His output of 2026-11-20: `docs/sync_addenda/2026-11-20_T03_max_inputs.md`.

The block below is the one he ran with the values taken out: each `<...>` stood for a value that is in the chat only. A thread that gives it again fills them from what Max gives it and tests the block on a throwaway repository first, once with a planted value and once without.

What it did not find, and could not: the same kind of value in another notation. The two tokens of finding F1 were addresses as `/proc/net/route` prints them, and the thread's scan by shape met them only after the push (erratum (d) of the T03 thread's packet; D67; the second line of D73). A next version searches the router-side address and the box's other known addresses in that notation as well.

```
cd ~/symbiont-os && python3 -I - <<'PY'
import json, os, pathlib, re, subprocess, sys
home = pathlib.Path(os.path.expanduser("~"))
wifi = pathlib.Path(os.path.expanduser("<path of the Wi-Fi file>"))
archive = home / "symbiont-archive" / "t03-fetched"
w = json.loads(wifi.read_text(encoding="utf-8"))
def forms(v):
    return {v.encode(), json.dumps(v)[1:-1].encode(), json.dumps(v, ensure_ascii=False)[1:-1].encode()}
def word(b, flags=0):
    return re.compile(rb"(?<![A-Za-z0-9_])" + re.escape(b) + rb"(?![A-Za-z0-9_])", flags)
wifi_pats = {
    "wifi " + k: re.compile(b"|".join(re.escape(f) for f in sorted(forms(v), key=len, reverse=True)))
    for k, v in w.items()
}
local_pats = {
    "login": word(b"<login>"),
    "host name": word(b"<host name>", re.I),
    "router-side address": re.compile(rb"(?<![0-9.])<router-side address, each dot escaped>(?![0-9])"),
    "key file name": re.compile(rb"<name of the key file>|<name of the Wi-Fi file>"),
    "qube adapter": re.compile(rb"<hardware address of the qube's adapter>|<its link-local address>", re.I),
}
all_pats = {**wifi_pats, **local_pats}
hits = []
def shown(name):
    b = os.fsencode(name)
    return name if not any(p.search(b) for p in wifi_pats.values()) else "<name withheld>"
def scan(data, where, pats):
    for name, pat in pats.items():
        n = len(pat.findall(data))
        if n:
            hits.append(f"  hit: {name} x{n} in {where}")
def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, capture_output=True, check=True).stdout
branch = git("branch", "--show-current").decode().strip()
ahead = int(git("rev-list", "--count", "main..HEAD").decode())
lines = git("rev-list", "--objects", "main..HEAD").decode("utf-8", "surrogateescape").splitlines()
entries = [line.partition(" ") for line in lines]
out = git("cat-file", "--batch", data=("\n".join(e[0] for e in entries) + "\n").encode()) if entries else b""
pos, kinds = 0, {}
for sha, _, path in entries:
    nl = out.index(b"\n", pos)
    head = out[pos:nl].split()
    typ, size = head[1].decode(), int(head[2])
    body = out[nl + 1 : nl + 1 + size]
    pos = nl + 1 + size + 1
    kinds[typ] = kinds.get(typ, 0) + 1
    if path:
        scan(os.fsencode(path), "the path of object " + sha[:7], all_pats)
    if typ in ("blob", "commit"):
        scan(body, typ + " " + sha[:7] + ((" " + shown(path)) if path else ""), all_pats)
print(f"branch {branch}, {ahead} commits ahead of main; objects new on the branch: {len(entries)} {dict(sorted(kinds.items()))}")
names = set(git("ls-files", "-m", "-o", "--exclude-standard", "-z").split(b"\0"))
names |= set(git("diff", "--cached", "--name-only", "-z").split(b"\0"))
names.discard(b"")
files = [p for p in (pathlib.Path(os.fsdecode(n)) for n in sorted(names)) if p.is_file()]
for p in files:
    scan(os.fsencode(str(p)), "the name of an uncommitted file", all_pats)
    scan(p.read_bytes(), "uncommitted file " + shown(str(p)), all_pats)
print(f"uncommitted files (changed, staged or untracked): {len(files)}")
afiles = sorted(p for p in archive.rglob("*") if p.is_file()) if archive.is_dir() else []
for p in afiles:
    scan(p.read_bytes(), "archive file " + shown(str(p.relative_to(archive))), wifi_pats)
print(f"archive files: {len(afiles)} (Wi-Fi values only; the originals hold the login by design)")
ctl = wifi.read_bytes()
samples = {
    "login": b"x <login>/y",
    "host name": b"host=<host name, first letter in the other case>.",
    "router-side address": b" <router-side address>:22",
    "key file name": b"<path of the Wi-Fi file>",
    "qube adapter": b"<its link-local address in capitals>%x",
}
control = (
    all(p.search(ctl) for p in wifi_pats.values())
    and all(local_pats[k].search(v) for k, v in samples.items())
    and not local_pats["login"].search(b"<a longer word that holds the login> <login>_x")
    and not local_pats["router-side address"].search(b"1<router-side address> <router-side address>0")
)
print("control (every pattern finds its own value):", "ok" if control else "FAILED")
problems = []
if branch != "task/T03":
    problems.append("the branch is not task/T03")
if ahead < 1:
    problems.append("no commit ahead of main")
if not afiles:
    problems.append("no archive files found")
if not control:
    problems.append("the control failed")
for h in hits:
    print(h)
for p in problems:
    print("  problem:", p)
print("RESULT:", "STOP" if hits or problems else "clean")
sys.exit(1 if hits or problems else 0)
PY
```
