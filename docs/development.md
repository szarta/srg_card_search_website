# Development

How to build, preview, check and deploy get-diced.com. For what the parts
are, see [architecture](architecture.md); for why they are that way, see
[decisions](decisions/README.md).

## Setup

    python -m venv ~/data/srg_venv
    ~/data/srg_venv/bin/pip install -r site/requirements.txt
    cd frontend && npm ci          # or let `invoke spa` do it the first time

- Node: `npm run build` works on Node 18, but the Vite dev server needs
  Node 20.19 or later (`nvm install 20.19.0`).
- Deploying needs the ssh alias `get-diced-static-deploy`: a non-wheel user
  that owns only the docroot. Root changes on the host go through its admin.

## Layout

| Path | What it is | Read before changing it |
|---|---|---|
| `cards/cards.yaml` | all card data | [0002](decisions/0002-cards-yaml-is-the-source-of-truth.md), [0006](decisions/0006-card-name-capitals.md) |
| `cards/logos.yaml`, `cards/card_logos.py` | logo ids and names; the logo checks and `invoke logos` | [0010](decisions/0010-logos-decide-finish-links.md) |
| `cards/cards_yaml.py` | reads and writes `cards.yaml` (key order, formatting, new `db_uuid`s); the only way to rewrite it | [0002](decisions/0002-cards-yaml-is-the-source-of-truth.md) |
| `cards/images/` | card images, not in git | [0008](decisions/0008-deploys-never-delete-images.md) |
| `site/` | `build.py` (cards.yaml → `site/out`), card/browse page templates, `skill_cards.py` | the [mobile sync contract](mobile-sync-contract.md) |
| `site/rules/`, `site/rules_pages.py` | a copy of srg_sim's `rules/` pages, and the code that turns them into get-diced.com/rules. Edit the rules in srg_sim, then `invoke rules`; never here | srg_sim's `rules/README.md` |
| `mobile/` | `create_mobile_db.py` (the apps' SQLite schema, used by the build), `contract_diff.py` (deployment diff) | the [mobile sync contract](mobile-sync-contract.md) |
| `frontend/` | the Vite + React SPA (search, table, Create List) | |
| `tools/` | run by hand: `validate_cards.py` and `validate_data.py` (checks and the data report), `add_card.py` (one new main deck card with its image), `convert_images.py` and `prune_images.py`, `check_docs.py`, `supershow_app.py` (compares a Supershow App export, the record of origin for divisions, with `cards.yaml`; confirmed name pairings in `supershow_app_map.yaml`), older data utilities | [0005](decisions/0005-data-problems-are-reported.md), [procedures/add-card-images.md](procedures/add-card-images.md) |
| `discord_bot/` | the Discord bot; runs on the decks host, pinned to a commit | its deployment is in the decks repo and vault notes |
| `tasks.py` | the `invoke` tasks below | |

## Tasks

Run from the repo root. `invoke --list` lists them; `invoke --help <task>`
gives the options.

| Task | What it does |
|---|---|
| `invoke uuids` | Give new cards a `db_uuid` and normalise `cards.yaml` in place. Commit the result. |
| `invoke logos` | Lists competitors whose finish links differ from their logos. `--apply` rewrites `related_finishes` from the logos; commit the result. |
| `invoke pull-images` | Dry run: lists images the host has that this machine lacks or has older. `--apply` copies them (keeping their modification times); never deletes or overwrites a newer local image. |
| `invoke images --src DIR` | Convert source images to fullsize, thumbnail and mobile WebP (runs `uuids` first; `--dry-run` to preview). |
| `invoke rules` | Copy srg_sim's rules pages (`../srg_sim/rules`, or `--src DIR`) into `site/rules/`. Review the diff and commit it; the build makes `/rules` from the copy. A new page also needs its place in `site/rules_pages.py`'s `ORDER`. |
| `invoke spa` | Build the SPA into `frontend/dist`. |
| `invoke build` | `uuids` → `validate_cards.py` (stops on a duplicate `db_uuid`, a bad field, or finish links that differ from the logos) → `spa` → `site/build.py` into `site/out`. `--skip-spa` reuses the last SPA build; `--skip-mobile` skips the DB and manifests. |
| `invoke validate` | Data report for fixing by hand. Changes nothing. `--only images,capitals,…`, `--out FILE`. |
| `invoke check` | Check `site/out` against the mobile sync contract. |
| `invoke deploy` | Dry run: prints every step. |
| `invoke deploy --apply` | `build` → `check` → push images → new release dir → switch `current` → keep the last 5 releases. Refuses an uncommitted `cards.yaml` (`--allow-dirty`), an image on the host that this machine lacks (run `pull-images`), or a newer image on the host (`pull-images`, or `--force-images`). |
| `invoke contract --target URL --prod URL` | Diff two deployments' mobile/API contract. Read-only against `--prod`. |

The procedures for the common jobs are in [procedures/](procedures/).

## Local preview

`npm run dev` in `frontend/` serves card data from `site/out` and
images from `cards/images`, so run `invoke build` first. Shared lists go
to decks.get-diced.com (`VITE_DECKS_API` overrides it). The card and browse
pages are static (`site/templates`) and share
`frontend/src/styles/site.css` with the SPA, so check them in
`site/out` after a build.

## Checks

- `cd frontend && npx eslint src` lints the SPA.
- `ruff check --select F tasks.py tools mobile site` catches Python
  errors and unused names.
- `invoke check` runs on every deploy; `invoke validate` is a report, never a
  gate.
- `tools/check_docs.py` checks that links between Markdown files resolve.

## Host notes

- OpenBSD ships only `openrsync`: no `--link-dest`, no `--update`, and every
  rsync needs `--rsync-path=openrsync`. `tasks.py` handles all of it.
- `httpd` matches locations again after a `request rewrite`, and its
  `location match` patterns are Lua patterns, which have no `(a|b)`
  alternation. A new SPA route needs its own location block, which is a root
  change on the host.
- Custom error pages come from `errdocs/` in the release.
