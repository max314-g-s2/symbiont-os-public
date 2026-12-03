Second P1 companion thread: the check for a push to the public repository (item 7 of docs/handoffs/handoff_2026-11-30_P1.md),
made on 2026-12-03 (UTC) at main 6110f97. The document for Max is docs/prompts/P1_public_push_check.md. This folder holds how
the check was made, what was read before anything was allowed, and how it was tested. Each tool is a Python or shell file with
".txt" added, so that no linter and no test takes it for code of the product; none is run by the product, by CI or by a code
session. No file here holds one of the five values of the chat: the last step of every copy into this folder was the search of
values_absent.py over all of its files.

How the check is made
  make_public.py.txt          derives the template from the fourth form's (../../../2026-11-24_T06a/thread/p/t06a_template.py.txt,
                              44259 bytes, 627 lines, sha256 936b8886...1d2f) by 8 replacements that each must match once and 5
                              cuts between two anchors, each proven by the digest of what it removes. The forms in which a value
                              of the capture archive is searched are lines 156 to 213 of the qube's block of P1 in its second form
                              (../../../2026-11-30_P1/thread/tools/p1_collect_and_scan_v2.py.txt, sha256 06efd0a5...1439), 42 lines
                              taken by line, their digest 3f8971053b80c29d asserted, one function renamed. It asserts that the
                              shapes, the scanner's rule and its data are the fourth form's.
  public_template.py.txt      the template, 55711 bytes, 765 lines.
  allowances_reading.tsv      every token that is allowed by its shape: kind, token, places in main's history, files, what it is.
                              70 rows. Made by make_reading.py.txt from the reading aid's detail and the thread's judgement of each
                              token, which stands in that script; it stops on a token without a judgement and on a judgement
                              without a token.
  public_params.json          the other parameters: the remote's name, the folder of the capture archive, the number of host keys,
                              the blob of .gitleaksignore, the default subnets, the two made-up lines of the engine's form, the one
                              digest of a ledger, the five places of a value.
  fill_public.py.txt          fills the template and wraps it; asserts the digest of the patterns, caee9da62184a010.
  public_body.py.txt          the body, which holds no value: 57691 bytes, 765 lines, sha256
                              abc7cf3269959116f36682c49ec832fa59eec56cf39435f135f092a486e81d59. It is the second body: the
                              first, d93670969ff023e2..., is the one of Max's first run and had no list of allowed names.
  public_block_values_out.txt the block with the six fields of its first line in angle brackets, as the document carries it.
  push_line_template.sh.txt   the push line before the body's 16 digits are put in.
  names_blocks.py.txt         makes the two blocks for a stop on a name under documents/ from the body's own rule for the
                              forms of a name: names_look.sh.txt and names_allow.sh.txt, with the field @TEXT@ for the text of
                              main that the name met.
  make_doc.py.txt, doc_template.txt, tests_section.txt
                              write the document from its text and from the files that hold its numbers.

What was read before anything was allowed
  read_history.py.txt         the reading aid: main's whole history by the fourth form's own patterns, with nothing allowed and no
                              base, with the ledger rule. Unlike the check it prints the tokens it finds by shape.
  history_scan.txt            its output at 6110f97: 36 commits, 446 trees, 2770 blobs. The five values: no object in any notation
                              but one, the message of commit 1e12e94 (D138), one match of one notation on line 287. The engine's
                              form: 7 made-up lines in 3 objects. By shape: 20 UUIDs, 11 hardware addresses, 3 key fingerprints, 3
                              IPv6 addresses, 2 tokens in route notation, 24 dotted tokens, 24 tokens of a key's shape. The ledgers:
                              6 versions read, one with a digest that no blob has. The scanner's rule: 0 candidates, 14 ignored.
                              Its detail (every token with every place) stays in the thread's private folder, as the first
                              thread's did.
  The reading of each token is the last column of the table. The first thread had read each kind at 9576124 and at c5160dd
  (../../../2026-11-30_P1/thread/interim/scan_at_head.txt); the distinct counts are the same at 6110f97.
  Note on two tokens of the vulkaninfo record of T02's benchmark (docs/benchmarks/2026-11-k9/2026-11-18_run-vulkaninfo.txt),
  the lines deviceUUID and driverUUID. By Mesa's source, src/intel/common/intel_uuid.c, the device identifier is a structure
  of the vendor, the device, the revision and the position on the PCI bus, and the driver identifier is a SHA-1 over the package
  version and the git revision of the Mesa build. So the first is the same on every unit of the model and the second on every
  machine with that Mesa package; neither names this box. How it was read, on 2026-12-03: in the excerpts that a web search
  returned from two mirrors of Mesa's repository (fuchsia.googlesource.com, third_party/mesa, main, the file itself; and
  android.googlesource.com, platform/external/mesa3d, commit 6a44bda, "intel/uuid: use git-sha1/package for the driver UUID"),
  not in the whole file and not at gitlab.freedesktop.org. The token of the record agrees with the structure: 8086, 7d55, a
  revision, and the position 00:02.0.
  ledger_t05_proof.py.txt, ledger_t05_proof.out
                              the one hit of the ledger rule: records 72 and 73 of docs/runs/2026-11-21_T05/commands.jsonl give
                              the digest of an earlier measurements.txt, written twice before the session's commit d643aff added
                              the base's last pass to the report. Proven: it is the committed file without its line 26. A text
                              that follows from a committed file holds nothing that the file does not hold; allowed by name. No
                              form of the check had read the ledgers of T03 to T06 by this rule (the fourth form read one branch).

