# Architecture

get-diced is two sites, two repositories and the clients that read from them.
This page is the overview of the whole system; each repository documents its
own half in detail.

| Part | What it is | Code | Hosting |
|---|---|---|---|
| **get-diced.com** | Card search, card pages, browse pages, the Create List page, and the card data every other part reads | this repository (public, GitHub) | static files on OpenBSD `httpd` |
| **decks.get-diced.com** | Accounts, decks, public deck browser, shared lists, finish odds and deck analysis | `decks_get_diced` (private, on the fleet git hub, never GitHub) | OpenBSD: `relayd` → `httpd` (frontend) + FastAPI/PostgreSQL (API) |
| **Mobile apps** | Android app (released) and iOS app (built, not released). Card search, collection, decks, gameplay | separate repositories | app stores |
| **Discord bot** | `/card` and `[[name]]` card lookups | `discord_bot/bot.py` in this repository | runs on the decks host, pinned to a commit of this repository |

Host details (users, paths, root setup, backups) are in the private decks
repository and in Brandon's vault notes, not here: this repository is public.

## Data flow

```
cards/cards.yaml  ──invoke build──►  site/out  ──invoke deploy──►  get-diced.com
cards/images/     ──invoke deploy (images tree, never deleted)──────────►  get-diced.com/images/
                                                                                       │
             ┌─────────────────────────────────────────────────────────────────────────┤
             ▼                              ▼                          ▼               ▼
     browsers (pages, SPA)     mobile apps (/api/cards/*,     decks.get-diced.com    Discord bot
                               /api/images/*, /images/mobile)  (polls /data/cards/)  (/cards/slug/*.json,
                                                                                      /images/fullsize)
```

- **`cards.yaml` is the only source of card data** ([decision 0002](decisions/0002-cards-yaml-is-the-source-of-truth.md)).
  Nothing is edited downstream of it. Postgres is gone from this repository.
- **The build is deterministic.** A rebuild with no card changes writes
  byte-identical files, so apps and the decks mirror download nothing.
- **decks.get-diced.com mirrors the cards** from
  `https://get-diced.com/data/cards/manifest.json` (its `invoke sync-cards`
  and a cron job). Decks reference cards by `db_uuid` and load images straight
  from get-diced.com; decks keeps no image table.
- **Card ids are permanent.** A `db_uuid` never changes and is never reused:
  apps, decks, shared lists and saved links all hold them.

## What get-diced.com serves

All of it comes from `site/out` (see the path list at the top of
`site/build.py`):

| Path | For | Notes |
|---|---|---|
| `/`, `/table`, `/create-list`, `/privacy` | browsers | the Vite SPA in `frontend/`; searches a generated index client-side |
| `/card/<slug>`, `/browse/<type>` | browsers, crawlers | static pages from `site/templates/` with OG/JSON-LD baked in |
| `/rules`, `/rules/<section>` | browsers, crawlers | static pages built from `site/rules/*.md`, a copy of srg_sim's rules (`invoke rules`) |
| `/api/cards/manifest`, `/api/cards/database`, `/api/images/manifest`, `/images/mobile/…` | mobile apps | frozen: see [mobile sync contract](mobile-sync-contract.md) |
| `/cards/<uuid>.json`, `/cards/slug/<slug>.json` | Discord bot, old third-party links | legacy JSON shapes from the old API; keep them |
| `/data/cards/manifest.json` and its files | decks.get-diced.com | full card export |
| `/images/{fullsize,thumbnails,mobile}/xx/<uuid>.webp` | everyone | a separate tree on the host, outside the releases |
| `/api/shared-lists*` | mobile apps | `307` to decks.get-diced.com, which owns shared lists |
| `/decks`, `/decks/<slug>`, `/finish-calculator` | old links | the SPA sends them to decks.get-diced.com |

There is no application server on get-diced.com. Anything that needs a write
or an account lives on decks.get-diced.com
([decision 0001](decisions/0001-get-diced-is-static.md)).

## Where the old code went

The FastAPI server and the Postgres loaders are deleted (git history keeps
them); Run It Back's code is in the engine's repository, `srg_sim`, under
`run-it-back/`
([decision 0004](decisions/0004-run-it-back-retired.md)). The tag
`pre-static-migration` (on `main`) marks the code before the migration removed anything.
