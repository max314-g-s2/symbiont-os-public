T06a companion thread: the check before the push of task/T06a (block P), prepared 2026-11-29, before the session's last commit.

make_t06a.py            derives the template from the T06 thread's block as committed (docs/prompts/T06_prepush_check.md, the
                        fenced block of 39410 bytes, sha256 d211006b817282fcbce67e0c3c43ce1773e0eff0943a3f6f6924312a4f56c4c7): back
                        to a template, then T06a's one addition, the engine's line with the end of its key, searched by its form
                        (api_keys: and four stars, then a character of a key; llama.cpp b12359, tools/server/server-http.cpp
                        line 319) in every new object, path, uncommitted file and the drafted body, not in the archive.
t06_template_back.py.txt the T06 block turned back into a template, before the addition. Filled with T06's own settings and
                        stand-in values it gives the committed T06 block again below its first line, the five values apart
                        (tried 2026-11-29; the first lines equal apart from the digest).
t06a_template.py.txt    the template with the addition, 39442 bytes, 556 lines. The shapes, the scanner's rule and its data
                        are the T06 block's byte for byte (asserted by make_t06a.py); the digest of the patterns is the one
                        the T05 thread tested, caee9da62184a010 (asserted by the filler).
fill_t06a.py            the T06 thread's filler with its docstring changed and nothing else (diff of the code: none).
standin_t06a.py         stand-in homes: clean, planted, kept (the engine's line added in one commit and taken out in a
                        later one), rewritten (the commit with the line rewritten, as the session rewrites its unpushed
                        history). It removes nothing and wants a new out folder.
regress_t06a.sh         the regression. The values file and the filled blocks lie in a private folder outside these
                        records; the outputs kept here were checked to hold none of the five values.
regress_run3/           outputs under Python 3.13.18: clean: RESULT: clean. planted: STOP, 24 hits (every notation of the
                        five values, a host key, three document names, key shapes, the engine's line in a record, in an
                        uncommitted file and in the body), 1 candidate of the scanner's rule. kept: STOP, the engine's line
                        in the blob of the earlier commit. rewritten: clean. Another head, no host key, one host key, no
                        drafted body: each STOP with its named problem. The same eight outcomes under Python 3.12.3 and
                        3.11.18. Not tried: Python 3.14, which the qube's template has (the T06 block ran there).
                        pty_clean_bracketed.out, pty_clean_typed.out: the filled block pasted into an interactive shell on a
                        pseudo-terminal, as a bracketed paste and as typed characters: "the block arrived unchanged: yes" and
                        the file run's lines in both (the typed paste shows one empty line of the terminal's echo).
push_line_template.sh.txt the guarded push line: on a stand-in with a bare repository as its origin it refuses on another
                        head and on another branch and pushes on its own (the test origin was set to take a push from the
                        workspace's shallow clone).
from_t06/               the T06 thread's tools as committed, the base of all of this.
Still to fill when the session stops: the head's full name; the folder of T06a's fetched originals under ~/symbiont-archive;
the blob of .gitleaksignore if the branch changed it; allowances by name if the first run names shapes that are no values.
No identifying preview was built; if the first run stops on shapes, the thread judges them from the places it names.

Added 2026-11-29 after the session's stop report (head ed0dba8ce3c8a897042b6734c9470815b7beb14a, 89 commits ahead of 06fa265,
the drafted body at ~/symbiont-archive/t06a-pr-body.md with 56907 characters; it names three made-up lines of the engine's
form in a test):
- An allowance by name for made-up lines of the engine's form: ALLOWED_ENGK, pairs of path and the characters after the four
  stars. A hit is left out only at its path with its ending; the check prints how many it left out and never a character.
  The filler has one line more than the T06 thread's for it (ENGKS). The template is now 40396 bytes, 568 lines.
