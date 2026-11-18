# Docs pull request <date>, <what>: checklist for Max

Used only when the thread could not push the branch itself. The packet arrived by `qvm-copy` and lies in `~/QubesIncoming/<source qube>/<packet>/` as a tree overlay (paths as in the repository). Run the blocks in order in the `a10_SymbiontOS` qube. Each block is followed by its expected output. Stop at the first difference and send the failing line to the thread.

## 1. Fresh main and the branch

```bash
cd ~/symbiont-os && source .venv/bin/activate
git switch main && git pull
GIT_PAGER=cat git log --oneline -1
git switch -c docs/<date>-<what>
```

Expected: `<hash> <the squash-merge commit this packet was written against>`.

## 2. Copy the overlay

```bash
P="$HOME/QubesIncoming/<source qube>/<packet>"
cp -r "$P"/. ~/symbiont-os/
find ~/symbiont-os -name '*:Zone.Identifier' -delete
git status --short
```

Expected: the list of added and modified files, exactly `<the list>`.

## 3. Apply the guarded edits (only if the packet has a patch script)

```bash
python docs/patches/<apply_docs_date_what>.py
```

Expected: `applied <n> of <n> edits; appended <k> section(s); nothing else written`.

## 4. Verify before the commit

```bash
GIT_PAGER=cat git diff main --stat
(cd installer && python -m pytest -q)
ruff check . && ruff format --check .
```

Expected: exactly these files in the stat: `<the list>`; then `<count> passed`; then `All checks passed!` twice.

## 5. Commit, push, pull request, merge

```bash
git add -A
git status --short
git commit -m "docs: <what>"
git push -u origin HEAD
gh pr create --fill
GH_PAGER=cat gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull
GIT_PAGER=cat git log --oneline -1
```

Expected: the `lint` and `gitleaks` checks pass; the last line is the squash-merge commit. Send its hash to the thread: the next branch is created from it.
