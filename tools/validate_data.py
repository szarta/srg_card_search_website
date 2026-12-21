#!/usr/bin/env python3
"""Card data and image validation report: things for a person to fix by hand.

Nothing here changes data. Each check lists what's wrong and where, so the fix
(rescan an image, correct cards.yaml) can be made at the
source. Run with `invoke validate`; `--out FILE` also writes the report as
Markdown.

Checks
  images     cards with no fullsize, thumbnail or mobile image
  capitals   card names with a word that doesn't start with a capital (the app
             sorts by exact name, so "the" and "The" sort apart); exceptions
             in NAME_CASE_OK / WORD_CASE_OK
  relations  related_cards / related_finishes / alt_art_of pointing at uuids
             not in the data
  finishes   single competitors missing a #28 Strike, #29 Grapple or
             #30 Submission finish, or with a finish of the wrong number/type
  divisions  single competitors with no division, or a division that isn't
             one of the known ones (division formats on decks.get-diced need it)
  stats      competitors whose six stats aren't one each of 5-10 (singles),
             10-20 by twos (Tornado: doubled) or 15-30 by threes (Trios: tripled)
  fields     main deck cards missing deck number, attack type or play order;
             competitors missing a stat; fields set on types that don't have them

Exit status is 0 even with findings (it's a report, not a gate); 2 on errors
reading the data.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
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
# Each competitor's six stats are one each of 5-10, times the team size.
STAT_SCALE = {
    "SingleCompetitorCard": 1,
    "TornadoCompetitorCard": 2,
    "TrioCompetitorCard": 3,
}
DIVISIONS = (
    "World Championship",
    "Underworld",
    "Global",
    "Intergalactic",
    "United States",
    "Hardcore",
    "Old School",
    "Super Lucha",
)


def check_images(cards, images: Path):
    out = []
    for c in cards:
        u = c["db_uuid"]
        missing = [
            kind
            for kind in ("fullsize", "thumbnails", "mobile")
            if not (images / kind / u[:2] / f"{u}.webp").exists()
        ]
        if missing:
            out.append((c, f"no {', '.join(missing)} image"))
    return out


# Kept lower-case on purpose (Brandon, 2026-12-13): styled names, and in any
# name foreign-language small words and shortened words.
NAME_CASE_OK = {
    "xROYCE (V1)",
    "xROYCE (V2)",
    "xHidden Threatx",
    "ō-Yoroi",
    "Anika al'Namira",
}
WORD_CASE_OK = {
    "de",
    "del",
    "los",
    "las",
    "la",
    "y",
    "por",
    "más",
    "du",
    "di",
    "von",
    "no",
    "ni",
    "'em",
    "em'",
    "'n",
    "n",
}


def _cap_word(w: str) -> str:
    """Capitalise a word that starts with a lower-case letter, after any
    opening bracket or quote ("(power)" -> "(Power)", "of" -> "Of"). Words
    starting with a digit or symbol ("7th", "$tretch") are left alone."""
    i = len(w) - len(w.lstrip("(\"'\u201c\u2018\u00a1\u00bf"))
    if i < len(w) and w[i].islower():
        return w[:i] + w[i].upper() + w[i + 1 :]
    return w


def check_capitals(cards):
    out = []
    for c in cards:
        name = c["name"]
        if name in NAME_CASE_OK:
            continue
        words = name.split(" ")
        fixed = [w if w in WORD_CASE_OK else _cap_word(w) for w in words]
        if fixed != words:
            low = [w for w, f in zip(words, fixed) if w != f]
            out.append(
                (
                    c,
                    f'lower-case {", ".join(repr(w) for w in low)} → "{" ".join(fixed)}"',
                )
            )
    return out


def check_relations(cards, by_uuid):
    out = []
    for c in cards:
        for key in ("related_cards", "related_finishes", "alt_art_of"):
            refs = c.get(key) or []
            refs = [refs] if isinstance(refs, str) else refs
            gone = [u for u in refs if u not in by_uuid]
            if gone:
                out.append(
                    (c, f"{key}: {len(gone)} unknown uuid(s) {', '.join(gone[:3])}")
                )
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
                out.append(
                    (
                        c,
                        f"finish '{f['name']}' is #{n} {atk or 'no attack type'}, "
                        "expected #28 Strike, #29 Grapple or #30 Submission",
                    )
                )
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
            out.append(
                (c, f"unknown division '{d}' (expected one of: {', '.join(DIVISIONS)})")
            )
    return out


def check_stats(cards):
    """Stat lines that break the 5-10 rule. Cards missing a stat are left to
    check_fields."""
    out = []
    for c in cards:
        k = STAT_SCALE.get(c["card_type"])
        if not k or any(c.get(st) is None for st in STATS):
            continue
        want = [v * k for v in range(10, 4, -1)]
        try:
            line = [int(c[st]) for st in STATS]
        except (TypeError, ValueError):
            out.append((c, "a stat isn't a number"))
            continue
        if sorted(line, reverse=True) != want:
            got = ", ".join(f"{st} {c[st]}" for st in STATS)
            out.append(
                (
                    c,
                    f"stats are {got}; expected one each of {', '.join(map(str, want))}",
                )
            )
    return out


# Iku Zo classes (archetypes): a competitor's 10 and 9, or a gimmick that names the class
CLASSES = ("Assassin", "Cyber", "Goliath", "Gunslinger", "Summoner", "Warrior")


def class_problem(c):
    """Turning Point cards have one of the classes; no other card has one."""
    cls, tp = c.get("class"), c["card_type"] == "TurningPointCard"
    if tp and cls not in CLASSES:
        return f"class {cls!r}: expected one of {', '.join(CLASSES)}"
    if cls and not tp:
        return "has a class, which only Turning Point cards have"
    return None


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
                out.append(
                    (c, f"has {', '.join(extra)}, which only Main Deck cards have")
                )
        if t in COMPETITOR_TYPES:
            missing = [s for s in STATS if c.get(s) is None]
            if missing:
                out.append((c, f"missing stat(s) {', '.join(missing)}"))
        if problem := class_problem(c):
            out.append((c, problem))
        if c.get("requirements") and t not in SKILL_REQ_TYPES:
            out.append(
                (
                    c,
                    "has skill requirements, which only Main Deck and Entrance cards have",
                )
            )
    return out


def card_line(c, slugs, what):
    label = TYPE_LABELS.get(c["card_type"], c["card_type"])
    return (
        f"- **{c['name']}** ({label}) — {what}  \n"
        f"  https://get-diced.com/card/{slugs[c['db_uuid']]} · `{c['db_uuid']}`"
    )


# (name for --only, report title, what to do, check(cards, by_uuid, images))
CHECKS = [
    (
        "images",
        "Missing images",
        "Scan or convert these (fullsize, thumbnail and mobile are made together by tools/convert_images.py).",
        lambda cards, by_uuid, images: check_images(cards, images),
    ),
    (
        "capitals",
        "Card name capitals",
        "Capitalise each word (Brandon, 2026-12-13); exceptions are NAME_CASE_OK / WORD_CASE_OK in this script.",
        lambda cards, by_uuid, images: check_capitals(cards),
    ),
    (
        "relations",
        "Broken related cards",
        "Relations to cards that are no longer in cards.yaml.",
        lambda cards, by_uuid, images: check_relations(cards, by_uuid),
    ),
    (
        "finishes",
        "Single competitor finishes",
        "Each needs at least one #28 Strike, #29 Grapple and #30 Submission finish linked (alternates are fine).",
        lambda cards, by_uuid, images: check_finishes(cards, by_uuid),
    ),
    (
        "divisions",
        "Competitor divisions",
        "Set `division` in cards.yaml to one of: " + ", ".join(DIVISIONS) + ".",
        lambda cards, by_uuid, images: check_divisions(cards),
    ),
    (
        "stats",
        "Competitor stat lines",
        "Each competitor's six stats are one each of 10, 9, 8, 7, 6, 5 (Tornado: doubled; Trios: tripled).",
        lambda cards, by_uuid, images: check_stats(cards),
    ),
    (
        "fields",
        "Card fields",
        "Missing fields, or fields on a card type that doesn't have them.",
        lambda cards, by_uuid, images: check_fields(cards),
    ),
]


def render(cards: list[dict], sections: list[tuple[str, str, list[str]]]) -> str:
    total = sum(len(lines) for _, _, lines in sections)
    report = [
        f"# Card data validation\n\n{len(cards):,} cards checked; {total} finding(s).\n"
    ]
    for title, help_, lines in sections:
        report.append(f"## {title} ({len(lines)})\n\n_{help_}_\n")
        report.append("\n".join(lines) if lines else "None.")
        report.append("")
    return "\n".join(report) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cards", type=Path, default=ROOT / "cards/cards.yaml")
    ap.add_argument("--images", type=Path, default=ROOT / "cards/images")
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

    sections = [
        (
            title,
            help_,
            [card_line(c, slugs, w) for c, w in check(cards, by_uuid, args.images)],
        )
        for name, title, help_, check in CHECKS
        if only is None or name in only
    ]
    text = render(cards, sections)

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
