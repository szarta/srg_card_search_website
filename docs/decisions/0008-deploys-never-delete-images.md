# 0008. Deploys never delete or overwrite newer images on the host

## Status

Accepted, 2026-12-11 (Brandon).

## Context

Images aren't in git. They live in `backend/app/images/` on whichever machine
Brandon is working on, and in a tree on the host outside the per-release
directories. Installed apps hold image hashes from the manifest and fetch
anything that changed. A deploy from a machine with an incomplete or older
images folder could remove or roll back images the apps still need.

## Decision

- `invoke deploy` uploads images with no `--delete`. Removing images is a
  separate, deliberate step (`backend/app/prune_images.py`).
- Before uploading, the deploy compares modification times and refuses if
  the host has a newer copy of any image (`--force-images` overrides when
  the local copy is known to be right). OpenBSD's `openrsync` has no
  `--update`, hence the check.
- Images go up before the release that lists them goes live (0003).

## Consequences

- Copy images between machines with `rsync -a` or `cp -p`, never plain
  `cp`: the guard relies on real modification times.
- Pull newer images from the host before deploying from a machine that is
  behind.

## Related decisions

- 0003: the manifest ordering this protects.
- 0007: where new images come from.
