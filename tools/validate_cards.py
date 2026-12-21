#!/usr/bin/env python3
"""
Validate cards.yaml for common issues before database generation.
Fails fast with clear error messages to catch problems early.
"""

import sys
import yaml
from pathlib import Path
from collections import defaultdict

# Valid card types
VALID_CARD_TYPES = {
    "MainDeckCard",
    "SingleCompetitorCard",
    "TornadoCompetitorCard",
    "TrioCompetitorCard",
    "EntranceCard",
    "SpectacleCard",
    "CrowdMeterCard",
    "TurningPointCard",
}

# Valid values for specific fields
VALID_ATK_TYPES = {"Strike", "Grapple", "Submission", None}
VALID_PLAY_ORDERS = {"Lead", "Followup", "Finish", None}


class ValidationError(Exception):
    pass


def validate_required_fields(card, index):
    """Validate required fields are present."""
    required = ["name", "db_uuid", "card_type"]
    missing = [field for field in required if not card.get(field)]

    if missing:
        raise ValidationError(
            f"Card #{index} ({card.get('name', 'UNNAMED')}): Missing required fields: {', '.join(missing)}"
        )


def validate_card_type(card, index):
    """Validate card_type is valid."""
    card_type = card.get("card_type")
    if card_type not in VALID_CARD_TYPES:
        raise ValidationError(
            f"Card #{index} ({card['name']}): Invalid card_type '{card_type}'. "
            f"Valid types: {', '.join(sorted(VALID_CARD_TYPES))}"
        )


def validate_uuid_format(card, index):
    """Validate db_uuid format."""
    uuid = card.get("db_uuid")
    if not uuid or not isinstance(uuid, str):
        raise ValidationError(
            f"Card #{index} ({card['name']}): db_uuid must be a non-empty string"
        )
    if len(uuid) != 32:
        raise ValidationError(
            f"Card #{index} ({card['name']}): db_uuid should be 32 characters (got {len(uuid)})"
        )


def validate_main_deck_card(card, index):
    """Validate MainDeckCard specific fields."""
    if card.get("atk_type") and card["atk_type"] not in VALID_ATK_TYPES:
        raise ValidationError(
            f"Card #{index} ({card['name']}): Invalid atk_type '{card['atk_type']}'. "
            f"Valid types: Strike, Grapple, Submission"
        )

    if card.get("play_order") and card["play_order"] not in VALID_PLAY_ORDERS:
        raise ValidationError(
            f"Card #{index} ({card['name']}): Invalid play_order '{card['play_order']}'. "
            f"Valid orders: Lead, Followup, Finish"
        )


def validate_competitor_card(card, index):
    """Validate Competitor card stats."""
    stat_fields = ["power", "agility", "strike", "submission", "grapple", "technique"]

    # Different stat ranges for different card types
    card_type = card.get("card_type")
    if card_type == "SingleCompetitorCard":
        max_stat = 20
    elif card_type == "TornadoCompetitorCard":
        max_stat = 25  # Tornado tags can have higher stats
    elif card_type == "TrioCompetitorCard":
        max_stat = 30  # Trios can have even higher stats
    else:
        max_stat = 20  # Default

    for field in stat_fields:
        value = card.get(field)
        if value is not None:
            if not isinstance(value, int):
                raise ValidationError(
                    f"Card #{index} ({card['name']}): {field} must be an integer (got {type(value).__name__})"
                )
            if value < 0 or value > max_stat:
                raise ValidationError(
                    f"Card #{index} ({card['name']}): {field}={value} is out of range (should be 0-{max_stat} for {card_type})"
                )


def validate_references(card, index, all_uuids):
    """Validate related_finishes and related_cards references."""
    # Validate related_finishes
    related_finishes = card.get("related_finishes", [])
    if related_finishes and not isinstance(related_finishes, list):
        raise ValidationError(
            f"Card #{index} ({card['name']}): related_finishes must be a list"
        )

    for finish_uuid in related_finishes:
        if finish_uuid not in all_uuids:
            raise ValidationError(
                f"Card #{index} ({card['name']}): related_finishes references unknown UUID: {finish_uuid}"
            )

    # Validate related_cards
    related_cards = card.get("related_cards", [])
    if related_cards and not isinstance(related_cards, list):
        raise ValidationError(
            f"Card #{index} ({card['name']}): related_cards must be a list"
        )

    for related_uuid in related_cards:
        if related_uuid not in all_uuids:
            raise ValidationError(
                f"Card #{index} ({card['name']}): related_cards references unknown UUID: {related_uuid}"
            )


def validate_alt_art(card, index, by_uuid):
    """alt_art_of names the main card this one is a different art of
    (docs/decisions/0009): a known uuid, not itself, of the same card type,
    and not itself an alternate art (no chains)."""
    main = card.get("alt_art_of")
    if main is None:
        return
    where = f"Card #{index} ({card['name']}): alt_art_of"
    if main not in by_uuid:
        raise ValidationError(f"{where} references unknown UUID: {main}")
    if main == card["db_uuid"]:
        raise ValidationError(f"{where} points at itself")
    target = by_uuid[main]
    if target.get("card_type") != card.get("card_type"):
        raise ValidationError(
            f"{where} points at a different card type ({target['name']})"
        )
    if target.get("alt_art_of"):
        raise ValidationError(
            f"{where} points at another alternate art ({target['name']})"
        )


