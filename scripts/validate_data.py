#!/usr/bin/env python3
"""Card data and image validation report: things for a person to fix by hand.

Nothing here changes data. Each check lists what's wrong and where, so the fix
(rescan an image, correct cards.yaml, edit an article) can be made at the
source. Run with `invoke validate`; `--out FILE` also writes the report as
Markdown.

Checks
  images     cards with no fullsize, thumbnail or mobile image
  articles   names in deck articles that match no card (shown as "image
             unavailable" or plain text on the site)
  relations  related_cards / related_finishes pointing at uuids not in the data
  finishes   single competitors missing a #28 Strike, #29 Grapple or
             #30 Submission finish, or with a finish of the wrong number/type
  divisions  single competitors with no division, or a division that isn't
             one of the known ones (division formats on decks.get-diced need it)
  fields     main deck cards missing deck number, attack type or play order;
             competitors missing a stat; fields set on types that don't have them

Exit status is 0 even with findings (it's a report, not a gate); 2 on errors
reading the data.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "static_build"))
from build import (  # noqa: E402
    COMPETITOR_TYPES,
    STATS,
    TYPE_LABELS,
    assign_slugs,
    load_cards,
)

FINISH_SET = {28: "Strike", 29: "Grapple", 30: "Submission"}
MAIN_ONLY = ("deck_card_number", "atk_type", "play_order")
SKILL_REQ_TYPES = {"MainDeckCard", "EntranceCard"}
DIVISIONS = ("World Championship", "Underworld", "Global", "Intergalactic",
             "United States", "Hardcore", "Old School", "Super Lucha")


def norm(s: str) -> str:
    """frontend/src/lib/cardIndex.js normalizeForMatching (deck fences)."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", (s or "").lower())).strip()


def slug_of(s: str) -> str:
    """cardIndex.js findCardByName's slug form ([[Name]] / [[[Name]]])."""
    return re.sub(r"(^-|-$)", "", re.sub(r"[^a-z0-9]+", "-", s.lower()))


def check_images(cards, images: Path):
    out = []
    for c in cards:
        u = c["db_uuid"]
        missing = [kind for kind in ("fullsize", "thumbnails", "mobile")
                   if not (images / kind / u[:2] / f"{u}.webp").exists()]
        if missing:
            out.append((c, f"no {', '.join(missing)} image"))
    return out


def check_articles(cards, slugs, articles: Path):
    by_norm = defaultdict(list)
    by_lower = {}
    by_slug = {}
    for c in cards:
        by_norm[norm(c["name"])].append(c)
        by_lower.setdefault(c["name"].lower(), c)
        by_slug[slugs[c["db_uuid"]]] = c
    names = sorted({c["name"] for c in cards})
    lower = {n.lower(): n for n in names}

    def hint(name):
        # Closest card names, e.g. a renamed card or its (V2)
        starts = [n for n in names if n.lower().startswith(name.lower() + " (")]
        close = difflib.get_close_matches(name.lower(), list(lower), n=3, cutoff=0.75)
        got = list(dict.fromkeys(starts + [lower[c] for c in close]))[:3]
        return f"; closest: {', '.join(got)}" if got else ""

    out = []
    for md in sorted(articles.glob("*.md")):
        text = md.read_text()
        # [[[Name]]] images and [[Name]] links: slug, then exact name
        for m in re.finditer(r"\[\[\[([^\]]+)\]\]\]|\[\[([^\]]+)\]\]", text):
            name = (m.group(1) or m.group(2)).strip()
            if not (by_slug.get(slug_of(name)) or by_lower.get(name.lower())):
                kind = "image" if m.group(1) else "link"
                out.append((md.name, name, f"[[{kind}]] matches no card{hint(name)}"))
        # ```deck fences: one name per line, normalized match
        for fence in re.finditer(r"```deck\s*\n(.*?)(?:```|\Z)", text, re.S):
            lines = [ln.strip() for ln in fence.group(1).splitlines()]
            lines = [re.sub(r"^[-*]\s+", "", ln) for ln in lines if ln]
            if lines and re.match(r"^title\s*:", lines[0], re.I):
                lines = lines[1:]
            for name in lines:
                if name.startswith("#"):
                    continue
                if not by_norm.get(norm(name)):
                    out.append((md.name, name, f"deck list name matches no card{hint(name)}"))
    return out


def check_relations(cards, by_uuid):
    out = []
    for c in cards:
        for key in ("related_cards", "related_finishes"):
            gone = [u for u in (c.get(key) or []) if u not in by_uuid]
            if gone:
                out.append((c, f"{key}: {len(gone)} unknown uuid(s) {', '.join(gone[:3])}"))
    return out


