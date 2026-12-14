# 0004. Run It Back is retired; the old server code is deleted

## Status

Accepted, 2026-12-12 (Brandon). Code moved to `reference/` 2026-12-13;
later that day Run It Back moved to `srg_sim` and the rest of the server was
deleted (Brandon).

## Context

Run It Back (web gameplay, PvP, game records, its own accounts) ran on the old
FastAPI server. Gameplay is moving to the mobile apps. The static migration
removed the server it needed. Its database tables were not archived (plan Q11).

## Decision

- Run It Back is not served. `/run-it-back` returns 404 on get-diced.com, and
  its routes are out of the SPA.
- Its code (frontend, backend, the design notes) is in the engine's
  repository, `srg_sim`, under `run-it-back/` (moved there 2026-12-13; it was
  under `reference/run-it-back/` here until then), less its WASM build,
  which the engine rebuilds.
- The rest of the old FastAPI server (app, routers, models, Postgres loaders,
  its deploy script) is deleted. It's in git history: the tag
  `pre-static-migration` (on `main`) marks the code before the migration
  removed anything, and `reference/fastapi-server/` held it until commit
  `770daed`.

## Alternatives considered

- **Keep it in a `reference/` folder.** Tried for a day: easier to find than
  an old commit, but nobody needed it, and git history keeps it anyway.

## Consequences

- If something from the old server is needed again, bring it back from
  history deliberately and give it tests.
- The Discord bot is not retired: it moved to the decks host and still runs
  from `discord_bot/bot.py`.

## Related decisions

- 0001: why there is no server to run it on.