- standin_t06a.py has a fifth mode, madeup: a test file with three such lines.
- regress_run5/: the twelve outcomes under Python 3.13.18: the eight of run 3 as before (the planted stand-in names 23 hits
  here and 24 in run 3: its made-up host key's fingerprint sometimes has the shape of a key and sometimes not), and
  madeup_no: STOP, 3 hits in the test's blob; madeup_yes (the three allowed by name): clean, 3 left out; madeup_onemissing:
  STOP, 1 hit; madeup_otherpath (the same endings under another path): STOP, 3 hits. The same twelve under Python 3.12.3 and
  3.11.18. The allowance-filled block pasted on a pseudo-terminal in both ways: arrives unchanged, RESULT: clean, the file
  run's lines.
- preread.sh.txt and preread_for_max_ed0dba8.sh.txt: a read-only listing for Max before the block: the branch and its head,
  the body, the two archive folders' file counts, .gitleaksignore at the base and at the head with its changed entries, and
  the engine's form over every commit of the branch (in Python files with the matched text, in other files the path only).
  Tried on the stand-ins madeup, kept, rewritten and planted. Found by it on the way: the base itself holds two made-up lines
  of that form in installer/tests/test_bench_engine.py (lines 1087 and 1088 at 06fa265).
- The folders under ~/symbiont-archive as Max listed them on 2026-11-29: bench-2026-11-k9-fetched, llama-b12359,
  reference-build-2026-11-18-run2, t03-fetched, t04-fetched, t05-fetched, t06-fetched, t06a-fetched, t06a-look. The block is
  filled with t06a-fetched and reference-build-2026-11-18-run2.

Added 2026-11-29 about 20:15 UTC, after Max's listing on the real branch (head as named, 89 commits, no uncommitted file;
the body 56913 bytes; 331 fetched files; 46 files under documents/; .gitleaksignore 316b531 at the base and at the head; the
engine's form in Python files over every commit: installer/tests/test_bench_engine.py with the ending Zq7x (the base's two
lines) and installer/tests/test_dev_install_t06a.py with the ending AbC1; in other files: none):
- The thread's judgement: both are made-up lines of tests (the first stands on main since T02, the second is the session's
  test of the drop of the key's line); allowed by name: (installer/tests/test_bench_engine.py, Zq7x) and
  (installer/tests/test_dev_install_t06a.py, AbC1).
- standin_t06a.py has a sixth mode, final: the new test with lines ending in AbC1 and the base's test file changed.
- final1_outputs/: on that stand-in, both allowed: clean, 4 left out; only the new test's line allowed: STOP on the base's
  test file; nothing allowed: STOP on both; the block as filled for Max (the real head ed0dba8) on the stand-in: no hit and
  the one problem that the head is not the named one, as it must be there. That exact block pasted on a pseudo-terminal in
  both ways: arrives unchanged, the file run's lines.
- The block as given: <size in the chat only>, 570 lines, plain ASCII, no tab, no trailing space. block_as_given_values_out.txt: the same
  with the five values and the digest taken out, for docs/prompts/T06a_prepush_check.md in the packet.

Added 2026-11-29 about 20:50 UTC, after the block's first run on the real branch (Max's output, about 20:25 UTC):
- The run: the block arrived unchanged; 961 new objects; 3 host keys; none of the five values; no line of the engine's form
  beyond the 42 made-up ones left out by name; no candidate of the scanner's rule; control ok. RESULT: STOP on one kind of
  hit, "the shape of a key x14", in three blobs of the run folder (measure-counts.json first at line 367,
  probe-serve-folders-p0.txt first at line 71, probe-serve-folders.txt first at line 284) and in their three fetched
  originals. The check names no value, so the hits could not be judged from its output.
