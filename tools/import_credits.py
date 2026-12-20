#!/usr/bin/env python3
"""
Copy art credits (copyright year and artist) from a credits CSV into cards.yaml.

    python tools/import_credits.py results.csv [--replace] [--dry-run]

The CSV has a row per card: db_uuid, year, credit (Illustrated, Photo, none or
empty) and artist. It is made by the app repository's credits_ocr/settle.py,
which reads the copyright line printed on each card's image. A card that
already has a different credit is left alone and reported unless --replace.
See docs/decisions/0011-art-credits-come-from-the-image.md.
"""

from __future__ import annotations

import argparse
import collections
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cards"))
import cards_yaml  # noqa: E402

YAML = ROOT / "cards" / "cards.yaml"
FIELDS = ("artist", "art_year", "art_photo")


def wanted(row: dict, photo_artists: set[str]) -> dict:
    """The cards.yaml fields one CSV row asks for."""
    artist = row["artist"].strip()
    if row["credit"] == "none" or artist.startswith("("):
        artist = ""  # no artist printed, e.g. "(no artist, NJPW)"
    out = {"art_year": int(row["year"])}
    if artist:
        out["artist"] = artist
        # rows typed by hand have no credit kind: an artist known only for photos took a photo
        if row["credit"] == "Photo" or (not row["credit"] and artist in photo_artists):
            out["art_photo"] = True
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("csv", type=Path)
    ap.add_argument(
        "--replace", action="store_true", help="overwrite credits that differ"
    )
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    rows = list(csv.DictReader(a.csv.open()))
    kinds = collections.defaultdict(set)
    for r in rows:
        if r["credit"]:
            kinds[r["artist"].strip()].add(r["credit"])
    photo_artists = {n for n, k in kinds.items() if k == {"Photo"}}

    cards = cards_yaml.read_yaml(str(YAML))
    by_uuid = {c["db_uuid"]: c for c in cards}
    n = collections.Counter()
    for r in rows:
        c = by_uuid.get(r["db_uuid"])
        if c is None:
            print(f"[MISSING] {r['db_uuid']} {r.get('name', '')}: not in cards.yaml")
            n["missing"] += 1
            continue
        new = wanted(r, photo_artists)
        old = {k: c[k] for k in FIELDS if k in c}
        if old == new:
            n["unchanged"] += 1
            continue
        if old and not a.replace:
            print(f"[KEPT] {c['name']}: has {old}, CSV says {new} (use --replace)")
            n["kept"] += 1
            continue
        for k in FIELDS:
            c.pop(k, None)
        c.update(new)
        n["replaced" if old else "added"] += 1

    print(", ".join(f"{k} {v}" for k, v in sorted(n.items())))
    if n["added"] + n["replaced"] and not a.dry_run:
        cards_yaml.normalize_entries(cards)
        cards_yaml.write_yaml(cards, str(YAML))
    return 1 if n["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
