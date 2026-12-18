# 0002. `cards.yaml` is the only source of card data, and a `db_uuid` is permanent

## Status

Accepted, 2026-12-11 (Brandon).

## Context

Card data used to pass through Postgres: `cards.yaml` was loaded into tables,
and the API, the mobile DB and the pages were built from those. Two copies of
the data could disagree, and copy/paste duplicates of a `db_uuid` slipped
through. Apps, decks, shared lists and saved links all store `db_uuid`s.

## Decision

- Edit card data only in `cards/cards.yaml`. Every output (pages,
  search index, legacy JSON, mobile DB, decks export) is generated from it.
- `invoke uuids` gives new cards a `db_uuid` and normalises the file
  (`cards/cards_yaml.py` owns the key order and formatting). Commit the
  result: the deploy refuses an uncommitted `cards.yaml`.
- A `db_uuid` never changes and is never reused, even when a card is renamed
  or removed. `tools/validate_cards.py` runs first in every build and
  stops on a duplicate.

## Alternatives considered

- **Postgres as the source, YAML as an export.** Two copies, and the
  database was the harder one to review and diff.

## Consequences

- Renaming a card is safe: links resolve by `db_uuid`, and slugs are
  generated. Re-using a uuid for a different card is never safe.
- Downstream copies (the decks mirror, app databases) are caches. Fix data in
  `cards.yaml`, never in a copy.
- Scripts that rewrite `cards.yaml` must write it with `cards_yaml.write_yaml`
  after `normalize_entries`, so the diff holds only the intended change.

## Related decisions

- 0005: how data problems found in `cards.yaml` are handled.
- 0006: the naming rule for the `name` field.

## Update

2026-12-17: card data also includes `cards/logos.yaml`, the names of the logo
ids that cards list in their `logos` field. `related_finishes` follow from
those logos and are rewritten by `invoke logos --apply`, not edited by hand
([0010](0010-logos-decide-finish-links.md)).
