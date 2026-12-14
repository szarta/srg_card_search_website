#!/usr/bin/env python3
"""Check that relative links between Markdown files resolve.

Every tracked *.md outside reference/ and docs/archive/ (records of the past,
whose links describe the tree as it was) is checked:

  [text](path)          the file or folder exists
  [text](path#anchor)   and, for a .md target, it has a heading with that slug
  [text](#anchor)       a heading in the same file

External links (http:, https:, mailto:) are not fetched. Exit status 1 when
any link is broken. `--root DIR` checks another repository (the decks repo
uses this script too).
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # --root replaces it
SKIP = ("reference/", "docs/archive/")
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
FENCE = re.compile(r"^(```|~~~)")


def tracked_markdown() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [ROOT / p for p in out.split() if not p.startswith(SKIP)]


def slug(heading: str) -> str:
    """GitHub's heading anchor: lower-case, drop punctuation, spaces to hyphens."""
    h = re.sub(r"[`*_]", "", heading.strip().lower())
    h = re.sub(r"[^\w\- ]", "", h)
    return h.replace(" ", "-")


def prose_lines(path: Path) -> list[tuple[int, str]]:
    lines, fenced = [], False
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if FENCE.match(line.strip()):
            fenced = not fenced
        elif not fenced and not line.startswith("    "):
            lines.append((n, line))
    return lines


def anchors(path: Path) -> set[str]:
    return {
        slug(line.lstrip("#")) for _, line in prose_lines(path) if line.startswith("#")
    }


def broken_links(path: Path) -> list[str]:
    bad = []
    for n, line in prose_lines(path):
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            if re.match(r"^[a-z]+:", target):
                continue
            file_part, _, anchor = target.partition("#")
            dest = (path.parent / file_part).resolve() if file_part else path
            where = f"{path.relative_to(ROOT)}:{n}: {target}"
            if not dest.exists():
                bad.append(f"{where} (no such file)")
            elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                bad.append(f"{where} (no heading #{anchor})")
    return bad


def main() -> int:
    global ROOT
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT, help="repository to check")
    ROOT = ap.parse_args().root.resolve()
    files = tracked_markdown()
    bad = [b for f in files for b in broken_links(f)]
    for b in bad:
        print(b)
    print(f"{len(files)} Markdown files, {len(bad)} broken links")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
