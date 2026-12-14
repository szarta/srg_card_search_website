# 0003. The mobile sync contract is frozen; the build and deploy enforce it

## Status

Accepted, 2026-12-11 (Brandon).

## Context

Released apps sync from fixed URLs and cannot be updated in step with the
site. The Android app replaces its whole card table by copying columns by
name with an insert that fails silently, so a renamed or missing `cards`
column empties the table, and the user's collection is restored only for
cards that still exist: none. The details are in
[mobile-sync-contract.md](../mobile-sync-contract.md).

## Decision

- The paths, JSON fields and `cards` columns in the contract don't change.
- `invoke check` verifies them on every build and deploy, and refuses a DB
  with no cards.
- Deploys upload images before the manifest that lists them, and switch the
  DB and its manifest together with one symlink change.
- Unknown `/api/*` paths return 404, never the SPA's `index.html`.

## Alternatives considered

- **Version the API.** The released apps would still call the old paths, so
  the old shape must be served regardless.

## Consequences

- A new card field can go in `cards.yaml`, the pages and the decks export
  freely; it reaches the mobile DB only if the apps first ship a version
  that tolerates it.
- The unreleased iOS app must use this same contract. Check it with
  `invoke contract` before it ships.
- Every change to card data gives a new DB hash, and every app re-downloads
  the DB once. That is expected.

## Related decisions

- 0001: why these are static files.
- 0008: the image half of the deploy order.
