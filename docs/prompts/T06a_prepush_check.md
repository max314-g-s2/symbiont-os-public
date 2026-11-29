# Check before the push: T06a (the T06a companion thread, 2026-11-29)

A block for Max, not a prompt for a session. He runs it in the dev qube when the session says that its last commit is ready, before every push of `task/T06a` (qc §C, D79). It prints names, counts, paths, line numbers, lengths and the first digits of digests, never a value. He pushes after `RESULT: clean` and after no other result. `RESULT: WAIT` says that nothing was found by value or by shape and that the scanner's generic rule has candidates, which the thread judges before the push (D74). Every other result, a Python error included, is a stop: nothing is pushed, and the output goes to the thread.

It is the T06 thread's check (`docs/prompts/T06_prepush_check.md`) with four additions. The patterns that search by shape, the scanner's rule and its data are the T06 block's, byte for byte: the script that derives this block from the committed one asserts it, and the digest of the patterns is the one the T05 thread tested, `caee9da62184a010`.

## What T06a adds

1. The engine's trace line that prints the end of its key (llama.cpp b12359, `tools/server/server-http.cpp` line 319), searched by its form in every new object of the branch, in the paths, in the uncommitted files and in the drafted body; not in the archive of fetched originals, which hold it by design. Reason: part 0's four checkpoint logs held that line in commits of the unpushed branch. A line of that form with made-up characters, as a test of the drop of that line needs it, is allowed by name, by its path and the characters after the stars (`ALLOWED_ENGK`); the check prints how many it left out. Allowed for T06a after Max's listing of the branch: `installer/tests/test_bench_engine.py` with `Zq7x` (on `main` since T02) and `installer/tests/test_dev_install_t06a.py` with `AbC1`.
2. A token of a key's shape that equals a path of the base with its slash written as `__`, `--`, `_`, `-` or nothing is that file's name and no key. The check derives these names from the base's own list of paths, leaves such a token out, counts it and prints the base's path. Reason: the block's first run on the branch stopped on 14 such tokens in three files of the run folder and in their originals; the box side keeps the texts of the plan's section 4.8 in one folder with two underscores for the slash. The judgement is on the rule and was made before the second run: a string computed from a committed path holds no secret. Every other token of that shape stops the check as before, and the check prints its length and the first 16 digits of its sha256, so that the thread can try a guess against it.
3. A record's digest that no committed file has. Every version of a `commands.jsonl` under a run folder that is new on the branch is read, and a digest in a record's `outputs` that neither a new blob of the branch nor a file of the base has is a hit. Reason: finding F3 of the review of PR #21. Records 213 to 216 of T06a's ledger gave the sha256 of the four fetched checkpoint logs, the originals with the engine's line, beside committed copies that lack that one line, so that the line could be tried against the digest. A file that a later record wrote anew stays allowed where an earlier commit holds it.
4. Where no head is filled in, the head's name is read from a file that the session writes outside the clone (`~/symbiont-archive/t06a-head.txt`, 40 characters). A missing or malformed file and another head are problems. The check prints the full name of the head it checked. Reason: after a rewrite of the history the head's name is known to the session alone, and a block that needs it filled in costs Max one more round.

## How it was derived and tested

`docs/runs/2026-11-24_T06a/thread/p/`: `make_t06a.py.txt` turns the committed T06 block back into a template and applies the four additions by replacements that each must match exactly once; `fill_t06a.py.txt` fills it and wraps it with the line that checks its own digest; `standin_t06a.py.txt` builds stand-in homes; `regress_t06a.sh.txt` runs the cases; `README.txt` has every step with its date. The stand-ins and the filled blocks are not in the repository: they hold the values that are in the chat only. The size and the sha256 of each block as given are in the chat only too.

- Twenty outcomes on stand-ins, the same under Python 3.13.18, 3.12.3 and 3.11.18 (`ledger_run2_outputs/`): clean; every value planted; the engine's line kept in an earlier commit; the same commit rewritten; another head; no host key and one host key; no drafted body; made-up lines allowed, not allowed, one missing, under another path; the names of base files; a name with one character changed beside a made-up key; a record with the digest of an unpublished text; a file written anew by a later record; the head's name from a file, right, other, malformed and missing.
- The block as filled for Max, pasted into an interactive shell on a pseudo-terminal as a bracketed paste and as typed characters: arrives unchanged and prints what the file run prints (`final3_outputs/`).
- On the branch as first pushed (`ed0dba8`), in a private stand-in home of the thread: the third form stops on 26 hits, all of addition 3, four in each of the 26 versions of the ledger from record 213 on, and on nothing in the 11 earlier versions.
- The push lines (`push_line_template.sh.txt`, `push_line_force_ed0dba8.sh.txt`): on stand-in repositories with their own origin each refuses on another branch and on another head; the second, which replaces a pushed branch, also refuses when the remote is not at the commit it names.
- Not tried by the thread: Python 3.14, which the qube runs; the block ran there three times.

## Max's runs

1. 2026-11-29, about 20:25 UTC, the first form at `ed0dba8`: `RESULT: STOP` on "the shape of a key x14" in `measure-counts.json`, `probe-serve-folders-p0.txt` and `probe-serve-folders.txt` and in their three originals; nothing else. The thread had given the block without a way to judge a hit by shape (erratum (y)).
2. 2026-11-29, about 21:25 UTC, the second form at `ed0dba8`: `RESULT: clean`, with the 14 names as the thread had counted them in its clone. Max pushed `task/T06a` at `ed0dba8`.
3. 2026-11-29, about 22:50 UTC, the third form at `1eb72be`, after the session's R60. Its output as his terminal showed it (`thread/review_pr/block3_run_on_rewritten_branch.out`):

