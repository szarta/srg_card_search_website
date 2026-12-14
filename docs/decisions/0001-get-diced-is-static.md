# 0001. get-diced.com is a static site; anything that writes or needs an account lives on decks.get-diced.com

## Status

Accepted, 2026-12-11 (Brandon). Cut over 2026-12-12; the old server was
deleted 2026-12-13.

## Context

get-diced.com ran FastAPI, Postgres and nginx on one Ubuntu box. Almost every
request was a read of card data that changes only when `cards.yaml` changes.
The box also carried Run It Back (accounts, game records) and the Discord bot,
so a public card site held user emails and secrets, and needed patching and
backups for data it barely used. The migration plan is in
[archive/static-migration-plan.md](../archive/static-migration-plan.md).

## Decision

- get-diced.com is plain files built from `cards.yaml`, served by OpenBSD
  base `httpd`. No application server, no database, no user data on that host.
- Anything that accepts a write or needs a login goes to decks.get-diced.com
  (accounts, decks, shared lists, finish odds). get-diced.com links or
  redirects there.
- Old URLs keep working: legacy JSON is generated, `/api/shared-lists*`
  redirects with `307`, and moved pages redirect from the SPA.

## Alternatives considered

- **Keep FastAPI for card reads.** It served data that is fixed between
  deploys, at the cost of a server to patch and a database to back up.
- **One dynamic host for both sites.** It would put accounts back on the
  public card host, which the split exists to avoid.

## Consequences

- A feature that needs server state is a decks feature. Don't add a server,
  CGI or database to get-diced.com for it.
- Client-side features on get-diced.com are fine (search runs in the browser
  over a generated index).
- `httpd` has no rewrite engine beyond `request rewrite` and Lua-pattern
  `location match` (no `(a|b)` alternation). New routes need a root change
  on the host, through its admin.

## Related decisions

- 0002: what the static build is built from.
- 0003: the parts of the static output the apps depend on.
- 0004: what happened to the code the server ran.
