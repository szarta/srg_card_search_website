# get-diced (srg_card_search_website)

get-diced.com: a static SRG Supershow card search site built from
`cards/cards.yaml`, and the card data source for the mobile apps, the
Discord bot and decks.get-diced.com. It is not the decks site (accounts,
decks, shared lists: the private `decks_get_diced` repository) and not the
mobile apps. This repository is public on GitHub: no host addresses, user
data or secrets in anything you commit.

## Layout

| Path | What it is | Read before changing it |
|---|---|---|
| `cards/cards.yaml`, `cards/logos.yaml` | all card data; logos decide finish links | `docs/decisions/0002`, `0005`, `0006`, `0010` |
| `site/build.py`, `mobile/create_mobile_db.py` | the build and the mobile DB | `docs/mobile-sync-contract.md` |
| `tasks.py` | build, check, deploy | `docs/decisions/0008` (image upload rules) |
| `frontend/` | the SPA | `docs/decisions/0001` (no server-side features) |
| `site/rules/` | copy of srg_sim's `rules/`, built into get-diced.com/rules | edit in srg_sim, then `invoke rules` |
| `discord_bot/` | live on the decks host, pinned to a commit | the decks repo's docs |

Docs index: `docs/README.md`. Commands: `docs/development.md`.

## Rules

- **Card data:** edit only `cards.yaml`. Report data problems with
  `invoke validate`; change card data only when Brandon asks for that change.
  Rewrite the file only through `cards_yaml.normalize_entries` +
  `write_yaml`, so the diff holds only the intended change.
- **Finish links come from logos.** Set a card's `logos` (new ids go in
  `cards/logos.yaml`), then `invoke logos --apply`; never edit
  `related_finishes` by hand.
- **Never change or reuse a `db_uuid`.** Apps, decks and shared lists hold
  them.
- **The mobile contract is frozen.** Don't add, drop or rename `cards`
  columns or manifest fields; `invoke check` must pass.
- **Deploys:** `invoke deploy` (dry run) first. `--apply`, pushing, and
  anything touching the host need Brandon's go-ahead each time. The deploy
  refuses an uncommitted `cards.yaml`; commit Brandon's edits only when he
  asks.
- **Root changes on the host** (httpd.conf, certs, pf) go to the host admin
  through Brandon's vault note for the host, never directly.
- Leave untracked files you didn't create alone.

## Checks before committing

    cd frontend && npx eslint src && npm run build
    ruff check --select F tasks.py tools mobile site
    python3 tools/check_docs.py
    ~/data/srg_venv/bin/invoke build --skip-spa && ~/data/srg_venv/bin/invoke check

## Maintaining this file

This file is loaded into every session. A line belongs here only if it
changes what an agent does.

- Rules and their reasons, not history.
- No live numbers, ids or statuses. Name the file or command that has the
  current value.
- State a thing once. Link instead of restating.
- Prefer the imperative.
- Per-person facts go in the agent's memory, not here.
- When a section stops being true, delete it in the commit that makes it
  untrue.
