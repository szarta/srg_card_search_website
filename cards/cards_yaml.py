#!/usr/bin/env python3
"""
cards.yaml helpers with no database dependency: read, assign missing db_uuids,
normalize (tags as lists, fixed key order) and write back in the house format.

load_cards_from_yaml.py (Postgres) and the static build both use these.

    python cards_yaml.py cards.yaml    # assign missing UUIDs + normalize, in place
"""

import sys
import uuid

import yaml

KEY_ORDER = [
    "name",
    "db_uuid",
    "is_banned",
    "spotlight",
    "srg_url",
    "srgpc_url",
    "card_type",
    "atk_type",
    "play_order",
    "deck_card_number",
    "division",
    "power",
    "technique",
    "agility",
    "strike",
    "submission",
    "grapple",
    "card_text",
    "errata_text",
    "comments",
    "release_set",
    "tags",
    "weapon_line",
    "requirements",
    "logos",
    "related_cards",
    "related_finishes",
    "alt_art_of",
    "help_wanted",
]


# --- Helper functions ---


def read_yaml(path: str):
    with open(path) as f:
        return yaml.safe_load(f)


def ensure_uuids(data: list[dict]):
    for entry in data:
        if not entry.get("db_uuid"):
            new_uuid = uuid.uuid4().hex
            entry["db_uuid"] = new_uuid
            print(f"[NEW] Generated UUID {new_uuid} for '{entry.get('name')}'")


def _normalize_tags_value(v) -> list[str]:
    """Coerce tags into a clean list of strings.

    Accepts:
      - None -> []
      - list[str|int|...] -> [stripped strings], drops empties
      - single string -> [string] or split by commas if comma-separated
    """
    if v is None:
        return []
    if isinstance(v, list):
        out = []
        for x in v:
            s = str(x).strip()
            if s:
                out.append(s)
        return out
    if isinstance(v, str):
        # allow either a single tag or comma-separated tags provided as one string
        parts = [p.strip() for p in v.split(",")]
        return [p for p in parts if p]
    # any other type -> best effort string
    s = str(v).strip()
    return [s] if s else []


def reorder_dict_keys(d: dict) -> dict:
    """Reorder dictionary keys according to KEY_ORDER, with remaining keys at the end."""
    ordered = {}

    # Add keys in the specified order if they exist
    for key in KEY_ORDER:
        if key in d:
            ordered[key] = d[key]

    # Add any remaining keys that weren't in KEY_ORDER
    for key in d:
        if key not in ordered:
            ordered[key] = d[key]

    return ordered


def normalize_entries(data: list[dict]):
    """Apply in-place normalization passes over raw YAML entries."""
    for i, e in enumerate(data):
        e["tags"] = _normalize_tags_value(e.get("tags"))
        # Reorder keys for better readability
        data[i] = reorder_dict_keys(e)


class YamlDumper(yaml.SafeDumper):
    """Custom YAML dumper with proper formatting for lists."""

    def write_line_break(self, data=None):
        super().write_line_break(data)

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def represent_list(dumper, data):
    """Custom list representation with proper spacing."""
    if len(data) == 0:
        return dumper.represent_list([])

    # Use block style for non-empty lists to ensure proper spacing
    return dumper.represent_list(data)


# Add the custom list representer
YamlDumper.add_representer(list, represent_list)


def write_yaml(data: list[dict], path: str):
    try:
        with open(path, "w") as f:
            yaml.dump(
                data,
                f,
                Dumper=YamlDumper,
                default_flow_style=False,
                sort_keys=False,
                allow_unicode=True,
                width=1000,  # Prevent unwanted line wrapping
                indent=2,
            )
        print(f"[SUCCESS] Wrote augmented YAML to {path}")
    except Exception as err:
        print(f"[ERROR] YAML write failed: {err}")


def prepare(path: str) -> list[str]:
    """Give every card without a db_uuid a new one and normalize, rewriting
    `path` only if anything changed. Returns the names that got new UUIDs.

    The new UUIDs live only in the rewritten file: commit it, or the next run
    will mint different ones."""
    with open(path) as f:
        before = f.read()
    data = yaml.safe_load(before)
    missing = [e.get("name") for e in data if not e.get("db_uuid")]
    ensure_uuids(data)
    normalize_entries(data)
    tmp = path + ".tmp"
    write_yaml(data, tmp)
    with open(tmp) as f:
        after = f.read()
    import os

    if after == before:
        os.remove(tmp)
        print(f"[OK] {path}: no new cards, already normalized")
    else:
        os.replace(tmp, path)
        print(f"[UPDATED] {path}: {len(missing)} new UUID(s); commit this file")
    return missing


if __name__ == "__main__":
    prepare(sys.argv[1] if len(sys.argv) > 1 else "cards.yaml")