```
the block arrived unchanged: yes
branch task/T06a at 1eb72be, 91 commits ahead of 06fa265; objects new on the branch: 975 {'blob': 494, 'commit': 91, 'tree': 390}
read for the allowances: 1947 files of 06fa265, 3 default subnets, 83 tokens and 25 networks that 06fa265 already holds
host keys of the installed system read from the qube's known hosts, searched by value: 3
the ledgers of the run folders (commands.jsonl), every version new on the branch: 38; each record's digest searched among those of the 2266 different files of the branch and of 06fa265
the engine's line with the end of its key (api_keys: and four stars, then a character of a key), searched by its form: in every new object, path, uncommitted file and the body; not in the archive
names under documents/ of the capture archive, searched by value and never printed: 46 files, 59 patterns, 1 more left out because 06fa265 holds them
allowed by name, each after the thread's judgement: 0 hardware addresses, 0 addresses, 0 alphabets (by digest), 2 made-up lines of the engine's form (by path and ending)
the generic rule of the scanner (gitleaks 8.24.3) over the lines that 91 commits add, and over the range as one commit (2134 hunks): 0 candidate(s), 0 ignored by .gitleaksignore
the scanner's files on the branch: .gitleaksignore as expected (14 entries of the generic rule); no scanner config
uncommitted files (changed, staged or untracked): 0
archive files: 331 (the Wi-Fi name, keys and private key blocks only; the originals hold the login and the addresses by design)
the pull request's body: 61821 bytes read
lines of the engine's form left out by name (made up, in a test): 42
names of files that 06fa265 holds, written with another sign for the slash (the shape of a key, and none), left out: 14 different, 84 times
    docs/runs/2026-11-20_T03/thread/README.md: x6
    docs/runs/2026-11-20_T04/thread/README.md: x6
    docs/runs/2026-11-21_T05/thread/README.md: x6
    docs/runs/2026-11-22_T06/thread/README.md: x6
    docs/runs/2026-11-22_T06/thread/review_pr18/review_record.md: x6
    docs/sync_addenda/2026-11-18_T01_max_inputs.md: x6
    docs/sync_addenda/2026-11-18_T01b_max_inputs.md: x6
    docs/sync_addenda/2026-11-18_T01b_quick_add.md: x6
    docs/sync_addenda/2026-11-18_T02_block9.md: x6
    docs/sync_addenda/2026-11-20_T03_max_inputs.md: x6
    docs/sync_addenda/2026-11-20_T04_max_inputs.md: x6
    docs/sync_addenda/2026-11-21_T05_max_inputs.md: x6
    docs/sync_addenda/2026-11-22_T06_max_inputs.md: x6
    docs/sync_addenda/2026-11-22_T06_max_inputs_2.md: x6
control (every pattern finds its own value, and none finds a neighbour): ok
the patterns are the ones the thread tested: yes
checked head: 1eb72be195bcaa23c66e6d22a95c9719ed4dbc3c
RESULT: clean
```

The push then replaced the branch: `+ ed0dba8...1eb72be task/T06a -> task/T06a (forced update)`, exit code 0.

## What the check does not find

A fingerprint of an unpublished file outside a ledger's `outputs`: a digest quoted in a note, a document or a commit message. The session searched the four digests of F3 by value (R60 point 1 d), and the thread did the same in the objects of the pull request. The sizes and digests of filled blocks in the thread's own notes were found by the thread's search of its records before the packet, not by this check.

The names of Max's documents in a branch that a thread checks in its own workspace. Those names are in the dev qube only, so a stand-in archive with made-up names stands in their place there, and a docs branch of a thread is searched for them by value only when Max runs the check in the qube.

## The check over its own text

The third form stops on its own text until `main` holds it. The control of its third addition wrote five made-up paths in one piece, and each has the shape of a key; T05's and T06's controls build their samples from parts for this reason (erratum (ae) in `docs/runs/2026-11-24_T06a/thread/review/README.txt`). No effect on Max's three runs: the block is no object of the branch it checks. An allowance by digest (`ALPHAS`) is no way out for a sample of the control: it takes the sample away from the control, which then fails, as the thread's second run over the packet's own branch showed. So the block stands below in a fourth form: each of the five paths is two literals that Python joins, and nothing else differs. The control tests the same bytes, the digest of the patterns is unchanged (`caee9da62184a010`), and the regression's 20 cases give the outputs of the third form (`docs/runs/2026-11-24_T06a/thread/review_pr/own_text/regress_with_parts.out`). For the next thread: the samples of a control are built from parts, and the name of a record with 40 characters or more, a capital and two digits has the shape of a key until `main` holds it; such a name is told by its digest and allowed with `ALPHAS`.

## The block

The block given to Max on 2026-11-29 for the head named in the session's file, with two changes. The values are taken out: each `<...>` in the line of the five values stood for a value that is in the chat only, and the first line's placeholder for the digest of the lines below it with the values in. And the control's five made-up paths stand in two literals each, which Python joins: the fourth form (see "The check over its own text"). The block as it stands here, from its `cd` line to its closing `PY` line with the final newline: 44873 bytes, sha256 `cc31dbd7a6c3bd971f260adcfec3ce07425be3d146721ab61fb182432bd0fd9d`. With the five pairs joined again it is the text as given with the values out, 44853 bytes, sha256 `f71ad85481d385bc480b907ecf86f1a0900eccec13ce8c1b4aab08f3605132c0`; `docs/runs/2026-11-24_T06a/thread/p/as_given.py.txt` joins them and prints both.

