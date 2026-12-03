# Check before a push to the public repository (the second P1 companion thread, 2026-12-03)

A block for Max, not a prompt for a session. He runs it in the dev qube before every push to the public repository `symbiont-os-public` (D131, D139, C25), on the commit of `main` that he releases. It prints names, counts, paths, line numbers, lengths and the first digits of digests, never a value. He pushes after `RESULT: clean` and after no other result, and only with the push line below, which pushes the commit that the check found clean and nothing else. `RESULT: WAIT` says that nothing was found by value or by shape and that the scanner's generic rule has candidates, which the thread judges before the push (D74). Every other result, a Python error included, is a stop: nothing is pushed, and the output goes to the thread.

It is made from the fourth form of the check before a push (`docs/prompts/T06a_prepush_check.md`), as item 7 of `docs/handoffs/handoff_2026-11-30_P1.md` asks. The patterns that search by shape, the scanner's rule and its data are the fourth form's, byte for byte: the script that derives this block asserts it, and the digest of the patterns is the one the T05 thread tested, `caee9da62184a010`.

## What differs from the fourth form

1. **What is checked is a commit, not a branch.** The block's first line names the commit of the private `main` that Max releases, by its 40 characters. The check reads that commit and what it reaches; it does not read what is checked out. The uncommitted files, the archive of fetched originals and a drafted body of a pull request are not read, because none of them is pushed. The commit must be on `main` of the private repository as the clone last fetched it.
2. **The base is the public head, or nothing.** The base is `refs/remotes/public/main`, the public head as the clone last fetched it. Before the first push that ref does not exist, every commit of `main` is new, and nothing is allowed because a base holds it. With a base, a token by shape that a file of the public head holds is not a hit, as in the fourth form; a value and a name of a document are searched in every new object whatever the base holds.
3. **The body holds no value.** The five values that stay in the chat stand on the block's first line and reach the body through the environment. The body below that line is the same for every push until the thread changes what is allowed, so the body in this file is the body that runs, and its digest may stand in a record: 57691 bytes, 765 lines, sha256 `abc7cf3269959116f36682c49ec832fa59eec56cf39435f135f092a486e81d59`.
4. **The values of the capture archive.** The second values file of the handoff's sentence is the one that the qube's block of P1 wrote from the capture archive of T01 on 2026-12-02 (`docs/runs/2026-11-30_P1/thread/tools/p1_collect_and_scan_v2.py.txt`): `~/symbiont-private/p1/values_capture.tsv`, outside the clone. The check reads it at run time and searches every value in every new object and path, in the forms of that block (its lines 156 to 213, taken by line and proven by digest). It prints the number of values and their kinds.
5. **Everything that is allowed is allowed by name, each after a reading by the thread.** See the next section.
6. **The ledgers, over the whole history.** Every version of a `commands.jsonl` under a run folder in what is pushed is read, and a digest in a record's `outputs` that no file of the pushed history or of the public head has is a hit (finding F3 of the review of PR #21). The fourth form read the ledgers of one branch; no form had read the ledgers of T03 to T06 by this rule.
7. **It binds to the commit it checked.** On `RESULT: clean`, and on no other result, the check writes the commit, the base and the first 16 digits of its own body's digest to `~/symbiont-private/p1/public_push_clean.txt`; at its start it writes "running" there. The push line reads that file and pushes that commit alone, and only if the result is of this form of the check.
8. **A name that Max has looked at is left out by a list in the qube.** `~/symbiont-private/p1/names_allowed.txt` holds one line for each pattern of a name under `documents/` that he has looked at and allowed: the first 16 digits of the sha256 of the pattern, and his note. The list holds no name, stands in no record, and is written by the block below. The check prints every place at which it left such a name out, so the thread reads the places at every run. Added after the first run in the qube (D155).

Further guards that the fourth form did not need: a commit with more than one parent among the new ones is a stop, because the check reads a commit by its one diff; a shallow clone is a stop; the default subnets of `defaults.py` at the released commit must be the three that the thread read (`10.10.10.0/24`, `192.168.100.0/24`, `192.168.200.0/24`); `.gitleaksignore` at the released commit must be the blob `316b531118ef499e39fd68b58cbc5fc221a15c8e` (14 entries of the generic rule, D74).

## What is allowed by name

Read by the thread at `6110f97` over the whole history (36 commits, 446 trees, 2770 blobs), with nothing allowed and no base; the reading aid is `read_history.py.txt` in the thread's folder, and its counts are in `history_scan.txt` there.

| what | how it is allowed | count | where the reading stands |
|---|---|---|---|
| a token by its shape | by its kind and the first 16 digits of the sha256 of its bytes | 70: 20 UUIDs, 11 hardware addresses, 3 key fingerprints, 3 IPv6 addresses, 2 tokens in route notation, 24 dotted tokens, 7 tokens of a key's shape | `allowances_reading.tsv`: every token with its places and what it is |
| a made-up line of the engine's form | by its path and the characters after the stars, as in the fourth form | 2: `installer/tests/test_bench_engine.py` with `Zq7x`, `installer/tests/test_dev_install_t06a.py` with `AbC1` | the T06a thread's reading; 7 lines in 3 objects of the history |
| the line of the message of commit `1e12e94` that names the two tokens of finding F1 | by the commit's name and the digest of the line, for one notation of the router-side network and for the address kinds of the capture archive, and for nothing else in that message | 1 line | D138; the line is line 287 of the object as the check numbers it |
| a place of a value of the capture archive | by the kind, the path and the digest of the line | 3 lines: one of `docs/runs/2026-11-20_T03/probe-wifi-adapter.txt`, one of `installer/tests/fixtures/sys_class_net_synthetic.txt`, one of `installer/tests/test_dev_install.py` | the first thread's reading of Max's run of 2026-12-02 (`docs/runs/2026-11-30_P1/thread/interim/qube_run_2026-12-02_reading.txt`); D150 for the third |
| a digest of a ledger | by the digest | 1: in records 72 and 73 of `docs/runs/2026-11-21_T05/commands.jsonl` | `ledger_t05_proof.py.txt` and its output: the earlier text is the committed `measurements.txt` without its line 26 |
| a name under `documents/` that is a word of the scanner's own word list | by its nature and not by its name: the name is one word of that list, and it stands on a line that holds nothing but words of that list | the case of D142 | D142; the two names, the word and the line stand in no record, so the check cannot name them either |
| a name under `documents/` that Max has looked at | by an entry of the qube's own list, which holds no name | 1 since the first run: the reference build's own security and logging guide, a copy kept in its knowledge base | D155; the check prints every place |
| a token of a key's shape that is a path of the pushed history or of the public head with its slash written as `__`, `--`, `_`, `-` or nothing | by the fourth form's rule, now over the paths of what is pushed too | 17 at `6110f97` | the T06a thread's judgement of the rule; the check prints each path |
| a candidate of the scanner's generic rule | by an entry of `.gitleaksignore` (D74) | 14 | the entries' own comments |

Allowed by place and not by value: the thread never sees a value of the capture archive. A line that is allowed stays allowed when it moves and stops being allowed when one character of it changes.

