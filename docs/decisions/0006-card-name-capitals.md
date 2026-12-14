# 0006. Card names capitalise every word, with named exceptions

## Status

Accepted, 2026-12-13 (Brandon).

## Context

The mobile app sorts cards by exact name, so "Circle of the Sun" and
"Circle Of The Sun" sort apart, and mixed styles scatter related cards. About
1,150 names had lower-case words when this was decided.

## Decision

Capitalise the first letter of every word in a card name, except:

- small words in other languages: de, del, los, las, la, y, por, más, du, di,
  von, no, ni
- styled names written as printed: xROYCE (V1), xROYCE (V2), xHidden Threatx,
  ō-Yoroi, Anika al'Namira
- shortened words: 'em, em', 'n, n

Words that start with a digit or symbol are left alone. The exceptions live
in `NAME_CASE_OK` and `WORD_CASE_OK` in `scripts/validate_data.py`;
`invoke validate --only capitals` reports anything else.

## Alternatives considered

- **Title case (lower-case articles and prepositions).** Conventional, but
  it is the case-sensitive sort that matters, and "every word" is a rule
  anyone can apply without a style guide.

## Consequences

- A new exception is a decision for Brandon: add it to the check, not just
  to the card.
- Nothing matches card names case-sensitively (slugs are lower-case; decks'
  pre-fill and slot rules compare case-insensitively), so recapitalising is
  safe.

## Related decisions

- 0005: why the rule lives in the validation check.
