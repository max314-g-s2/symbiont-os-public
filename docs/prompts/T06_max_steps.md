# Max's steps in the run of T06: the ports, the look, the report (the T06 companion thread, 2026-11-22)

Blocks for Max, not prompts for a session. The approved plan stops the driver twice for him (`max/ports-and-look` after `run/all`, and `max/look-d92` after the run that wrote the profiles of D92). Each time the thread gave him one message with every step in it. The steps below are the first message's, as given on 2026-11-22 after the session had reached its stop (00:43:56 UTC in `docs/runs/2026-11-22_T06/commands.jsonl`); only the pointer to the dev-link commands, which stood at the end of the message, is replaced by their place in the repository.

What the blocks hold: no value that is in the chat only. Block A reads the router-side address from the qube's SSH configuration and prints verdicts, never the address; the LAN address is the default of `defaults.py`; `researcher` is the dev config's user name (`scripts/dev_install.py`). Block A's body is the approved plan's, byte for byte; the thread's wrapper checks that it arrived unchanged and writes its output into the file that the last step reads.

## 1. Tools, folder, display

```bash
for t in python3 ssh xclip tee; do command -v "$t" >/dev/null || echo "problem: $t is not installed in this qube"; done; [ -d ~/symbiont-archive ] && echo "the folder is there" || echo "problem: ~/symbiont-archive is not there"; [ -n "$DISPLAY" ] && echo "this terminal has a display" || echo "problem: this terminal has no display (the clipboard needs one)"
```

Expected:

```
the folder is there
this terminal has a display
```

Only if it says `problem: xclip is not installed in this qube`: run `sudo dnf install -y xclip`, then step 1 again. I have not tested that install; in an app qube it lasts until the qube restarts.

## 2. Block A: the three ports from the dev link and from the router's side