- The thread's reading, from its own clone at 06fa265 and not from the branch (names_expected_14.txt): the plan's set of
  texts (section 4.8; ../engine/wholetext_set.py) is 76 Markdown files of the base and two diffs, 78 with the session's own
  count of "78 texts under texts/"; the box side keeps them in one folder. Written with two signs for the slash and the dot
  kept, exactly 14 of the 76 names have the shape of a key; with one sign or none 9; with the dot written as a sign too 17
  or 13. The first of the 14 is the 52nd name of the sorted set, and 367 lines over 52 entries is 7.06 lines an entry. Not
  verified: the thread has not seen the tokens.
- What changed in the check (make_t06a.py, its step 3; the template is now 42212 bytes, 593 lines): a token of a key's shape
  that equals a path of the base with its slash written as __, --, _, - or nothing is that file's name. The check derives
  these names from the base's list of paths, leaves such a token out, counts it and prints the base's path. The judgement
  is on the rule and was made before the run: a string that is a function of a path of the base and a fixed sign holds no
  secret. Every other token of that shape stops the check as before, and the check now prints its length and the first 16
  digits of its sha256, never a character, so that a guess can be tried against it without another step of Max's. The
  control proves at every run that a made-up path's two forms have the shape of a key and are derived, and that a name with
  one character changed, with a slash written once, with the dot written as a sign, and a made-up key are not.
  No allowance by digest was added: a list of 14 digests would have been filled from the thread's guess.
