# 0010. Logos decide which finishes a competitor can use

## Status

Accepted, 2026-12-17 (Brandon).

## Context

A competitor can play a finish when the finish prints a logo that the
competitor's card also prints. Teams print their members' logos, promotions
(TNA, Wrestling Revolver) and factions (Scallywag) print shared ones, and a
new version of a competitor may print its old logo, a new one, or both.

`related_finishes` used to be entered by hand, card by card. The links
missed most of those shared logos, and nothing could tell a missing link
from a deliberate one. Brandon reviewed every competitor's logos in
December 2026 (versions, Tornados and Trios, team finishes), and those
answers are the data this record builds on.

## Decision

- Every competitor and every finish in `cards/cards.yaml` lists the
  `logos` it counts as having. `cards/logos.yaml` names each logo id.
- A competitor can use every finish that shares a logo with it.
  `related_finishes`, and the competitor back-links in each finish's
  `related_cards`, follow from the logos: `invoke logos` reports where they
  differ, and `invoke logos --apply` rewrites them.
- The links stay in `cards.yaml`, so the site, the apps and the decks
  mirror read them exactly as before. `tools/validate_cards.py`, which runs
  first in every build, stops on an unknown logo id, a competitor or finish
  without logos, a tagged competitor missing its tag's logo (the `tags`
  section of `logos.yaml`), or a link the logos don't back.
- A finish printed with no logo has none and carries the `Logoless` tag. A
  competitor whose logos are unknown has none and a `help_wanted` note.
- Promotion and faction logos are written on each card, not inferred from
  tags. The tag only checks that the logo is there.
- A ruling that lets a competitor use finishes whose logo it doesn't print
  is recorded by listing that logo on it, with the ruling in the review
  notes. So `logos` means the logos a card counts as having, which is almost
  always what it prints. Jordan Oliver (V1) lists V2's logo: "the old logo
  has been implemented into the new logo" (Boss, 2024).
- A logo id is permanent once a card uses it; only its display name may
  change. Ids are slugs of the competitor's name, with `-v1`, `-v2` where
  versions print different logos.

## Alternatives considered

- **Keep entering links by hand.** The December review found about 1,800
  links missing; nothing would stop new ones going missing.
- **The build computes the links and `cards.yaml` drops them.** Every
  reader of `related_finishes` (the mobile DB, the API JSON, the decks
  mirror, the Discord bot) would change at once. Keeping the links in the
  file and checking them gives the same guarantee with no reader touched.
- **All logo data in `logos.yaml`, keyed by card.** A second file to keep
  in step with every card rename or deletion. A field on the card moves
  with it.

## Consequences

- To add a finish or a competitor: give it `logos`, run `invoke logos
  --apply`, commit both. Editing `related_finishes` by hand fails the build.
- A new logo goes in `logos.yaml` first.
- `logos` is a `cards.yaml` field only: no mobile column, no manifest
  field ([0003](0003-mobile-contract-is-frozen.md)). The site's exports
  name their fields, so it doesn't leak into them.
- Game rules about logos (which finishes count as a team's, promotion
  logos, version rulings) belong to the decks repository's
  `docs/game-rules.md`; this record covers only how the card data
  stores them.

## Related decisions

- [0002](0002-cards-yaml-is-the-source-of-truth.md): logos are card data, in
  `cards.yaml` and `logos.yaml`.
- [0003](0003-mobile-contract-is-frozen.md): the apps receive the derived
  links, not the logos.
- [0009](0009-alternate-arts-are-cards.md): different logos make a version,
  not an alternate art.

## Update

2026-12-17: a finish prints at most one logo (Brandon). The six finishes the
first pass gave two logos each print one: Lily Mai's three print the V1 fox
mask, and Scrappers' three print Scruffy & Ariel Lipstick's. Lily Mai (V2) and
Scrappers print those logos on the competitor card, so they keep the
finishes. `tools/validate_cards.py` now stops a build on a finish with more
than one logo.