Paste, press Enter, wait about 15 seconds (the three attempts on the router's side wait 5 seconds each). It prints verdicts only and never the router-side address. Its output also goes into `~/symbiont-archive/t06-max-ports.txt`, which step 6 reads.

```bash
python3 -u -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "a4968cb51d10d475"; print("the block arrived unchanged:", "yes" if ok else "NO", file=sys.stderr); exec(compile(s, "ports", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY' | tee ~/symbiont-archive/t06-max-ports.txt
import http.client, socket, subprocess
LAN, PORTS, CONTROL = "10.10.10.1", (3000, 3001, 5000), 22
def router_side():
    out = subprocess.run(["ssh", "-G", "symbiont-box"], capture_output=True, text=True).stdout
    names = [l.split(" ", 1)[1].strip() for l in out.splitlines() if l.startswith("hostname ")]
    return names[0] if names and not names[0].startswith("10.10.10.") else None
def challenge(port):
    try:
        c = http.client.HTTPConnection(LAN, port, timeout=5)
        c.request("GET", "/")
        r = c.getresponse()
        basic = (r.getheader("WWW-Authenticate") or "").startswith("Basic ")
        return f"{r.status} {'with' if basic else 'without'} the Basic challenge"
    except ConnectionRefusedError:
        return "refused"
    except OSError as exc:
        return f"no answer ({type(exc).__name__})"
def attempt(addr, port):
    s = socket.socket(); s.settimeout(5)
    try:
        code = s.connect_ex((addr, port))
    except OSError:
        code = -1
    finally:
        s.close()
    return "CONNECTED" if code == 0 else ("refused" if code == 111 else "no answer")
lan = {p: challenge(p) for p in PORTS}
for p in PORTS: print(f"LAN {p}: {lan[p]}")
addr = router_side()
if addr is None:
    print("problem: no router-side address in the qube's SSH configuration"); print("RESULT: NOT SHOWN")
else:
    ctl = attempt(addr, CONTROL); print(f"router side {CONTROL} (control): {ctl}")
    rs = {p: attempt(addr, p) for p in PORTS}
    for p in PORTS: print(f"router side {p}: {rs[p]}")
    ok = all(lan[p].startswith("401 with") for p in (3000, 3001)) and all(v == "no answer" for v in rs.values())
    print("RESULT: " + ("pass" if ok and ctl == "CONNECTED" else ("FAIL" if not ok else "NO CONTROL")))
PY
```

Expected:

```
the block arrived unchanged: yes
LAN 3000: 401 with the Basic challenge
LAN 3001: 401 with the Basic challenge
LAN 5000: refused
router side 22 (control): CONNECTED
router side 3000: no answer
router side 3001: no answer
router side 5000: no answer
RESULT: pass
```

If all three `LAN` lines say `no answer`, the dev link is down: the commands for that are blocks 1 to 3 of `docs/dev_link.md`; after them, step 2 again.

## 3. Block B: the password into this qube's clipboard

It reads the dev config's password on the box and puts it into the clipboard without showing it.

```bash
( set -o pipefail; ssh -o BatchMode=yes symbiont-box-lan "sudo -n python3 -I -c 'import json,sys; sys.stdout.write(json.load(open(\"/opt/symbiont/config.json\"))[\"admin_password\"])'" | xclip -selection clipboard ) && echo "the password is in this qube's clipboard; it is cleared in 5 minutes" || { pkill -x xclip; echo "problem: the password was not read; there is nothing to paste"; }
( sleep 300; pkill -x xclip ) >/dev/null 2>&1 &
```

Expected (the number differs):

```
the password is in this qube's clipboard; it is cleared in 5 minutes
[1] 12345
```

Five minutes later the terminal shows one more line that begins with `[1]+` (`Done` or `Exit 1`): that is the clearing job ending; step 5 clears earlier. If a paste in step 4 comes up empty, run this block again.

## 4. The look, in the qube's browser

1. Open `http://10.10.10.1:3000/` (the Vault). The browser shows its own dialog for name and password. Name: `researcher`. Password: paste it. If the browser offers to save the password, decline. If the browser first warns that the site has no HTTPS, continue to the HTTP site: these two ports speak plain HTTP at this task.
2. The chat page of Open WebUI appears (tab title `Vault (Open WebUI)`), with no login form of Open WebUI. If a "What's New" dialog covers the page, close it with its button.
3. Leave the model as it is (`fast`), ask one question, for example `What is 17 times 3?`, and wait for the answer.
4. The same at `http://10.10.10.1:3001/` (the Studio): the dialog comes again, the same name, paste again, one question.
5. Close both tabs.

## 5. Clear the clipboard

```bash
pkill -x xclip; echo "the clipboard is cleared"
```

Expected:

```
the clipboard is cleared
```

## 6. The report file

Run this only if each of these three sentences is true for both instances (they are the plan's own):

- The browser showed its own dialog for name and password.
- After it the chat page appeared, with no login form of Open WebUI.
- The question was answered.

If one is not, this is the stop rule: write me what you saw instead, and I give you the lines.

```bash
python3 -I -c 'import hashlib, sys; s = sys.stdin.read(); ok = hashlib.sha256(s.encode()).hexdigest()[:16] == "d7ee7da86612cc09"; print("the block arrived unchanged:", "yes" if ok else "NO", file=sys.stderr); exec(compile(s, "report", "exec"), {"__name__": "__main__"}) if ok else sys.exit("RESULT: STOP (the block arrived changed: copy it again)")' <<'PY'
import pathlib
folder = pathlib.Path.home() / "symbiont-archive"
ports, report = folder / "t06-max-ports.txt", folder / "t06-max-report.txt"
LOOK = (
    "The browser showed its own dialog for name and password.\n"
    "After it the chat page appeared, with no login form of Open WebUI.\n"
    "The question was answered.\n"
)
report.unlink(missing_ok=True)
text = ports.read_text() if ports.is_file() else ""
if "RESULT: pass" not in text.splitlines():
    print("problem: the ports file holds no line RESULT: pass; no report was written")
else:
    report.write_text(text + LOOK + LOOK)  # the Vault's three lines, then the Studio's
    print(report.read_text(), end="")
    print(f"written: {len(report.read_text().splitlines())} lines in ~/symbiont-archive/t06-max-report.txt")
PY
```

Expected:

```
the block arrived unchanged: yes
LAN 3000: 401 with the Basic challenge
LAN 3001: 401 with the Basic challenge
LAN 5000: refused
router side 22 (control): CONNECTED
router side 3000: no answer
router side 3001: no answer
router side 5000: no answer
RESULT: pass
The browser showed its own dialog for name and password.
After it the chat page appeared, with no login form of Open WebUI.
The question was answered.
The browser showed its own dialog for name and password.
After it the chat page appeared, with no login form of Open WebUI.
The question was answered.
written: 14 lines in ~/symbiont-archive/t06-max-report.txt
```

## 7. Hand the file to the session

Send the session this line; it continues with `--resume --max-file`:

```
The report is at ~/symbiont-archive/t06-max-report.txt: block A's output, then three lines for the Vault, then three lines for the Studio. Continue.
```

Nothing comes back to me if steps 1 to 6 gave the expected output. The file holds no address of the router's side and no name of the box, of the network or of your login: block A prints none, and the six lines are the plan's.

## Tested before it was given

In the thread's workspace, not in the qube (`docs/runs/2026-11-22_T06/thread/step4/`): block A in its wrapper in the rig of the plan review, with the same verdicts as the plan's bare block in six cases (`pass`; `FAIL` on a refusal, on a connection and on a stack that does not answer; `NO CONTROL`; `NOT SHOWN`), one changed character (`NO`, `STOP`, nothing runs) and the link down; block A and the report block pasted into an interactive shell on a pseudo-terminal, as a bracketed paste and line by line; block B under a virtual X server with a stand-in for `ssh`. Not tested: Max's browser and its dialog, `xclip` in his qube, a clipboard manager there, the session's code.

A weakness of block B, found while testing and told to Max with the message (erratum E5 of the closing packet): the clearing job ends when the terminal is closed inside its five minutes, and the clipboard then keeps the password. Step 5 clears at once; a later block detaches the job.

## The second look (D92)

The same steps with two file names changed, so that the first look's files stay: `t06-max-ports-d92.txt` and `t06-max-report-d92.txt`. Block A's body is unchanged (the same digest in its first line); block B, the pre-check and the clearing are byte for byte the same; the report block differs in the two names and so in its digest. The look itself moved into a new private window of the browser, both instances in two tabs of it, because a session of the first look admits without the browser's dialog (D88); and the install of `xclip`, a sentence in the first message, stood as a block of its own. The rig was run again with these blocks: the same verdicts in every case (`thread/step4b/`).

Max's own account of the second look, which is not in his file: before the private window he opened both addresses in a normal window of the browser of the first look, and both pages came without the dialog. The session's section of `docs/decision_log.md` records it with R17.

## The unlock

After `box/reboot` the session stops, and Max unlocks the box from his own terminal with blocks 11 and 10 of `docs/dev_link.md`, which the thread's message repeated as they stand there. His report to the session is the first paragraph of the text in `docs/prompts/T06_run_answers.md`, section 6.

## The check before the push and the push

`docs/prompts/T06_prepush_check.md`.

## The merge of a docs pull request

Added by part 2 of the thread's closing packet. For part 1 (PR #19) the thread gave Max one line, as it stands below, with the six outputs it expects. The line merges only if the head on GitHub is the one the thread checked; on any other head it prints one line and merges nothing.

```bash
cd ~/symbiont-os && H=$(GH_PAGER=cat gh pr view 19 --json headRefOid --jq .headRefOid) && echo "head on GitHub: $H" && if [ "$H" = 606ad308e83e57f4fa65a89b31c5ad420d6cc52c ]; then GH_PAGER=cat gh pr checks 19 && GH_PAGER=cat gh pr merge 19 --squash --delete-branch && git switch main && git pull --ff-only && GIT_PAGER=cat git log --oneline -1; else echo "STOP: the head on GitHub is not the one the thread checked; nothing was merged"; fi
```

Expected, in order: the head's hash after "head on GitHub:"; "All checks were successful" with four successful; the line of the squash and merge; the line of the deleted remote branch; the pull as a fast-forward with the count of changed files; the last line with the new hash of `main` and the pull request's title.

Tested before it was given, with a stand-in for `gh` in the thread's workspace: with the checked head it calls the checks, the merge, the switch and the pull in that order; with another head it prints the STOP line and calls nothing else. The real `gh pr view` could not be run there. Max's run on 2026-11-22 gave the six outputs (`docs/sync_addenda/2026-11-22_T06_max_inputs_2.md`).

For part 2 the same line is given with that pull request's number and the full hash of its head, which a file inside the pull request cannot name; the thread's hand-off message carries it.
