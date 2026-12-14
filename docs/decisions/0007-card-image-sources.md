# 0007. srgpc.net images may fill gaps; clean scans replace them

## Status

Accepted, 2026-12-13 (Brandon).

## Context

Some cards have no image on get-diced.com. srgpc.net has images for many of
them, carrying an "SRG Universe" watermark. get-diced is listed among the
friends of SRGPC, and links to srgpc.net wherever it can.

## Decision

- Brandon has permission to use images from srgpc.net, and the go-ahead to
  replace them with non-watermarked versions where available.
- Use a watermarked srgpc.net image to fill a missing image; replace it with
  a clean scan when one exists.
- Record the card's srgpc.net page in its `srgpc_url` field. Card pages link
  to it.

## Consequences

- Don't take images from other sites without the same kind of permission.
- The procedure is [procedures/add-card-images.md](../procedures/add-card-images.md).

## Related decisions

- 0008: how images reach the host.
