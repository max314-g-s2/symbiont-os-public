# Answers before the plan and during the run: T06 (the T06 companion thread, 2026-11-21 and 2026-11-22)

What the session asked or needed outside the plan review, and what the thread answered. Each block is the text Max pasted into the session, as it stands. The decisions these texts hold are entered in `docs/decision_log.md` as D86 to D92.

## 1. The correction of the kick-off prompt (erratum (k) of the T05 thread)

A late input of the T05 thread, brought by Max on 2026-11-21 after the session had started: lines 26 to 28 of the kick-off block named the root of T01's capture archive, under which Max's own documents lie unredacted, and not the one item the session may read. The middle paragraph of the block is the T05 thread's sentence, word for word; the last paragraph is the T06 thread's, so that the plan bounds what the session had already read. Given to the session before its plan; the plan answers it in its section 1b: before the correction arrived the session had listed the archive's top level and its two groups and read a summary file, a Dockerfile and the groups' image lists outside the one item, used for nothing, and it had neither listed nor opened the documents folder or `~/symbiont-plan/`. `docs/prompts/T06_claude_code.md` carries the corrected sentence since this packet. The block stood in the chat only; it is copied from there.

```
From the thread, before the plan: a correction of the kick-off prompt.

The sentence of the kick-off that begins "You may read the reference build's compose files" is
withdrawn. In its place:

Of T01's capture archive in the dev qube (~/symbiont-archive/reference-build-2026-11-18-run2/)
you may read one item, for structure: vm/compose, the compose directory of each of the reference
build's VMs as a redacted tree, in vm-isolated/vm/compose/ (the Secure VM, forerunner of the
Vault) and vm-nat/vm/compose/ (the Insecure VM, forerunner of the Studio; its nginx
configuration and SearXNG settings should lie in that tree), each listed in the file
vm/compose.index.txt of its group. If a file you expect is not there, ask the thread; do not
search the archive. Read nothing else of it, and do not list or open its documents/ folder,
which holds Max's own documents, unredacted. ~/symbiont-plan/ is not read in this task. No
literal of the archive enters the repository.

In the plan, under a heading of its own, list every path outside the clone that you listed or
opened in this session so far, one per line, with the tool that read it and what you took from
it. For anything under the archive's documents/ folder or under ~/symbiont-plan/ give the folder
and a count only, never a file name, say so in the first line of that section, quote nothing
from it anywhere, and carry no name of it into the plan, a file, a commit message or the body
of the pull request.
```

## 2. The session's four questions before its plan

As Max relayed them on 2026-11-21, each with the options the session offered, copied from the chat. The third arrived without its own text, only with its two options, twice.

```
Local Deep Research 2.0.2 (newest, released 2026-11-21) has mandatory accounts of its own: the first visit is its login page with a register link, the password is the key of the user's encrypted SQLCipher database, and it has no trusted-header or fixed-user mode. How should T06 handle it?
1) Leave it out (Recommended)
Fallback item 4 of TASKS.md: the Studio ships without it, no LDR pin, phase 08 serves 3000 and 3001 only. Acceptance 9 is shown for 3000 and 3001; 5000 is reported as not served. The finding goes to Max through the thread.
2) Ship it, same pair
Phase 07 registers one LDR account with the wizard's name and password, then turns registration off. At :5000 LDR's own form asks for that same pair, with no nginx login in front. A later password change must also re-key LDR's database (T09).
3) Other
---
The Studio's Open WebUI reaches the engine through nginx inside the VM (spec §10), with nginx passing only the routes Open WebUI needs (G32). Should the Vault's Open WebUI reach the engine the same way?
1) Through nginx, both (Recommended)
One nginx template for both instances. G32's route list holds in both. Open WebUI and Docling sit on an internal-only Docker network in both, and only nginx has a way to the gateway's three ports.
2) Direct in the Vault
As the reference build did: the Vault's Open WebUI sits on a plain Docker network and reaches the gateway's three ports itself, with no route filtering in the Vault.
3) Other
---

Accept the bypass (Recommended)
What remains: a valid Open WebUI session token works without the Basic login until it expires, which is the session lifetime of G29 (named under D80 in the plan).
Stop for a decision
Treat it as the stop 'Open WebUI refuses the trusted-header login': report it and wait for a decision on the login design before any plan.
1) Accept the bypass (Recommended)
What remains: a valid Open WebUI session token works without the Basic login until it expires, which is the session lifetime of G29 (named under D80 in the plan).
2) Stop for a decision
Treat it as the stop 'Open WebUI refuses the trusted-header login': report it and wait for a decision on the login design before any plan.
3) Other
---
G31 asks the Vault's verify to read back 'direct connections: off'. Open WebUI 0.13.4 has no ENABLE_DIRECT_CONNECTIONS setting any more; its successor, Tether user connections, has no switch at the pin. How should the verify treat it?
1) Report it as absent (Recommended)
The Vault's G31 verdicts list 'direct connections: no such setting at the pin', with the Tether finding reported for the thread; no stop.
2) Stop for a decision
Treat the missing switch as a gap in G31 that needs a decision before the plan.
3) Other
```