def check_finishes(cards, by_uuid):
    """Single competitors need at least one finish for each of #28 Strike,
    #29 Grapple and #30 Submission. More than one per number is normal
    (alternative and logoless finishes)."""
    out = []
    for c in cards:
        if c["card_type"] != "SingleCompetitorCard":
            continue
        fins = [by_uuid[u] for u in (c.get("related_finishes") or []) if u in by_uuid]
        if not fins:
            out.append((c, "no finishes linked"))
            continue
        nums = {f.get("deck_card_number") for f in fins}
        gaps = [f"#{n} {a}" for n, a in FINISH_SET.items() if n not in nums]
        if gaps:
            out.append((c, f"no {' or '.join(gaps)} finish linked"))
        for f in fins:
            n, atk = f.get("deck_card_number"), f.get("atk_type")
            if FINISH_SET.get(n) != atk:
                out.append((c, f"finish '{f['name']}' is #{n} {atk or 'no attack type'}, "
                               "expected #28 Strike, #29 Grapple or #30 Submission"))
    return out


def check_divisions(cards):
    """Single competitors need a division (deck formats and the public deck
    library filter by it). Tornado and Trios competitors have none."""
    out = []
    for c in cards:
        if c["card_type"] not in COMPETITOR_TYPES:
            continue
        d = c.get("division")
        if c["card_type"] == "SingleCompetitorCard" and not d:
            out.append((c, "no division"))
        elif d and d not in DIVISIONS:
            out.append((c, f"unknown division '{d}' (expected one of: {', '.join(DIVISIONS)})"))
    return out


def check_fields(cards):
    out = []
    for c in cards:
        t = c["card_type"]
        if t == "MainDeckCard":
            missing = [k for k in MAIN_ONLY if c.get(k) in (None, "")]
            if missing:
                out.append((c, f"missing {', '.join(missing)}"))
        else:
            extra = [k for k in MAIN_ONLY if c.get(k) not in (None, "")]
            if extra:
                out.append((c, f"has {', '.join(extra)}, which only Main Deck cards have"))
        if t in COMPETITOR_TYPES:
            missing = [s for s in STATS if c.get(s) is None]
            if missing:
                out.append((c, f"missing stat(s) {', '.join(missing)}"))
        if c.get("requirements") and t not in SKILL_REQ_TYPES:
            out.append((c, "has skill requirements, which only Main Deck and Entrance cards have"))
    return out


def card_line(c, slugs, what):
    label = TYPE_LABELS.get(c["card_type"], c["card_type"])
    return (f"- **{c['name']}** ({label}) — {what}  \n"
            f"  https://get-diced.com/card/{slugs[c['db_uuid']]} · `{c['db_uuid']}`")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cards", type=Path, default=ROOT / "backend/app/cards.yaml")
    ap.add_argument("--images", type=Path, default=ROOT / "backend/app/images")
    ap.add_argument("--articles", type=Path, default=ROOT / "frontend/public/articles")
    ap.add_argument("--only", help="comma-separated checks to run (default: all)")
    ap.add_argument("--out", type=Path, help="also write the report here (Markdown)")
    args = ap.parse_args()

    try:
        cards = load_cards(args.cards)
    except Exception as e:  # noqa: BLE001
        print(f"error reading {args.cards}: {e}", file=sys.stderr)
        return 2
    by_uuid = {c["db_uuid"]: c for c in cards}
    slugs = assign_slugs(cards)
    only = set(args.only.split(",")) if args.only else None
    want = lambda name: only is None or name in only  # noqa: E731

    sections = []  # (title, help, lines)
    if want("images"):
        found = check_images(cards, args.images)
        sections.append(("Missing images", "Scan or convert these (fullsize, thumbnail and mobile are made together by helpers/convert_images.py).",
                         [card_line(c, slugs, w) for c, w in found]))
    if want("articles"):
        found = check_articles(cards, slugs, args.articles)
        sections.append(("Article names that match no card", "Fix the spelling in the article, or the card was renamed/removed.",
                         [f"- `{f}`: **{n}** — {w}" for f, n, w in found]))
    if want("relations"):
        found = check_relations(cards, by_uuid)
        sections.append(("Broken related cards", "Relations to cards that are no longer in cards.yaml.",
                         [card_line(c, slugs, w) for c, w in found]))
    if want("finishes"):
        found = check_finishes(cards, by_uuid)
        sections.append(("Single competitor finishes", "Each needs at least one #28 Strike, #29 Grapple and #30 Submission finish linked (alternates are fine).",
                         [card_line(c, slugs, w) for c, w in found]))
    if want("divisions"):
        found = check_divisions(cards)
        sections.append(("Competitor divisions", "Set `division` in cards.yaml to one of: " + ", ".join(DIVISIONS) + ".",
                         [card_line(c, slugs, w) for c, w in found]))
    if want("fields"):
        found = check_fields(cards)
        sections.append(("Card fields", "Missing fields, or fields on a card type that doesn't have them.",
                         [card_line(c, slugs, w) for c, w in found]))

    total = sum(len(lines) for _, _, lines in sections)
    report = [f"# Card data validation\n\n{len(cards):,} cards checked; {total} finding(s).\n"]
    for title, help_, lines in sections:
        report.append(f"## {title} ({len(lines)})\n\n_{help_}_\n")
        report.append("\n".join(lines) if lines else "None.")
        report.append("")
    text = "\n".join(report) + "\n"

    # Terminal: counts first, details below
    for title, _, lines in sections:
        print(f"{len(lines):5}  {title}")
    print()
    print(text)
    if args.out:
        args.out.write_text(text)
        print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