How it was tested
  standin_public.py.txt       builds a stand-in home. Its made-up values stand in parts; the values that it needs from main's own
                              text it reads at run time at the places the first thread's reading names, and spells none.
  regress_public.sh.txt       the 25 cases. regress_py311.out, regress_py312.out, regress_py313.out, regress_py314.out: its
                              summaries under Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6. They agree but for the number that the
                              planted host key gets among the three that each stand-in makes on the spot.
  real_unlisted.out, real_listed.out, real_clean.out, real_nothing.out, planted.out, base_clean.out
                              six outputs of the run under 3.14.6, whole.
  pty_bracketed.out, pty_typed.out
                              the block as given pasted into an interactive shell on a pseudo-terminal, with the T06 thread's tool
                              (../../../2026-11-24_T06a/thread/p/from_t06/pty_paste_full.py.txt).
  own_text_base.out, own_text_whole.out
                              the check over the commit that adds this folder and the document: with 6110f97 as the base, and over
                              the whole history with no base, which is what the first push sends.
  push_line_test.sh.txt, push_line_test.out
                              the push line and the remote's setup on stand-in repositories.
  values_absent.py.txt        says whether a text holds one of the five values; it reads them from a file of the private folder.
  The stand-in homes, the values file of the five and every block as given lie in the thread's private folder and end with the
  thread. The size and the digest of a block as given stand nowhere: it holds the five values.

The first run in the qube, 2026-12-03 (max_run1.out: the check's output as Max's terminal showed it, first form, at 6110f97)
  RESULT: STOP on one kind, a name under documents/ of the capture archive, in 11 hit lines; no problem, no candidate, no
  other hit. The qube's python3 3.14.10 ran it; his values file gave 77 values of 10 kinds, which hit nowhere but at the places
  allowed by name; the rule of D142 left out 1 pattern 9 times, as the first thread's reading had it.
  The thread's reading of the 11 places in its clone: they are the five places of main that hold the file name of the
  publication-safe security and logging guide, which the first thread added on 2026-12-03, after the names were last searched
  on 2026-12-02: the file's path, the line of the decision log that names it (8 versions of that file), two lines of the record
  of quick-add 4, and the message of commit e3a86b7. Tried in the clone against the whole history: that file name whole, and its
  words followed by its ending as one more word, each give those 11 lines and no other; its four words alone give 24. So the
  name carries those words and that ending, in that order, and then more.
  Max looked at the file in the qube with the look block and ruled in a dialog: it is the reference build's own guide, a copy
  kept in its knowledge base, and the records may say so (D155). The check gained the list of allowed names in the qube; the
  stand-ins gained a name of that form; real_unlisted.out gives the 11 hit lines of his run, object for object.

The second run in the qube, 2026-12-03 (max_run2.out: the second form, at 6110f97)
  After the allow block, which printed "names that meet the text: 1; entries written: 1; entries in the list now: 1":
  RESULT: clean. The list leaves out 1 name 12 times, at the 11 places of the first run's hit lines and at no other. Apart
  from the form's digest every other line is the first run's, and apart from the counts of the values file and of the names
  every line is that of the stand-in's clean run (real_clean.out). make_doc.py.txt asserts the first of these.

Not tried, not verified
  GitHub as the remote of the push line.

Seen on the way and put to Max on 2026-12-03, before the pull request with this folder was merged; his ruling is D150
  The records of the first thread at the head name the line of main at which a user name of the capture archive's values file
  stands (../../../2026-11-30_P1/thread/interim/qube_run_2026-12-02_reading.txt, scan_at_head.txt beside it, and the expectations
  of 2026-12-03), and a line of docs/decision_log.md gives that name's length. Whoever reads the line knows the name. This
  check allows that line by its kind, its path and the digest of the line, and prints the place among what it left out, so it
  says the same. The Project's rule keeps the user names of the reference build out of what is published. Max, in the dialog of
  2026-12-03, with the two ways and their costs before him: "Accept it (Recommended)". Nothing is rewritten (D150).

Errata of this thread, so far
  (a) Its first stand-in gave a document of the capture archive a name that every repository holds, and a made-up address that
      the stand-ins of T06 and T06a had planted before. The first run on the real history stopped on both. Impact: two runs in
      the workspace; no record held them.
  (b) The first draft of the table of tokens spelled one private range without its length, which is a notation of the
      router-side network. The check stopped on the table in the test over its own text. Impact: nothing left the workspace;
      the table writes three ranges as their source does, and the filler takes the length off before it computes a digest.
  (c) The control that the thread added for the forms of a capture value held one made-up address outside the documentation
      ranges. In a run folder a dotted token is not read by shape, so the test over this folder's files passed; in the
      document under docs/prompts/ it is read, and the check stopped on its own document in the first run over the branch.
      Impact: one more round of the regression under the four Python versions; the commit with that body never left the
      workspace. The sample is now of a documentation range, and the body's digest in this folder is the later one.
  On the documents it worked from: the handoff of 2026-12-03 says of commit 1e12e94 "in two notations of one of the five
  values". Measured: one match of one notation, the router-side network as /proc/net/route prints it. The second token of that
  line is an address in the same notation that is none of the five; by the first thread's reading the capture archive's values
  file holds it. The expectations of 2026-12-03 name no digest of a ledger among what is to be allowed: the ledger rule over
  the whole history is new with this form, and it finds one.