The thread's answers: option 1 for the first two, and for the third and the fourth "Other" with the texts below.

- Question 1, Local Deep Research: "Leave it out" (D86). The handoff names that way ("Fallback or split"); whether it returns is O17.
- Question 2, the Vault's path to the engine: "Through nginx, both" (D87).
- Question 3 (D88), read by the thread as the collision of the page's own token with the Basic login:

```
Other. Accept, in a checked form; it is the thread's decision D88, which Max takes by giving
you this answer. nginx admits a request in exactly two cases: valid Basic credentials, or a
session that Open WebUI itself confirms. For a request without valid Basic credentials nginx
asks Open WebUI's own session route on the internal network (GET /api/v1/auths/ at v0.13.4,
with the request's Authorization header and its cookies; nginx's auth_request, or a way of
equal effect that the plan names) and admits the request only on 200. The presence of a Bearer
header or of a token cookie alone admits nothing. The trusted header is set only from a name
that Basic authentication established and is removed from every other request, a client's own
header of that name included, so that the sign-in route is never reached with a name that
nginx did not check. State the nginx configuration in full with this, and the session lifetime
under D80 with its source (G29). Report three more probes beside acceptance item 4: a made-up
Bearer token gets 401 from nginx, a made-up token cookie gets 401 from nginx, and a request
with a made-up Bearer token and a trusted header of its own creates no user. What remains and
is accepted: a token that Open WebUI issued works without the Basic login until it expires or
is revoked. If the pinned nginx or Open WebUI cannot do this, stop and report; no bypass on
the shape of a header.
```

- Question 4, direct connections in the Vault (D89):

```
Other. Report the setting as absent, and close the way in the Vault at the proxy; it is the
thread's decision D89. At v0.13.4 Tether has one route, the WebSocket /api/v1/tether/connect
(routers/tether.py line 34 in the image, the thread's reading; read it at your pin). The
Vault's nginx refuses that route, and the Vault's verify of G31 takes this as its verdict for
direct connections: a request for the route through nginx gets the refusal. The Studio's nginx
passes the route. State the location and its status code in the plan, and what the page shows
of Tether while the route is refused, as far as you can read it; that is reported, not
asserted. No stop.
```

The thread ran the form of D88 against the pinned image in its workspace the same hour, with its own draft of the nginx file: 24 of 24 probes (`docs/runs/2026-11-22_T06/thread/loginbed/transcript_login.txt`).

## 3. D90, before the plan

Proposed by the thread on its measurement of the two small servers (`docs/runs/2026-11-22_T06/thread/engine/`); Max: "I want D90, yes". The session's first plan was written before the text reached it, so the same content went in as R1 of the plan review's first round.

```
From the thread, before the plan: decision D90, which Max takes by giving you this.

D85's option is not used. Measured by the thread with the pinned build b12359 and the two
manifest files, started with the unit's own flags: an input of 1025 tokens, and one of 4670,
passes on the embeddings server and on the reranker with the default batch; the limit is the
context of 8192 tokens. So: the template of the two small servers does not change, no test of
the engine's units changes, phase 04 reports "in place" at the first invocation, and the plan
names no batch value. What stays of scope item 5: a read-only step, before the stacks are
built, sends the chunk-sized input of LaTeX-heavy text that the driver carries to both servers
as they are, and reports the token count as each server counts it and the two resident sizes
after it. If either server refuses the chunk on the box: stop and report with the server's
message; no option without the thread's answer. In the handoff this replaces the second bullet
of scope item 5, the words on D85 in "State in the plan", in "Files touched", in "Tests" and in
commit 4, and the stop "a chunk-sized input does not pass on a small server with D85's option".
```

