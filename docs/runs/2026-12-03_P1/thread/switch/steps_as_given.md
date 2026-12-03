# The steps around the switch, as the thread gave them to Max

Given in the chat on 2026-12-03 (UTC). All in the dev qube, except where a step says "in the browser".

## The default repository of `gh` (erratum (e))

Owed with the first push and missing from its steps: since the clone has two remotes on GitHub, `gh` wants to be told which repository its pull request commands mean. Without it the merge line of PR #37 stopped at `gh pr checks` and merged nothing.

```
cd ~/symbiont-os && gh repo set-default max314-g-s2/symbiont-os && echo "default repository for gh: $(gh repo set-default --view)" && git config --get-regexp 'gh-resolved'
```

Expected: a line of `gh`'s own, then `default repository for gh: max314-g-s2/symbiont-os` and `remote.origin.gh-resolved base`.

## The switch

1. The ten sessions (C27): print their addresses from the commit messages, open each in the browser and look at its Share setting. Each says Private.

```
cd ~/symbiont-os && GIT_PAGER=cat git log --format=%B origin/main | grep -o 'https://claude.ai/code/session_[A-Za-z0-9]*' | sort -u
```

2. The switch, which runs only if the repository is the one the thread read: private, pull requests, Wiki and Projects off, Actions disabled, the head as pushed.

```
R=max314-g-s2/symbiont-os-public; S=$(GH_PAGER=cat gh api repos/$R --jq '"\(.full_name) private:\(.private) pulls:\(.has_pull_requests) wiki:\(.has_wiki) projects:\(.has_projects)"'); A=$(GH_PAGER=cat gh api repos/$R/actions/permissions --jq .enabled); H=$(GH_PAGER=cat gh api repos/$R/commits/main --jq .sha); echo "before: $S actions:$A head:$H"; if [ "$S" = "max314-g-s2/symbiont-os-public private:true pulls:false wiki:false projects:false" ] && [ "$A" = false ] && [ "$H" = 16ddc00fa568d087aad126a6932ba634424b7f66 ]; then GH_PAGER=cat gh repo edit $R --visibility public --accept-visibility-change-consequences && GH_PAGER=cat gh api repos/$R --jq '"after: \(.full_name) visibility:\(.visibility) private:\(.private)"'; else echo "STOP: this is not the repository as the thread read it; nothing was changed"; fi
```

Expected: the `before:` line with `private:true`, `actions:false` and the head, a line of `gh`'s own, and `after: max314-g-s2/symbiont-os-public visibility:public private:false`.

3. Private vulnerability reporting (D147), read back.

```
R=repos/max314-g-s2/symbiont-os-public; GH_PAGER=cat gh api -X PUT $R/private-vulnerability-reporting && GH_PAGER=cat gh api $R/private-vulnerability-reporting --jq '"private vulnerability reporting enabled: \(.enabled)"'
```

Expected: `private vulnerability reporting enabled: true`.

4. In the browser, on GitHub: the Claude GitHub app taken off `symbiont-os-public` (D158): "Settings", "Applications", "Installed GitHub Apps", "Configure", "Repository access".

5. What a stranger gets, without credentials.

```
curl -s -o /dev/null -w 'public repository page: %{http_code}\n' https://github.com/max314-g-s2/symbiont-os-public; curl -s -o /dev/null -w 'private repository page: %{http_code}\n' https://github.com/max314-g-s2/symbiont-os; git ls-remote https://github.com/max314-g-s2/symbiont-os-public.git; echo "push.negotiate: $(git config --show-origin --get-all push.negotiate || echo 'not set')"
```

Expected: `public repository page: 200`, `private repository page: 404`, the two refs at the pushed head with no passphrase asked, and the setting as a read for the record.
