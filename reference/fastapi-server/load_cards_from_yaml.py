#!/usr/bin/env python3
"""
Refactored two-pass loader for SRG Supershow cards:
 - Break load_cards into smaller functions to reduce complexity
 - Ensure UUIDs, insert base cards, link finishes, and dump YAML
 - **Normalize tags to always be a list of strings**
 - **Order keys for readability and proper YAML formatting**
"""

import sys
from sqlalchemy.exc import IntegrityError
from database import SessionLocal
from models.base import (
    Card,
    CardType,
    MainDeckCard,
    CompetitorCard,
    SingleCompetitorCard,
    TornadoCompetitorCard,
    TrioCompetitorCard,
    EntranceCard,
    SpectacleCard,
    CrowdMeterCard,
    AttackSubtype,
    PlayOrderSubtype,
)

# Map CardType.value -> model class
MODEL_MAP = {
    CardType.main_deck.value: MainDeckCard,
    CardType.single_competitor.value: SingleCompetitorCard,
    CardType.tornado_competitor.value: TornadoCompetitorCard,
    CardType.trio_competitor.value: TrioCompetitorCard,
    CardType.entrance.value: EntranceCard,
    CardType.spectacle.value: SpectacleCard,
    CardType.crowd_meter.value: CrowdMeterCard,
}

# Define the desired key ordering
from cards_yaml import (  # noqa: F401  (re-exported for add_requirements.py)
    KEY_ORDER,
    YamlDumper,
    ensure_uuids,
    normalize_entries,
    read_yaml,
    reorder_dict_keys,
    write_yaml,
)


def split_entries(data: list[dict]):
    """Split entries into those without references and those with references."""
    no_refs = []
    with_refs = []
    for e in data:
        has_refs = e.get("related_finishes") or e.get("related_cards")
        (with_refs if has_refs else no_refs).append(e)
    return no_refs, with_refs


def insert_entries(session, entries: list[dict], inserted: dict[str, object]):
    for entry in entries:
        ctype = entry.get("card_type")
        cls = MODEL_MAP.get(ctype)
        if not cls:
            print(f"[WARNING] Unknown card_type {ctype!r} for {entry.get('name')!r}")
            continue
        kwargs = _build_kwargs(entry)
        try:
            card = cls(**kwargs)
            session.add(card)
            session.flush()
            inserted[entry["db_uuid"]] = card
            print(f"[OK] Inserted {cls.__name__} '{card.name}'")
        except IntegrityError as err:
            session.rollback()
            print(f"[ERROR] Insert failed {entry.get('name')!r}: {err}")


def link_finishes(session, entries: list[dict], inserted: dict[str, object]):
    for entry in entries:
        card = inserted.get(entry["db_uuid"])
        if not card:
            continue
        for fid in entry.get("related_finishes", []):
            finish = (
                inserted.get(fid)
                or session.query(MainDeckCard).filter_by(db_uuid=fid).one()
            )
            card.related_finishes.append(finish)
        session.flush()
        print(f"[LINKED] Linked finishes for '{card.name}'")


def link_related_cards(session, entries: list[dict], inserted: dict[str, object]):
    """Link related_cards relationships for all entries that have them."""
    for entry in entries:
        # Skip if no related_cards defined
        if not entry.get("related_cards"):
            continue

        card = inserted.get(entry["db_uuid"])
        if not card:
            print(
                f"[WARNING] Card {entry['db_uuid']} not found in inserted cards for related_cards linking"
            )
            continue

        related_count = 0
        for rid in entry.get("related_cards", []):
            # Try to find the related card in multiple tables
            related = (
                inserted.get(rid) or session.query(Card).filter_by(db_uuid=rid).first()
            )

            if related:
                card.related_cards.append(related)
                related_count += 1
            else:
                print(f"[WARNING] Related card {rid} not found for '{card.name}'")

        if related_count > 0:
            session.flush()
            print(f"[LINKED] Linked {related_count} related_cards for '{card.name}'")


def _build_kwargs(entry: dict) -> dict:
    # Common fields
    kw = {
        "db_uuid": entry["db_uuid"],
        "name": entry["name"],
        "srg_url": entry.get("srg_url"),
        "srgpc_url": entry.get("srgpc_url"),
        "release_set": entry.get("release_set"),
        "is_banned": entry.get("is_banned", False),
        "spotlight": entry.get("spotlight", False),
        "card_text": entry.get("card_text"),
        "errata_text": entry.get("errata_text"),
        "comments": entry.get("comments"),
        # IMPORTANT: tags are now always a list (ARRAY in Postgres)
        "tags": _normalize_tags_value(entry.get("tags")),
        # requirements: list of dicts (e.g. [{"min_strike": 8}]); JSONB in Postgres
        "requirements": entry.get("requirements") or None,
        "card_type": entry.get("card_type"),
    }

    cls = MODEL_MAP.get(entry.get("card_type"))

    if cls is MainDeckCard:
        if entry.get("deck_card_number") is not None:
            kw["deck_card_number"] = entry["deck_card_number"]
        if entry.get("atk_type"):
            kw["atk_type"] = AttackSubtype(entry["atk_type"])
        if entry.get("play_order"):
            kw["play_order"] = PlayOrderSubtype(entry["play_order"])

    elif issubclass(cls or type(None), CompetitorCard):
        for stat in [
            "power",
            "agility",
            "strike",
            "submission",
            "grapple",
            "technique",
        ]:
            if entry.get(stat) is not None:
                kw[stat] = entry[stat]

        # division for all competitor variants
        if entry.get("division"):
            kw["division"] = entry["division"]

    return kw


# --- Main loader orchestration ---


def load_cards(input_path: str, output_path: str):
    data = read_yaml(input_path)
    ensure_uuids(data)

    # Normalize tags (and any future in-place normalizations) before DB insert and YAML write
    normalize_entries(data)

    no_refs, with_refs = split_entries(data)

    session = SessionLocal()
    inserted: dict[str, object] = {}

    print("[STARTING] Phase 1 - Base inserts...")
    insert_entries(session, no_refs, inserted)

    print("[STARTING] Phase 2 - Reference linking...")
    insert_entries(session, with_refs, inserted)
    link_finishes(session, with_refs, inserted)
    link_related_cards(session, with_refs, inserted)
    session.commit()
    session.close()
    print("[COMPLETE] DB load complete.")

    write_yaml(data, output_path)


# CLI
if __name__ == "__main__":
    inp = sys.argv[1] if len(sys.argv) > 1 else "cards.yaml"
    out = sys.argv[2] if len(sys.argv) > 2 else "augmented_cards.yaml"
    load_cards(inp, out)
