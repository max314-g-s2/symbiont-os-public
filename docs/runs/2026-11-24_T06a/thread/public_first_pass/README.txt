What the thread read on 2026-11-30 for Max's talk on the timeline (D131, O22, O27), each script beside its transcript.
Nothing here holds a value that stays in the chat: the scans print the kind of a value and a count, never the value.

- reads.sh.txt, reads_2026-11-30.txt: the repository over GitHub's REST interface and in the thread's clone: its
  visibility and licence; the counts of pull requests, comments, releases, tags, runs and artifacts; the activity log;
  the head that the force push of task/T06a replaced (served by the API, fetched by its name, 61 commits only under it);
  the addresses of authors and committers by domain; the counts at 791768f. The transcript is of a run at 02:07 UTC. The
  first reads, from 01:18 UTC on, were single commands with the same figures. The script spells the earlier name of the
  reference build as a pattern, so that it does not carry the name itself (D135).
- scan_by_value.py.txt, scan_git_2026-11-30.txt: every blob with its path, every tree by its path and every commit
  object under main and the 23 pull request heads, and what stands only under the replaced head, searched for the five
  values; then the control, one string that stands nowhere and one that stands in the tree. Before it:
  git fetch origin '+refs/pull/*/head:refs/remotes/pull/*', the fetch of the replaced head by its name, and
  git update-ref refs/orphans/t06a-before-forcepush <that head>. In the transcript the control's hits are cut to three
  per group and their paths are replaced by <path>.
- scan_pulls_by_value.py.txt, scan_pulls_2026-11-30.txt: the titles and bodies of the 23 pull requests, as
  gh api "repos/max314-g-s2/symbiont-os/pulls?state=all&per_page=100" --jq '.[] | [.number, .title, (.body // "")] | @json'
  returned them (382399 bytes of bodies; that file is not kept here).
- Read once and not kept: artifact 14675971009 of run 44830080510 (task/T04, 2026-11-20), one of the two artifacts of
  7562 bytes: a report of gitleaks with 208 rules and 2 results, rule generic-api-key, docs/runs/2026-11-20_T04/
  commands.jsonl lines 36 and 39, commit 16dae7d, the matched text given as the word REDACTED. They are the two findings
  that D74 settled. The other, 14675848164 of run 44830248063, is of the same size, branch and head and was not read.

A first pass and not the check: it knows the five values and no shape, and it does not know the old build's values
(D134). The logs of the 89 runs were not read; they stay in the private repository (D131).
