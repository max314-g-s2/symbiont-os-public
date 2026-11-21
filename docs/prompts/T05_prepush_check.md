# Check before the push: T05 (the T05 companion thread, 2026-11-21)

A block for Max, not a prompt for a session. He runs it in the dev qube when the session says that its last commit is ready, before every push of `task/T05` (qc §C, D79). It prints names, counts, paths and line numbers, never a value. He pushes after `RESULT: clean` and after no other result. `RESULT: WAIT` says that nothing was found by value or by shape and that the scanner's generic rule has candidates, which the thread judges before the push (D74). Every other result, a Python error included, is a stop: nothing is pushed, and the output goes to the thread.

## What it searches

As the T04 thread's third version did (`docs/prompts/T04_prepush_check.md`): every object that is new on the branch (every version of every file, and every commit message without its signature), the paths, every changed, staged or untracked file, the drafted body of the pull request, and, for the Wi-Fi network's name, keys and private key blocks, the unredacted originals outside the clone. By value: the login; the host name; the router-side address in six notations; every address of the router-side /24 in two; the name of the key file; the name of the Wi-Fi network; the fingerprints of the installed system's host keys. By shape, unless `main` already holds the same token: a key, a key fingerprint, an SSH public key, a private key block, a hardware address, a routed IPv6 address, an address in the notation of `/proc/net/route`, a dotted address in a handwritten file, a UUID.

What T05 changed before the plan review (`docs/runs/2026-11-21_T05/thread/prepush/make_t05.py.txt`): the fingerprints of the host keys are read at run time from the qube's known hosts for the box's alias and are no longer typed; a UUID that `main` does not hold is a shape; the two fixed hardware addresses of `VM_MACS` are allowed, because they may stand in defaults.py, tests and documents (A1 of `docs/prompts/T05_plan_revision.md`); addresses of 172.17.0.0/16 and of 169.254.2.0/24 are kept. The second range holds the addresses of the libguestfs appliance (libguestfs 1.52.0, `lib/guestfs-internal.h` lines 158 and 184) and lies inside the link-local range, which the check keeps anyway. The first is the range the thread took for Docker's default bridge; that reading is not verified against a source in this thread.

## The scanner's generic rule, as the scanner applies it

The block below is the second version. It carries the rule `generic-api-key` of gitleaks 8.24.3 with everything that decides a finding of that rule, read from the scanner's own config at its pin (`config/gitleaks.toml` at commit `107a41827bb6698dbbff756b2300537774a1d84c`, sha256 `8f393899dbdc67e4eae580909e496acab9cf3a75aacfb6fac56b6eb16bb9e051`) by `make_t05_v2.py.txt`, never typed:

- the rule's regex and its entropy floor of 3.5;
- the global allowlist: 13 regexes on the value and 2 stopwords;
- the rule's allowlists: one regex on the value; one regex on the whole match together with 1477 stopwords, of which 1446 are distinct and each is carried once; two regexes on the line;
- the way the scanner applies them (`detect/detect.go` lines 380 to 563, `detect/location.go`, `detect/git.go` lines 53 to 65, `config/allowlist.go` lines 79 to 91): the regex runs over a whole hunk of added lines and not line by line, so a match may span lines; the value is the first group of the regex matched again on the match; a finding is dropped when its entropy is not above the floor, when a regex of an allowlist matches its target, or when the value in lower case contains a stopword.

It reads the added lines twice: per commit, which is what CI's job reads on the pull request, and over the whole range as one commit, which is what the job reads on `main` after the squash merge (D74: 13 commits scanned on the pull request, 1 on `main`). A line is named once, with the commit that adds it or as a line of the range as one commit. Entries of the branch's `.gitleaksignore` in the form `file:rule:line` are honoured and counted.