The counts by kind equal the expectation of `docs/handoffs/expectations_2026-12-03_P1.md` (3 key fingerprints, 11 hardware addresses, 20 UUIDs, 3 IPv6 addresses, 2 tokens in route notation, 24 dotted tokens, 24 tokens of a key's shape, of which 17 follow from a path and 7 are in the table). One allowance is new against that expectation: the digest of the T05 ledger.

## How it was derived and tested

`docs/runs/2026-12-03_P1/thread/check/`: `make_public.py.txt` derives the template from the fourth form's by replacements that each must match exactly once and by cuts whose removed text is proven by its digest; `fill_public.py.txt` fills it from `public_params.json` and `allowances_reading.tsv` and wraps it with the line that checks its own digest; `standin_public.py.txt` builds stand-in homes; `regress_public.sh.txt` runs the cases; `push_line_test.sh.txt` tries the push line and the remote's setup on stand-in repositories; `README.txt` has every step. The stand-ins and the blocks as given are not in the repository: the blocks as given hold the five values.

- **25 outcomes on stand-ins, the same under Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6** (`regress_py311.out` to `regress_py314.out`; they differ only in the number that the planted host key gets among the three that each stand-in makes on the spot). A stand-in home holds a copy of `main` with its whole history, a values file in the form of the qube's block with made-up values of every kind and with the values that `main`'s own text holds at the places the first thread's reading names, made-up document names with two whose stem is a word that the history holds only in the scanner's list and one whose name meets the file name of a publication-safe document, as the first run in the qube met one, and three host keys. The qube's list of allowed names is written in each stand-in by the allow block itself.
  - `main`'s real history at `6110f97` with no base and with no list of allowed names: `RESULT: STOP` with the 11 hit lines of Max's first run, object for object and line for line (`real_unlisted.out`). After the look block and the allow block on that stand-in: `RESULT: clean`, with the same 11 places printed as left out (`real_listed.out`). The allow block a second time writes nothing.
  - The same history in a stand-in that has the list from the start: `RESULT: clean`, and what is left out by name equals the reading (`real_clean.out`).
  - The same with nothing allowed: `RESULT: STOP`, 328 hit lines (`real_nothing.out`), so every allowance is one that the history needs.
  - Every value of the five in every notation, a value of every kind of the values file, a document name, shapes, the engine's line, a ledger digest and a line for the scanner's rule, planted in one commit: `RESULT: STOP` with 39 hit lines and 1 candidate with no base, 38 hit lines with the real head as the base (`planted.out`). The difference of one: the public head's files hold the network in which the planted token in route notation lies, so its shape does not hit there, as in the fourth form; its value does, in both.
  - The parent of the head as the public head: clean, 1 commit new (`base_clean.out`).
  - An allowed line moved down by one line: clean. One character of it changed: stop. The word of D142's case in a sentence outside the scanner's list: stop.
  - Each guard alone, each a stop with its one problem or hit: `.gitleaksignore` changed; a scanner configuration; a default subnet changed; a commit with two parents; a ledger record with the digest of a text that no file has; a released commit that `origin/main` does not reach; no commit new to the public repository; a public head that is no ancestor of the released commit; no values file; no documents folder; no host key and one host key in the known hosts; a first line without one of the five values; a released commit that the clone does not hold; one character of the block changed.
  - The marker file reads "clean" after the four clean outcomes and "running" after every stop that got past the first line.
- **The block as given, pasted into an interactive shell on a pseudo-terminal** as a bracketed paste and as typed characters, with the T06 thread's tool: it arrives unchanged and prints the file run's lines in both (`pty_bracketed.out`, `pty_typed.out`).
- **The check over its own text**: the four commits of the pull request that add the thread's folder and this document, at `47d9ecc`, with `6110f97` as the base: clean, 107 objects (`own_text_base.out`). The whole history with those commits and no base, which is what the first push sends: clean, 40 commits (`own_text_whole.out`). Both in a stand-in with the list of allowed names, which leaves out the name of D155 at the places printed. On the way the first draft of the table of tokens stopped the check: it spelled one private range without its length, which is a notation of the router-side network; the table now writes three ranges as their source does.
- **The push line and the remote's setup** on stand-in repositories with their own origin (`push_line_test.out`): no marker file, a marker that says running, a clean result of another form of the check, a clean result for a commit that the clone does not hold: each "not pushed". A clean result: the commit is pushed as `main` and nothing else, neither a tag nor a task branch of the clone. A second one ahead of it: a fast-forward. One behind the public head: rejected by git, the public repository unchanged. `git push public main`, `git push public <a task branch>`, `git push --all public` and `git push --mirror public`: each fails with exit code 128 before it reaches a repository. A task branch pushed in the daily way reaches the origin alone.
- **Tried in the qube by Max's first run**: Python 3.14.10, his values file of the capture archive with 77 values, his 46 names, the rule of D142 on his two names. **Tried by his second run**: the allow block and the list of allowed names in the qube. **Not tried by anyone**: GitHub as the remote of the push line.

## The steps of a push

The first push has more steps (the public repository itself, its settings and the remote): they stand in the thread's message for item 9 of the handoff and in its closing packet. Every push has these three, in the dev qube, in this order.

1. Fetch both sides, so that the check knows the private `main` and the public head:

```
cd ~/symbiont-os && git fetch origin && { git ls-remote --heads public | grep -q refs/heads/main && git fetch public; echo "private main: $(git rev-parse origin/main) | public head: $(git rev-parse -q --verify refs/remotes/public/main || echo none)"; }
```

Expected: one line, `private main: <40 characters> | public head: <40 characters>`, or `public head: none` before the first push.

2. The check, as the thread gives it in the chat with its first line filled in (the released commit and the five values). Expected: `the block arrived unchanged: yes`, the lines of what was read, searched and left out, `control ... ok`, `the patterns are the ones the thread tested: yes`, `checked head: <the released commit>`, `RESULT: clean`. Any other last line: stop, and the output goes to the thread.

3. The push line, pasted as it stands:

```
cd ~/symbiont-os && { read -r W S B D 2>/dev/null < ~/symbiont-private/p1/public_push_clean.txt; U=$(git remote get-url public 2>/dev/null); if [ "$W" = clean ] && [ "$D" = "abc7cf3269959116" ] && [ -n "$U" ] && [ "$(git rev-parse -q --verify "$S^{commit}" 2>/dev/null)" = "$S" ]; then git push --no-follow-tags "$U" "$S:refs/heads/main"; rc=$?; echo "push: exit code $rc"; [ $rc = 0 ] && git fetch -q public && echo "the public head as this clone now has it: $(git rev-parse refs/remotes/public/main)"; else echo "not pushed: no clean result of this form of the check is on file"; fi; }
```

Expected: git's lines for the push, `push: exit code 0`, and `the public head as this clone now has it: <the released commit>`. `not pushed: no clean result of this form of the check is on file` means that step 2 did not end in `RESULT: clean` for this form. Then the thread verifies over GitHub's REST interface that the public repository holds `main` at that commit and no other ref.

The remote `public` is set up so that no other command pushes there: its fetch address is the public repository's and its push address is no repository, so `git push public`, with any argument, fails before it reaches the network. The push line passes the fetch address to `git push` by itself.

## When the check stops on a name

The check cannot say which name it met: it prints the place in `main`. The thread reads that place in its clone and finds the text that the name met there, which is text of the repository. With that text in the field of their third line, two blocks for the dev qube, made by `names_blocks.py.txt` from the check's own rule for the forms of a name.

The look. It prints to Max's terminal alone the files under `documents/` whose name meets the text, and writes nothing:

```
cd ~ && python3 -I - <<'PY'
import datetime, hashlib, os, pathlib, re
TEXT = b"<the text of main that the name met>"
DOCS = pathlib.Path.home() / "symbiont-archive" / "reference-build-2026-11-18-run2" / "documents"
LIST = pathlib.Path.home() / "symbiont-private" / "p1" / "names_allowed.txt"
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
files = sorted(p for p in DOCS.rglob("*") if p.is_file()) if DOCS.is_dir() else []
met = [(p, [pat for pat in doc_patterns(p.name) if re.search(pat, TEXT, re.I)]) for p in files]
met = [(p, pats) for p, pats in met if pats]
print("files under documents/: %d; names that meet the text: %d" % (len(files), len(met)))
for p, pats in met:
    print("    %s  (%d bytes, %d of its forms)" % (p.relative_to(DOCS), p.stat().st_size, len(pats)))
print("nothing was written")
PY
```

Expected: `files under documents/: 46; names that meet the text: <n>`, one indented line per file, `nothing was written`.

The allow. Only after his look and his ruling. It appends, for the patterns of those names that meet the text, their entries to the qube's list:

```
cd ~ && python3 -I - <<'PY'
import datetime, hashlib, os, pathlib, re
TEXT = b"<the text of main that the name met>"
DOCS = pathlib.Path.home() / "symbiont-archive" / "reference-build-2026-11-18-run2" / "documents"
LIST = pathlib.Path.home() / "symbiont-private" / "p1" / "names_allowed.txt"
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
files = sorted(p for p in DOCS.rglob("*") if p.is_file()) if DOCS.is_dir() else []
met = [(p, [pat for pat in doc_patterns(p.name) if re.search(pat, TEXT, re.I)]) for p in files]
met = [(p, pats) for p, pats in met if pats]
have = {row[:16] for row in LIST.read_text().split("\n")} if LIST.is_file() else set()
new = sorted({hashlib.sha256(pat).hexdigest()[:16] for p, pats in met for pat in pats} - have)
if not files or not LIST.parent.is_dir():
    print("STOP: the documents folder or the private folder is not where the check reads it; nothing was written")
else:
    with open(LIST, "a") as f:
        for d in new:
            f.write("%s allowed by Max on %s (UTC) after his look: the name meets a text of main that is public\n" % (d, datetime.datetime.now(datetime.timezone.utc).date()))
    os.chmod(LIST, 0o600)
    print("names that meet the text: %d; entries written: %d; entries in the list now: %d" % (len(met), len(new), len(have - {""}) + len(new)))
PY
```

Expected: `names that meet the text: <n>; entries written: <n>; entries in the list now: <n>`. A second run writes nothing.

## Max's runs

1. 2026-12-03, the first form (body `d93670969ff023e2`) at `6110f97`, under the qube's Python 3.14.10: `RESULT: STOP` on one kind, a name under `documents/`, in 11 hit lines, and on nothing else. The name meets the file name of the publication-safe security and logging guide at its five places: the file's path, one line of the decision log in its 8 versions, the record of the first thread's quick-add 4, the message of commit `e3a86b7`. That file had been added on 2026-12-03, after the names were last searched on 2026-12-02. Max looked at the file in the qube: it is the reference build's own guide, a copy kept in its knowledge base (D155). Everything else is as the thread's stand-in run printed it: the 77 values of the capture archive hit nowhere but at the places allowed by name, the rule of D142 leaves out 1 pattern 9 times, the ledger digest twice, 70 tokens, 0 candidates. His output as his terminal showed it, from the check's first line to its last (`max_run1.out` in the thread's folder):

```
the block arrived unchanged: yes
this form of the check, by the first 16 digits of its body's sha256: d93670969ff023e2
released commit of the private main: 6110f97; the public head as this clone last fetched it: nothing; commits new to the public repository: 36; objects new: 3252 {'blob': 2770, 'commit': 36, 'tree': 446}
read for the allowances: 0 files of the public head, 3 default subnets, 0 tokens and 0 networks that the public head already holds
host keys of the installed system read from the qube's known hosts, searched by value: 3
the ledgers of the run folders (commands.jsonl), every version among the new objects: 6; each record's digest searched among those of the 2770 different files of the new objects and of the public head
the engine's line with the end of its key (api_keys: and four stars, then a character of a key), searched by its form: in every new object and path
values of the capture archive, read from the values file outside the clone, searched by value and never printed: 77 values of 10 kinds, 91 patterns
    kinds: UUID; Wi-Fi name; address, private range; address, public range; hash of a USB device; host name; key fingerprint; name in a knowledge inventory; serial number; user name
names under documents/ of the capture archive, searched by value and never printed: 46 files, 60 patterns
allowed by name, each after the thread's reading: 20 x a UUID, 11 x a hardware address outside the documentation range, 3 x a key fingerprint, 3 x an IPv6 address outside the documentation range, 2 x an address in the notation of /proc/net/route outside the kept ranges, 24 x an address outside the kept ranges, in a file outside the run folders, 7 x the shape of a key (each by digest); 2 made-up lines of the engine's form (by path and ending); 5 places of a value (by kind, object and the line's digest); 1 digest(s) of a ledger
the generic rule of the scanner (gitleaks 8.24.3) over the lines that 36 commits add, and over the range as one commit (6875 hunks): 0 candidate(s), 14 ignored by .gitleaksignore
the scanner's files at the released commit: .gitleaksignore as expected (14 entries of the generic rule); no scanner config
lines of the engine's form left out by name (made up, in a test): 7
tokens by shape left out by name: a UUID: 20 different, 87 times; a hardware address outside the documentation range: 11 different, 143 times; a key fingerprint: 3 different, 183 times; an IPv6 address outside the documentation range: 3 different, 10 times; an address in the notation of /proc/net/route outside the kept ranges: 2 different, 4 times; an address outside the kept ranges, in a file outside the run folders: 24 different, 119 times; the shape of a key: 7 different, 155 times
places of a value left out by name: 8
    a value of the capture archive: address, private range, as /proc/net/route prints it x1 in commit 1e12e94
    a value of the capture archive: address, private range, its network of 24 bits, as /proc/net/route prints it x3 in commit 1e12e94
    a value of the capture archive: address, public range, as /proc/net/route prints it x1 in commit 1e12e94
    a value of the capture archive: serial number x1 in blob 755a41d installer/tests/fixtures/sys_class_net_synthetic.txt
    a value of the capture archive: serial number x1 in blob c1dfec5 docs/runs/2026-11-20_T03/probe-wifi-adapter.txt
    a value of the capture archive: user name, in a login, a home path or after a user key x1 in blob 4b27b3a installer/tests/test_dev_install.py
    a value of the capture archive: user name, in a login, a home path or after a user key x1 in blob ff0ce04 installer/tests/test_dev_install.py
    router-side network, as /proc/net/route prints it x1 in commit 1e12e94
digests of a ledger left out by name: 2 time(s)
names under documents/ that are a word of the scanner's own word list, on a line of that list (D142), left out: 1 pattern(s), 9 time(s)
names of files that the pushed history or the public head holds, written with another sign for the slash (the shape of a key, and none), left out: 17 different, 60 times
    docs/runs/2026-11-20_T03/thread/README.md: x3
    docs/runs/2026-11-20_T04/thread/README.md: x3
    docs/runs/2026-11-21_T05/thread/README.md: x3
    docs/runs/2026-11-22_T06/thread/README.md: x3
    docs/runs/2026-11-22_T06/thread/review_pr18/review_record.md: x3
    docs/runs/2026-11-24_T06a/thread/review/answer_A25_before_addendum4_review_as_given.txt: x6
    docs/runs/2026-11-24_T06a/thread/review/answer_A28_pr_body_gotcha_count_as_given.txt: x6
    docs/runs/2026-11-24_T06a/thread/review/answer_A29_look_done_hung_upload_as_given.txt: x6
    docs/sync_addenda/2026-11-18_T01_max_inputs.md: x3
    docs/sync_addenda/2026-11-18_T01b_max_inputs.md: x3
    docs/sync_addenda/2026-11-18_T01b_quick_add.md: x3
    docs/sync_addenda/2026-11-18_T02_block9.md: x3
    docs/sync_addenda/2026-11-20_T03_max_inputs.md: x3
    docs/sync_addenda/2026-11-20_T04_max_inputs.md: x3
    docs/sync_addenda/2026-11-21_T05_max_inputs.md: x3
    docs/sync_addenda/2026-11-22_T06_max_inputs.md: x3
    docs/sync_addenda/2026-11-22_T06_max_inputs_2.md: x3
control (every pattern finds its own value, and none finds a neighbour): ok
the patterns are the ones the thread tested: yes
  hit: a name under documents/ of the capture archive x1 in commit e3a86b7, first at line 8
  hit: a name under documents/ of the capture archive x1 in blob f61243f docs/decision_log.md, first at line 802
  hit: a name under documents/ of the capture archive x1 in the path of object fe2fc76, first at line 1
  hit: a name under documents/ of the capture archive x2 in blob de1e2b4 docs/runs/2026-11-30_P1/thread/quickadd4/security_guide_record.txt, first at line 1
  hit: a name under documents/ of the capture archive x1 in blob 375f20a docs/decision_log.md, first at line 801
  hit: a name under documents/ of the capture archive x1 in blob 92d0023 docs/decision_log.md, first at line 800
  hit: a name under documents/ of the capture archive x1 in blob 1ef14f6 docs/decision_log.md, first at line 799
  hit: a name under documents/ of the capture archive x1 in blob dde0d8e docs/decision_log.md, first at line 799
  hit: a name under documents/ of the capture archive x1 in blob a49fe6b docs/decision_log.md, first at line 799
  hit: a name under documents/ of the capture archive x1 in blob bb2d873 docs/decision_log.md, first at line 798
  hit: a name under documents/ of the capture archive x1 in blob de44b4a docs/decision_log.md, first at line 798
RESULT: STOP
```

This form, with the list of point 8, follows from that run.

2. 2026-12-03, the second form (body `abc7cf3269959116`) at `6110f97`, after the allow block, which printed `names that meet the text: 1; entries written: 1; entries in the list now: 1`: `RESULT: clean`. The list leaves out 1 name 12 times, at the 11 places that run 1 had as its hit lines, and at no other place. Every other line is that of run 1 but for the form's digest. His output (`max_run2.out`):

```
the block arrived unchanged: yes
this form of the check, by the first 16 digits of its body's sha256: abc7cf3269959116
released commit of the private main: 6110f97; the public head as this clone last fetched it: nothing; commits new to the public repository: 36; objects new: 3252 {'blob': 2770, 'commit': 36, 'tree': 446}
read for the allowances: 0 files of the public head, 3 default subnets, 0 tokens and 0 networks that the public head already holds
host keys of the installed system read from the qube's known hosts, searched by value: 3
the ledgers of the run folders (commands.jsonl), every version among the new objects: 6; each record's digest searched among those of the 2770 different files of the new objects and of the public head
the engine's line with the end of its key (api_keys: and four stars, then a character of a key), searched by its form: in every new object and path
values of the capture archive, read from the values file outside the clone, searched by value and never printed: 77 values of 10 kinds, 91 patterns
    kinds: UUID; Wi-Fi name; address, private range; address, public range; hash of a USB device; host name; key fingerprint; name in a knowledge inventory; serial number; user name
names under documents/ of the capture archive, searched by value and never printed: 46 files, 60 patterns
allowed by name, each after the thread's reading: 20 x a UUID, 11 x a hardware address outside the documentation range, 3 x a key fingerprint, 3 x an IPv6 address outside the documentation range, 2 x an address in the notation of /proc/net/route outside the kept ranges, 24 x an address outside the kept ranges, in a file outside the run folders, 7 x the shape of a key (each by digest); 2 made-up lines of the engine's form (by path and ending); 5 places of a value (by kind, object and the line's digest); 1 digest(s) of a ledger
the generic rule of the scanner (gitleaks 8.24.3) over the lines that 36 commits add, and over the range as one commit (6875 hunks): 0 candidate(s), 14 ignored by .gitleaksignore
the scanner's files at the released commit: .gitleaksignore as expected (14 entries of the generic rule); no scanner config
lines of the engine's form left out by name (made up, in a test): 7
tokens by shape left out by name: a UUID: 20 different, 87 times; a hardware address outside the documentation range: 11 different, 143 times; a key fingerprint: 3 different, 183 times; an IPv6 address outside the documentation range: 3 different, 10 times; an address in the notation of /proc/net/route outside the kept ranges: 2 different, 4 times; an address outside the kept ranges, in a file outside the run folders: 24 different, 119 times; the shape of a key: 7 different, 155 times
places of a value left out by name: 8
    a value of the capture archive: address, private range, as /proc/net/route prints it x1 in commit 1e12e94
    a value of the capture archive: address, private range, its network of 24 bits, as /proc/net/route prints it x3 in commit 1e12e94
    a value of the capture archive: address, public range, as /proc/net/route prints it x1 in commit 1e12e94
    a value of the capture archive: serial number x1 in blob 755a41d installer/tests/fixtures/sys_class_net_synthetic.txt
    a value of the capture archive: serial number x1 in blob c1dfec5 docs/runs/2026-11-20_T03/probe-wifi-adapter.txt
    a value of the capture archive: user name, in a login, a home path or after a user key x1 in blob 4b27b3a installer/tests/test_dev_install.py
    a value of the capture archive: user name, in a login, a home path or after a user key x1 in blob ff0ce04 installer/tests/test_dev_install.py
    router-side network, as /proc/net/route prints it x1 in commit 1e12e94
digests of a ledger left out by name: 2 time(s)
names under documents/ that are a word of the scanner's own word list, on a line of that list (D142), left out: 1 pattern(s), 9 time(s)
names under documents/ that Max's own list in the qube allows, each after his look (1 entries; the list holds no name): 1 met, 12 time(s)
    x1 in commit e3a86b7, first at line 8
    x1 in blob f61243f docs/decision_log.md, first at line 802
    x1 in the path of object fe2fc76, first at line 1
    x2 in blob de1e2b4 docs/runs/2026-11-30_P1/thread/quickadd4/security_guide_record.txt, first at line 1
    x1 in blob 375f20a docs/decision_log.md, first at line 801
    x1 in blob 92d0023 docs/decision_log.md, first at line 800
    x1 in blob 1ef14f6 docs/decision_log.md, first at line 799
    x1 in blob dde0d8e docs/decision_log.md, first at line 799
    x1 in blob a49fe6b docs/decision_log.md, first at line 799
    x1 in blob bb2d873 docs/decision_log.md, first at line 798
    x1 in blob de44b4a docs/decision_log.md, first at line 798
names of files that the pushed history or the public head holds, written with another sign for the slash (the shape of a key, and none), left out: 17 different, 60 times
    docs/runs/2026-11-20_T03/thread/README.md: x3
    docs/runs/2026-11-20_T04/thread/README.md: x3
    docs/runs/2026-11-21_T05/thread/README.md: x3
    docs/runs/2026-11-22_T06/thread/README.md: x3
    docs/runs/2026-11-22_T06/thread/review_pr18/review_record.md: x3
    docs/runs/2026-11-24_T06a/thread/review/answer_A25_before_addendum4_review_as_given.txt: x6
    docs/runs/2026-11-24_T06a/thread/review/answer_A28_pr_body_gotcha_count_as_given.txt: x6
    docs/runs/2026-11-24_T06a/thread/review/answer_A29_look_done_hung_upload_as_given.txt: x6
    docs/sync_addenda/2026-11-18_T01_max_inputs.md: x3
    docs/sync_addenda/2026-11-18_T01b_max_inputs.md: x3
    docs/sync_addenda/2026-11-18_T01b_quick_add.md: x3
    docs/sync_addenda/2026-11-18_T02_block9.md: x3
    docs/sync_addenda/2026-11-20_T03_max_inputs.md: x3
    docs/sync_addenda/2026-11-20_T04_max_inputs.md: x3
    docs/sync_addenda/2026-11-21_T05_max_inputs.md: x3
    docs/sync_addenda/2026-11-22_T06_max_inputs.md: x3
    docs/sync_addenda/2026-11-22_T06_max_inputs_2.md: x3
control (every pattern finds its own value, and none finds a neighbour): ok
the patterns are the ones the thread tested: yes
checked head: 6110f97ba98b22377b972b70b42f6094310186e2
RESULT: clean
```

Both runs were at `6110f97`, before the pull request with this file was merged. The run that a push stands on is the one at the released commit.

## What the check does not find

- A credential of the reference build's originals. The capture of T01 redacted credentials, so the values file of the capture archive holds none. The first P1 thread collected them from the originals into a private file, searched `main`'s whole history with it up to the head of its interim packet and each later document before its commit; that file ended with the thread (D148). No later thread reads the originals, and no publication-safe document is made again from them without a new collection.
- A label inside an image (D134, point 3), and a personal detail that has no shape and stands in no values file. The review by a fresh thread reads for those.
- A fingerprint of an unpublished file outside a ledger's `outputs`: a digest quoted in a note, a document or a commit message.
- The names of the Library test documents: no folder with them is named to the thread; they come into the qube under their class names (docs/STATUS.md, section 4).
- Anything that is not pushed: the pull requests, the task branches and the CI logs of the private repository (D131). What the public repository's own Actions runs print, once they run there, is public with them.
- A place that a record names. The check prints, and this file names, the three lines of `main` where a value of the capture archive stands, by kind. Whoever reads the line then knows the value. For two of the three the value is a position on the board's bus; for the third it is a user name of the reference build, which Max accepted on 2026-12-03 as one that may be known (D150).

## The block

The body is the text from the line after the first line to the line before the closing `PY`. The first line carries six fields in angle brackets: the released commit and the five values, which are in the chat only. The block as it stands here, from its `cd` line to its closing `PY` line with the final newline: 58266 bytes, 767 lines, sha256 `58ac61b9b8e3ceb5a1b6e765bdcf99aeb06904402c49b4aa9b279471153cfb59`.

```
cd ~/symbiont-os && P1_RELEASE=<the released commit, 40 characters> P1_LOGIN='<login>' P1_HOST='<host name>' P1_ADDR='<router-side address>' P1_KEYFILE='<name of the key file>' P1_SSID='<name of the Wi-Fi network>' python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); d = hashlib.sha256(s.encode()).hexdigest()[:16]; ok = d == "abc7cf3269959116"; print("the block arrived unchanged:", "yes" if ok else "NO"); exec(compile(s, "check", "exec"), {"__name__": "__main__", "BODY": d}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import hashlib, ipaddress, math, os, pathlib, re, subprocess, sys
RELEASE = os.environ.get("P1_RELEASE", "")
PUBLIC_REF, ORIGIN_REF = "refs/remotes/public/main", "refs/remotes/origin/main"
IGNORE_EXPECTED = "316b531118ef499e39fd68b58cbc5fc221a15c8e"
home = pathlib.Path(os.path.expanduser("~"))
PRIVATE = home / "symbiont-private" / "p1"
VALUES, CLEAN, NAMES_ALLOWED = PRIVATE / "values_capture.tsv", PRIVATE / "public_push_clean.txt", PRIVATE / "names_allowed.txt"
DOCS = home / "symbiont-archive" / "reference-build-2026-11-18-run2" / "documents"
LOGIN, HOST, ADDR, KEYFILE, SSID = (os.environ.get("P1_" + k, "") for k in ("LOGIN", "HOST", "ADDR", "KEYFILE", "SSID"))
if not all((LOGIN, HOST, KEYFILE, SSID)) or not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", ADDR) or not re.fullmatch(r"[0-9a-f]{40}", RELEASE):
    print("  problem: the block's first line does not carry the five values and the 40 characters of the released commit")
    print("RESULT: STOP")
    sys.exit(1)
if PRIVATE.is_dir():
    CLEAN.write_text("running %s\n" % RELEASE)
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
ALLOWED_SHAPES = {}
ALLOWED_SHAPES[UUIDN] = "09ffcce3cd4082c4 14730e44efdad851 16b5ab1cb29caec6 22df266d896ed6c2 4178c1ceb2f7f4f7 46c81c1f9a2f6e67 6316e01c9e1d33de 6f82d154ecb6f2ee 74fb91f759e3e075 7ac1b8d7010bb6cd 876def2cd3cdd791 906b4b4e327c6ae1 90d5b0a26955772e 9f92e8cc69db1c9d a628e99dba6c31db bfd2b872e151700a c67f2fc391b67892 c812e1edb64417d6 ca55ceea2bd0618b cefaca0c8261c425".split()
ALLOWED_SHAPES[MACN] = "2256e30e36c0074e 2a48e12b64d95770 6aa1a7a23e5008c9 98784c3923eb0211 a1f8dd8902b0fc9c acc422c0c695c660 b97b8d780b40a878 ddae5f37c91a9594 e39444787e5bbc27 e9fae54948c6c570 ea62bcdc4c5adbba".split()
ALLOWED_SHAPES[FPR] = "424dd20c99d2366c 9a17064c1e4fe374 cfbbbc4b4700452a".split()
ALLOWED_SHAPES[V6N] = "4254584272af1e4b ae58a01f45ef3678 c311144c668cd07d".split()
ALLOWED_SHAPES[RTN] = "5d33b47d2e74f2ce d1a3f7f969a7be0d".split()
ALLOWED_SHAPES[V4N] = "13819f01d7d57452 1554d400969b9d1f 1d36028cd3817d40 203e16c3b14fa753 39e3b42aefc26bf2 4be83b3115428950 4d0dc973e08042f6 4fb0798e0eb02d53 5d10900a5b002866 5da4236dba69f926 7a84f99e237d7133 837fb1f784cd2326 98b7c10379f3c3d7 9cb6c6afbb013f10 9cc593bfe9ce7996 a19f294ac4611f33 ab9e34a1378c6cb1 b0d56c1d28390f7e b3a3743b859ca357 bace5a951e5b4f22 c311115e003e440d ec11948531144de3 fd1d8760356db83e fdafcf7e4db68a2a".split()
ALLOWED_SHAPES[KEY] = "14241c8e217b88a4 540363d1071a0029 9a17064c1e4fe374 a58bba2cc561bddb b0536f5f835062d7 bcc104615dc9a6ae cfbbbc4b4700452a".split()
ALLOWED_LEDGER = "a6896c8310fb48e639c3e9e86f0c7ba0f076fe536e3f87dd1df774b35e4258af".split()
ALLOWED_PLACES = (("router-side network, as /proc/net/route prints it", "commit", "1e12e940232235e973cc56e87a6cc60a282ca995", "44197ad9520e0436"), ("a value of the capture archive: address", "commit", "1e12e940232235e973cc56e87a6cc60a282ca995", "44197ad9520e0436"), ("a value of the capture archive: serial number", "blob", "docs/runs/2026-11-20_T03/probe-wifi-adapter.txt", "a9277374837d9689"), ("a value of the capture archive: serial number", "blob", "installer/tests/fixtures/sys_class_net_synthetic.txt", "f3f1ce8de0298f0a"), ("a value of the capture archive: user name", "blob", "installer/tests/test_dev_install.py", "a196fc45a5212319"), )
DEFAULT_NETS_EXPECTED = "10.10.10.0/24 192.168.100.0/24 192.168.200.0/24".split()
shapes_left, places_left, ledger_left, stop_left = {}, {}, [0], [0, set()]
def allowed_shape(name, tok, table=None):
    return hashlib.sha256(tok).hexdigest()[:16] in (ALLOWED_SHAPES if table is None else table).get(name, ())
def line_at(data, start):
    a = data.rfind(b"\n", 0, start) + 1
    b = data.find(b"\n", start)
    return data[a : len(data) if b < 0 else b]
def place_allowed(name, typ, key, data, start, table=None):
    digest = hashlib.sha256(line_at(data, start)).hexdigest()[:16]
    return any(name.startswith(k) and (t, w, d) == (typ, key, digest) for k, t, w, d in (ALLOWED_PLACES if table is None else table))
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
if subprocess.run(["git", "cat-file", "-e", RELEASE + "^{commit}"], capture_output=True).returncode:
    print("  problem: the clone does not hold the released commit " + RELEASE[:7] + " (git fetch origin)")
    print("RESULT: STOP")
    sys.exit(1)
BASE = git("rev-parse", "-q", "--verify", PUBLIC_REF + "^{commit}", check=False).decode().strip()
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
RANGE = [BASE + ".." + RELEASE] if BASE else [RELEASE]
defaults_text = git("show", RELEASE + ":installer/symbiont_install/defaults.py", check=False)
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
HI = chr(0x80) + "-" + chr(0xFFFF)
WORD = "0-9A-Za-z" + HI
def name_parts(name):
    name = UPLOAD_PREFIX.sub("", name)
    stem = name.rsplit(".", 1)[0] if "." in name[1:] else name
    return name, stem, [t for t in re.split("[^" + WORD + "]+", stem) if t]
def cap_doc_patterns(name):
    name, stem, parts = name_parts(name)
    found = []
    if len(name) >= 5:
        found.append((os.fsencode(name).lower(), b"(?i)" + EDGE[0] + re.escape(os.fsencode(name)) + EDGE[1]))
    if len(parts) >= 2 and sum(len(t) for t in parts) >= 10:
        found.append((os.fsencode(max(parts, key=len)).lower(), b"(?i)" + EDGE[0] + rb"[^0-9A-Za-z\x80-\xff]{0,3}".join(re.escape(os.fsencode(t)) for t in parts) + EDGE[1]))
    elif len(stem) >= 8:
        found.append((os.fsencode(stem).lower(), b"(?i)" + EDGE[0] + re.escape(os.fsencode(stem)) + EDGE[1]))
    return found
def esc(v):
    return re.escape(v.encode("utf-8"))
def forms(kind, v):  # (name of the form, a lower-case needle that every match holds or None, the pattern)
    low = v.encode("utf-8").lower()
    if kind == "host name":
        return [(kind, low, rb"(?i)(?<![A-Za-z0-9_-])" + esc(v) + rb"(?![A-Za-z0-9_-])")]
    if kind == "user name":
        return [(kind + ", in a login, a home path or after a user key", low, rb"(?<![A-Za-z0-9_.-])" + esc(v) + rb"@(?=[A-Za-z0-9<$\[{])|/home/" + esc(v) + rb"(?![A-Za-z0-9_-])|(?i:(?:user(?:name)?|login|-l|--user|-u)[ =:\"']{1,3})" + esc(v) + rb"(?![A-Za-z0-9_-])")]
    if kind.startswith("address"):
        o = [int(x) for x in v.split(".")]
        hexa = b"%02x%02x%02x%02x" % (o[3], o[2], o[1], o[0])
        found = [(kind + ", dotted", low, rb"(?<![0-9.])" + esc(v) + rb"(?![0-9])(?!/(?:8|12|16)(?![0-9]))"), (kind + ", as /proc/net/route prints it", hexa, rb"(?i)(?<![0-9A-Fa-f])" + hexa + rb"(?![0-9A-Fa-f])")]
        if kind.endswith("private range"):
            found.append((kind + ", its network of 24 bits, dotted", b"%d.%d.%d." % tuple(o[:3]), rb"(?<![0-9.])%d\.%d\.%d\.[0-9]{1,3}(?![0-9])(?!/(?:8|12|16)(?![0-9]))" % tuple(o[:3])))
            found.append((kind + ", its network of 24 bits, as /proc/net/route prints it", hexa[2:], rb"(?i)(?<![0-9A-Fa-f])[0-9a-f]{2}" + hexa[2:] + rb"(?![0-9A-Fa-f])"))
        return found
    if kind == "IPv6 prefix of 64 bits":
        short = ":".join(h.lstrip("0") or "0" for h in v.split(":"))
        return [(kind, None, rb"(?i)(?<![0-9a-f:])(?:" + esc(v) + rb"|" + esc(short) + rb")(?=:)")]
    if kind == "Wi-Fi name":
        return [(kind, low, rb"(?<![A-Za-z0-9_])" + esc(v) + rb"(?![A-Za-z0-9_])")]
    if kind == "name in a knowledge inventory":
        return [(kind, needle, pat) for needle, pat in cap_doc_patterns(v)]
    if kind.startswith("serial number") or kind == "identifier of a drive":
        return [(kind, low, rb"(?i)(?<![0-9A-Za-z])" + esc(v) + rb"(?![0-9A-Za-z])")]
    return [(kind, low, rb"(?i)" + esc(v))]
CAPN = "a value of the capture archive"
cap_values, cap_pats, cap_unread = set(), [], 0
if VALUES.is_file():
    for row in VALUES.read_text(encoding="utf-8", errors="replace").split("\n"):
        if row.strip() and not row.startswith("#"):
            cap_values.add(tuple((row.split("\t") + [""])[:2]))
for kind, value in sorted(cap_values):
    try:
        cap_pats += [(CAPN + ": " + name, needle, re.compile(pat)) for name, needle, pat in forms(kind, value)]
    except (ValueError, IndexError, TypeError, re.error):
        cap_unread += 1
STOP_SET = {w.replace(b"\\", b"") for w in GL_STOPWORDS.pattern.split(b"|")}
def stop_line(data, m):
    row = line_at(data, m.start()).split()
    return len(row) >= 2 and m.group(0).lower() in STOP_SET and all(w in STOP_SET for w in row)
main_blobs = [e.split(b"\t", 1)[0].split()[2].decode() for e in (git("ls-tree", "-r", "-z", BASE) if BASE else b"").split(b"\0") if e and e.split()[1] == b"blob"]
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
main_paths = git("ls-tree", "-r", "--name-only", "-z", BASE) if BASE else b""
doc_search = [(hashlib.sha256(pat).hexdigest()[:16], rx) for pat, rx in sorted(doc_pats.items())]
names_ok = set()
if NAMES_ALLOWED.is_file():
    names_ok = {row[:16] for row in NAMES_ALLOWED.read_text(errors="replace").split("\n") if re.fullmatch(r"[0-9a-f]{16}(?:[ \t].*)?", row)}
names_met = [{}, set()]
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
    raw = os.fsencode(name)
    return name if not any(p.search(raw) for p in [*value_pats.values(), *(rx for d, rx in doc_search if d not in names_ok), *(rx for _, _, rx in cap_pats)]) else "<name withheld>"
def scan(data, where, values=True, shape_names=None, handwritten=True, path="", typ="", key=""):
    def first_line(found):
        return data.count(b"\n", 0, found[0].start()) + 1
    def left(name, found, kept):
        if len(kept) != len(found):
            places_left[(name, where)] = places_left.get((name, where), 0) + len(found) - len(kept)
        return kept
    if values:
        low = data.lower()
        for name, pat in value_pats.items():
            found = engk_hits(data, path) if name == ENGK else list(pat.finditer(data))
            if name == ENGK:
                engk_left[0] += len(pat.findall(data)) - len(found)
            kept = left(name, found, [m for m in found if not place_allowed(name, typ, key, data, m.start())])
            if kept:
                hits.append(f"  hit: {name} x{len(kept)} in {where}, first at line {first_line(kept)}")
        by_label = {}
        for name, needle, rx in cap_pats:
            if needle is None or needle in low:
                found = list(rx.finditer(data))
                by_label.setdefault(name, []).extend(left(name, found, [m for m in found if not place_allowed(name, typ, key, data, m.start())]))
        for name, kept in by_label.items():
            if kept:
                kept.sort(key=lambda m: m.start())
                hits.append(f"  hit: {name} x{len(kept)} in {where}, first at line {first_line(kept)}")
        found = [(d, m, stop_line(data, m)) for d, rx in doc_search for m in rx.finditer(data)]
        kept = sorted((m for d, m, word in found if not word and d not in names_ok), key=lambda m: m.start())
        listed = sorted((m for d, m, word in found if not word and d in names_ok), key=lambda m: m.start())
        stop_left[0] += sum(1 for d, m, word in found if word)
        stop_left[1].update(d for d, m, word in found if word)
        if listed:
            names_met[0][where] = (len(listed), first_line(listed))
            names_met[1].update(d for d, m, word in found if not word and d in names_ok)
        if kept:
            hits.append(f"  hit: {DOCN} x{len(kept)} in {where}, first at line {first_line(kept)}")
    if shape_names is None or shape_names:
        seen = {}
        for name, tok, start, net24 in shapes(data, handwritten):
            if (name, tok) not in main_holds and net24 not in main_nets and (shape_names is None or name in shape_names):
                if name == KEY and tok in base_names:
                    names_left[tok] = names_left.get(tok, 0) + 1
                    continue
                if allowed_shape(name, tok):
                    shapes_left.setdefault(name, {})[tok] = shapes_left.setdefault(name, {}).get(tok, 0) + 1
                    continue
                seen.setdefault(name, []).append(data.count(b"\n", 0, start) + 1)
                if name == KEY:
                    key_places.setdefault(tok, []).append(where)
        for name, lines in seen.items():
            hits.append(f"  hit: {name} x{len(lines)} in {where}, first at line {lines[0]}")
head = git("rev-parse", RELEASE + "^{commit}").decode().strip()
on_origin = subprocess.run(["git", "merge-base", "--is-ancestor", RELEASE, ORIGIN_REF], capture_output=True).returncode == 0
shallow = git("rev-parse", "--is-shallow-repository").decode().strip() != "false"
base_shown = BASE[:7] if BASE else "nothing"
ahead = int(git("rev-list", "--count", *RANGE).decode())
merges = int(git("rev-list", "--count", "--merges", *RANGE).decode())
base_ok = not BASE or subprocess.run(["git", "merge-base", "--is-ancestor", BASE, RELEASE], capture_output=True).returncode == 0
lines = git("rev-list", "--objects", *RANGE).decode("utf-8", "surrogateescape").splitlines()
paths = dict((line.partition(" ")[0], line.partition(" ")[2]) for line in lines)
for tok, raw in names_from(b"\0".join(sorted({os.fsencode(p) for p in paths.values() if p}))).items():
    base_names.setdefault(tok, raw)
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
        scan(body, typ + " " + sha[:7] + ((" " + shown(path)) if path else ""), handwritten=not path.startswith(RUN_FOLDERS), path=path, typ=typ, key=sha if typ == "commit" else path)
for sha, path, body in ledgers:
    misses = ledger_misses(body, file_digests | set(ALLOWED_LEDGER))
    ledger_left[0] += len(ledger_misses(body, file_digests)) - len(misses)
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
ignored = read_ignore(RELEASE)
ignore_blob = git("rev-parse", "-q", "--verify", RELEASE + ":.gitleaksignore", check=False).decode().strip()
ignore_expected = IGNORE_EXPECTED or (git("rev-parse", "-q", "--verify", BASE + ":.gitleaksignore", check=False).decode().strip() if BASE else "")
scanner_config = git("rev-parse", "-q", "--verify", RELEASE + ":.gitleaks.toml", check=False).decode().strip()
candidates, seen, skipped, fragments_read = [], set(), set(), 0
commits = git("rev-list", "--reverse", *RANGE).decode().split()
views = [(sha[:7], "in commit " + sha[:7], git("-c", "core.quotepath=off", "diff-tree", "--root", *DIFF, sha)) for sha in commits]
views.append(("whole", "in the range as one commit", git("-c", "core.quotepath=off", "diff-tree", *DIFF, BASE or EMPTY_TREE, RELEASE)))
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
cap_kinds = sorted({kind for kind, _ in cap_values})
print("this form of the check, by the first 16 digits of its body's sha256:", globals().get("BODY", "unbound"))
print(f"released commit of the private main: {head[:7]}; the public head as this clone last fetched it: {base_shown}; commits new to the public repository: {ahead}; objects new: {len(paths)} {dict(sorted(kinds.items()))}")
print(f"read for the allowances: {len(main_blobs)} files of the public head, {len(DEFAULT_NETS)} default subnets, {len(main_holds)} tokens and {len(main_nets)} networks that the public head already holds")
print(f"host keys of the installed system read from the qube's known hosts, searched by value: {len(SYSTEM_FPS)}")
print(f"the ledgers of the run folders (commands.jsonl), every version among the new objects: {len(ledgers)}; each record's digest searched among those of the {len(file_digests)} different files of the new objects and of the public head")
print("the engine's line with the end of its key (api_keys: and four stars, then a character of a key), searched by its form: in every new object and path")
print(f"values of the capture archive, read from the values file outside the clone, searched by value and never printed: {len(cap_values)} values of {len(cap_kinds)} kinds, {len(cap_pats)} patterns")
print("    kinds: " + ("; ".join(cap_kinds) or "none"))
print(f"names under documents/ of the capture archive, searched by value and never printed: {len(doc_files)} files, {len(doc_search)} patterns")
print("allowed by name, each after the thread's reading: " + ", ".join("%d x %s" % (len(v), k) for k, v in ALLOWED_SHAPES.items()) + f" (each by digest); {len(ALLOWED_ENGK)} made-up lines of the engine's form (by path and ending); {len(ALLOWED_PLACES)} places of a value (by kind, object and the line's digest); {len(ALLOWED_LEDGER)} digest(s) of a ledger")
print(f"the generic rule of the scanner (gitleaks 8.24.3) over the lines that {len(commits)} commits add, and over the range as one commit ({fragments_read} hunks): {len(candidates)} candidate(s), {len(skipped)} ignored by .gitleaksignore")
print("the scanner's files at the released commit: .gitleaksignore", "as expected" if ignore_blob == ignore_expected else "NOT as expected", f"({len(ignored)} entries of the generic rule);", "a scanner config" if scanner_config else "no scanner config")
print(f"lines of the engine's form left out by name (made up, in a test): {engk_left[0]}")
print("tokens by shape left out by name: " + ("; ".join("%s: %d different, %d times" % (k, len(v), sum(v.values())) for k, v in sorted(shapes_left.items())) or "none"))
print(f"places of a value left out by name: {len(places_left)}")
for (name, where), n in sorted(places_left.items()):
    print(f"    {name} x{n} in {where}")
print(f"digests of a ledger left out by name: {ledger_left[0]} time(s)")
print(f"names under documents/ that are a word of the scanner's own word list, on a line of that list (D142), left out: {len(stop_left[1])} pattern(s), {stop_left[0]} time(s)")
print(f"names under documents/ that Max's own list in the qube allows, each after his look ({len(names_ok)} entries; the list holds no name): {len(names_met[1])} met, {sum(n for n, _ in names_met[0].values())} time(s)")
for where, (n, row) in names_met[0].items():
    print(f"    x{n} in {where}, first at line {row}")
print(f"names of files that the pushed history or the public head holds, written with another sign for the slash (the shape of a key, and none), left out: {len(names_left)} different, {sum(names_left.values())} times")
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
    and (one := {KEY: (hashlib.sha256(sample_key).hexdigest()[:16],)}) is not None
    and allowed_shape(KEY, sample_key, one) and not allowed_shape(FPR, sample_key, one) and not allowed_shape(KEY, sample_key + b"x", one) and not allowed_shape(KEY, sample_key)
    and (spot := ((CAPN + ": serial", "blob", "a/b.txt", hashlib.sha256(b"the second line").hexdigest()[:16]),)) is not None
    and place_allowed(CAPN + ": serial number", "blob", "a/b.txt", b"first\nthe second line\nthird", 9, spot)
    and not place_allowed(CAPN + ": user name", "blob", "a/b.txt", b"first\nthe second line\nthird", 9, spot)
    and not place_allowed(CAPN + ": serial number", "blob", "a/c.txt", b"first\nthe second line\nthird", 9, spot)
    and not place_allowed(CAPN + ": serial number", "commit", "a/b.txt", b"first\nthe second line\nthird", 9, spot)
    and not place_allowed(CAPN + ": serial number", "blob", "a/b.txt", b"first\nthe second line.\nthird", 9, spot)
    and not place_allowed(CAPN + ": serial number", "blob", "a/b.txt", b"first\nthe second line\nthird", 2, spot)
    and len(STOP_SET) == GL_STOPWORDS.pattern.count(b"|") + 1 and all(GL_STOPWORDS.fullmatch(w) for w in STOP_SET)
    and (words := sorted(w for w in STOP_SET if len(w) >= 9 and w.isalpha())[:3]) is not None and len(words) == 3
    and stop_line(b"x\n" + b" ".join(words) + b"\ny", re.search(re.escape(words[1]), b"x\n" + b" ".join(words) + b"\ny"))
    and not stop_line(b"see " + words[1] + b" there", re.search(re.escape(words[1]), b"see " + words[1] + b" there"))
    and not stop_line(b" ".join(words), re.search(re.escape(words[1] + b" " + words[2]), b" ".join(words)))
    and not stop_line(words[1], re.search(re.escape(words[1]), words[1]))
    and ledger_misses(b'{"outputs": {"a.txt": "' + sample_hex + b'", "b.txt": "' + sample_hex[::-1] + b'"}}\n', {sample_hex.decode()} | {sample_hex[::-1].decode()}) == []
    and all(re.fullmatch(r"[0-9a-f]{16}", d) for d, _ in doc_search) and len({d for d, _ in doc_search}) == len(doc_search)
    and cap_unread == 0
    and all(
        any(rx.search(b" " + (value + "@x" if kind == "user name" else value + ":" if kind.startswith("IPv6") else value).encode("utf-8") + b" ") for _, _, rx in [(n, s, re.compile(p)) for n, s, p in forms(kind, value)][:1])
        for kind, value in cap_values if kind != "name in a knowledge inventory"
    )
    and [name for name, _, _ in ((CAPN + ": " + n, s, p) for n, s, p in forms("address, private range", "192.0.2.77"))] == [CAPN + ": address, private range" + t for t in (", dotted", ", as /proc/net/route prints it", ", its network of 24 bits, dotted", ", its network of 24 bits, as /proc/net/route prints it")]
    and all(re.search(p, t) for (_, _, p), t in zip(forms("address, private range", "192.0.2.77"), (b" 192.0.2.77 ", b"\t4D0200C0\t", b"via 192.0.2.1 dev", b"\t010200c0\t")))
    and not any(re.search(p, b" 198.51.100.77 4D0200C01 1192.0.2.77 192.0.2.0/16 ") for _, _, p in forms("address, private range", "192.0.2.77"))
    and re.search(forms("user name", "zaphod")[0][2], b"ssh zaphod@box") and re.search(forms("user name", "zaphod")[0][2], b"/home/zaphod/x") and not re.search(forms("user name", "zaphod")[0][2], b"zaphod said: /home/zaphodx a.zaphod@x")
    and re.search(forms("host name", "Marvin-07")[0][2], b"host marvin-07.lan") and not re.search(forms("host name", "Marvin-07")[0][2], b"marvin-070 xmarvin-07")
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
if shallow:
    problems.append("the clone is shallow: its history is not whole")
if not on_origin:
    problems.append("the released commit " + head[:7] + " is not on the private main as this clone last fetched it (git fetch origin)")
if not base_ok:
    problems.append("the public head " + base_shown + " is not an ancestor of the released commit: the push would not be a fast-forward")
if base_ok and ahead < 1:
    problems.append("no commit is new to the public repository")
if merges:
    problems.append("%d commit(s) with more than one parent among the new ones: the check reads a commit by its one diff" % merges)
if sorted(str(n) for n in DEFAULT_NETS) != sorted(DEFAULT_NETS_EXPECTED):
    problems.append("the default subnets of defaults.py at the released commit are not the ones the thread read: %d read, %d expected" % (len(DEFAULT_NETS), len(DEFAULT_NETS_EXPECTED)))
if not PRIVATE.is_dir() or not VALUES.is_file():
    problems.append("the values file of the capture archive is not where the qube's block of P1 wrote it: its values were not searched")
elif not cap_values:
    problems.append("the values file of the capture archive holds no value")
if cap_unread:
    problems.append("%d row(s) of the values file could not be read as a value of their kind" % cap_unread)
if str(VALUES.resolve()).startswith(str(pathlib.Path.cwd().resolve()) + os.sep):
    problems.append("the values file lies inside the clone")
if not doc_files:
    problems.append("no file found under documents/ of the capture archive: its names were not searched")
if len(SYSTEM_FPS) != HOST_KEYS_EXPECTED:
    problems.append("%d host key(s) of the installed system read from the qube's known hosts, not the %d that the check of T05 read there" % (len(SYSTEM_FPS), HOST_KEYS_EXPECTED))
if unread:
    problems.append("the check could not read %d part(s) of a diff (%s)" % (len(unread), ", ".join(sorted(set(unread)))))
if ignore_blob != ignore_expected:
    problems.append(".gitleaksignore at the released commit is not the file the thread expects (D74)")
if scanner_config:
    problems.append("the released commit carries a scanner config, .gitleaks.toml (D74)")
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
CLEAN.write_text("clean %s %s %s\n" % (head, BASE or "none", globals().get("BODY", "unbound")))
print("RESULT: clean")
PY
```
