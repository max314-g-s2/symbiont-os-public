# Fresh review of `max314-g-s2/symbiont-os-public` before it becomes public

Reviewed on 2026-12-03 (UTC) by a thread that saw none of the work. Values that I think should not be repeated are named by path, line or commit and by kind, never written out.

## 1. What I could see

Beyond the message and the clone, my context held three things. I opened none of them and searched no earlier chat.

- The user's standing preferences on working style (tone, sourcing, no chosen limits). They shaped how this file is written, nothing else.
- A short personal profile of the user (first name, studies, work, origin, interests). Personal, not about the project.
- A listing of the titles of the user's memory files and project folders, with one line each. One folder carries this project's name, one file describes a self-hosted AI setup, and one folder title is a likely candidate for the reference build's earlier name. I read the earlier name from the clone alone (`git show 11ff363`), and finding 3 rests on that.

One lapse, bounded: one of my word sweeps held four search terms that came from the profile and the listing and not from the clone (two place names, an institution's abbreviation, the name of a funding programme), and three generic ones that coincide with the profile (a country, a continent, a field of study). The four have no hit as such anywhere in the history (the abbreviation hits only inside an identifier of benchmark logs). The three hit only test strings, one example in the specification and the reference build's own documents. No finding rests on any of them.

## 2. What I reviewed

- The commit: `c50a1281722ab7cd99e9acec49960f1fda759e35`, confirmed as `HEAD`, `main` and `origin/main`; `git ls-remote` shows that one branch and no tag. The clone is not shallow.
- The history: 37 commits, one root (`36d84c2`), no merge. 3309 objects: 37 commits, 455 trees, 2817 blobs. 2760 files at the head, about 16.3 MB, all text (two transcripts hold one NUL byte each, one file is empty). No path was ever deleted or renamed; 352 blobs are older versions of files that still exist.
- I did not register the repository with my session, so `CLAUDE.md` and `.claude/` were read as files and never loaded as instructions. I ran nothing of the repository and changed nothing; the working tree is clean at the end.

Read in full: `README.md`, `CLAUDE.md`, `.claude/settings.json`, `.gitignore`, `.gitleaksignore`, `SECURITY.md`, `CONTRIBUTING.md`, `bootstrap.sh`, `requirements-dev.txt`, `ruff.toml`, the four files under `.github/`, `docs/STATUS.md`, `docs/qc_checklist.md`, `docs/README.md`, the READMEs of `docs/handoffs/` and `docs/prompts/`, D130 to D155 of the decision log, the two scan records under `docs/runs/2026-11-30_P1/thread/interim/`, and the author and committer fields and the titles of all 37 commits.

Read in part: the T05 handoff (lines 1 to 60) and the T05 plan review, each with long lines clipped; the record of the earlier name's replacement, `max_run2.out` and `ledger_t05_proof.out` of the check, with long lines clipped; of the decision log its headings, the T05 closing packet, O22 and C20 to C26, about a tenth of the file; the first lines of every row of `docs/TASKS.md` and its status column; `docs/dev_link.md` lines 1 to 60; the header and the closing list of each of the six publication-safe documents, and every line of theirs that stands beside a credential word; the openings of `CHANGELOG.md`, `docs/spec.md`, `docs/install.md`, `docs/reference-build.md`, `docs/limits.md` and the benchmark report; one sync addendum; the placeholders under `verify/`, `console/` and `companion/`; seven run records and six fixtures with names that sound like identity or credentials; two commit messages in part.

Searched by pattern, over every one of the 2817 blobs (so every version of every file) and over all 37 commit messages: mail addresses; IPv4 addresses, each classed as documentation, private, loopback or public shape, with every public shape read in its place; IPv6 addresses; hardware addresses, classed by prefix; UUIDs; private key blocks; SSH public keys; key fingerprints (SHA256 and MD5 form); the token shapes of GitHub, OpenAI, Anthropic, Hugging Face, AWS, Slack, GitLab, Google, Tailscale, npm and PyPI, and JWTs; bearer tokens; `--api-key` arguments; assignments to names that hold password, passphrase, secret, api key, token, psk, credential or private key; `/home/<name>`, `/Users/<name>` and `user@host`; every URL host and every GitHub and Hugging Face owner; key and value pairs for Wi-Fi names, host names, serial numbers and machine ids; qube names; words of personal context (family, study, employer, place, money, photographs); the earlier name and its stem; the author's given name and surname; pairs of capitalised words in every Markdown file; zero-width and bidirectional characters; HTML comments. File names: all 2760 paths, which are every path of the history.

Recounted with my own scripts: the digests of all five run ledgers against the committed files; all benchmark sidecars; the number of test methods, by parsing; the imports of the installer package; every relative Markdown link; the counts of the six closing lists; several counts that the decision log states about the history; and one fetch by name of a replaced commit from the public repository.

Not looked at, or not possible:

- Not read line by line: nine tenths of `docs/decision_log.md`; `docs/reference.md`, `docs/spec.md`, `docs/architecture.md`, `docs/troubleshooting.md`; most handoffs, expectations, prompts and sync addenda; the bodies of the six publication-safe documents beyond what is named above; the 21199 lines of `scripts/`, the installer's code and its tests; the 1459 files under `docs/runs/` and the 957 under `docs/benchmarks/` apart from about a dozen samples. All of these were searched by the patterns above.
- A value without a shape. A host name that is an ordinary word, a Wi-Fi name or a nickname would pass my search unseen. The repository's own check searches by value from a private file that I do not have.
- No scanner ran. My session refused the download of gitleaks, so the patterns are mine alone.
- GitHub's side: the settings (pull requests, issues, vulnerability reporting, Actions), the description and topics, releases, wiki, Actions history, how GitHub renders the large files, how it shows the root commit's author. Of objects outside `main` I tested one name.
- The ten Claude session links: not opened.
- No test, linter or script was run. "1203 passed" and "ruff clean" are not reproduced.
- External facts: versions and pins of third-party software, the licences in `THIRD_PARTY.md`, digests of models and images, what GitHub's and Anthropic's documentation says.
- What the documents under `docs/reference-build-documents/` state about the old system: not tested, as instructed.

## 3. Verdict

Yes: I would make this repository public as it stands, and nothing has to change first. I found no credential and no key material at the head, in any of the 2817 file versions of the history or in the 37 commit messages, and of the machines no hardware address, no serial number and no host name that my patterns could meet; the README states the state of the work without inflation; and every claim about tests, runs and records that I could check against the repository holds, with one mismatch that the decision log itself reports (finding 11). Two small defects lie on the reader's path and cost one docs commit, and I would close them with the commit that records this review, before the switch: the issue chooser's security link points to the private repository (finding 5), and `docs/STATUS.md` tells its reader that nothing is public yet (finding 6). Three things become final with the switch and are already decided in the decision log. I confirm that each is as exposed as the log says, the third more plainly than the head suggests: 17 commit messages link to ten Claude sessions whose privacy the repository cannot show (finding 1), the root commit carries a personal mail address (finding 2), and the reference build's earlier name is one command away (finding 3).

## 4. The four questions

### 4.1 What does a stranger conclude about what exists?

A one-person project, built with Claude and documented to an unusual depth, that is partway to its first version and says so.

- The product: an installer that turns a mini PC with Ubuntu Server into an AI appliance with a local llama.cpp engine and two virtual machines running Open WebUI, one isolated and one online. No release, no date, not installable by a stranger; the README says all three in its first screen.
- What is code: the installer package, 13283 lines of Python on the standard library alone, with 57 templates. Phases 00 to 08 are real (5511 lines, each with `check`, `run` and `verify`). Phases 09 to 12 are placeholders (94 lines), and `verify/`, `console/` and `companion/` together are 72 lines of docstrings and READMEs. Of the nine components in the README's table three are built, five designed, one not started. What a user would touch (the Library, the air-gap toggle, the security layers, the Console, the Companion, the documentation) is not built.
- What is evidence: five run folders of one machine with 820 ledger records, and a benchmark with 478 raw outputs. By count the repository is mostly record: 2527 of 2760 files are under `docs/`.
- Two things a stranger may not expect. The developer's tooling is larger than the product: `scripts/` holds 21199 lines, one driver alone 13095, and 492 of the 1192 test methods test those scripts and not the installer. And the code and nearly all text are written by Claude, with the maintainer deciding and merging; the README says so.
- How far along: 9 of the 21 rows of the task board are done and one is in progress, T06a with "13 of 14" stated openly. A stranger will not overestimate it.
- The documents of the reference build describe another, older system. Each header says so in its third paragraph, clearly enough.

### 4.2 Does anything read as a claim that is not met?

Checked and met:

- Built: the README's table and repository map agree with the code. Phases 00 to 08 are implemented; phases 09 to 12, `verify/`, `console/` and `companion/` are the placeholders they are said to be.
- Standard library only: the installer package imports nothing else.
- Tests: 1192 test methods in 55 files, 1203 once the 11 that one class inherits are counted, which is the number of `docs/STATUS.md` section 5. The same count gives 451, 589, 714 and 852 at the four earlier commits whose STATUS names a number. No skip and no expected failure in the test files. Whether they pass I did not run.
- Run and recorded: 743 of the 744 output digests in the five `commands.jsonl` equal the sha256 of the committed file (the one: finding 11). Every top-level file of the run folders but three is named by a ledger, and the ledgers call `bootstrap.sh` in 71 records. All 478 benchmark sidecars carry the sha256 of their raw file. The T05 packet's "69 read-only records and 22 writing ones" and its times are the ledger's.
- Numbers of STATUS section 1: the thirteen I traced stand in the code or in a run record.
- The redaction records: every count of the six closing lists holds; the earlier name stood in 95 of 2663 blobs and on 30 lines of 11 files at `791768f` and stands in 105 blobs now; "332 lines of 55 files" holds; 2770 blobs, 36 commits and 446 trees at `6110f97` hold; 17 commit messages link to 10 sessions; 13 rows of `docs/reference.md` name a publication-safe version.
- No em-dash in any Markdown file outside the raw records. 51 relative links in 152 Markdown files, none broken.
- The public repository does not hold the replaced commit that C25 names: a fetch by its name is refused.

Not met, or reads wrong: findings 5, 6 and 12.

Cannot be shown by the repository, and a stranger has to take it on the log's word: that the tests pass and CI is green; the reviews of the pull requests, which are private; the public repository's settings; that the ten sessions are private; that the check passed at the commit that was pushed (finding 13); and everything about the box beyond the records agreeing with themselves.

### 4.3 Does anything look like a secret, a personal detail or a name that should not be there?

- Secrets: none found. Every key-shaped, token-shaped and password-shaped string that my patterns met is a placeholder, a test value, a regular expression of the project's own check or a public digest. The 14 entries of `.gitleaksignore` point at two digests of committed files of 33 bytes and at one image digest that stands twelve times, as their comments say.
- Machines: of the box and of the old build, no hardware address (the few with a vendor prefix are made up, in tests), no host name, no serial number and no UUID of a disk or machine that my patterns met. The run records are redacted consistently (`<mac>`, `<login>`, `<host>` and the like). The one machine name I met is that of the development qube (finding 7).
- Personal details and names: the items of findings 1 to 4, 7 and 8. Each of 1 to 4 and 8 is known to the decision log and kept by a ruling.
- Author and committer: the author of all 37 commits is the maintainer's full name; 36 carry GitHub's no-reply address, which holds the account's id and login, and the root commit a personal address (finding 2). The committer of all 37 is GitHub's own. All dates are in UTC, so no time zone shows.
- File names and commit messages: no name of a person beyond "Max", no value. One commit message holds two address tokens (finding 7).
- Not a secret, for completeness: three executable stand-ins named `ssh` and `xclip` under `docs/runs/2026-11-24_T06a/thread/`; I read them, and they are harmless stubs of a test rig.

### 4.4 Does the reader's path work?

Yes. Every step leads where it says; the cost is vocabulary and size.

1. "What it is", the README: works. The state table is the best page of the repository.
2. "Where it stands", `docs/STATUS.md`: the link works and the facts are there (what was tried on the box and what is not verified, lines 16 and 18). Its longest paragraph is about the publication itself and says that nothing is public yet (finding 6), and it speaks in D, O and C numbers and in "thread", "qube" and "packet" before step 3 has introduced the method.
3. "How it is built", `CLAUDE.md` and `docs/qc_checklist.md`: both exist and say how work is checked. They are rules addressed to sessions and threads. The plain account for a stranger is the README's own section of the same title, further down the same page.
4. T05, four targets: all exist. The handoff is a real specification, and the plan review shows a review with measured findings, the most convincing page on the path. The run folder opens as a list of 83 files without an index (finding 10). The heading named for the review exists, at line 576 of a file of 485 KB.
5. The reference build's documents: six files, as said. Each says in its header what it is and is not, and at its end what was changed.

What the path leaves out and I went looking for: `docs/TASKS.md`, where a reader sees the whole plan and what is done, and `docs/README.md`, which explains the run folders.

## 5. Findings

Most serious first. "Before public" says whether I hold that it must be closed before the switch.

1. **Seventeen commit messages link to ten Claude sessions.**
   Where: the last lines of the messages of `6aba034`, `8b4088c`, `9073b28`, `9ecd06b`, `9891f10`, `e2581b0`, `b6a85c3`, `883c0cb`, `c99d87b`, `bc4b3e4`, `e37d7bf`, `eee905f`, `06fa265`, `4d69bbe`, `791768f`, `9576124` and `78877a5`; 78 lines, 10 distinct addresses. D144; `docs/decision_log.md` line 836.
   A stranger sees: ten addresses of sessions on claude.ai, each one click from the commit log.
   Why it matters: by the log's own reading of Anthropic's documentation, a shared session shows its whole conversation, file contents, command output and credentials included. The links turn any later share of one of these sessions, also a mistaken one, into a publication to every reader of the log. Line 836 records Max's look at the setting and that no thread can see it. No file states the standing consequence: these ten sessions are never shared, or they are deleted.
   How sure: certain that the links are there. I cannot assess the sessions; I did not open the addresses.
   Before public: nothing in the repository. Outside it, one more look at the ten settings on the day of the switch. I would add the standing rule in one line where the threads read it. Whether a deleted session's address stops answering I do not know.

2. **The root commit carries a personal mail address, and every commit the author's full name.**
   Where: the author field of `36d84c2` (D137); the author fields of all 37 commits.
   A stranger sees: in any clone, a private mailbox address of the maintainer beside his full name. I did not test what GitHub's pages print; the clone is enough.
   Why it matters: it is the one address of a person in the commit data that is not a no-reply address, it can be harvested, and it ties the name to a mailbox. It cannot be taken back after the switch; the only remedy is a history with a new root, and so new names for all commits.
   How sure: certain.
   Before public: no. Ruled in D137, and I see no reason in the repository to reopen it.

3. **The reference build's earlier name is one command away.**
   Where: no line, no path and no commit message of the head holds it (checked without regard to case, the stem too). The history holds it in 105 blobs, in the trees of 30 commits from `7df8688` to `ce2f530`. `git show 11ff363` prints it 36 times as removed text. `docs/runs/2026-11-30_P1/thread/quickadd7/earlier_name_record.txt` lists every file and line where it stood, and D135 says how many blobs carry it. With it the history holds the file names of the original documents and, in older versions of `docs/troubleshooting.md`, made-up DNS names that contain it.
   A stranger sees: a head that marks the name as withheld in more than a hundred places, and a decision log that tells him which commit to open.
   Why it matters: D135 quotes "no one needs to know". The head-only replacement is tidiness, not protection, and a reader of the six documents may take it for more. With the switch the choice is final.
   How sure: certain.
   Before public: no, if the name is merely unwanted, and I see nothing in the name that harms. If it must not be known, only a public history with names of its own keeps it out, which D135 weighed and declined. That choice is Max's.

4. **The history names a private person by relationship.**
   Where: 29 versions of `docs/decision_log.md`, in the trees from `6aba034` to `ce2f530` (the row O4), and the version of `docs/runs/2026-11-24_T06a/max-step-2.txt` at `9ed13fb`. At the head both read "[a private person]" (D146).
   A stranger sees: one word that says what this person is to the maintainer. No name, nothing else about the person.
   Why it matters: it concerns someone who is not the author.
   How sure: certain; I read the line in the oldest version.
   Before public: no. No name, and D146 rules it.

5. **The issue chooser's security link points to the private repository.**
   Where: `.github/ISSUE_TEMPLATE/config.yml` line 4.
   A stranger sees: for whoever may open an issue, a contact link "Report a security vulnerability" that leads to the security policy of `max314-g-s2/symbiont-os`, which the public cannot open.
   Why it matters: it is a reporting path for vulnerabilities, and it is dead. D147 set `README.md`, `SECURITY.md` and `CONTRIBUTING.md` against two repositories; this file was not among them. `SECURITY.md` itself is right.
   How sure: certain of the line; that the address fails for the public follows from the repository being private.
   Before public: not required, since issues are for collaborators only. One line; I would close it with the next docs commit.

6. **`docs/STATUS.md` says that nothing is public yet.**
   Where: `docs/STATUS.md` line 8 ("Nothing is public yet"), line 7 (`main` at `6110f97` plus this pull request) and section 2, which lists the creation of the public repository, this review and the switch as steps to come.
   A stranger sees: on step 2 of the README's path, on the first day, a status page that describes his reading it as a future event.
   Why it matters: it is dated and reads as a snapshot, so it misleads nobody for long. It is still the one page whose job is to say where things stand.
   How sure: certain.
   Before public: not required. The commit that records this review rewrites the file anyway; let it read true for the day of the switch.

7. **Small personal details at the head add up to a profile.**
   Where and what kind:
   - Country and internet provider. The message of `1e12e94`, line 282, holds two tokens in the notation of `/proc/net/route` (D138). One decodes to the gateway of a common private network, the other to a resolver address of a named provider. The country prefix of the Ubuntu archive mirror stands in 65 files of the head, for example `installer/tests/fixtures/ubuntu_sources.txt` line 2.
   - Studies. `docs/sync_addenda/2026-12-03_P1_max_inputs_1.md` line 30 quotes him on two files made for a class and names its subject; `docs/decision_log.md` line 192 says "made for a class".
   - The name of the development qube on his workstation: 10 lines in 6 files, among them `docs/dev_link.md` lines 5, 73 and 76 and `docs/reference.md` line 20. `docs/reference-build-documents/how-symbiontos-was-planned.md` line 857 shows the scheme of his qube names.
   - His full name in one file: `docs/reference-build-documents/how-symbiontos-was-planned.md` line 489.
   - The contact address: `SECURITY.md` line 10. Meant to be public.
   - His working hours: the records carry the UTC times of his runs, answers and merges over sixteen days.
   A stranger sees: name, country, provider, that he studies or studied, his workstation's system and qube names, and when he works.
   Why it matters: none of it is a secret, and most of it is what building in public means. Together it is more than any one line suggests.
   How sure: certain that each is there. The decoding of the provider is mine, and I am confident of it.
   Before public: no.

8. **The fingerprints of the box's initramfs host keys are published.**
   Where: three distinct fingerprints in 62 files of the head, for example `docs/runs/2026-11-20_T03/wait-unlock.txt` line 1 and `docs/sync_addenda/2026-11-20_T03_max_inputs.md` line 21; `docs/STATUS.md` line 9 names them as kept.
   A stranger sees: the fingerprints of the public halves.
   Why it matters: little. They are no secret; they let someone who meets the box on a network recognise it.
   How sure: certain.
   Before public: no.

9. **The record cites objects that only the private repository holds.**
   Where: of 147 distinct hash tokens in backticks in `README.md`, `CHANGELOG.md`, `docs/STATUS.md`, `docs/TASKS.md` and `docs/decision_log.md`, 86 are no object of this history. Of twelve that I read in place, eleven are commits of task branches or heads of pull requests of the private repository and one is a commit of another project. Pull requests and CI runs are cited the same way.
   A stranger sees: a review trail whose steps he cannot open. The README explains the "(#N)" of the commit titles and says nothing of the hashes.
   Why it matters: a stranger can check the outcome on `main`, and I did, but not the trail. One sentence in the README would say so. Besides, once the public repository has issues, GitHub may link the "(#N)" of the 36 commit titles to issues of the same number; `docs/STATUS.md` line 20 lists that as not verified, and I did not verify it either.
   How sure: certain of the counts; unsure of GitHub's linking.
   Before public: no.

10. **Three frictions on the reader's path.**
    Where: `docs/runs/2026-11-21_T05/` opens as 83 files without an index, and the README does not name `commands.jsonl` or `measurements.txt` as the files to open (`docs/README.md` line 40 does). The review of T05 is a heading at line 576 of `docs/decision_log.md`, 485 KB with lines of up to 5423 characters and no anchor in the README's link. And "companion thread", "the Project", "qube", "closing packet", "quick-add" and "the look" are used from step 2 on and defined nowhere for a stranger.
    A stranger sees: the right place each time, and then has to search inside it.
    Why it matters: the path's purpose is that he need not.
    How sure: certain of the facts. Whether GitHub shows a Markdown file of that size rendered or raw I did not test.
    Before public: no.

11. **One ledger digest no longer matches its file, and the note of it is far from the ledger.**
    Where: `docs/runs/2026-11-24_T06a/commands.jsonl` line 393 against `docs/runs/2026-11-24_T06a/max-step-2.txt`, which the replacement of the earlier name changed (PRs #31 and #32). Reported at `docs/decision_log.md` line 864 and in the two records of quick-adds 7 and 8.
    A stranger sees: if he runs the ledger check that `docs/qc_checklist.md` section C names, one failure with no word about it in the run folder.
    Why it matters: it is the only place where a record was edited after its run, and the ledger exists to show that none was.
    How sure: certain.
    Before public: no. One line in the run folder's `thread/README.md` would do.

12. **Small statements that do not hold as written.**
    - `SECURITY.md` lines 38 and 39 name `docs/security-model.md` with "(written before the first release)". The file does not exist, and the bracket reads as if it did.
    - `.github/ISSUE_TEMPLATE/feature_request.md` line 13 points to `docs/roadmap.md`, which does not exist; `bug_report.md` asks for the Console page, the Companion screen and the Library job, none of which exists.
    - Three rows of `docs/reference.md` still cite only documents that are not published (`k9_ram_gb`, `ref_build_security_layers`, `ref_build_nginx_settings`).
    - `LICENSE` is the Apache text and names no copyright holder, and no file does. The root commit carried the GPL version 3 beside a two-line README; the second commit replaced it. Fine for a sole author; a stranger who reads the history sees the change.
    How sure: certain. Before public: no.

13. **What the repository cannot show about its own publication.**
    Where: `docs/runs/2026-12-03_P1/thread/check/max_run2.out` records the check as clean at `6110f97`, 36 commits. The commit that was pushed is `c50a128`, the 37th, which changes 48 files and is not covered by that record; `own_text_base.out` and `own_text_whole.out` cover the first commit of its branch.
    A stranger sees: no record that the check ran on the commit he is reading. No commit can hold its own check, so this is the form's limit and not a lapse.
    Why it matters: C26 says that the reading for what has no shape is left to this review. My searches covered `c50a128` whole and found nothing that the earlier commits do not hold, within the gaps of section 2.
    How sure: certain of what is recorded; of the commit's content, as sure as my patterns allow.
    Before public: no. The run at the pushed commit belongs in the next packet.
