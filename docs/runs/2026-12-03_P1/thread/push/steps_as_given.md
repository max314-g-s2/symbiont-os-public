# The steps of the first push, as the thread gave them to Max (item 9 of the P1 handoff)

Given in the chat on 2026-12-03 (UTC), after the merge of PR #36 (`main` at `c50a128`), in two messages. All in the dev qube, except where a step says "in the browser". Every later push has only steps 5 to 7 (`docs/prompts/P1_public_push_check.md`, "The steps of a push"). The digest of the check file is left out here: the file holds the five values, and neither its size nor its digest enters a record.

## First message

1. Create the repository, private (D152).

```
GH_PAGER=cat gh api -X POST user/repos -f name=symbiont-os-public -F private=true --jq '"created: \(.full_name) | private: \(.private)"'
```

Expected: `created: max314-g-s2/symbiont-os-public | private: true`.

2. Actions off (D151), pull requests off (D147), read back.

```
R=repos/max314-g-s2/symbiont-os-public; GH_PAGER=cat gh api -X PUT $R/actions/permissions -F enabled=false && GH_PAGER=cat gh api $R/actions/permissions --jq '"Actions enabled: \(.enabled)"' && GH_PAGER=cat gh api -X PATCH $R -F has_pull_requests=false --silent && GH_PAGER=cat gh api $R --jq '"pull requests: \(.has_pull_requests) | issues: \(.has_issues) | private: \(.private)"'
```

Expected: `Actions enabled: false`, then `pull requests: false | issues: true | private: true`.

3. In the browser, in the repository's Settings: under "Features", in the dropdown under "Issues", "Collaborators only" (D147); under "Commits", "Allow comments on individual commits" cleared (D156). Neither has a field in GitHub's REST answer.

4. The remote `public` in the clone: its fetch address is the public repository's, its push address is no repository.

```
cd ~/symbiont-os && O=$(git remote get-url origin) && P=$(printf '%s' "$O" | sed -E 's#/symbiont-os(\.git)?$#/symbiont-os-public\1#') && if [ "$P" != "$O" ] && ! git remote get-url public >/dev/null 2>&1; then git remote add public "$P" && git config remote.public.pushurl /dev/null/no-push-here-use-the-guarded-line && git config remote.public.fetch "+refs/heads/main:refs/remotes/public/main" && git config remote.public.tagOpt --no-tags && git remote -v && git config --get-regexp '^remote\.public\.'; else echo "STOP: nothing was set up (origin: $O)"; fi
```

Expected: the two lines of `origin`, the fetch line of `public` with `-public` after `symbiont-os`, its push line `/dev/null/no-push-here-use-the-guarded-line`, and the four `remote.public.` lines (url, fetch, pushurl, tagopt).

5. Fetch both sides.

```
cd ~/symbiont-os && git fetch origin && { git ls-remote --heads public | grep -q refs/heads/main && git fetch public; echo "private main: $(git rev-parse origin/main) | public head: $(git rev-parse -q --verify refs/remotes/public/main || echo none)"; }
```

Expected: `private main: c50a1281722ab7cd99e9acec49960f1fda759e35 | public head: none`.

6. The check, from the file the thread sent, which runs only if its digest is the one the thread named.

```
F=~/Downloads/p1_public_check_c50a128.sh; if [ "$(sha256sum "$F" | cut -d' ' -f1)" = <the digest, in the chat> ]; then bash "$F"; else echo "STOP: the file is not the one the thread made; nothing was run"; fi
```

Expected: `the block arrived unchanged: yes`, the form `abc7cf3269959116`, 37 commits and 3309 objects new to the public repository, the allowed name met 13 times at 12 places, `checked head: c50a1281722ab7cd99e9acec49960f1fda759e35`, `RESULT: clean`.

7. The push line, as it stands in `docs/prompts/P1_public_push_check.md`. Expected: git's lines, ` * [new branch]      c50a1281722ab7cd99e9acec49960f1fda759e35 -> main`, `push: exit code 0`, `the public head as this clone now has it: c50a1281722ab7cd99e9acec49960f1fda759e35`.

8. Every ref the new repository holds.

```
cd ~/symbiont-os && git ls-remote public
```

Expected: two lines, `HEAD` and `refs/heads/main`, both at `c50a1281722ab7cd99e9acec49960f1fda759e35`.

## Second message, after Max's answers in the dialog (D157)

1. The description, no Wiki, no Projects, read back.

```
R=repos/max314-g-s2/symbiont-os-public; GH_PAGER=cat gh api -X PATCH $R -f description='SymbiontOS: an appliance layer on Ubuntu Server for an air-gappable AI research server on a mini PC. Work in progress, built in public; no release yet.' -F has_wiki=false -F has_projects=false --silent && GH_PAGER=cat gh api $R --jq '"description: \(.description)\nwiki: \(.has_wiki) | projects: \(.has_projects) | pull requests: \(.has_pull_requests) | issues: \(.has_issues) | private: \(.private)"'
```

Expected: the description, then `wiki: false | projects: false | pull requests: false | issues: true | private: true`.

2. In the browser, on GitHub: the Claude GitHub app is given the new repository (profile picture, "Settings", "Integrations", "Applications", "Installed GitHub Apps", "Configure", "Repository access", "Select repositories", "Save"), so that the thread and the fresh thread can read it while it is private (D158). It is taken off again with the switch.

## Owed after the switch to public

Private vulnerability reporting enabled (D147; GitHub offers it to public repositories), and the Claude GitHub app taken off `symbiont-os-public`.
