"""Guarded docs patch (template). Copy to docs/patches/apply_docs_<date>_<what>.py, fill EDITS and
APPENDS, and name it in the checklist of the docs pull request. Run from the repository root:

    python docs/patches/apply_docs_<date>_<what>.py

Every edit is guarded: its anchor must occur exactly once in the file as it stands, and no two
anchors of one file may overlap. Every check runs before the first write; on the first failure the
script stops and writes nothing. A second run on a patched tree changes nothing: it reports that
every edit is already applied (an edit that only deletes text cannot be recognized as applied, so a
patch with such an edit stops on the missing anchor instead).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# (path relative to the repository root, exact old text, exact new text, label for messages)
EDITS: list[tuple[str, str, str, str]] = []

# (path relative to the repository root, text appended as a new block at the end of the file).
# The first line of the text is the guard: if the file already holds it, the block is not appended.
APPENDS: list[tuple[str, str]] = []


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    print("nothing written")
    sys.exit(1)


def read(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        fail(f"missing file {relative}")
    return path.read_text(encoding="utf-8")


def plan() -> tuple[dict[str, str], int, int, bool]:
    """Return the new text per file, the counts of edits and appends to apply, and whether the
    tree is already patched."""
    texts: dict[str, str] = {}
    spans: dict[str, list[tuple[int, int, str, str]]] = {}
    already = 0
    for relative, old, new, label in EDITS:
        if not old or old == new:
            fail(f"{label}: empty anchor or no change")
        text = texts.setdefault(relative, read(relative))
        # Already applied: the new text is there and the old text occurs nowhere outside it. The
        # second condition matters when the new text contains the old one (an edit that extends
        # a line).
        if new and new in text and old not in text.replace(new, "\x00"):
            already += 1
            continue
        count = text.count(old)
        if count != 1:
            fail(f"{label}: {count} matches for the anchor in {relative} (expected 1)")
        start = text.index(old)
        spans.setdefault(relative, []).append((start, start + len(old), new, label))

    appended = 0
    append_texts: dict[str, list[str]] = {}
    for relative, block in APPENDS:
        block = block.strip("\n")
        if not block:
            fail(f"append to {relative}: empty block")
        guard = block.split("\n", 1)[0]
        text = texts.setdefault(relative, read(relative))
        if guard in text:
            already += 1
            continue
        append_texts.setdefault(relative, []).append(block)
        appended += 1

    total = len(EDITS) + len(APPENDS)
    applied = sum(len(items) for items in spans.values())
    if already and (applied or appended):
        fail(f"the tree is partly patched: {already} of {total} items are already applied")
    if already == total and total > 0:
        return {}, 0, 0, True

    result: dict[str, str] = {}
    for relative, text in texts.items():
        items = sorted(spans.get(relative, []))
        for (_, end_a, _, label_a), (start_b, _, _, label_b) in zip(items, items[1:], strict=False):
            if start_b < end_a:
                fail(f"{label_a} and {label_b}: anchors overlap in {relative}")
        for start, end, new, _ in reversed(items):
            text = text[:start] + new + text[end:]
        for block in append_texts.get(relative, []):
            text = text.rstrip("\n") + "\n\n" + block + "\n"
        result[relative] = text
    return result, applied, appended, False


def main() -> int:
    result, applied, appended, already = plan()
    if already:
        print("nothing to do: every edit is already applied")
        return 0
    for relative, text in result.items():
        with open(ROOT / relative, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    print(
        f"applied {applied} of {len(EDITS)} edits; appended {appended} section(s); "
        "nothing else written"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