```
cd ~/symbiont-os && python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "<digest of the lines below it with the values in>"; print("the block arrived unchanged:", "yes" if ok else "NO"); exec(compile(s, "check", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import hashlib, ipaddress, math, os, pathlib, re, subprocess, sys
BRANCH, BASE, HEAD_EXPECTED = "task/T06a", "06fa265895559255605213173e83f4dedbc76eab", ""
HEAD_FILE = "~/symbiont-archive/t06a-head.txt"
if HEAD_FILE and not HEAD_EXPECTED:
    named = pathlib.Path(HEAD_FILE).expanduser()
    named = named.read_text(errors="replace").strip() if named.is_file() else ""
    HEAD_EXPECTED = named if re.fullmatch(r"[0-9a-f]{40}", named) else "?"
PUSHED = ""
IGNORE_EXPECTED = ""
PR_BODY, PR_BODY_REQUIRED = pathlib.Path("~/symbiont-archive/t06a-pr-body.md").expanduser(), True
home = pathlib.Path(os.path.expanduser("~"))
archive = home / "symbiont-archive" / "t06a-fetched"
DOCS = home / "symbiont-archive" / "reference-build-2026-11-18-run2" / "documents"
LOGIN, HOST, ADDR, KEYFILE, SSID = "<login>", "<host name>", "<router-side address>", "<name of the key file>", "<name of the Wi-Fi network>"
ALLOWED_MACS = ()
ALLOWED_V4 = ()
ALLOWED_ALPHABETS = ()
ALLOWED_ENGK = (("installer/tests/test_bench_engine.py", b"Zq7x"), ("installer/tests/test_dev_install_t06a.py", b"AbC1"), )
HOST_KEYS_EXPECTED = 3
def host_fingerprints():
    shown = subprocess.run(["ssh", "-G", "symbiont-box-lan"], capture_output=True, text=True).stdout
    alias = re.search(r"^hostkeyalias (\S+)$", shown, re.M)
    files = re.search(r"^userknownhostsfile (.+)$", shown, re.M)
    found = set()
    for f in (files.group(1).split() if files else ["~/.ssh/known_hosts"]):
        f = os.path.expanduser(f)
        if os.path.isfile(f):
            out = subprocess.run(["ssh-keygen", "-l", "-F", alias.group(1) if alias else ADDR, "-f", f], capture_output=True, text=True).stdout
            found.update(re.findall(r"SHA256:([A-Za-z0-9+/]{43})(?![A-Za-z0-9+/])", out))
    return sorted(found)
SYSTEM_FPS = host_fingerprints()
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
}
for n, fp in enumerate(SYSTEM_FPS, 1):
    value_pats["host key %d of the installed system" % n] = re.compile(re.escape(fp.encode()))
ENGK = "the engine's line with the end of its key"
value_pats[ENGK] = re.compile(rb"api_keys: \*{4}([0-9A-Za-z_-]{1,4})")
engk_left = [0]
def engk_hits(data, path):
    found = [m for m in value_pats[ENGK].finditer(data) if (path, m.group(1)) not in ALLOWED_ENGK]
    return found
KEY = "the shape of a key"
FPR = "a key fingerprint"
PUB = "an SSH public key"
PRIV = "a private key block"
MACN = "a hardware address outside the documentation range"
V6N = "an IPv6 address outside the documentation range"
RTN = "an address in the notation of /proc/net/route outside the kept ranges"
V4N = "an address outside the kept ranges, in a file outside the run folders"
UUIDN = "a UUID"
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
UUID = re.compile(rb"(?<![0-9A-Fa-f-])[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}(?![0-9A-Fa-f-])")
GL = re.compile(rb"""(?i)[\w.-]{0,50}?(?:access|auth|(?-i:[Aa]pi|API)|credential|creds|key|passw(?:or)?d|secret|token)(?:[ \t\w.-]{0,20})[\s'"]{0,3}(?:=|>|:{1,3}=|\|\||:|=>|\?=|,)[\x60'"\s=]{0,5}([\w.=-]{10,150}|[a-z0-9][a-z0-9+/]{11,}={0,3})(?:[\x60'"\s;]|\\[nr]|$)""")
GL_ENTROPY = 3.5
GL_GLOBAL_OK = [re.compile(p) for p in (
    b'(?i)^true|false|null$',
    b'^(?i:a+|b+|c+|d+|e+|f+|g+|h+|i+|j+|k+|l+|m+|n+|o+|p+|q+|r+|s+|t+|u+|v+|w+|x+|y+|z+|\\*+|\\.+)$',
    b'^\\$(?:\\d+|{\\d+})$',
    b'^\\$(?:[A-Z_]+|[a-z_]+)$',
    b'^\\${(?:[A-Z_]+|[a-z_]+)}$',
    b'^\\{\\{[ \\t]*[\\w ().|]+[ \\t]*}}$',
    b'^\\$\\{\\{[ \\t]*(?:(?:env|github|secrets|vars)(?:\\.[A-Za-z]\\w+)+[\\w "\'&./=|]*)[ \\t]*}}$',
    b'^%(?:[A-Z_]+|[a-z_]+)%$',
    b'^%[+\\-# 0]?[bcdeEfFgGoOpqstTUvxX]$',
    b'^\\{\\d{0,2}}$',
    b'^@(?:[A-Z_]+|[a-z_]+)@$',
    b'^/Users/(?i:[a-z0-9]+/[\\w .-/]+)$',
    b'^/(?:bin|etc|home|opt|tmp|usr|var)/[\\w ./-]+$',
)]
GL_GLOBAL_STOP = re.compile(b'abcdefghijklmnopqrstuvwxyz|014df517\\-39d1\\-4453\\-b7b3\\-9930c563627c')
GL_SECRET_OK = [re.compile(p) for p in (
    b'^[a-zA-Z_.-]+$',
)]
GL_MATCH_OK = [re.compile(p) for p in (
    b'(?i)(?:access(?:ibility|or)|access[_.-]?id|random[_.-]?access|api[_.-]?(?:id|name|version)|rapid|capital|[a-z0-9-]*?api['
    b'a-z0-9-]*?:jar:|author|X-MS-Exchange-Organization-Auth|Authentication-Results|(?:credentials?[_.-]?id|withCredentials)|('
    b'?:bucket|foreign|hot|idx|natural|primary|pub(?:lic)?|schema|sequence)[_.-]?key|(?:turkey)|key[_.-]?(?:alias|board|code|f'
    b'rame|id|length|mesh|name|pair|press(?:ed)?|ring|selector|signature|size|stone|storetype|word|up|down|left|right)|key[_.-'
    b']?vault[_.-]?(?:id|name)|keyVaultToStoreSecrets|key(?:store|tab)[_.-]?(?:file|path)|issuerkeyhash|(?-i:[DdMm]onkey|[DM]O'
    b'NKEY)|keying|(?:secret)[_.-]?(?:length|name|size)|UserSecretsId|(?:csrf)[_.-]?token|(?:io\\.jsonwebtoken[ \\t]?:[ \\t]?[\\w-'
    b']+)|(?:api|credentials|token)[_.-]?(?:endpoint|ur[il])|public[_.-]?token|(?:key|token)[_.-]?file|(?-i:(?:[A-Z_]+=\\n[A-Z_'
    b']+=|[a-z_]+=\\n[a-z_]+=)(?:\\n|\\Z))|(?-i:(?:[A-Z.]+=\\n[A-Z.]+=|[a-z.]+=\\n[a-z.]+=)(?:\\n|\\Z)))',
)]
GL_STOPWORDS = re.compile(b"|".join(re.escape(w) for w in b"""
000000 aaaaaa about abstract academy acces account act- act. act_ action active actively activity adapter add-
add. add_ add-on addon addres admin adobe advanced adventure agent agile air- air. air_ ajax akka alert alfred
algorithm all- all. all_ alloy alpha amazon amqp analysi analytic analyzer android angular angularj animate
animation another ansible answer ant- ant. ant_ any- any. any_ apache app- app. app_ apple arch archive
archived arduino array art- art. art_ article asp- asp. asp_ asset async atom attention audio audit aura auth
author authorize auto automated automatic awesome aws_ azure back backbone backend backup bar- bar. bar_ base
based bash basic batch been beer behavior being benchmark best beta better big- big. big_ binary binding bit-
bit. bit_ bitcoin block blog board book bookmark boost boot bootstrap bosh bot- bot. bot_ bower box- box. box_
boxen bracket branch bridge browser brunch buffer bug- bug. bug_ build builder building buildout buildpack
built bundle busines but- but. but_ button cache caching cakephp calendar call camera campfire can- can. can_
canva captcha capture card carousel case cassandra cat- cat. cat_ category center cento challenge change
changelog channel chart chat cheat check checker chef ches chinese chosen chrome ckeditor clas classe classic
clean cli- cli. cli_ client clojure clone closure cloud club cluster cms- cms_ coco code coding coffee color
combination combo command commander comment commit common community compas compiler complete component
composer computer computing con- con. con_ concept conf config connect connector console contact container
contao content contest context control convert converter conway' cookbook cookie cool copy cordova core
couchbase couchdb countdown counter course craft crawler create creating creator credential crm- crm. crm_
cros crud csv- csv. csv_ cube cucumber cuda current currently custom daemon dark dart dash dashboard data
database date day- day. day_ dead debian debug debugger deck define del- del. del_ delete demo deploy design
designer desktop detection detector dev- dev. dev_ develop developer device devise diff digital directive
directory discovery display django dns- dns_ doc- doc. doc_ docker docpad doctrine document doe- doe. doe_
dojo dom- dom. dom_ domain done don't dot- dot. dot_ dotfile download draft drag drill drive driven driver
drop dropbox drupal dsl- dsl. dsl_ dynamic easy _ec2_ ecdsa eclipse edit editing edition editor element emac
email embed embedded ember emitter emulator encoding endpoint engine english enhanced entity entry env_
episode erlang error espresso event evented example exchange exercise experiment expire exploit explorer
export exporter expres ext- ext. ext_ extended extension external extra extractor fabric facebook factory fake
fast feature feed fewfwef ffmpeg field file filter find finder firefox firmware first fish fix- fix_ flash
flask flat flex flexible flickr flow fluent fluentd fluid folder font force foreman fork form format formatter
forum foundry framework free friend friendly front-end frontend ftp- ftp. ftp_ fuel full fun- fun. fun_ func
future gaia gallery game gateway gem- gem. gem_ gen- gen. gen_ general generator generic genetic get- get.
get_ getenv getting ghost gist git- git. git_ github gitignore gitlab glas gmail gnome gnu- gnu. gnu_ goal
golang gollum good google gpu- gpu. gpu_ gradle grail graph graphic great grid groovy group grunt guard gui-
gui. gui_ guide guideline gulp gwt- gwt. gwt_ hack hackathon hacker hacking hadoop haml handler hardware has-
has_ hash haskell have haxe hello help helper here hero heroku high hipchat history home homebrew homepage
hook host hosting hot- hot. hot_ house how- how. how_ html http hub- hub. hub_ hubot human icon ide- ide. ide_
idea identity idiomatic image impact import important importer impres index infinite info injection inline
input inside inspector instagram install installer instant intellij interface internet interview into intro
ionic iphone ipython irc- irc_ iso- iso. iso_ issue jade jasmine java jbos jekyll jenkin jetbrains job- job.
job_ joomla jpa- jpa. jpa_ jquery json just kafka karma kata kernel keyboard kindle kit- kit. kit_ kitchen
knife koan kohana lab- lab. lab_ lambda lamp language laravel last latest latex launcher layer layout lazy
ldap leaflet league learn learning led- led. led_ leetcode les- les. les_ level leveldb lib- lib. lib_
librarie library license life liferay light lightbox like line link linked linkedin linux lisp list lite
little load loader local location lock log- log. log_ logger logging logic login logstash longer look love
lua- lua. lua_ mac- mac. mac_ machine made magento magic mail make maker making man- man. man_ manage manager
manifest manual map- map. map_ mapper mapping markdown markup master math matrix maven md5 mean media
mediawiki meetup memcached memory menu merchant message messaging meta metadata meteor method metric micro
middleman migration minecraft miner mini minimal mirror mit- mit. mit_ mobile mocha mock mod- mod. mod_ mode
model modern modular module modx money mongo mongodb mongoid mongoose monitor monkey more motion moved movie
mozilla mqtt mule multi multiple music mustache mvc- mvc. mvc_ mysql nagio name native need neo- neo. neo_
nest nested net- net. net_ nette network new- new. new_ next nginx ninja nlp- nlp. nlp_ node nodej nosql not-
not. not_ note notebook notepad notice notifier now- now. now_ number oauth object objective obsolete ocaml
octopres official old- old. old_ onboard online only open opencv opengl openshift openwrt option oracle org-
org. org_ origin original orm- orm. orm_ osx- osx_ our- our. our_ out- out. out_ output over overview own-
own. own_ pack package packet page panel paper paperclip para parallax parallel parse parser parsing particle
party password patch path pattern payment paypal pdf- pdf. pdf_ pebble people perl personal phalcon phoenix
phone phonegap photo php- php. php_ physic picker pipeline platform play player please plu- plu. plu_ plug-in
plugin plupload png- png. png_ poker polyfill polymer pool pop- pop. pop_ popcorn popup port portable portal
portfolio post power powered powerful prelude pretty preview principle print pro- pro. pro_ problem proc
product profile profiler program progres project protocol prototype provider proxy public pull puppet pure
purpose push pusher pyramid python quality query queue quick rabbitmq rack radio rail railscast random range
raspberry rdf- rdf. rdf_ react reactive read reader readme ready real reality real-time realtime recipe
recorder red- red. red_ reddit redi redmine reference refinery refresh registry related release remote
rendering repo report request require required requirej research resource response resque rest restful resume
reveal reverse review riak rich right ring robot role room router routing rpc- rpc. rpc_ rpg- rpg. rpg_ rspec
ruby- ruby. ruby_ rule run- run. run_ runner running runtime rust rvm- rvm. rvm_ salt sample sandbox sas- sas.
sas_ sbt- sbt. sbt_ scala scalable scanner schema scheme school science scraper scratch screen script scroll
scs- scs. scs_ sdk- sdk. sdk_ sdl- sdl. sdl_ search secure security see- see. see_ seed select selector
selenium semantic sencha send sentiment serie server service session set- set. set_ setting setup sha1 sha2
sha256 share shared sharing sheet shell shield shipping shop shopify shortener should show showcase side silex
simple simulator single site skeleton sketch skin slack slide slider slim small smart smtp snake snapshot
snippet soap social socket software solarized solr solution solver some soon source space spark spatial spec
sphinx spine spotify spree spring sprite sql- sql. sql_ sqlite ssh- ssh. ssh_ stack staging standard stanford
start started starter startup stat statamic state static statistic statsd statu steam step still stm- stm.
stm_ storage store storm story strategy stream streaming string stripe structure studio study stuff style
sublime sugar suite summary super support supported svg- svg. svg_ svn- svn. svn_ swagger swift switch
switcher symfony symphony sync synopsi syntax system tab- tab. tab_ table tag- tag. tag_ talk target task tcp-
tcp. tcp_ tdd- tdd. tdd_ team tech template term terminal testing tetri text textmate theme theory three
thrift time timeline timer tiny tinymce tip- tip. tip_ title todo todomvc token tool toolbox toolkit top- top.
top_ tornado touch tower tracker tracking traffic training transfer translate transport tree trello try- try.
try_ tumblr tut- tut. tut_ tutorial tweet twig twitter type typo ubuntu uiview ultimate under unit unity
universal unix update updated upgrade upload uploader uri- uri. uri_ url- url. url_ usage usb- usb. usb_ use-
use. use_ used useful user using util utilitie utility vagrant validator value variou varnish version via-
via. via_ video view viewer vim- vim. vim_ vimrc virtual vision visual vpn want warning watch watcher wave
way- way. way_ weather web- web_ webapp webgl webhook webkit webrtc website websocket welcome what what' when
where which why- why. why_ widget wifi wiki win- win. win_ window wip- wip. wip_ within without wizard word
wordpres work worker workflow working workshop world wrapper write writer writing written www- www. www_
xamarin xcode xml- xml. xml_ xmpp xxxxxx yahoo yaml yandex yeoman yet- yet. yet_ yii- yii. yii_ youtube yui-
yui. yui_ zend zero zip- zip. zip_ zsh- zsh. zsh_ 6fe4476ee5a1832882e326b506d14126
""".split()))
GL_LINE_OK = [re.compile(p) for p in (
    b'--mount=type=secret,',
    b'import[ \\t]+{[ \\t\\w,]+}[ \\t]+from[ \\t]+[\'"][^\'"]+[\'"]',
)]
HUNK = re.compile(rb"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DOC4 = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
PRODUCT4 = [ipaddress.ip_network(n) for n in ("172.17.0.0/16", "169.254.2.0/24")]
DOC6 = ipaddress.ip_network("2001:db8::/32")
ROUTED6 = [ipaddress.IPv6Network((first << 112, bits)) for first, bits in ((0x2000, 3), (0xFC00, 7), (0xFE80, 10))]
RUN_FOLDERS = ("docs/runs/", "docs/benchmarks/")
SIGNATURE = re.compile(rb"^gpgsig(?:-sha256)? .*\n(?: .*\n)*", re.M)
TESTED = "caee9da62184a010"
intact = hashlib.sha256(b"\n".join(x.pattern for x in (TOKEN, CHAT_ID, HEXONLY, FPRINT, PUBKEY, PRIVKEY, MAC, V6, ROUTE, V4, SIGNATURE, UUID, GL, *GL_GLOBAL_OK, GL_GLOBAL_STOP, *GL_SECRET_OK, *GL_MATCH_OK, GL_STOPWORDS, *GL_LINE_OK, HUNK))).hexdigest()[:16] == TESTED
def git(*args, data=None, check=True):
    return subprocess.run(["git", *args], input=data, capture_output=True, check=check).stdout
defaults_text = git("show", BASE + ":installer/symbiont_install/defaults.py", check=False)
DEFAULT_NETS = [ipaddress.ip_network(m.decode()) for m in re.findall(rb'"(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})"', defaults_text)]
def kept4(a):
    v = int(a)
    mask = bool(v & 0x80000000) and (v | (v - 1)) == 0xFFFFFFFF
    return a.is_loopback or a.is_unspecified or a.is_multicast or a.is_link_local or mask or any(a in n for n in DOC4 + PRODUCT4 + DEFAULT_NETS)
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
                and len(re.findall(rb"[0-9]", t)) >= 2 and len(set(t)) >= 20 and hashlib.sha256(t).hexdigest()[:16] not in ALLOWED_ALPHABETS):
            found.append((KEY, t, m.start(), None))
    found += [(FPR, m.group(1), m.start(), None) for m in FPRINT.finditer(data) if len(set(m.group(1))) >= 20]
    found += [(PUB, m.group(0), m.start(), None) for m in PUBKEY.finditer(data)]
    found += [(PRIV, m.group(0), m.start(), None) for m in PRIVKEY.finditer(data)]
    for m in MAC.finditer(data):
        t = m.group(0).lower()
        if t not in (b"ff:ff:ff:ff:ff:ff", b"00:00:00:00:00:00") and not t.startswith(b"00:00:5e:00:53:") and t not in ALLOWED_MACS:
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
    for m in UUID.finditer(data):
        t = m.group(0).lower()
        if set(t) - set(b"0-"):
            found.append((UUIDN, t, m.start(), None))
    if handwritten:
        for m in V4.finditer(data):
            try:
                a = ipaddress.IPv4Address(m.group(1).decode())
            except ValueError:
                continue
            if not kept4(a) and m.group(1) not in ALLOWED_V4:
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
UPLOAD_PREFIX = re.compile(r"^[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}[_-]")
EDGE = (rb"(?<![0-9A-Za-z\x80-\xff])", rb"(?![0-9A-Za-z\x80-\xff])")
def doc_patterns(name):
    name = UPLOAD_PREFIX.sub("", name)
    stem = name.rsplit(".", 1)[0] if "." in name[1:] else name
    parts = [t for t in re.split(r"[^0-9A-Za-z\u0080-\uffff]+", stem) if t]
    found = []
    if len(name) >= 5:
        found.append(EDGE[0] + re.escape(os.fsencode(name)) + EDGE[1])
    if len(parts) >= 2 and sum(len(t) for t in parts) >= 10:
        found.append(EDGE[0] + rb"[^0-9A-Za-z\x80-\xff]{0,3}".join(re.escape(os.fsencode(t)) for t in parts) + EDGE[1])
    elif len(stem) >= 8:
        found.append(EDGE[0] + re.escape(os.fsencode(stem)) + EDGE[1])
    return found
doc_files = sorted(p for p in DOCS.rglob("*") if p.is_file()) if DOCS.is_dir() else []
doc_pats = {}
for p in doc_files:
    for pat in doc_patterns(p.name):
        doc_pats.setdefault(pat, re.compile(pat, re.I))
doc_held = set()
main_blobs = [e.split(b"\t", 1)[0].split()[2].decode() for e in git("ls-tree", "-r", "-z", BASE).split(b"\0") if e and e.split()[1] == b"blob"]
LEDGERN = "a record's digest that no committed file has (the fingerprint of a file that is not published)"
file_digests, ledgers = set(), []
def ledger_misses(body, known):
    import json
    found = []
    for n, row in enumerate(body.split(b"\n"), 1):
        try:
            record = json.loads(row)
        except ValueError:
            continue
        outputs = record.get("outputs") if isinstance(record, dict) else None
        for value in (outputs.values() if isinstance(outputs, dict) else ()):
            if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) and value not in known:
                found.append(n)
    return found
for _, _, body in read_objects(main_blobs):
    file_digests.add(hashlib.sha256(body).hexdigest())
    for name, tok, _, net24 in shapes(body, True):
        main_holds.add((name, tok))
        main_nets.update(() if net24 is None else (net24,))
    doc_held.update(pat for pat, rx in doc_pats.items() if pat not in doc_held and rx.search(body))
main_paths = git("ls-tree", "-r", "--name-only", "-z", BASE)
doc_held.update(pat for pat, rx in doc_pats.items() if rx.search(main_paths))
doc_search = [rx for pat, rx in sorted(doc_pats.items()) if pat not in doc_held]
NAME_SIGNS = (b"/", b"__", b"--", b"_", b"-", b"")
def names_from(listing):
    found = {}
    for raw in listing.split(b"\0"):
        for sign in NAME_SIGNS:
            for m in TOKEN.finditer(raw.replace(b"/", sign)):
                found.setdefault(m.group(0), raw)
    return found
base_names = names_from(main_paths)
names_left, key_places = {}, {}
DOCN = "a name under documents/ of the capture archive"
hits = []
def shown(name):
    return name if not any(p.search(os.fsencode(name)) for p in [*value_pats.values(), *doc_search]) else "<name withheld>"
def scan(data, where, values=True, shape_names=None, handwritten=True, only=None, path=""):
    if values:
        for name, pat in value_pats.items():
            n = len(pat.findall(data)) if not only or name in only else 0
            if n and name == ENGK:
                kept = len(engk_hits(data, path))
                engk_left[0] += n - kept
                n = kept
            if n:
                hits.append(f"  hit: {name} x{n} in {where}")
        if not only:
            places = sorted(data.count(b"\n", 0, m.start()) + 1 for rx in doc_search for m in rx.finditer(data))
            if places:
                hits.append(f"  hit: {DOCN} x{len(places)} in {where}, first at line {places[0]}")
    if shape_names is None or shape_names:
        seen = {}
        for name, tok, start, net24 in shapes(data, handwritten):
            if (name, tok) not in main_holds and net24 not in main_nets and (shape_names is None or name in shape_names):
                if name == KEY and tok in base_names:
                    names_left[tok] = names_left.get(tok, 0) + 1
                    continue
                seen.setdefault(name, []).append(data.count(b"\n", 0, start) + 1)
                if name == KEY:
                    key_places.setdefault(tok, []).append(where)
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
    if typ == "blob":
        file_digests.add(hashlib.sha256(body).hexdigest())
        if path.startswith(RUN_FOLDERS) and path.endswith("/commands.jsonl"):
            ledgers.append((sha, path, body))
    if path:
        scan(os.fsencode(path), "the path of object " + sha[:7], shape_names=())
    if typ == "commit":
        header, _, message = body.partition(b"\n\n")
        body = SIGNATURE.sub(b"", header + b"\n") + b"\n" + message
    if typ in ("blob", "commit"):
        scan(body, typ + " " + sha[:7] + ((" " + shown(path)) if path else ""), handwritten=not path.startswith(RUN_FOLDERS), path=path)
for sha, path, body in ledgers:
    misses = ledger_misses(body, file_digests)
    if misses:
        hits.append(f"  hit: {LEDGERN} x{len(misses)} in blob {sha[:7]} {shown(path)}, first at line {misses[0]}")
def entropy(t):
    return -sum(c / len(t) * math.log2(c / len(t)) for c in (t.count(bytes([b])) for b in set(t)))
def generic_rule(frag):
    for m in GL.finditer(frag):
        whole = m.group(0).strip(b"\n")
        again = GL.search(whole)
        secret = again.group(1) if again else whole
        low = secret.lower()
        if (entropy(secret) <= GL_ENTROPY or any(p.search(secret) for p in GL_GLOBAL_OK + GL_SECRET_OK) or GL_GLOBAL_STOP.search(low)
                or GL_STOPWORDS.search(low) or any(p.search(whole) for p in GL_MATCH_OK)):
            continue
        start, end = m.start(), m.start() + len(whole)
        if b"\n" not in frag:
            line = frag
        elif frag.find(b"\n", start) < 0:
            cr = frag.find(b"\r", end)
            line = frag[: cr if cr >= 0 else len(frag)]
        else:
            stop = frag.find(b"\n", end)
            line = frag[max(frag.rfind(b"\n", 0, start), 0) : max(stop if stop >= 0 else frag.find(b"\n", start), end)]
        if any(p.search(line) for p in GL_LINE_OK):
            continue
        yield frag.count(b"\n", 0, start), entropy(secret), len(secret), (whole[: again.start(1)] if again else b"")[-40:].decode("ascii", "replace")
unread = []
def fragments(patch):
    path, rows, i = None, patch.split(b"\n"), 0
    while i < len(rows):
        raw, h = rows[i], HUNK.match(rows[i])
        i += 1
        if raw.startswith(b"diff --git "):
            path = None
        elif raw.startswith(b"+++ "):
            path = raw[6:].rstrip(b"\t").decode("utf-8", "surrogateescape") if raw.startswith(b"+++ b/") else None
            if path is None and raw != b"+++ /dev/null":
                unread.append("a file header")
        elif h:
            old, new, added, last = int(h.group(1) or 1), int(h.group(3) or 1), [], b"\n"
            while i < len(rows):
                if old and rows[i].startswith(b"-"):
                    old -= 1
                elif new and not old and rows[i].startswith(b"+"):
                    new -= 1
                    added.append(rows[i][1:])
                elif rows[i].startswith(b"\\"):
                    last = b"" if added else last
                else:
                    break
                i += 1
            if old or new:
                unread.append("a hunk")
            if added and path is not None:
                yield path, int(h.group(2)), b"\n".join(added) + last
DIFF = ("-p", "-U0", "-r", "--no-commit-id", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--diff-algorithm=myers", "--src-prefix=a/", "--dst-prefix=b/")
def read_ignore(rev):
    found = set()
    for entry in git("show", rev + ":.gitleaksignore", check=False).decode("utf-8", "replace").splitlines():
        parts = entry.strip().split(":")
        if len(parts) >= 3 and not entry.startswith("#") and parts[-2] == "generic-api-key" and parts[-1].isdigit():
            found.add((":".join(parts[:-2]), int(parts[-1])))
    return found
ignored = read_ignore("HEAD")
ignore_blob = git("rev-parse", "-q", "--verify", "HEAD:.gitleaksignore", check=False).decode().strip()
ignore_expected = IGNORE_EXPECTED or git("rev-parse", "-q", "--verify", BASE + ":.gitleaksignore", check=False).decode().strip()
scanner_config = git("rev-parse", "-q", "--verify", "HEAD:.gitleaks.toml", check=False).decode().strip()
candidates, seen, skipped, fragments_read = [], set(), set(), 0
commits = git("rev-list", "--reverse", BASE + "..HEAD").decode().split()
views = [(sha[:7], "in commit " + sha[:7], git("-c", "core.quotepath=off", "diff-tree", *DIFF, sha)) for sha in commits]
views.append(("squash", "in the range as one commit, which is what the squash commit shows", git("-c", "core.quotepath=off", "diff-tree", *DIFF, BASE, "HEAD")))
for _, where, patch in views:
    for path, first, frag in fragments(patch):
        fragments_read += 1
        for offset, e, n, before in generic_rule(frag):
            lineno = first + offset
            if (path, lineno) in ignored:
                skipped.add((path, lineno))
            elif (path, lineno) not in seen:
                seen.add((path, lineno))
                candidates.append(f"  candidate of the scanner's generic rule: {shown(path)}:{lineno} {where}, entropy {e:.2f}, {n} characters after {before!r}")
since_text = f", {since} of them since the pushed head {PUSHED[:7]}" if PUSHED else ""
print(f"branch {branch} at {head[:7]}, {ahead} commits ahead of {base_shown}{since_text}; objects new on the branch: {len(paths)} {dict(sorted(kinds.items()))}")
print(f"read for the allowances: {len(main_blobs)} files of {base_shown}, {len(DEFAULT_NETS)} default subnets, {len(main_holds)} tokens and {len(main_nets)} networks that {base_shown} already holds")
print(f"host keys of the installed system read from the qube's known hosts, searched by value: {len(SYSTEM_FPS)}")
print(f"the ledgers of the run folders (commands.jsonl), every version new on the branch: {len(ledgers)}; each record's digest searched among those of the {len(file_digests)} different files of the branch and of {base_shown}")
print("the engine's line with the end of its key (api_keys: and four stars, then a character of a key), searched by its form: in every new object, path, uncommitted file and the body; not in the archive")
print(f"names under documents/ of the capture archive, searched by value and never printed: {len(doc_files)} files, {len(doc_search)} patterns, {len(doc_held)} more left out because {base_shown} holds them")
print(f"allowed by name, each after the thread's judgement: {len(ALLOWED_MACS)} hardware addresses, {len(ALLOWED_V4)} addresses, {len(ALLOWED_ALPHABETS)} alphabets (by digest), {len(ALLOWED_ENGK)} made-up lines of the engine's form (by path and ending)")
print(f"the generic rule of the scanner (gitleaks 8.24.3) over the lines that {len(commits)} commits add, and over the range as one commit ({fragments_read} hunks): {len(candidates)} candidate(s), {len(skipped)} ignored by .gitleaksignore")
print("the scanner's files on the branch: .gitleaksignore", "as expected" if ignore_blob == ignore_expected else "NOT as expected", f"({len(ignored)} entries of the generic rule);", "a scanner config" if scanner_config else "no scanner config")
names = set(git("ls-files", "-m", "-o", "--exclude-standard", "-z").split(b"\0"))
names |= set(git("diff", "--cached", "--name-only", "-z").split(b"\0"))
names.discard(b"")
files = [p for p in (pathlib.Path(os.fsdecode(n)) for n in sorted(names)) if p.is_file()]
for p in files:
    scan(os.fsencode(str(p)), "the name of an uncommitted file", shape_names=())
    scan(p.read_bytes(), "uncommitted file " + shown(str(p)), handwritten=not str(p).startswith(RUN_FOLDERS), path=str(p))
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
print(f"lines of the engine's form left out by name (made up, in a test): {engk_left[0]}")
print(f"names of files that {base_shown} holds, written with another sign for the slash (the shape of a key, and none), left out: {len(names_left)} different, {sum(names_left.values())} times")
for tok in sorted(names_left, key=lambda t: base_names[t]):
    print("    " + shown(os.fsdecode(base_names[tok])) + f": x{names_left[tok]}")
sample_key = bytes(range(48, 58)) + bytes(range(65, 91)) + b"-_" + bytes(range(97, 102))
sample_hex = hashlib.sha256(b"x").hexdigest().encode()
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
    ENGK: b"srv  init_listene: api_keys: " + b"*" * 4 + b"a1B_\n",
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
    and not value_pats[ENGK].search(b"api_keys: 2 keys loaded | features.api_keys: true | the line api_keys: " + b"*" * 4 + b" | api_keys: " + b"*" * 4 + b"`. | api_keys: " + b"*" * 3 + b"a1B_")
    and len(engk_hits(b"x api_keys: " + b"*" * 4 + b"a1B_\n", "no/such/path.py")) == 1
    and all(engk_hits(b"api_keys: " + b"*" * 4 + e + b"\\n", p) == [] and len(engk_hits(b"api_keys: " + b"*" * 4 + e, p + "x")) == 1 and (len(engk_hits(b"api_keys: " + b"*" * 4 + (b"Z" if e[:1] != b"Z" else b"Y") + e[1:], p)) == 1 or (p, (b"Z" if e[:1] != b"Z" else b"Y") + e[1:]) in ALLOWED_ENGK) for p, e in ALLOWED_ENGK)
    and names_of(b"Bearer " + sample_key + b"\n") == [KEY]
    and (made := names_from(b"docs/runs/2026-01-02_T99/thread/Made_Up_Record_07.md\0docs/x.md")) is not None
    and all(names_of(b"texts/" + t + b".md 4096") == [KEY] and made.get(t) == b"docs/runs/2026-01-02_T99/thread/Made_Up_Record_07.md"
            for t in (b"docs__runs__2026-01-02_T99__thread__" b"Made_Up_Record_07", b"docs--runs--2026-01-02_T99--thread--" b"Made_Up_Record_07"))
    and not any(t in made for t in (b"docs__runs__2026-01-02_T99__thread__" b"Made_Up_Record_08", b"docs__runs__2026-01-02_T99__thread_" b"Made_Up_Record_07", b"docs__runs__2026-01-02_T99__thread__" b"Made_Up_Record_07_md", sample_key))
    and sample_key not in base_names
    and ledger_misses(b'{"outputs": {"a.txt": "' + sample_hex + b'"}}\n{"outputs": {"b.txt": "' + sample_hex[::-1] + b'", "c.txt": "' + sample_hex + b'"}}\nno record\n{"outputs": null}\n', {sample_hex.decode()}) == [2]
    and names_of(b"SHA256:" + bytes(range(48, 58)) + bytes(range(65, 75)) + b"+" + bytes(range(75, 91)) + bytes(range(97, 101)) + b"/e x") == [FPR]
    and all(value_pats["host key %d of the installed system" % n].search(b"SHA256:" + fp.encode()) for n, fp in enumerate(SYSTEM_FPS, 1))
    and names_of(b"<uuid>" + b"0f8fad5b-d9cb-469f-a165-70867728950e" + b"</uuid>") == [UUIDN]
    and names_of(b"00000000-0000-0000-0000-000000000000 172.17.0.1 169.254.2.3") == []
    and [f[0] for f in generic_rule(b'{"label": "probe/x", "outputs": {"probe-key-before.txt": "' + sample_hex + b'"}}\n')] == [0]
    and [f[0] for f in generic_rule(b"first\nsecond\napi_token:\n  " + sample_hex + b"\n" + b'key = "' + sample_hex[::-1] + b'"')] == [2, 4]
    and not list(generic_rule(b'"engine_key_file": "engine-api-key", "keyword": "example-not-a-secret", "token_count": 512\n'))
    and not list(generic_rule(b'"libvolume-key1": "0.3.12-7build2"\n"key_id": "' + sample_hex + b'"\nkey = "example-not-a-secret-engine-key-0123456789"\n'))
    and not list(generic_rule(b"import { a, b } from 'c'; key = \"" + sample_hex + b"\"\n"))
    and (unread_before := len(unread)) >= 0 and list(fragments(b"diff --git a/x y b/x y\n--- a/x y\t\n+++ b/x y\t\n@@ -3 +3,2 @@\n-+++ b/z\n+@@ -1 +1 @@\n+b\n@@ -9,0 +11 @@\n+c\n\\ No newline at end of file\n"))
        == [("x y", 3, b"@@ -1 +1 @@\nb\n"), ("x y", 11, b"c")] and len(unread) == unread_before
    and PUB in names_of(b"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + sample_key.replace(b"-", b"+").replace(b"_", b"/") + b" c")
    and names_of(b"-----BEGIN OPENSSH PRIVATE" + b" KEY-----") == [PRIV]
    and [re.compile(p, re.I).search(t) is not None for p in doc_patterns("0f8fad5b-d9cb-469f-a165-70867728950e_Made Up Lecture-Notes 07.pdf")
         for t in (b"see made_up_lecture notes 07 there", b"file Made Up Lecture-Notes 07.pdf.", b"made up lecture notes 070", b"unmade up lecture notes 07")]
        == [False, True, False, False, True, True, False, False]
    and doc_patterns("a.md") == [] and len(doc_patterns("notes.txt")) == 1 and len(doc_patterns("Thermodynamik.pdf")) == 2
    and names_of(b"link/ether " + far_mac + b" brd ff:ff:ff:ff:ff:ff") == [MACN]
    and all(names_of(b"link/ether " + t + b" brd ff:ff:ff:ff:ff:ff") == [] for t in ALLOWED_MACS)
    and all(names_of(b"nameserver " + t + b"\n") == [] for t in ALLOWED_V4)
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
if HEAD_EXPECTED == "?":
    problems.append("the session's file with the head's name is missing or does not hold 40 characters of a name: " + HEAD_FILE)
elif not head.startswith(HEAD_EXPECTED):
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
if not doc_files:
    problems.append("no file found under documents/ of the capture archive: its names were not searched")
if len(SYSTEM_FPS) != HOST_KEYS_EXPECTED:
    problems.append("%d host key(s) of the installed system read from the qube's known hosts, not the %d that the check of T05 read there" % (len(SYSTEM_FPS), HOST_KEYS_EXPECTED))
if unread:
    problems.append("the check could not read %d part(s) of a diff (%s)" % (len(unread), ", ".join(sorted(set(unread)))))
if ignore_blob != ignore_expected:
    problems.append(".gitleaksignore on the branch is not the file the thread expects (D74)")
if scanner_config:
    problems.append("the branch carries a scanner config, .gitleaks.toml (D74)")
if not control:
    problems.append("the control failed")
if not intact:
    problems.append("a pattern arrived changed: copy the block again")
for h in hits:
    print(h)
for tok in sorted(key_places, key=lambda t: key_places[t][0]):
    print(f"  of the shape of a key: {len(tok)} characters, sha256 begins {hashlib.sha256(tok).hexdigest()[:16]}, x{len(key_places[tok])}, first in {key_places[tok][0]}")
for c in candidates:
    print(c)
for p in problems:
    print("  problem:", p)
if hits or problems:
    print("RESULT: STOP")
    sys.exit(1)
if candidates:
    print("RESULT: WAIT (nothing found by value or by shape; %d candidate(s) of the scanner's rule: the thread judges them before the push)" % len(candidates))
    sys.exit(3)
print("checked head:", head)
print("RESULT: clean")
PY
```
