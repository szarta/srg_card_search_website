# Decision records

Each record settles a question that would otherwise be argued again: the rule,
the reason, and where it stops. The title is the rule.

- Numbers are permanent. Never renumber or delete a record.
- An accepted record is not rewritten. A changed fact or a narrowing ruling
  goes in a dated `## Update` section. A replaced decision gets a new record,
  and the old one's status points to it.
- Write a new one with the template in [0000-template.md](0000-template.md).

| # | Decision |
|---|---|
| [0001](0001-get-diced-is-static.md) | get-diced.com is a static site; anything that writes or needs an account lives on decks.get-diced.com |
| [0002](0002-cards-yaml-is-the-source-of-truth.md) | `cards.yaml` is the only source of card data, and a `db_uuid` is permanent |
| [0003](0003-mobile-contract-is-frozen.md) | The mobile sync contract is frozen; the build and deploy enforce it |
| [0004](0004-run-it-back-retired.md) | Run It Back is retired; the old server code is deleted |
| [0005](0005-data-problems-are-reported.md) | Card data problems are reported for Brandon to fix, not patched silently |
| [0006](0006-card-name-capitals.md) | Card names capitalise every word, with named exceptions |
| [0007](0007-card-image-sources.md) | srgpc.net images may fill gaps; clean scans replace them |
| [0008](0008-deploys-never-delete-images.md) | Deploys never delete or overwrite newer images on the host |
| [0009](0009-alternate-arts-are-cards.md) | An alternate art is its own card, marked with `alt_art_of` |
| [0010](0010-logos-decide-finish-links.md) | Logos decide which finishes a competitor can use |
| [0011](0011-art-credits-come-from-the-image.md) | A card's art credit is the copyright line printed on its image |
