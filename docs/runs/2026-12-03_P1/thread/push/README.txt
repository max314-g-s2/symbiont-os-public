Second P1 companion thread: the first push to the public repository (item 9 of docs/handoffs/handoff_2026-11-30_P1.md),
2026-12-03 (UTC). max314-g-s2/symbiont-os-public was created as a private repository (D152) and holds main at c50a128, the
squash merge of PR #36. No file here holds one of the five values of the chat.

  steps_as_given.md            the steps for Max, each with its expected output, without the digest of the check file.
  max_first_push_terminal.txt  Max's terminal text of steps 1, 2 and 4 to 8, as he pasted it, with one change: in the command
                               line of step 6 the digest of the check file is replaced by a note in angle brackets.
  max_run3.out                 the check's output in that text, alone: the second form (abc7cf3269959116) at c50a128 with
                               nothing as the base, in the qube under Python 3.14.10. RESULT: clean. 37 commits, 3309 objects.
  standin_first_push.out       the thread's run of the same file on its stand-in of main at c50a128, before Max's. The two
                               outputs are equal line for line except five lines that carry the counts of Max's own files:
                               the values file (3 lines), one count of a place in commit 1e12e94, and the line of D142.
  max_description_step.txt     Max's terminal text of the step that set the description and switched Wiki and Projects off.
  rest_read.txt                the thread's own read of the new repository over REST and in a clone of its own: one ref,
                               refs/heads/main at c50a128; the tree, the 37 commits and the 3309 objects of the private main.

Every later push repeats the fetch, the check and the push line; its run of the check is filed with that push.

  quickadd2_patch.py.txt       the guarded patch of this quick-add: one line of .github/ISSUE_TEMPLATE/config.yml (D159), two
                               lines of SECURITY.md, eight rows of docs/reference.md, D156 to D160 and C27. Every anchor must
                               match exactly once, or nothing is written.