- standin_t06a.py has three more modes: names, names_off, finalnames.
- names_run1_outputs/: the fourteen outcomes under Python 3.13.18: the twelve of run 5 as before; names: clean, 5 names
  left out 20 times (four with __, one with --, in two blobs and two originals); names_off: STOP, the name with one
  character changed and the made-up key each named with length and digest (3255e90a2a7dd2ff and 6aec319c4d76ec6d, both
  equal to the thread's own sha256 of the two strings). The same fourteen under Python 3.12.3 and 3.11.18.
- final2_outputs/: the stand-in finalnames. Filled with its own head: clean, 4 lines of the engine's form and 5 names left
  out. The block as filled for Max (the real head ed0dba8): no hit and the one problem that the head is not the named
  one. That exact block pasted on a pseudo-terminal in both ways: arrives unchanged, the file run's lines.
- The second block as given: <size in the chat only>, 595 lines, plain ASCII, no tab, no trailing space, sha256
  <in the chat only>. block2_as_given_values_out.txt: the same with the five
  values and the digest taken out; it replaces block_as_given_values_out.txt (the first block, kept) as the text for
  docs/prompts/T06a_prepush_check.md in the packet.
- Not tried: Python 3.14 for the added lines (the first block ran on the qube's); the real branch.

Added 2026-11-29 about 22:00 UTC, after the block's second run (RESULT: clean, the 14 expected paths, 84 times), Max's push
(task/T06a at ed0dba8 on GitHub, no pull request yet) and the thread's review of the pushed branch:
- What the review found that the check had not: records 213 to 216 of T06a's ledger give the sha256 of the four fetched
  checkpoint logs, the originals with the engine's line with the end of its key, beside committed copies without that line:
  a fingerprint from which the line can be tried (about 106 time stamps times 64^4 endings; 59991 candidates a second on
  one core in Python here, measured with a made-up line; about 8 core-hours). The check never compared a record's digest
  with the committed file.
- What changed in the check (make_t06a.py, its step 4; the template is now 44239 bytes, 627 lines):
  (a) every version of a commands.jsonl under a run folder that is new on the branch is read, and a record's digest that
  neither a new blob of the branch nor a file of the base has is a hit, named by blob, path and first line, never by value;
  a file that a later record wrote anew stays allowed where an earlier commit holds it; the control proves the function on
  made-up records;
  (b) where no head is filled in, the head's name comes from a file the session writes outside the clone
  (~/symbiont-archive/t06a-head.txt, 40 characters); a missing or malformed file and another head are problems; the check
  prints the full name of the head it checked. Reason: R60 has the session rewrite the history, so the head's name is
  known to the session alone, and a block that needs it filled in costs Max one more round with the thread.
  The filler takes HEADFILE for it. The patterns' digest is unchanged (caee9da62184a010).
- standin_t06a.py: the clean branch's ledger now gives the true digests of its two outputs (two made-up ones before, which
  the new rule stops on); two more modes, ledger_off and ledger_hist.
- ledger_run2_outputs/: the twenty outcomes under Python 3.13.18: the fourteen as before; ledger_off: STOP, one hit of the
  new rule at line 3; ledger_hist: clean; the head's name from a file: the right name clean with "checked head:", another
  name, a malformed file and no file each STOP with its problem. The same twenty under Python 3.12.3 and 3.11.18.
- final3_outputs/: the block as filled for Max (no head filled in, the session's file, nothing pushed before in the
  check's sense because the branch is rewritten): on the stand-in finalnames with its head in the file: clean; pasted on a
  pseudo-terminal in both ways: arrives unchanged, the file run's lines. On the branch as GitHub holds it now, in the
  thread's private stand-in home (its archive and host keys made up): STOP on 26 hits, all of the new rule (x4 in each of
  the 26 versions of the ledger from record 213 on; 37 versions read), no problem, no other hit: the rule finds what the
  review found, and nothing in the 11 earlier versions.
- push_line_force_ed0dba8.sh.txt: the guarded push that replaces the pushed branch: it pushes only from task/T06a, only if
  the head is the one in the session's file, and only if GitHub's branch still stands at ed0dba8 (--force-with-lease with
  that name). Tried on a made-up repository with its own origin: another name in the file, no file, another branch: each
  "not pushed"; the remote at another commit: rejected (stale info), exit 1, remote unchanged; the right case: forced update,
  main untouched.
- The third block as given: <size in the chat only>, 629 lines, plain ASCII, no tab, no trailing space, sha256
  <in the chat only>. block3_as_given_values_out.txt: the same with the five
  values and the digest taken out; it replaces block2_as_given_values_out.txt as the text for
  docs/prompts/T06a_prepush_check.md in the packet.
- Not tried: Python 3.14 for the added lines; a force push to GitHub.
- For qc section C in the packet: the comparison of every record's digest with the committed file, as a line of the
  review's commands.

Note of 2026-11-29, before these records were committed: the size and the sha256 of each block as given to Max, with the
five values in, are taken out of this file and stand in the chat only, as the T06 thread kept them: they would let a guess
at a value be tested. The copies with the values taken out (block*_as_given_values_out.txt) carry no such figure.

Note of 2026-11-29 (late), before these records were committed: standin_t06a.py writes its made-up names in parts, each word
broken, so that the check passes over the file in a stand-in home that the file made (review/README.txt, the check over the
packet's own branch, erratum (ad)). Every string it builds is the same as in the runs recorded here: the parser joins
adjacent literals (305 of 306 string constants equal), and the one expression that was split with a plus sign gives the same
49 characters (review_pr/own_text/standin_strings_same.out). The text with the names in one piece is in no commit.

Note of 2026-11-29 (late), the fourth form: make_t06a.py writes the control's five made-up paths in two literals each
(t06a_template.py.txt, 44259 bytes, 627 lines; joined again it is the third form's 44239 bytes, byte for byte). In one piece
each has the shape of a key, and the check stopped on its own block when the thread ran it over these records; an allowance
by digest fails the control (review/README.txt, the check over the packet's own branch, erratum (ae)). In the repository
block2_as_given_values_out.txt and block3_as_given_values_out.txt carry the five pairs too; in the workspace they stand as
given. as_given.py joins the pairs and prints the digests of the texts as given with the values out: block 2, 42844 bytes,
sha256 8b4cabb9b3a9c27cdc057cf2aee86913ed1ceb330c02556f433951144dba1275; block 3, 44853 bytes, sha256
f71ad85481d385bc480b907ecf86f1a0900eccec13ce8c1b4aab08f3605132c0. regress_t06a.sh with the fourth form: review_pr/own_text/
regress_with_parts.out.
