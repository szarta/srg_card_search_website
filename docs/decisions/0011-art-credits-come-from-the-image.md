# 0011. A card's art credit is the copyright line printed on its image

## Status

Accepted, 2026-12-20 (Brandon).

## Context

Players asked who drew a card and wanted to find an artist's other work.
Every standard-frame main deck card prints a line such as "Copyright SRG
Universe 2018. Illustrated By Lada." Alternate arts are their own cards
([0009](0009-alternate-arts-are-cards.md)), so one credit per card is one per
art. The lines were read for all standard-frame cards (OCR, two trained
second opinions, and Brandon's review of every doubtful one) in the
srg_collection_manager_app repository, `credits_ocr/`.

## Decision

- `cards.yaml` carries `artist` (the name), `art_year` (the copyright year)
  and `art_photo: true` when the line says "Photo By". A card whose line
  names nobody has `art_year` only.
- The credit is what the image we hold prints, not a claim about other
  printings: when an image is replaced, read its line again. Where no line
  can be read, leave the fields out; Brandon may fill one from a card's set
  (Depths Of Hades has no line and carries its sister finishes' credit).
- One spelling per artist. A name printed short or misspelled ("Kolesnick")
  is filed under the artist's usual name, so `artist:` search finds all of
  their work. A collaboration names both ("Roval & Val Tarroza", "Squires &
  Nunoh"), so a search for either finds it.
- `tools/import_credits.py` copies a credits CSV into `cards.yaml` and never
  overwrites a different credit without `--replace`.
- Card pages show the credit and link the artist to an `artist:"name"`
  search. Year is shown but not searchable: it dates this printing's art,
  not the card's first release.
- Not in the mobile DB ([0003](0003-mobile-contract-is-frozen.md)).

## Alternatives considered

- **A year search filter.** The year belongs to the image, so reprints and
  re-arts make it misleading as "when was this card released".
- **Keeping credits in a separate file.** Every other card fact lives in
  `cards.yaml` ([0002](0002-cards-yaml-is-the-source-of-truth.md)); a second
  file would drift from renames and new cards.

## Consequences

- Competitors, entrances and special cards have no credits yet; only
  standard-frame main deck cards were read.
- New cards need their line read: add `artist` and `art_year` with the card.

## Related decisions

- 0002: `cards.yaml` is the only source of card data.
- 0003: the mobile contract is frozen, so the fields stay out of the app DB.
- 0009: alternate arts are cards, which makes the credit per art.
