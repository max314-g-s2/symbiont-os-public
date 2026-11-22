#!/usr/bin/env python3
"""Render every compose template with dummy values and validate it with ``docker compose config``.

This is a CI step (``.github/workflows/lint.yml``; CLAUDE.md: "``docker compose config`` for
compose files").

- **Templates:** ``*.yml.tmpl`` files in a ``compose/`` directory, or with "compose" in their
  name, under ``installer/symbiont_install/templates/``. Also the self-test under
  ``installer/tests/fixtures/compose/``, which proves the step works on its own.
- **Values:** ``installer/tests/fixtures/dummy_values.json``. They are dummy values only, never
  secrets. The stacks' templates of phase 07 (``templates/stack/compose-*.yml.tmpl``, T06) are
  rendered through ``symbiont_install.stacks`` with the made-up instance names below, so that the
  file checked is the file phase 07 writes; the files they name beside themselves (the env files,
  nginx's configuration) get empty stand-ins in the temporary directory.
- Each template is rendered into its own temporary directory, so ``env_file`` and relative paths
  can never resolve against the repository.

``--render-only`` skips docker, for local runs without it.
Exit codes: 0 all valid, 1 a template failed, 2 usage or environment problem.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "installer"))

from symbiont_install import stacks  # noqa: E402
from symbiont_install.templates import TEMPLATE_DIR, TemplateError, render_template  # noqa: E402

TEMPLATE_ROOTS = (
    REPO / "installer" / "symbiont_install" / "templates",
    REPO / "installer" / "tests" / "fixtures" / "compose",
)
DUMMY_VALUES = REPO / "installer" / "tests" / "fixtures" / "dummy_values.json"
STACK_DIR = TEMPLATE_DIR / "stack"
# Made-up instance names for the stacks' templates, with characters compose must keep as they are
# (G38): a dollar sign, quotes, a non-ASCII letter.
EXAMPLE_NAMES = {"vault": 'Example "Vault" $1', "studio": "Exämple Studio"}


def stack_renders(template: Path) -> list[tuple[str, str, list[str]]] | None:
    """(label, text, stand-in names) for a template of phase 07's stacks; None for any other."""
    if template.parent != STACK_DIR:
        return None
    key = template.name.removeprefix("compose-").removesuffix(".yml.tmpl")
    instance = stacks.instances(EXAMPLE_NAMES)[key]
    return [(key, stacks.render_compose(instance), stacks.compose_sidecars(instance))]


def find_templates(roots: tuple[Path, ...] | None = None) -> list[Path]:
    found: list[Path] = []
    for root in roots if roots is not None else TEMPLATE_ROOTS:
        if root.is_dir():
            found.extend(
                p
                for p in sorted(root.rglob("*.yml.tmpl"))
                if p.parent.name == "compose" or "compose" in p.name
            )
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--render-only", action="store_true", help="render, do not run docker")
    parser.add_argument("--values", type=Path, default=DUMMY_VALUES)
    args = parser.parse_args(argv)

    templates = find_templates()
    if not templates:
        print("check-compose: no compose templates found; nothing to check")
        return 0
    try:
        values = json.loads(args.values.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check-compose: cannot read {args.values}: {exc}", file=sys.stderr)
        return 2
    docker = None if args.render_only else shutil.which("docker")
    if not args.render_only and docker is None:
        print("check-compose: docker not found (use --render-only locally)", file=sys.stderr)
        return 2

    failures = 0
    for template in templates:
        name = template.relative_to(REPO)
        try:
            renders = stack_renders(template)
            if renders is None:
                renders = [("", render_template(template, values, comment="#"), [])]
        except (TemplateError, ValueError) as exc:
            print(f"FAIL {name}: {exc}")
            failures += 1
            continue
        for _label, rendered, sidecars in renders:
            failures += check_one(docker, name, template, rendered, sidecars)
    return 1 if failures else 0


def check_one(docker: str | None, name: Path, template: Path, rendered: str, sidecars) -> int:
    with tempfile.TemporaryDirectory(prefix="check-compose-") as tmp:
        out = Path(tmp) / template.name.removesuffix(".tmpl")
        out.write_text(rendered, encoding="utf-8")
        for sidecar in sidecars:
            (Path(tmp) / sidecar).write_text("", encoding="utf-8")
        if docker is None:
            print(f"ok   {name} (rendered only)")
            return 0
        result = subprocess.run(
            [docker, "compose", "-f", str(out), "config", "-q"],
            cwd=tmp,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            print(f"FAIL {name}: docker compose config exited {result.returncode}")
            print(result.stderr.strip() or result.stdout.strip())
            return 1
        print(f"ok   {name}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
