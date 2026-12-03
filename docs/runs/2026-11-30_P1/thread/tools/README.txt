The tools of the first P1 companion thread that hold neither a value nor the earlier name, as they stood in the
thread's workspace on 2026-12-03 (UTC). Each is a Python file with ".txt" added, so that no linter and no test
takes it for code of the product. They are records, and the starting point of the second thread; none is run by
the product, by CI or by a code session.

Checked before the commit, each file: no hit of the five values; every hit of the old build's values file read
with the value masked, and each is an ordinary word of code (the name of a built-in function, a call that reads
the environment, the word for a credential); the earlier name stands in none; gitleaks 8.24.3 finds no leak.

The qube's half (run by Max in the dev qube; it changes nothing but its own values file)
  p1_collect_and_scan.py.txt       the first form: collects the old build's values by kind from the capture
                                   archive of T01 into a values file outside the clone, and searches main's
                                   history for them. sha256 7aa83a12c5c18c6b7a73f30bd0fffcd19d12d4fb7dd76a9b4cbeea24aae41040
  make_v2.py.txt                   makes the second form from the first by guarded replacements
  v2_search_half.py.txt            the search half of the second form: the forms of each kind of value
  p1_collect_and_scan_v2.py.txt    the second form, the one Max ran on 2026-12-02.
                                   sha256 06efd0a58c9d7eb264701bd1b02135cb9d54f00deaeea1fffa869afe7dc71439

The thread's half (run in the thread's clone, with its two private values files)
  scan_main.py.txt                 main's whole history by the fourth form's own patterns: the five values in
                                   their notations, the shapes with nothing allowed, the scanner's generic rule
  check_file.py.txt                one file by value and by shape, as every publication-safe document was checked
  hits_masked.py.txt               where the values hit in one file, each masked by its kind
  redact.py.txt                    a publication-safe document from its original by an ordered list of guarded
                                   operations; the lists of operations stay private, because they hold the old text

Item 5
  correct_name_forms.py.txt        the guarded correction of quick-add 8

Not here, and why
  The values files, the originals, the lists of operations of the redactions, and five makers that hold text of
  the originals or spell the private reference of D146 from parts (the maker and the proof of the planning
  document, the makers of the diagram and of the page of everyday procedures, the script of quick-add 7).
  Three more tools, because each spells a value of the old build in a login form: the collection from originals,
  the search of the history by the private values file, and the reading aid that masks values. The thread had
  first staged them; the search of the whole history at the branch's head named the places, and the commit that
  held them was taken back before any push.
  The detail of the whole-history scan (every hit with its place) stays private too: it holds one of the five
  values in a notation and entries of the private values file. Its counts by kind are in
  ../interim/scan_at_head.txt.

What the tools' own text brings by shape, for the check of a push to the public repository: four type GUIDs of
the GPT, the networks 192.168.122.0 and 172.16.0.0, and the prefixes 2000:: and fc00::. All are public constants
that the collection leaves out by name.
