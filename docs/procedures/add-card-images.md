# Add or replace card images

Turns a source image (scan or download) into the fullsize, thumbnail and
mobile WebP files for one or more cards, and ships them.

## When to use

- `invoke validate --only images` lists a card with no image.
- A watermarked image can be replaced by a clean scan.
- Where images may come from: [decision 0007](../decisions/0007-card-image-sources.md).

## Prerequisites

- [Development setup](../development.md#setup).
- This machine's `cards/images/` is current: `invoke pull-images --apply`
  copies anything another machine added or replaced since. The deploy
  refuses to go ahead while the host has an image this machine lacks or has
  older ([decision 0008](../decisions/0008-deploys-never-delete-images.md)).

## Procedure

### Step 1: Stage the source images

Put them in an empty folder, each named exactly as its card's `name` in
`cards.yaml` (for example `Powerbomb (Power).jpg`). The converter matches
filenames to card names and falls back to a fuzzy match, so an exact name
keeps it from picking a similarly named card.

### Step 2: Dry run

    python tools/convert_images.py --yaml cards/cards.yaml \
      --src <folder> --out cards/images \
      --thumb-height 200 --cutoff 0.86 --dry-run

Each file should print `[OK] … match='<card name>' (1.00)`, and the summary
`Unmatched: 0`.

### Step 3: Convert

Run the same command without `--dry-run`, adding `--report <file.csv>` if you
want a record. It writes
`cards/images/{fullsize,thumbnails,mobile}/<xx>/<uuid>.webp`.
`invoke validate --only images` should no longer list the card.

### Step 4: Record the source

If the image came from srgpc.net, set the card's `srgpc_url` in `cards.yaml`
to its page there (for example `https://www.srgpc.net/cards/23/powerbomb/`).

### Step 5: Deploy

Commit `cards.yaml` if it changed, then follow
[update-cards.md](update-cards.md) from Step 4. The deploy uploads new images
before the manifest that lists them. It worked when
`https://get-diced.com/images/fullsize/<xx>/<uuid>.webp` returns 200 and
the mobile image count printed by the deploy went up.

## Related documents

- [mobile-sync-contract.md](../mobile-sync-contract.md): apps fetch any image
  whose hash changed at their next sync.