def validate_art_credit(card, index):
    """artist, art_year and art_photo copy the copyright line printed on this
    card's image (docs/decisions/0011): who made the art, and the year."""
    where = f"Card #{index} ({card['name']})"
    artist, year, photo = (
        card.get("artist"),
        card.get("art_year"),
        card.get("art_photo"),
    )
    if artist is not None and (not isinstance(artist, str) or not artist.strip()):
        raise ValidationError(f"{where}: artist must be a non-empty string")
    if year is not None and (
        isinstance(year, bool) or not isinstance(year, int) or not 2010 <= year <= 2100
    ):
        raise ValidationError(f"{where}: art_year must be a year, got {year!r}")
    if photo is not None and (photo is not True or artist is None):
        raise ValidationError(
            f"{where}: art_photo is true or absent, and needs an artist"
        )


def validate_help_wanted(card, index):
    """help_wanted is a short note on what the data is missing, shown on the
    public help wanted page (site/build.py)."""
    note = card.get("help_wanted")
    if note is not None and (not isinstance(note, str) or not note.strip()):
        raise ValidationError(
            f"Card #{index} ({card['name']}): help_wanted must be a non-empty string"
        )


def check_duplicates(cards):
    """Check for duplicate UUIDs and names."""
    uuid_to_cards = defaultdict(list)
    name_to_cards = defaultdict(list)

    for i, card in enumerate(cards, 1):
        uuid = card.get("db_uuid")
        name = card.get("name")

        if uuid:
            uuid_to_cards[uuid].append((i, name))
        if name:
            name_to_cards[name].append((i, uuid))

    # Check duplicate UUIDs
    duplicate_uuids = {
        uuid: cards for uuid, cards in uuid_to_cards.items() if len(cards) > 1
    }
    if duplicate_uuids:
        errors = []
        for uuid, cards_list in duplicate_uuids.items():
            cards_str = ", ".join([f"#{i} ({name})" for i, name in cards_list])
            errors.append(f"UUID {uuid} used by: {cards_str}")
        raise ValidationError("Duplicate UUIDs found:\n  " + "\n  ".join(errors))

    # Check duplicate names (warning only)
    duplicate_names = {
        name: cards for name, cards in name_to_cards.items() if len(cards) > 1
    }
    if duplicate_names:
        print("\n⚠️  WARNING: Duplicate card names found:")
        for name, cards_list in duplicate_names.items():
            cards_str = ", ".join([f"#{i} ({uuid})" for i, uuid in cards_list])
            print(f"  '{name}' appears in: {cards_str}")


def validate_cards_yaml(yaml_path):
    """Main validation function."""
    print(f"🔍 Validating {yaml_path}...")

    if not Path(yaml_path).exists():
        raise ValidationError(f"File not found: {yaml_path}")

    # Load YAML
    try:
        with open(yaml_path) as f:
            cards = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValidationError(f"YAML parsing error: {e}")

    if not cards:
        raise ValidationError("No cards found in YAML file")

    if not isinstance(cards, list):
        raise ValidationError("YAML root must be a list of cards")

    print(f"📊 Found {len(cards)} cards")

    # Collect all UUIDs for reference validation
    all_uuids = {card.get("db_uuid") for card in cards if card.get("db_uuid")}
    by_uuid = {card["db_uuid"]: card for card in cards if card.get("db_uuid")}

    # Check for duplicates first
    check_duplicates(cards)

    # Validate each card
    errors = []
    competitor_types = {
        "SingleCompetitorCard",
        "TornadoCompetitorCard",
        "TrioCompetitorCard",
    }

    for i, card in enumerate(cards, 1):
        try:
            # Required fields
            validate_required_fields(card, i)
            validate_card_type(card, i)
            validate_uuid_format(card, i)

            # Type-specific validation
            card_type = card.get("card_type")
            if card_type == "MainDeckCard":
                validate_main_deck_card(card, i)
            elif card_type in competitor_types:
                validate_competitor_card(card, i)

            # Validate references
            validate_references(card, i, all_uuids)
            validate_alt_art(card, i, by_uuid)
            validate_help_wanted(card, i)
            validate_art_credit(card, i)

        except ValidationError as e:
            errors.append(str(e))

        # Progress indicator for large files
        if i % 500 == 0:
            print(f"  Validated {i}/{len(cards)} cards...")

    # Logos decide the finish links (docs/decisions/0010): once cards/logos.yaml
    # exists, an unknown logo or a link the logos don't back stops the build.
    reg = Path(yaml_path).with_name("logos.yaml")
    if reg.exists():
        sys.path.insert(0, str(Path(yaml_path).resolve().parent))
        import card_logos

        errors += card_logos.problems(cards, card_logos.load_registry(reg))

    if errors:
        print(f"\n❌ VALIDATION FAILED: {len(errors)} error(s) found\n")
        for error in errors:
            print(f"  • {error}")
        print()
        return False

    print(f"✅ Validation passed! All {len(cards)} cards are valid.\n")
    return True


if __name__ == "__main__":
    yaml_path = sys.argv[1] if len(sys.argv) > 1 else "cards.yaml"

    try:
        if not validate_cards_yaml(yaml_path):
            sys.exit(1)
    except ValidationError as e:
        print(f"\n❌ VALIDATION ERROR: {e}\n")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ UNEXPECTED ERROR: {e}\n")
        import traceback

        traceback.print_exc()
        sys.exit(1)
