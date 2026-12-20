# Update card data and deploy

Takes a change to `cards/cards.yaml` to get-diced.com, the apps and
decks.get-diced.com.

## When to use

- New cards, corrections, new tags or fields, `is_stop` and similar flags.
- For why `cards.yaml` is the only place to edit, see
  [decision 0002](../decisions/0002-cards-yaml-is-the-source-of-truth.md).

## Prerequisites

- [Development setup](../development.md#setup) and the
  `get-diced-static-deploy` ssh alias.
- For the last step, the `decks-deploy` alias and a checkout of the decks
  repository.

## Procedure

### Step 1: Edit and normalise

Edit `cards/cards.yaml`, then run `invoke uuids`. New cards get a
`db_uuid`, and keys go into their standard order (the build does the same,
so doing it now keeps the deploy from finding `cards.yaml` changed). `git diff`
should show only your change plus any key moves.

For one new main deck card with a picture, `tools/add_card.py` does this step
and the image together (`--help` lists the fields; `--dry-run` first):

    ~/data/srg_venv/bin/python tools/add_card.py --name "Powerbomb" --number 23 \
      --attack Grapple --order Followup --text 'Draw 1 card.' --image scan.png

It refuses a name that's already taken, and only ever writes the new card's
own images. `--set 'requirements=[{min_power: 8}]'` sets any other field.

For a competitor's finishes, `cards/finishes.txt` is a blank #28 Strike,
#29 Grapple and #30 Submission to paste into `cards.yaml` and fill in. After
`invoke uuids` gives them their `db_uuid`s, add those to the competitor's
`related_finishes` (and to every competitor that shares them).

An alternate art (same text and stats, new art) is a new card with
`alt_art_of: <main card's db_uuid>`; see
[decision 0009](../decisions/0009-alternate-arts-are-cards.md).

Give a new standard-frame card the credit printed on its image:
`artist: <name>` and `art_year: <year>` (plus `art_photo: true` for "Photo
By"); see [decision 0011](../decisions/0011-art-credits-come-from-the-image.md).

When a card is known to be incomplete (a finish nobody has recorded, an
alternate art with no picture), give it `help_wanted: <what's missing>`. The
public help wanted page (`/browse/help-wanted`) lists it, so players who own
the card can send a photo. Remove the note when the gap is filled. It is not
in the mobile DB.

### Step 2: Look at the report

`invoke validate` (or `--only` the checks you care about). It changes nothing
([decision 0005](../decisions/0005-data-problems-are-reported.md)). Fix what
you mean to fix in `cards.yaml`.

### Step 3: Commit

Commit `cards.yaml`. The deploy refuses it uncommitted.

### Step 4: Dry run, then deploy

    invoke deploy
    invoke deploy --apply

It worked when it prints `ok: … cards, … mobile images, db <hash>` and the
`ln -sfh releases/<timestamp> …/current` line, and `git status` still shows
`cards.yaml` clean. Open a changed card's page on get-diced.com.

### Step 5: Refresh the decks mirror (optional)

decks.get-diced.com polls get-diced's card export every 15 minutes. To pick
the change up now, from the decks repository:

    backend/.venv/bin/invoke -r . sync-cards

It prints `cards loaded: <hash>, N cards (+added -removed)`.

## Related documents

- [mobile-sync-contract.md](../mobile-sync-contract.md): why a card change makes
  every app re-download the DB once.
- [add-card-images.md](add-card-images.md): images go up with the same deploy.
