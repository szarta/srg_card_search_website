#!/usr/bin/env python3
"""
Add one main deck card to cards.yaml, with its image.

    python tools/add_card.py --name "Powerbomb" --number 23 --attack Grapple \\
        --order Followup --text 'Draw 1 card.' --image scan.png [--stop] [--dry-run]

Everything is checked before anything is written. The image goes to the new
card's own db_uuid, so no other card's image can be touched. Commit the result.
See docs/procedures/update-cards.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "cards"), str(ROOT / "tools")]
import cards_yaml  # noqa: E402
import convert_images  # noqa: E402

ATTACKS = ("Strike", "Grapple", "Submission")
ORDERS = ("Lead", "Followup", "Finish")


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Add one main deck card with its image.")
    ap.add_argument("--name", required=True)
    ap.add_argument("--number", required=True, type=int, help="deck card number, 1-30")
    ap.add_argument("--attack", required=True, choices=ATTACKS)
    ap.add_argument("--order", required=True, choices=ORDERS)
    ap.add_argument("--text", required=True, help=r"rules text; \n starts a new line")
    ap.add_argument("--stop", action="store_true", help="prints the Stop sign")
    ap.add_argument("--spotlight", action="store_true", help="prints the spotlight")
    ap.add_argument("--srgpc-url")
    ap.add_argument("--srg-url")
    ap.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FIELD=YAML",
        help="any other field, e.g. 'requirements=[{min_power: 8}]'",
    )
    ap.add_argument("--image", type=Path, help="scan or photo")
    ap.add_argument("--cards", type=Path, default=ROOT / "cards/cards.yaml")
    ap.add_argument("--images", type=Path, default=ROOT / "cards/images")
    ap.add_argument("--dry-run", action="store_true")
    return ap.parse_args(argv)


def new_card(args) -> dict:
    card = {
        "name": args.name.strip(),
        "card_type": "MainDeckCard",
        "atk_type": args.attack,
        "play_order": args.order,
        "deck_card_number": args.number,
        "card_text": args.text.replace("\\n", "\n").strip(),
        "tags": [],
    }
    if args.stop:
        card["is_stop"] = True
    if args.spotlight:
        card["spotlight"] = True
    if args.srgpc_url:
        card["srgpc_url"] = args.srgpc_url
    if args.srg_url:
        card["srg_url"] = args.srg_url
    for item in args.set:
        field, eq, value = item.partition("=")
        if not eq or not field:
            sys.exit(f"ERROR: --set needs FIELD=YAML, got {item!r}")
        if field == "db_uuid":
            sys.exit("ERROR: db_uuid is always generated")
        card[field] = yaml.safe_load(value)
    return card


def main(argv=None) -> None:
    args = parse_args(argv)
    if not 1 <= args.number <= 30:
        sys.exit("ERROR: --number must be 1-30")
    data = cards_yaml.read_yaml(str(args.cards))
    card = new_card(args)
    known = {field for c in data for field in c}
    if unknown := set(card) - known:
        sys.exit(f"ERROR: no card has the field {', '.join(sorted(unknown))}")
    same = convert_images.slug(card["name"])
    for c in data:
        if convert_images.slug(c["name"]) == same:
            sys.exit(f"ERROR: '{c['name']}' ({c['db_uuid']}) already has that name")
    if args.image:
        try:
            with Image.open(args.image) as im:
                im.load()
                print(f"image: {args.image.name} {im.width}x{im.height}")
        except OSError as e:
            sys.exit(f"ERROR: can't read the image: {e}")

    print(yaml.safe_dump([card], sort_keys=False, allow_unicode=True))
    if args.dry_run:
        print("dry run: nothing written")
        return

    # after the last main deck card with the same number
    at = max(
        (i for i, c in enumerate(data) if c.get("deck_card_number") == args.number),
        default=len(data) - 1,
    )
    data.insert(at + 1, card)
    cards_yaml.ensure_uuids(data)
    cards_yaml.normalize_entries(data)
    cards_yaml.write_yaml(data, str(args.cards))

    # read the card back before its image is written
    saved = [
        c
        for c in cards_yaml.read_yaml(str(args.cards))
        if c.get("db_uuid") and c["name"] == card["name"]
    ]
    if len(saved) != 1:
        sys.exit("ERROR: the card was not saved; no image written")
    uuid = saved[0]["db_uuid"]
    print(f"added {card['name']} {uuid}")

    if args.image:
        shard = uuid[:2]
        opts = argparse.Namespace(
            quality=88,
            thumb_quality=80,
            thumb_height=200,
            mobile_quality=75,
            dry_run=False,
        )
        print(
            "images:",
            *convert_images.convert_one(args.image, args.images, shard, uuid, opts),
        )


if __name__ == "__main__":
    main()
