# The steps of the third thread, as it gave them to Max

Given in the chat on 2026-12-03 and 2026-12-05 (UTC). All in the dev qube. The digest of the check file is left out: the file holds the five values, and neither its size nor its digest enters a record.

## The third push, 2026-12-03

The check file `p1_public_check_e003174.sh` reached Max as a file of the chat, saved to `~/Downloads`.

1. Fetch both sides.

```
cd ~/symbiont-os && git fetch origin && { git ls-remote --heads public | grep -q refs/heads/main && git fetch public; echo "private main: $(git rev-parse origin/main) | public head: $(git rev-parse -q --verify refs/remotes/public/main || echo none)"; }
```

Expected: three passphrase prompts, one per connection, then `private main: e00317409434fbee654bace36e14704c46e90168 | public head: 16ddc00fa568d087aad126a6932ba634424b7f66`.

2. The check, which starts only if the file is the one the thread made.

```
F=~/Downloads/p1_public_check_e003174.sh; if [ "$(sha256sum "$F" | cut -d' ' -f1)" = <the digest of the file as given: it stays in the chat> ]; then bash "$F"; else echo "STOP: the file is not the one the thread made; nothing was run"; fi
```

Expected, among the other lines: `the block arrived unchanged: yes`; the form `abc7cf3269959116`; `commits new to the public repository: 1; objects new: 30 {'blob': 19, 'commit': 1, 'tree': 10}`; the one name of Max's list met once, in blob `69de784` of `docs/decision_log.md`, first at line 816; `checked head: e00317409434fbee654bace36e14704c46e90168`; `RESULT: clean`.

3. The push line of `docs/prompts/P1_public_push_check.md`, as it stands there. Expected: a fast-forward `16ddc00..e003174`, `push: exit code 0`, and `the public head as this clone now has it: e00317409434fbee654bace36e14704c46e90168`.

4. The read-back, with and without credentials.

```
cd ~/symbiont-os && git ls-remote public; curl -s -o /dev/null -w 'public repository page: %{http_code}\n' https://github.com/max314-g-s2/symbiont-os-public; curl -s -o /dev/null -w 'private repository page: %{http_code}\n' https://github.com/max314-g-s2/symbiont-os; git ls-remote https://github.com/max314-g-s2/symbiont-os-public.git
```

Expected: `HEAD` and `refs/heads/main` at the pushed commit and no other ref; `public repository page: 200`; `private repository page: 404`; the same two refs again with no passphrase asked.

## Secret scanning and push protection in the public repository, 2026-12-05 (D164)

It runs only if the repository is public and both settings read "disabled". The thread could not try it: its session cannot write there, and it does not read that repository over REST.

```
R=repos/max314-g-s2/symbiont-os-public; Q='"visibility: \(.visibility) | secret scanning: \(.security_and_analysis.secret_scanning.status) | push protection: \(.security_and_analysis.secret_scanning_push_protection.status) | Dependabot security updates: \(.security_and_analysis.dependabot_security_updates.status)"'; B=$(GH_PAGER=cat gh api $R --jq "$Q"); echo "before: $B"; if [ "$B" = "visibility: public | secret scanning: disabled | push protection: disabled | Dependabot security updates: disabled" ]; then printf '%s' '{"security_and_analysis":{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}}' | GH_PAGER=cat gh api -X PATCH $R --input - --silent; echo "patch: exit code $?"; echo "after: $(GH_PAGER=cat gh api $R --jq "$Q")"; echo "alerts open now: $(GH_PAGER=cat gh api "$R/secret-scanning/alerts?state=open" --jq length)"; else echo "STOP: the repository is not as the second thread read it; nothing was changed"; fi
```

Expected: the `before:` line with `visibility: public` and three times `disabled`; `patch: exit code 0`; the `after:` line with `secret scanning: enabled`, `push protection: enabled` and `Dependabot security updates: disabled`; `alerts open now:` with a number. GitHub scans the whole history after the switch; how long that takes is not known to the thread, so a 0 right after it is no result yet.