## 4. R16, after Max's first look (D92)

Given on 2026-11-22 between 01:55 UTC (the time of the text's file in the thread's workspace; the expectations P23 to P27 were committed before it, at 01:52 UTC) and 02:19 UTC (the session's commit of the change). 4910 bytes, sha256 `362704e4cc48a97f24ee7755f3f703f39d51be897aba34c3af1a4a9b09db95b3`. Max's first look had ended with "Context size has been exceeded." at the Studio's first attempt. The text records the look, gives the cause as the thread had read and measured it (`docs/runs/2026-11-22_T06/thread/look/`), asks for three read-only readings first (C1 to C3), and changes one thing: the function-calling mode of every profile.

```
R16, from the T06 companion thread, after Max's look on 2026-11-22. It holds D92, a decision Max takes by giving you this text. Max's step 4 is not finished: no report file comes now. Nothing here changes the engine, the context, the task settings or the retrieval settings.

A. Max's first look, for the record as he reports it.
Block A: RESULT: pass, with the eight expected lines. Vault: the browser's own dialog, then the chat page with no login form of Open WebUI, and the question "What is 17 times 3?" answered. Studio: the dialog and the chat page as in the Vault; the same question got the message "Context size has been exceeded." at the first attempt (01:16 by the page's clock) and was answered at the second (01:19). The usage panels he photographed: Vault, input_tokens 12616, output_tokens 178, prompt_tokens 6396, cache_n 6216, prompt_n 180, completion_tokens 1; the Studio's second attempt, cache_n 0, prompt_n 7447, prompt_ms 164526.813, predicted_n 64, predicted_ms 8880.146.

B. The cause as the thread read and measured it. Read the lines yourself before you build on them.
1. At the pin a chat from the page runs with function_calling "native" unless the request or the profile says otherwise (main.py lines 1324 to 1328), and a request of the page, which has a session, then carries Open WebUI's built-in tools (utils/middleware.py lines 2086 to 2090). The driver's chat probe has no session and gets none, which fits its answer in 3 s.
2. In that mode the page's chats use neither the retrieval template (utils/tools.py lines 618 to 623) nor the web search pipeline that the settings of the plan's section 7 belong to (utils/middleware.py lines 2396 to 2405).
3. Measured in the thread's replica of the plan's Studio stack with a stand-in for the engine, for the question above: with the profile as the plan has it the chat request is 27710 bytes and holds 39 tool specifications; with params.function_calling "legacy" in the profile it is 617 bytes and holds none. A new chat sends four requests: the title request (max_tokens 1000) before or beside the chat request, then follow-ups and tags.
4. The pinned llama-server (build 12359), started with -c 8192 and no word on slots, logs "n_slots = 4, n_ctx_slot = 8192, kv_unified = 'true'": four slots share one context of 8192 tokens. In the thread's workspace two requests that are both busy when their tokens together reach 8192 both end with status 500 and "Context size has been exceeded."; the large one alone passes.

C. Before any change, three steps that change nothing on the box beyond a sign-in of the kind your probes already make; this text names them to Max (D73). Reported, not asserted.
1. The engine's journal for the hour of the look: the load line of fast with n_slots, n_ctx_slot and kv_unified; the lines "failed to find a memory slot", "failed to find free space in the KV cache" and "purging slot" with their times; how many tasks were busy at the failure. Through the box side's masking, and no prompt text.
2. The stored usage of the answers in Max's two chats, read inside each instance: numbers only, no message text.
3. `@B@ stack marks`, as the reading to compare with after the change.
If the journal shows something other than B4 (one busy task only, or another error), stop and tell Max: the thread's account is then wrong.

D. D92, the change. Every profile that phase 07 writes sets params.function_calling to "legacy", beside params.system. One constant of stacks.py, PROFILE_FUNCTION_CALLING = "legacy", with the source lines of B1 and B2 in its comment; approved by name here. The in-container script writes it and reads it back like every other field, and check() compares it. Tests: the profile form holds the field for every tier; the read-back sees a differing value and writes; the fake box answers with it. Documents: the phase 07 section of docs/architecture.md (the mode and why), and a [traced] row in docs/reference.md. D92 joins the binding decisions as D90 and D91 did; the thread's packet writes its line, with numbers from committed files only (C gives them).

E. On the box, after the tests are green. How your driver re-enters its list is yours; name to Max the steps you repeat before they run. Expected: phases 01 to 06 and 08 in place, phase 07 with the profiles written and nothing else; no container created anew (creation times and image ids equal to C3); the settings probe reads "legacy" in every profile. A step that changes the box in any other way waits for the thread.
Then Max's step again, with the thread's blocks; then C2 once more for his two new answers; then the rest of the list on this state. The first run's record stays as committed.

F. Not part of this change, recorded by the thread for its packet: four slots that share one context of 8192 tokens; three task requests beside every new chat; retrieval's ten chunks of up to 1024 tokens beside that context.
```

## 5. After Max's second look: R17

Given on 2026-11-22 after the second look (05:12 to 05:18 UTC by the engine's journal); the text's file is of 05:58 UTC. 1796 bytes, sha256 `de1f67a849578d8ce777fa0ee1d0a40ee014fef60812c11f42419f443ff9a2f0`. Written in Max's voice, because he pastes it as his own message; the paragraph that begins "R17" is the thread's.

```
The report of the second look is at ~/symbiont-archive/t06-max-report-d92.txt: block A's output, then three lines for the Vault, then three lines for the Studio. The six lines describe a private window of the browser, where I asked the question once in each instance, in two tabs, and each was answered at its first attempt. Continue.

For your record of the look, not in the file: before the private window I opened both addresses in a normal window of the browser I had used at the first look. Both pages came without the browser's dialog. The thread reads that as D88's session or the browser's own memory of the credentials at work, not as a fault.

R17, from the T06 companion thread, for C2 (read-only, as before): read every answer of mine that is stored since the first look's, in both instances, and state how many there are in each. The thread expects one per instance, from the private window; more would mean that I also asked in the normal window. The reason: the Vault's panel showed cache_n 120 and prompt_n 4 for a request of 124 tokens, so the engine had read that request before, and the thread wants to know from where.

Two things from the thread; neither changes T06. (1) main has moved by two docs commits (pull requests 16 and 17: docs/decision_log.md, docs/qc_checklist.md, CLAUDE.md and two new files under docs/sync_addenda/). Merge origin/main into task/T06 before your last commit. R16 stands as given, and D94's entry says that T06 is finished as its plan was approved. (2) One rule is new and holds from now on (D96, in CLAUDE.md after that merge): if a wait runs out or a step hangs, stop at that step and tell Max what was waited for, for how long and what was seen instead. Do not raise the value, repeat the step until it passes, skip it, go around it or go on.
```

## 6. At the unlock: R18

Given on 2026-11-22 with Max's unlock after the reboot; the text's file is of 06:17 UTC, and the box answered on the LAN again at 06:23:43 UTC. The first paragraph is Max's report of the unlock; the others are the thread's.

```
The box is unlocked: block 11 ended with "cryptsetup: dm_crypt-0 set up successfully", and block 10 answers SUDO_OK. Continue with --resume.

R18, from the T06 companion thread. A read-only step added to your list; this text names it to Max (D73). After the after-boot probes, read the engine's journal for 2026-11-22 05:10 to 05:22 UTC as C1 was read: through the box side's masking, numbers only, no prompt text. For every task of fast in that window: its slot, its start, how its slot was chosen (the line "selected slot by LCP similarity" with its f_sim value, or "selected slot by LRU"), the tokens it read anew and the tokens it wrote (the two print_timing lines), and n_tokens at its release. It is the reading behind R17's count and behind concern C11. It is reported, not asserted, and no verdict hangs on it. If the journal of the boot before this one cannot be read, say so and go on.

On your report: the thread takes your inference on the Studio's answer of 05:12:33 as the likely account, and R18 is the read you named. It reads the approved rule on a disturbed cell as you do: neither a wait nor a hang.
```

What R17 and R18 showed is in the session's section of `docs/decision_log.md` and in concern C11.
