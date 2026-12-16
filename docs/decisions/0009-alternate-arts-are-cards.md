# 0009. An alternate art is its own card, marked with `alt_art_of`

## Status

Accepted, 2026-12-16 (Brandon).

## Context

Some cards were printed more than once with new art but the same text and
stats. Several of them are already in `cards.yaml` as V1/V2/V3 cards with
their own `db_uuid`s (Juggler's Paradise V1 to V3 were the first marked),
although V1 and V2 elsewhere mean the text or rules changed. Apps, decks and
collections already hold those uuids, so they cannot be merged
([0002](0002-cards-yaml-is-the-source-of-truth.md)).

## Decision

- An alternate art gets its own card and `db_uuid`, like any other card.
- It carries `alt_art_of: <db_uuid>` naming the **main card**: the one
  printing everything else treats as the card. The main card has no
  `alt_art_of`.
- Names: the main card has no version suffix ("Juggler's Paradise"); its
  alternate arts are "(ALT-1)", "(ALT-2)" and so on. "(V1)", "(V2)" are kept
  for versions that play differently: changed text, stats, deck number,
  finishes or competitors. The ALT numbers follow the order the uuids were
  added, not print history; ordering them properly is work for a card
  historian.
- The alternate art matches the main card's card type, stats and text. Links
  (`srg_url`, `srgpc_url`), images, tags, release set and comments may differ.
- No chains: `alt_art_of` always names a main card, never another alternate
  art. `tools/validate_cards.py` (run by every build) refuses an unknown
  uuid, a self-reference, a different card type or a chain.
- Anything that counts or matches cards (deck copy limits, search results,
  the collection page) treats an alternate art as its main card.

## Alternatives considered

- **An `alt_arts` list on the main card, with no uuid of its own** (the
  first collection design in the decks repository). The art would need a
  second permanent id that the apps have never seen, a separate image path
  kept out of the mobile manifest, and a new static file to list it.
  Existing split cards would still need marking. A card per art reuses the
  uuid, image and sync paths everything already has.
- **Merging the existing V-cards into one uuid.** Breaks every deck and
  collection that holds the others.

## Consequences

- New alternate arts are added like new cards: `invoke uuids`, an image under
  their own uuid, then `alt_art_of`. They reach the apps as ordinary cards,
  so the mobile contract ([0003](0003-mobile-contract-is-frozen.md)) is
  unchanged; `alt_art_of` is not a mobile column.
- The field is in `cards.yaml` only. The card export that decks mirrors and
  the site's pages don't carry it yet; adding it there is the step that lets
  decks and the collection page group alternate arts.
- This does not apply to cards that play differently: those stay separate
  V1/V2 cards with no `alt_art_of`. Different logos, finishes or deck
  numbers make a version (Zack Sabre Jr. V1/V2), and so do different
  members on a Tornado or Trio, since members bring their finishes (Sweet
  Innuendos V1/V2).
- Renaming a card to its ALT name keeps its uuid, so decks, collections and
  the apps are unaffected; `card/<uuid>` links still redirect, but a link to
  the old name's page stops working.

## Related decisions

- 0002: why the existing uuids stay.
- 0003: why the field stays out of the mobile `cards` table.