Two more stops belong to it: `.gitleaksignore` on the branch is not the blob the thread expects (the base's, unless the thread filled in another after a fix request under D74), and the branch carries a scanner config `.gitleaks.toml`. A diff header or a hunk that the check cannot read is a stop as well; a file whose name git quotes is such a case.

## Two versions, and an erratum of the thread

The first version was derived on 2026-11-21 at about 00:49 UTC and tested on stand-ins. It was never given to Max. It applied the generic rule line by line with a part of its allowlists: the regex, the entropy floor, the regexes on the value and on the line; not the regex on the match and not the stopwords. Erratum: an emulation without all allowlists names lines that the scanner does not flag, and one that reads line by line misses a finding whose match spans two lines. The thread saw it at about 07:50 UTC, when the session had named three candidates of its own rough scan (two lines with the package `libvolume-key1` and its version, and a placeholder in a test) and the thread ran the scanner itself over such lines: none is a finding, because the values contain the stopwords `build`, `example`, `engine` and `not-`. Impact: none on the branch, since the first version never ran on it. On the stand-in with the rule's cases it named 10 candidates where the scanner has 9 findings: 3 that are none, and 2 findings missed (a pair of lines in one hunk, and a pair that only the range as one commit holds in one hunk). It also printed a tab after a path with a space.

## Tested before it was given

In the thread's workspace (git 2.43.0, bash 5.2.21, Python 3.12.3, 3.13.18 and 3.14.6), with the values in. The record is `docs/runs/2026-11-21_T05/thread/prepush/`: `validate.sh.txt` and `validate_stops.sh.txt` ran everything below in one go each, `validation_transcript.txt` and `stops_transcript.txt` are their outputs.

Against the scanner itself, built from the source at the pin with go 1.24.7, on the same input, findings compared by file, line, length and entropy of the value (`gl_difftest.py.txt`, which takes the rule's code out of the template as it is sent). These are comparisons of two programs, a consistency check; what CI says about the branch is the validation, and it comes after the push.

- Directory mode over a corpus of 4394 files and 53 MB (`gl_corpus.py.txt`: the repository's files, the thread's transcripts, package status and configuration and Python sources of the workspace, the scanner's own rule cases, package lines in 26 forms that apt and dpkg print, and 240 files of lines around the rule's limits from a fixed seed): 6670 findings of the scanner, 6670 of the emulation, the same ones.
- Git mode over all 66 commits the thread's clone holds (`main`, the branches of pull requests 10, 12 and 13, the thread's branch; 2832 hunks): 4 and 4, the same ones. They are the two lines of D74, each in the commit of its pull request and in the squash commit.
- Git mode over a synthetic history of six commits (`synth_history.py.txt`, 1913 hunks): 3132 and 3132, the same ones.
- A stand-in branch with the rule's cases (`rule_cases_repo.py.txt`): the scanner with all of its 208 rules finds 8 lines over the commits and 8 over the squash commit, 9 different lines in all; the check names the same 9, eight with their commit and one as a line of the range as one commit. No line of the kinds the session named is among them.

The check as a whole (`regress.py.txt`, `pty_paste.py.txt`):

- Both versions on nine stand-in states under the three versions of Python: the same output under each. Between the versions only the lines of the generic rule differ: the range of T03 (stop, 68 lines in both), the first head of T04 (wait, the two findings CI then had), the final head of T04 (clean with the expected blob filled in, 2 ignored; a stop without it), benign neighbours of every pattern (clean), 25 planted hits (stop, the same hits), a rewritten branch (stop), every file of `main` once more as a new file (wait, 2 candidates where the first version had 3), the rule's cases (wait, 9 where the first version had 10).
- The three added stops, each named: a scanner config, a file name that git quotes, an ignore file that is not the base's.
- A block filled as the one for Max, with the stand-in's head: clean when run as a file and when pasted into an interactive shell on a pseudo-terminal, with and without bracketed paste; with one character changed on the way its first line says NO and nothing runs. It has no tab, no byte outside ASCII and no line that ends in a blank.
- The block for Max itself, on a stand-in whose head is another commit: every line as above and one problem, the head.

## What it does not find, and cannot

- The scanner's other 207 rules are not carried. In the corpus parts that resemble this repository (its own files, the thread's transcripts, the package lines) the scanner with all rules found the generic rule and `private-key` and no other; a private key block is a shape of this check. That is an observation on a corpus and no proof.
- One of those rules needs no keyword beside the value. Once the name of a code search service (`source` and `graph`, written in two parts here so that this file does not hold it) or the prefix of its tokens stands anywhere in a hunk, the scanner flags every word of 40 hexadecimal digits in that hunk that a blank, a quote or a backtick follows: every full commit hash as this repository's documents write them. Asked of the scanner for all 208 rules with ten common shapes of values (`bare_values.py.txt` and `bare_values_transcript.txt` in the record's folder): this rule and no other. The thread met it in the first transcript of its own tests, which listed that rule's name in the same file as the scanner's commit hash; the listing was shortened before anything was committed.
- Not applied, so that the check reads more than the scanner: the scanner's list of 24 paths it leaves out; the rule's fourth allowlist, which holds for Yocto recipes only; comments with `gitleaks:allow` (D74 names `.gitleaksignore` as the only way). The check reads diffs without rename detection, the scanner with git's defaults: a renamed file is read whole here.
- A kernel log of a boot holds a line that the scanner flags: `Loaded X.509 cert 'Build time autogenerated kernel key: ...'`, the identifier of a public key (seen in the thread's own boot transcripts in the workspace, which are not committed). A record that holds a full boot log will show it as a candidate.
- As before: identifiers of 32 hexadecimal digits (machine id, boot id); a dotted address inside the run folders that lies outside the router-side /24; the admin password of the dev config and the disk passphrase, which the thread never holds.

## The block

The second version, as given to Max on 2026-11-21 at about 08:50 UTC for the head `3f1b1b6d8749eda46d26ba59464d690d635b1276`, with the values taken out: each `<...>` stood for a value that is in the chat only, and the first line's placeholder for the digest of the lines below it with the values in. The sha256 of the block as it stands here, from its `cd` line to its closing `PY` line with the final newline, is `85070631cf1f913ff148f50d7a28e2bfc59a7bbcadec39b19df670eb1c29ac61` (36212 bytes). What Max's run printed is in the thread's closing packet.

```
cd ~/symbiont-os && python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "<the first 16 characters of the sha256 of the lines between this one and the closing PY, values filled in>"; print("the block arrived unchanged:", "yes" if ok else "NO"); exec(compile(s, "check", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import hashlib, ipaddress, math, os, pathlib, re, subprocess, sys
BRANCH, BASE, HEAD_EXPECTED = "task/T05", "883c0cb686f6d62121f8fff07d05150c0eb79d96", "3f1b1b6d8749eda46d26ba59464d690d635b1276"
PUSHED = ""
IGNORE_EXPECTED = ""
PR_BODY, PR_BODY_REQUIRED = pathlib.Path("~/symbiont-archive/t05-pr-body.md").expanduser(), True
home = pathlib.Path(os.path.expanduser("~"))
archive = home / "symbiont-archive" / "t05-fetched"
LOGIN, HOST, ADDR, KEYFILE, SSID = "<login>", "<host name>", "<router-side address>", "<name of the key file>", "<name of the Wi-Fi network>"
ALLOWED_MACS = (b"52:54:00:00:01:01", b"52:54:00:00:02:01", )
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
                and len(re.findall(rb"[0-9]", t)) >= 2 and len(set(t)) >= 20):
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
print(f"the generic rule of the scanner (gitleaks 8.24.3) over the lines that {len(commits)} commits add, and over the range as one commit ({fragments_read} hunks): {len(candidates)} candidate(s), {len(skipped)} ignored by .gitleaksignore")
print("the scanner's files on the branch: .gitleaksignore", "as expected" if ignore_blob == ignore_expected else "NOT as expected", f"({len(ignored)} entries of the generic rule);", "a scanner config" if scanner_config else "no scanner config")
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
print("RESULT: clean")
PY
```

## The stop at `3f1b1b6`, the identifying block and the third version

Added by the thread on 2026-11-21 after the merge of PR #14. The outputs are in `docs/runs/2026-11-21_T05/thread/prepush/` as Max's terminal showed them, without the echo of the block (`max_run1_check_output.txt`, `max_run2_identify_output.txt`, `max_run3_check_output.txt`); the raw captures and the filled blocks stay in the thread's workspace, because the filled blocks hold the values that are in the chat only.

1. **Run 1, the second version at `3f1b1b6`: `RESULT: STOP`.** Nothing by value; 0 candidates of the scanner's generic rule over the lines of 13 commits and over the range as one commit (530 hunks); 210 new objects, 81 originals, the body's 39299 bytes and 3 host keys read. Twelve hit lines by shape, all in three new test files: address-shaped tokens outside the kept ranges in `installer/tests/test_dev_install_t05.py` and `installer/tests/test_p06_kvm.py`, and hardware addresses outside the documentation range in `installer/tests/test_kvm.py` and `installer/tests/test_p06_kvm.py`. The check cannot tell a made-up value from a real one by its shape, which is what the last sentence of qc §H exists for.
2. **The identifying block** (`make_identify.py.txt`; tested on a stand-in, `identify_standin_repo.py.txt` and `identify_standin_output.txt`). For every token the check stops on by shape it prints where the token stands and whether it has a trace: in the unredacted originals of the four runs, in the other files of the archive, and in the qube's links, addresses, neighbours, SSH configuration and known hosts. It prints a token only when it has no trace anywhere, so a real value of the box or of the qube is never printed. It holds none of the chat's values.
3. **Run 2, the identifying block: 7 tokens, 0 with a trace.** `1.23.145.201` and `12.34.145.201` (made-up log stamps of the engine in the redaction test), `198.18.7.200` (a made-up address to be masked), `10.20.30.0` (a made-up `lan_subnet`), `52:54:00:00:00:00` (the bridge's address in a synthetic dump), `52:54:00:00:01:02` (a second reservation) and `52:54:00:00:09:09` (a wrong address). The thread judged all seven made up and harmless, and left their conformance to qc §H to the review (finding 3 of the review; D84).
4. **The third version** (`make_t05_v3.py.txt`): the second with the seven tokens allowed by name, beside the two of `VM_MACS`: a tuple of allowed addresses joins the tuple of allowed hardware addresses, one line prints the counts ("allowed by name, each after the thread's judgement: 5 hardware addresses, 4 addresses"), and the control gains two lines (an allowed token is not a hit; its neighbour still is). Nothing else differs from the second version, and the patterns are the ones tested for it.
5. **Run 3, the third version at `3f1b1b6`: `RESULT: clean`**, 13 lines, equal to the lines the thread had given as expected. Max pushed with a command that pushes only when the head is `3f1b1b6d8749eda46d26ba59464d690d635b1276` on `task/T05`.
6. **The prediction against the scanner.** A consistency check before the push: the scanner's binary at its pin over the 13 commits and over a squash of them in the thread's workspace, 0 findings. The validation: CI's job "gitleaks (full history)" on the pushed branch read 13 commits (the range `87012c6^..3f1b1b6`) and found no leak, on the push and on the pull request (runs 44890197959 and 44890260973), and again on `main` at the squash commit `e6c8f73` (job 136863576153).

Errata of this part. (a) The identifying block labels a count as "version(s)" that is a count of occurrences: "x8 in 5 versions" in the check is 20 occurrences in the block's line. A label; the verdicts do not depend on it. (b) The allowances by name are an exception that this task needed and the next should not: with made-up values from the documentation ranges the check decides by itself. T06's first commit replaces the seven values (D84), and the check for `task/T06` starts from the second version's rules with `VM_MACS` as its only named allowance.

The filled blocks' sizes, digests and sha256 are in the chat only: they are derived from the values.
