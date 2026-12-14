# 0004. Run It Back is retired; old server code is kept under `reference/`, never built

## Status

Accepted, 2026-12-12 (Brandon). Code moved to `reference/` 2026-12-13.

## Context

Run It Back (web gameplay, PvP, game records, its own accounts) ran on the old
FastAPI server. Gameplay is moving to the mobile apps. The static migration
removed the server it needed. Its database tables were not archived (plan Q11).

## Decision

- Run It Back is not served. `/run-it-back` returns 404 on get-diced.com, and
  its routes are out of the SPA.
- Its code (frontend, backend, the design notes) is in the engine's
  repository, `srg_sim`, under `run-it-back/` (moved there 2026-12-13; it was
  under `reference/run-it-back/` here until then). The rest of the old
  FastAPI server is under `reference/fastapi-server/`.
- Nothing under `reference/` is built, tested, linted or deployed. The tag
  `pre-static-migration` (on `main`) marks the code before the migration
  removed anything.

## Alternatives considered

- **Delete it.** History keeps it either way, but a folder is easier for the
  app team to find and read than an old commit.

## Consequences

- Don't import from `reference/`, and don't fix bugs there. If something in
  it is needed again, move it back out deliberately and give it tests.
- The Discord bot is not retired: it moved to the decks host and still runs
  from `discord_bot/bot.py`.

## Related decisions

- 0001: why there is no server to run it on.
