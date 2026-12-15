# get-diced.com: static-first migration plan

Status: **proposal, for approval.** Nothing on the production server, DNS, certs
or the Discord application has been touched. The prototype lives on branch
`static-migration-plan` (`static_build/`, `tasks.py`, this file).

Decisions already made (2026-12-10):

- Gameplay (Run It Back vs-AI, PvP) ships in the **mobile app**, not the site.
- A future PvP match server runs on its **own dedicated host** with its own
  security surface. It never runs on the get-diced box.
- `cards.yaml` stays the single source of truth for card data. Images are
  produced locally with `helpers/convert_images.py` from scans.
- Workflow automation via **python invoke** tasks is welcome. Python env: `~/data/srg_venv`.

---

## 0. Summary

| | Today | After |
|---|---|---|
| Public host | Ubuntu, nginx → gunicorn/FastAPI → Postgres, `srg` engine binary, Discord bot, Run It Back | OpenBSD, base `httpd` + `acme-client`, **files only**. Shared lists (and future login/deckbuilding) move to a separate `decks.get-diced.com` node; get-diced only redirects to it (§5.1) |
| Publish | `git push`, then `ssh get-diced` and run `backend/app/workflow.sh` (pull, rebuild Postgres, mobile DB, manifests on the server) and separately rsync images | `invoke deploy --host … --apply` on your machine: build, check contract, rsync images, rsync release, switch symlink. No user data on this path. |
| Secrets on public host | `RIB_SECRET_KEY`, `SRG_MATCH_TOKEN_SECRET` (if set), `DISCORD_TOKEN`, Postgres password | TLS private key and ACME account key only (both unavoidable; both created on the box) |
| Installed Android app | works | works unchanged: same URLs, same bytes/shapes (verified, §2) |

The one thing that can't be static is **creating** shared lists, which the
installed app POSTs (§2.3). They move to their own node, `decks.get-diced.com`,
which can later grow logins and deckbuilding. get-diced redirects to it (§5.1)
and publishes the card data it needs (§5.4).

---

## 1. Current inventory

Sources: `backend/app/main.py` and `routers/*`, `frontend/src/**`,
`discord_bot/bot.py`, `SEO.md`, `README.md`, and the Android app at
`~/data/srg_collection_manager_app` (`api/GetDicedApi.kt`, `api/*Repository.kt`,
`ui/*`). Paths without `/api` are served at the root (nginx proxies `/cards`,
`/images` and `/api` to FastAPI).

Users: **W** = website, **A** = Android app (com.srg.inventory 1.0.19),
**B** = Discord bot, **R** = Run It Back.

### 1.1 Card data and SEO

| Route | Users | Fate |
|---|---|---|
| `GET /cards?q=&card_type=&…` (search, filters, paging; reads everything per request) | W (Home, TableView, CardLink, CardImage, DeckGridFromNames) | **Client-side** search over `data/search-index.<hash>.json` (§3.3). The app declares `searchCards` but never calls it. |
| `GET /cards/{uuid}` | W (CardDetail) | **Static** page `card/<uuid>.html` (redirect stub) and compat JSON `cards/<uuid>.json` |
| `GET /cards/slug/{slug}` | W (CardDetail, CardLink, CardImage), **B** | **Static** compat JSON `cards/slug/<slug>.json`, same shape as today. Any re-hosted bot keeps working unchanged. |
| `POST /cards/by-uuids` | W (CreateList, RIB replay) | **Client-side** against the index. The app declares it but never calls it. |
| `POST /cards/by-names` (fuzzy name match) | W (CreateList, ArticlePage, DeckGridFromNames) | **Client-side**. Port `normalize_for_matching` to JS (10 lines). |
| `GET /cards/{uuid}/images` | none found | **Drop.** It returns `.png` URLs that don't exist (images are `.webp`). |
| `GET /card-meta/{slug}` + nginx bot-UA rewrite on `/card/` | crawlers, unfurlers (Discord, Slack, FB…) | **Replaced** by real per-card pages with OG/Twitter/JSON-LD baked in (§3.2). Every client, bot or human, gets the same HTML, so UA sniffing goes away. Confirmed in the prototype. |
| `GET /sitemap.xml` (built per request) | crawlers | **Static** `sitemap.xml` |
| `GET /favicon.ico`, `robots.txt`, `google83a….html` | all | **Static** (already in `frontend/public`) |
| `/articles/*.md`, `/decks`, `/decks/:slug` | W | **Static** (already static files plus SPA) |
| `/lists/<slug>.txt|json` (curated lists in CreateList) | W | Not in git, ever. Either server-only files or dead code. **Open question Q5.** |

### 1.2 Mobile sync (§2 has the full contract)

| Route | Users | Fate |
|---|---|---|
| `GET /api/cards/manifest` | **A** | **Static** file, same JSON |
| `GET /api/cards/database` | **A** | **Static** SQLite file, same schema and rows |
| `GET /api/images/manifest` | **A** | **Static** file, same JSON |
| `GET /images/mobile/xx/<uuid>.webp` | **A** (sync) | **Static** image tree |
| `GET /images/{thumbnails,fullsize}/xx/<uuid>.webp` | W, A (Coil fallback), B, OG tags | **Static** image tree |

### 1.3 Other dynamic features (not Run It Back, not the bot)

| Route | Users | Notes | Options (you decide, §5) |
|---|---|---|---|
| `POST /api/shared-lists` | **A** (3 call sites), W (CreateList share, ArticlePage QR) | Writes user data. The app hardcodes the URL. | **Redirect to `decks.get-diced.com`** (§5.1) |
| `GET /api/shared-lists/{id}` | **A** (QR scan, paste link, deck import), W | Read-only | **Redirect to `decks.get-diced.com`** (§5.1) |
| `DELETE /api/shared-lists/{id}` | nobody (declared in the app, never called) | **Unauthenticated: anyone can delete any list** | **Drop** |
| `GET /api/shared-lists?limit&offset` | nobody | **Unauthenticated: lists every list, so enumerate-then-delete works** | **Drop** |
| `POST /api/submissions/missing-card` | W | Writes `.txt` to `uploads/` | drop+link / minimal API (§5.2) |
| `POST /api/submissions/missing-image` | W | Unauthenticated upload, no size cap, extension from client filename | drop+link / minimal API (§5.2) |
| Finish Calculator, Privacy, Table view UI | W | Already client-side, or will be once `/cards` is client-side | Static |

> **Live issue today, independent of this migration:** the two shared-list
> endpoints together allow anyone to enumerate and delete every saved list. I
> haven't changed anything on the server. Two nginx `location` denies
> (`DELETE` and the bare `GET /api/shared-lists`) would close it now. Say the
> word and I'll draft them.

### 1.4 Run It Back (all leaves the site)

| Route | Users | Fate |
|---|---|---|
| `POST /api/rib/auth/login`, `/logout`, `GET /me` (cookie or `Bearer <access key>`) | R | Removed from site |
| `/api/rib/decks` CRUD, `/{id}/enriched` (shells `srg`) | R | Removed |
| `/api/rib/games` CRUD, `/import`, `/import/check` (shells `srg`) | R | Removed |
| `/api/rib/matches/token`, `/{id}/token` (mints PvP JWTs) | R (PvP) | Removed; moves to the PvP host design |
| `/api/decks/engine-info`, `/enrich`, `/validate` (public, shell `srg`) | R | Removed |
| `/api/games/public`, `/{id}` (public replays) | R | Removed (optionally freeze to static JSON, Q8) |
| SPA `/run-it-back/**` (13 pages, WASM engine 1.4 MB) | R | Removed from the build; the URL serves a "moved to the app" page |
| `srg` engine binary on host, `SRG_BIN`/`SRG_SIM_DIR`/`SRG_CARDS` | R | Removed from host |

The app makes **no** RIB, auth or cookie calls, so removing RIB can't break it.

### 1.5 Discord bot (`srg-discord-bot` systemd unit)

Reads `GET {API_BASE}/cards/slug/{slug}` only, and needs `DISCORD_TOKEN` from
`.env`. Removed from the host. Code stays in the repo. Because
`cards/slug/<slug>.json` stays available as a static file, the bot runs
unchanged from any other machine if you ever want it back (Q4). Small
pre-existing bug: it reads `rules_text`, but the API returns `card_text`, so
embeds never show rules.

### 1.6 Where the old code goes

- Tag `pre-static-migration` on `main` before any removal.
- Move it, don't delete it:
  - `discord_bot/` → `reference/discord_bot/`
  - RIB frontend (`pages/RunItBack`, `runitback/`, `auth/`, `lib/{apiClient,matchServer,ribDecks}.js`) → `reference/run-it-back/frontend/`
  - RIB backend (`routers/rib_*`, `records_public`, `decks_public`, `auth.py`, `rib_*.py`, `mint_user.py`, `create_rib_tables.py`, the RIB models) → `reference/run-it-back/backend/`
  - `PVP_DESIGN.md` and `FRONTEND_FRAME_ASKS.md` move alongside them.
- Nothing under `reference/` is built or deployed. That gives the app team one place to read from.

---

## 2. The mobile sync contract (as it is today)

Verified from the app source (`GetDicedApi.kt`, `ApiModels.kt`,
`CardSyncRepository.kt`, `ImageSyncRepository.kt`, `ImageUtils.kt`,
`QRCodeScanScreen.kt`, `DeckEditorScreen.kt`, `DecksScreen.kt`,
`CollectionViewModel.kt`). Base URL is hardcoded as `https://get-diced.com/`.

### 2.1 What the app calls

| # | Request | Client | Expects |
|---|---|---|---|
| 1 | `GET /api/cards/manifest` | Retrofit+Gson | JSON `{version:int, generated:str, filename:str, hash:str, size_bytes:long, card_count:int, related_finishes_count:int, related_cards_count:int}` |
| 2 | `GET /api/cards/database` | raw OkHttp | 2xx, body = SQLite file (written to `cacheDir/temp_cards.db`) |
| 3 | `GET /api/images/manifest` | Retrofit+Gson | JSON `{version, generated, image_count, images: {<uuid>: {path:"xx/<uuid>.webp", hash:<sha256>}}}` |
| 4 | `GET /images/mobile/<path>` | raw OkHttp | 2xx WebP |
| 5 | `GET /images/{thumbnails,fullsize}/xx/<uuid>.webp` | Coil (only if not bundled or synced) | WebP |
| 6 | `POST /api/shared-lists` | Retrofit (Collection, Decks) **and** raw `HttpURLConnection` (DeckEditor) | Body `{name?, description?, card_uuids[], list_type?="COLLECTION"|"DECK", deck_data?}`. Status **200 or 201**, JSON `{id, url, message}`; the app shows `https://get-diced.com${url}` |
| 7 | `GET /api/shared-lists/{id}` | Retrofit **and** raw `HttpURLConnection` | JSON `{id, name?, description?, card_uuids[], list_type, deck_data?{spectacle_type, slots[{slot_type, slot_number, card_uuid}]}, created_at?}` |

Shared-list ids are pulled out of scanned or pasted URLs only through
`substringAfter("shared=")`. QR codes must keep the form
`https://get-diced.com/create-list?shared=<id>`.

No auth, no cookies, no custom headers. No `ETag`/`If-None-Match`/`If-Modified-Since`.
OkHttp sends `Accept-Encoding: gzip` and decompresses transparently. HTTP/1.1 is fine.

### 2.2 How change detection works

- **Cards:** the app compares the manifest `hash` string with the last hash it
  stored. If they differ it downloads the DB, then **deletes every card and
  re-inserts the cards table, copying columns by name**. `folder_cards` is
  backed up and restored for uuids that still exist. The hash is never checked
  against the downloaded bytes. Only a string inequality triggers a sync.
- **Images:** per uuid, the app downloads when its local hash differs from the
  manifest or the file is missing (bundled assets count). Each image downloads
  separately; a failure is logged and retried on the next sync.

### 2.3 Hazards the new design must respect

1. **Schema drift wipes collections.** The merge uses `SQLiteDatabase.insert()`,
   which swallows errors and returns -1. If the published DB gains, loses or
   renames a `cards` column, inserts fail silently and users end up with an empty
   card table. `folder_cards` is then restored only for cards that exist, i.e.
   none, so collections are lost. **The `cards` column list is frozen.** The build
   and `invoke check` both fail on drift.
2. **A bad download is caught only by luck.** An HTML error page or a truncated
   file usually fails to open as SQLite before the delete, so there's no damage.
   A file that opens but has an empty `cards` table would wipe data. Mitigations:
   - the build refuses a DB with 0 cards
   - rsync writes temp files and renames them (never `--inplace`)
   - the DB and its manifest ship in the same release directory and go live with one symlink switch
   - httpd never falls back to `index.html` for `/api/*`
3. **Unknown routes must 404, not serve the SPA.** Gson would choke on HTML
   (harmless), but an HTML 200 at `/api/cards/database` is the case above.
4. **Images first, manifest second.** The new image manifest only goes live
   after the images it lists are on the host.
5. **Every new DB file means every app re-downloads it** (3.4 MB). That's true
   today too. The first deploy from the new pipeline changes the file bytes
   (`VACUUM`; the SQL content is identical, see §3.6), so every install re-syncs
   once. Rebuilds with no card changes are byte-identical, so they cause no syncs.
6. **POST to a static server fails gracefully.** The app shows "Share failed:
   …", and no data is touched. That's the failure mode if shared-list creation
   is dropped (§5.1).

### 2.4 How the new design serves it

| # | Served from (host path under the httpd root) | Mechanism |
|---|---|---|
| 1 | `api/cards/manifest.json` | `request rewrite`; `.json` → `application/json` |
| 2 | `api/cards/srg_cards_mobile.db` | `request rewrite`; `.db` → `application/octet-stream` |
| 3 | `api/images/manifest.json` | `request rewrite` |
| 4, 5 | `images/…` (separate tree, not per-release) | plain files |
| 7 | `decks.get-diced.com` | `307` redirect (§5.1) |
| 6 | `decks.get-diced.com` | `307` redirect (§5.1); the only write path, and it's off this host |

Versioning and caching: the **manifest is the version**. It's small, always
revalidated, and carries the SHA-256 of the DB and of every image. Bulky files
are only fetched when a hash changes, which is exactly how the app works today,
so it needs no HTTP ETags. `httpd` sends `Last-Modified` and honours
`If-Modified-Since` (verify on the target release), and rsync preserves mtimes.
Browsers revalidate cheaply as a result. Anything content-hashed in its name
(the search index, Vite assets) is cacheable forever.

---

## 3. Build design

### 3.1 Generator choice

**Python + Jinja2, reading `cards.yaml` directly.** No SSG. Reasons:

- Postgres is only ever a derived copy of `cards.yaml` (`create_db.py` drops
  and `load_cards_from_yaml.py` refills on every deploy). Reading the YAML
  removes Postgres from the build entirely.
- The existing mobile-DB code (`create_mobile_db.py`) is Python and is reused
  as-is, so the schema has one owner.
- The interactive parts (search, table, create-list, finish calculator,
  articles) are already a Vite/React SPA. Keep it and point its data layer at
  the static index. Jinja only renders pages that should work without JS
  (cards, browse, sitemap).
- An SSG (Hugo, Eleventy, Astro) would add a second toolchain and a data
  adapter for no gain at 7k pages.

Note: `cards.yaml` has **6,874 cards** today (5,356 main deck, 1,031 singles,
164 entrances, 145 tornado, 76 crowd meter, 62 trios, 40 spectacles), not 8,000+.
The design is sized for well beyond either number.

### 3.2 Output layout (`static_build/out/` → one release directory)

```
index.html, assets/*            Vite SPA build (search, table, create-list, …)
create-list/ table/ decks/ …    served via httpd rewrite to index.html (see §4.4)
card/<slug>.html                per-card page: title, description, canonical,
                                OG + Twitter card, JSON-LD, stats, rules,
                                errata, tags, related cards/finishes, image
card/<uuid>.html                ~300 B stub: canonical + refresh → /card/<slug>
cards/<uuid>.json               legacy GET /cards/{uuid} shape
cards/slug/<slug>.json          legacy GET /cards/slug/{slug} shape (bot)
browse/<type>.html              per card type
data/search-index.<hash>.json   client search index (immutable, hashed name)
data/index.json                 {index: "/data/search-index.<hash>.json", fields, card_count}
data/cards/cards.<hash>.json    full card export for machine consumers (decks node §5.4,
                                srg_sim): every cards.yaml field verbatim (incl.
                                wants_keywords, text_lines_count) + slug
data/cards/manifest.json        {version, generated, hash, card_count, file}
sitemap.xml, robots.txt, favicon.ico, google….html
api/cards/manifest.json         mobile
api/cards/srg_cards_mobile.db   mobile
api/images/manifest.json        mobile
```

Outside the release (persistent on the host):

```
images/{fullsize,thumbnails,mobile}/xx/<uuid>.webp   930 MB, rsynced incrementally
```

**Slug collisions.** Seven names collide when slugified: `muta-lock`,
`trick-or-treat`, `dive-off-the-top-rope`, `brain-buster`, `the-sweet-spot`,
`jumping-piledriver`, `lil-g`. Today `/card/<slug>` returns whichever row
Postgres happens to return first. The build gives the bare slug to the first
card in `cards.yaml` order and `<slug>-<uuid8>` to the rest, so every card has
a stable, unique URL (Q7).

Measured on the prototype (6,874 cards):

| Output | Size |
|---|---|
| Card pages (6,874 full + 6,874 stubs) | 26 MB (avg 3.6 KB per full page) |
| Compat JSON | 18 MB |
| Mobile DB + manifests | 4.5 MB (DB 3.4 MB, image manifest 1.3 MB) |
| Search index | 2.1 MB raw, **475 KB gzip -9** |
| **Total per release (excl. images, SPA)** | **52 MB, 27.5k files** |

Each release starts as a hardlink copy of the live one (`pax -rwl` on the host;
OpenBSD's openrsync has no `--link-dest`), then is rsynced over. Unchanged files
stay hardlinks, and a release costs only what changed (about 2 MB for a one-card
change, measured 2026-12-11).

### 3.3 Search index

One JSON array of positional rows. Column names are published in `data/index.json`:

`uuid, name, slug, type, text, tags, stats[6], division, deck_no, atk_type,
play_order, banned, requirements, release_set, errata, related_cards,
related_finishes, srg_url, srgpc_url, comments, spotlight`

(2026-12-11: full `requirements` and the last four columns were added so the
SPA gets every field `GET /cards` returned; 2.5 MB raw, **505 KB gzip**.
`frontend/src/lib/cardIndex.js` decodes it by the names in `fields`.)

That covers every filter `GET /cards` supports today: substring on
name/text/tags, type, attack type, play order, deck-number range, banned, set,
division list, per-stat `lt/eq/gt/ne`, and requirements `any/none/<stat>`. It
also covers the category-then-deck-number sort and the `by-uuids`/`by-names`
lookups. A linear scan of 7k rows in JS takes well under 10 ms, so no
full-text library is needed. Lunr, MiniSearch and Pagefind were all considered
and don't fit structured filters better than a plain array.

Load cost: one 475 KB gzip download, cached forever by its hashed name, so it's
re-fetched only when cards change. A text-less split only saves ~180 KB gzipped,
so one file is simpler. Revisit at ~20k cards.

### 3.4 Incremental rebuilds (you update `cards.yaml` and images often)

- Every file is written **only if its bytes changed**, atomically (temp +
  rename). Unchanged files keep their mtimes.
- Measured: cold build 30 s. **Rebuild after a change: ~13–16 s.** Rebuild with
  no changes: **0 files written**. Most of the time is the reused mobile-DB code
  re-parsing YAML with the pure-Python loader. Moving it to `CSafeLoader` (as the
  page build already does) gets the whole thing to about 6 s. Not done yet, to
  keep `create_mobile_db.py` untouched.
- The image manifest caches SHA-256s by size and mtime, so only new or changed
  images are re-hashed.
- The mobile DB and both manifests are byte-stable when nothing changed (the
  `generated` timestamp is kept), so a no-op deploy triggers **zero** app syncs.
- A card edit changes its page, its compat JSON, the index file, the mobile DB
  and the DB manifest. rsync ships only those.

### 3.5 Image pipeline

Today: scans → `helpers/convert_images.py --yaml cards.yaml --src <scans> --out <images>`.
That writes `fullsize/`, `thumbnails/` **and** `mobile/` together, rebuilding
when the scan is newer. Then you copy into `backend/app/images` and rsync to the
server. (`backend/app/convert_to_mobile.py` is a second mobile generator with
different settings, 800×1120 instead of full-res q75. A sample shows 299 of 300
mobile images came from `convert_images.py`, so treat `convert_to_mobile.py`
as legacy and retire it.)

New:

1. `invoke images --src <scans>` runs `convert_images.py` into `backend/app/images` (unchanged script).
2. `invoke build` reads `images/mobile/` for the image manifest. It **fails** if
   any fullsize image changed but its mobile copy didn't. That was a real gap: a
   rescanned card's new image never reached the app. File mtimes don't work here
   (copying the tree resets them; all 6,779 looked "stale" by mtime), so the
   build keeps `images/.image_pairs.json` of `(fullsize sha, mobile sha)`,
   seeded from today's tree.
3. `invoke deploy` rsyncs `images/` to the host **before** the release that
   carries the new manifest, and **without `--delete`**, so an incomplete local
   folder can never remove images that apps still reference. Pruning is a
   separate, deliberate step (`helpers/prune_images.py`).

### 3.6 Verification done in the prototype

- New `srg_cards_mobile.db` vs `create_mobile_db.py` output: **identical SQL dump**
  (sha256 of `.dump` equal). Column list matches the frozen contract.
- Manifest shapes match `ApiModels.kt` field-for-field (`invoke check`).
- All 6,779 image-manifest entries exist on disk.
- Same output under `srg_venv` and `venv` (both Python 3.14).

Not done yet: the SPA data-layer port (§4.1). The card-page template is
deliberately plain and still needs the site's styling.

---

## 4. Phased steps (each leaves the site working)

### Publish workflow, all phases (replaces `workflow.sh`)

```
# once
pip install invoke        # into ~/data/srg_venv; everything else is already there

# every update
edit cards.yaml (new cards: leave db_uuid out or null)
invoke uuids                                  # mints their UUIDs into cards.yaml
invoke images --src <scans>                   # if there are scans (runs uuids too)
git commit && git push                        # deploy refuses an uncommitted cards.yaml
invoke deploy                                 # dry run: prints every command
invoke deploy --apply                         # --host defaults to get-diced-static-deploy
```

`deploy` does, in order:

1. Build. `invoke uuids` runs first: any card without a `db_uuid` gets a new
   `uuid4` and `cards.yaml` is rewritten in place in the loader's format
   (`backend/app/cards_yaml.py`, the helpers split out of
   `load_cards_from_yaml.py`, so no Postgres; a no-op file is left untouched).
   This replaces the old `create_db.py` + `load_cards_from_yaml.py` round trip.
   Then `validate_cards.py` runs and stops the build on duplicate or
   malformed `db_uuid`s, bad card types or stats, and dangling `related_*`
   references. It is the only uniqueness check: `build.py`'s uuid maps are
   last-wins, so a copy/paste duplicate would silently drop a card. Image URLs,
   the mobile DB and every collection and deck on `decks.get-diced.com` are keyed
   by `db_uuid`, so this guards the whole contract. Then `build.py` refuses cards
   without a `db_uuid`, and stale mobile images.
2. `invoke check`: the mobile contract.
3. Image guard: one ssh call lists every image's mtime and size on the host. If
   any host copy is newer than the local one and differs, stop (deploys come
   from carbon or dev-921, and the trees can drift; openrsync has no
   `--update`). `--force-images` overrides. This trusts mtimes, so copy images
   between machines with `rsync -a` or `cp -p`, never plain `cp`.
4. rsync images (`--rsync-path=openrsync`), adding new and changing changed,
   never deleting.
5. On the host, `mkdir releases/<timestamp>` and hardlink-copy `current` into it
   (`pax -rwl -p e`; skipped on the very first deploy). Then rsync the build
   over it with `--delete`. rsync writes to a temp file and renames, so changed
   files get new inodes and older releases are never modified.
6. Atomically switch the `current` symlink and keep the last 5 releases.

The decks node picks up the new card data on its own by polling the export
manifest (§5.4). Saved lists never touch this pipeline.

`build.py --shared-lists <dir>` (the check that flags lists referencing missing
cards) stays available. The decks node, or you against a dump of it, can run it.

Rollback is re-pointing `current` at the previous release. Nothing is built on
the host, and the host has no git checkout, Python, Node or Postgres.

`validate_cards.py`, which `workflow.sh` calls, used to exist only on the
server. It is now in the repo at `backend/app/validate_cards.py` (byte-identical
to the server copy) and `invoke build` runs it first (2026-12-11). The old box
must not be retired before that, since it was the only duplicate-`db_uuid` check.

### Phase 1: static build alongside the current site (no traffic change)

1. Finish the generator: site styling on card and browse pages, robots.txt, 404 page.
   **404 done 2026-12-12:** the build writes `errdocs/404.html` (suggests a
   search for a mistyped or renamed card link) and `errdocs/err.html` (other
   errors), served by httpd's `errdocs`; the SPA has a matching `*` route.
   `robots.txt` ships from `frontend/public`. Card/browse page styling remains.
2. Port the SPA data layer. **Done 2026-12-11:** `frontend/src/lib/cardIndex.js`
   implements `searchCards` (`GET /cards`), `cardsByUuids`, `cardsByNames`,
   `findCardByName` and `cardSlug`, returning the backend's JSON shapes; every
   `fetch('/cards…')` in Home, TableView, CardLink, CardImage,
   DeckGridFromNames, CreateList and ArticlePage now calls it, and CardDetail
   reads the static compat JSON. `frontend/scripts/parity.mjs` diffs it against
   a live backend (31 `/cards` queries plus by-names/by-uuids, every field of
   every item): all match production. `invoke build` runs the Vite build and
   `build.py --spa` publishes it at the root, with `.gz` siblings of the index
   and assets for `gzip-static`. In-app card links still open the SPA's
   CardDetail (now fed by `/cards/<uuid>.json`); a direct visit gets the static
   page. Still to do here: shared lists and submissions (need the decks node /
   §5.2), curated `/lists/*` (Q5), and dropping Run It Back from the bundle
   (Phase 3; `/run-it-back` 404s on the new host meanwhile).
3. Article QR codes: compute each article deck's list at build time, with a
   deterministic id (`uuid5(article slug + deck hash)`), and publish them as
   `data/article-decks.json`. The decks node imports them with its card data
   (§5.4), so they exist there under those ids. The QR keeps the
   `create-list?shared=<id>` form, so the app scans it unchanged, and opening an
   article's share dialog no longer creates a new DB row every time.
4. ~~Write `scripts/contract_diff.py`~~ **Done 2026-12-12** (`invoke contract`).
   Against production and a deployment (default: the new host by IP) it diffs
   the card manifest (shape, counts, served DB hash and size), the DB (tables,
   column names/order/types, every row), the image manifest (every entry) plus
   a sample of image bytes against their hashes, a sample of shared lists
   (production serves them; the target 307s GET and POST to the decks node),
   a sample of legacy `/cards/<uuid>` JSON, and 404s for unknown `/api/*`.
   Read-only against production: its one POST goes to the target and the
   redirect isn't followed. First run against `20261212-104604`: all pass.
   The DB file hash differs from production's (expected, §2.3 #5) while every
   row matches; legacy JSON `related_*` lists differ in order only (production
   has no `ORDER BY`; the build keeps `cards.yaml` order). A plain
   `http.server` of `out/` lacks the rewrites, so test a real httpd.
5. ~~Bring in `validate_cards.py`~~ (done 2026-12-11, wired into `invoke build`);
   ~~add the invoke tasks to the README~~ (done 2026-12-12).

Exit: the SPA runs against the static build locally, and `contract_diff` is clean.

### Phase 2: switch traffic on the current host

Needs your approval: changes nginx and the deploy on the current box.

1. Deploy the build to the current box as `releases/…` plus a `current` symlink.
2. nginx `root` → `current`. Static `location`s for `/card/`, `/cards/`,
   `/api/cards/*`, `/api/images/manifest` and `/sitemap.xml` (exact rewrites in
   §4.4, so behaviour matches the future httpd config).
3. nginx still proxies to FastAPI for: `POST /api/shared-lists`,
   `/api/submissions/*`, `/api/rib/*`, `/api/decks/*`, `/api/games/*`, and the
   `/run-it-back` SPA.
4. Stand up the interim `decks.get-diced.com` (§5.1): the existing shared-lists
   router only, against the existing Postgres data, with DELETE and list-all
   removed. Then switch `/api/shared-lists*` and `/create-list?shared=` on
   get-diced to the 307/302 redirects. Test the redirects with the app on an
   emulator before changing anything public.
5. Remove the bot-UA `/card-meta` rewrite; static pages cover crawlers.
6. Watch nginx logs for a week: 404s and any remaining hits on `/cards?…`
   (third-party users of the old API, Q9).

Rollback: point nginx back at the old config (keep it as `srg.conf.pre-static`).

### Phase 3: remove Run It Back and the bot

Needs your approval: stops services, touches the Discord application.

1. `pg_dump -Fc srg_cards --exclude-table='rib_*'` (Run It Back is dropped
   entirely, Q11: its tables aren't archived), plus a tarball of `uploads/`.
   Copy both off-host and encrypt them (e.g. `age`). Store them on your machine
   and one offline copy. **Nothing is deleted.** The DB stays on the old box
   until it's decommissioned.
2. Stop and disable `srg-discord-bot`. Remove its `.env` from the host. Then
   reset the bot token in the Discord developer portal, which invalidates the
   copy that sat on a public box.
3. Remove the RIB and decks/games routers from `main.py`. Stop setting
   `RIB_SECRET_KEY`/`RIB_COOKIE_SECURE`/`SRG_MATCH_TOKEN_SECRET` in the unit.
   Remove the `srg` binary.
4. Frontend: remove the RIB routes and footer link. `/run-it-back/*` serves a
   static "Run It Back is moving to the app" page.
5. Repo: tag, then move the code under `reference/` (§1.6).
6. FastAPI is now only the shared-list POST and, if kept, submissions.

### Phase 4: stand up OpenBSD in parallel

Nothing public points at it yet.

1. Linode: OpenBSD isn't a stock image. Install from the `miniroot` image onto
   a raw disk (Linode's documented custom-distro path). Q10.
2. Base system only:
   - `httpd`, `acme-client`, `pf`, `openrsync`. Confirmed on 8.0: openrsync
     has no `--link-dest` and no `--update`, and there's no `rsync` in `PATH`,
     so every rsync passes `--rsync-path=openrsync`. We stay base-only (no
     `pkg_add rsync`); §3.2 and the deploy steps above work around both.
   - user `deploy`, SSH key only, `restrict` in `authorized_keys`. Not in
     wheel; owns only `/var/www/htdocs/get-diced`. (Built 2026-12-11 without a
     `command=` wrapper: the non-wheel, docroot-only user is the limit. A
     forced-command wrapper can come later.)
   - `sshd`: no root login, no passwords.
   - `pf`: allow 22 (limit to your IPs if practical), 80, 443; `max-src-conn-rate`
     on 443.
3. `httpd.conf` as in §4.4; get a staging cert first (see §4.5).
4. Deploy to it with `invoke deploy --apply` (alias `get-diced-static-deploy`).
   Done 2026-12-11: host `get-diced-static`, 172.239.53.61, OpenBSD 8.0; see
   `docs/get-diced-static-handoff.md`.
5. Test without DNS:
   - `curl --resolve get-diced.com:443:<new-ip> …` against every route in §2.1
   - `contract_diff.py` against the new IP (passes over HTTP by IP, 2026-12-12;
     rerun over HTTPS once the cert is in: `invoke contract --target https://…`)
   - an Android emulator with a hosts override (`-writable-system`) to run a
     real sync, a QR scan and a share

### Phase 5: cutover

1. T-48 h: lower the TTL on the `get-diced.com` A record (no AAAA exists; `www`
   is a CNAME to it, Q6) to 300 s.
2. Cert handover (§4.5): the new box holds a valid production cert **before** DNS moves.
3. Freeze: deploy the same release to both boxes. Shared lists need no copy:
   both boxes redirect to `decks.get-diced.com`, which is a separate DNS name and
   doesn't move in this cutover.
4. Flip A/AAAA to the new box.
5. During the TTL tail, both boxes take traffic and serve identical files.
6. Watch `httpd` logs for 404s on the paths in §2.1 and §1.1.
7. Keep the old box running, unchanged, for at least 2 weeks.

**Rollback:** flip DNS back (5-minute TTL). The old box still has its cert,
nginx and data. Nothing user-written lives on either box. After 2 quiet weeks
(and with your approval), take the final `pg_dump` and decommission the old box.

### 4.4 Draft `httpd.conf` (port-80 version live on the new host since 2026-12-11)

**Rewrites are re-matched.** After `request rewrite`, httpd matches the
locations again against the new path. The first draft sent
`/api/cards/manifest` → `/api/cards/manifest.json` straight into the `/api/*`
404 and broke every mobile sync route. Rule: **any rewrite target that falls
under a `block` location needs its own `pass` location above it.** The `/card/`,
`/cards/` and SPA rewrites only work because nothing later catches their targets;
keep it that way when adding rules.

```
types {
    include "/usr/share/misc/mime.types"
    application/octet-stream db
    application/wasm wasm
}

server "get-diced.com" {
    alias "www.get-diced.com"
    listen on * port 80
    listen on :: port 80
    location "/.well-known/acme-challenge/*" {
        root "/acme"
        request strip 2
    }
    # Same as the old nginx: every http request goes to the https apex.
    location * { block return 301 "https://get-diced.com$REQUEST_URI" }
}

# www → apex, as the old nginx does (its `if ($host = www…)` block).
server "www.get-diced.com" {
    listen on * tls port 443
    listen on :: tls port 443
    tls {
        certificate "/etc/ssl/get-diced.com.fullchain.pem"
        key "/etc/ssl/private/get-diced.com.key"
    }
    location * { block return 301 "https://get-diced.com$REQUEST_URI" }
}

server "get-diced.com" {
    listen on * tls port 443
    listen on :: tls port 443
    tls {
        certificate "/etc/ssl/get-diced.com.fullchain.pem"
        key "/etc/ssl/private/get-diced.com.key"
    }
    hsts max-age 31536000
    root "/htdocs/get-diced/current"
    gzip-static                          # serves foo.gz if present (7.1+)
    errdocs "/htdocs/get-diced/current/errdocs"  # 404.html, err.html from the build
    connection max request body 65536    # /api/shared-lists POSTs must fit before the 307
    errdocs "/htdocs/get-diced/current/errdocs"

    # Images live outside releases.
    location "/images/*" { root "/htdocs/get-diced"; }

    # Shared lists live on the decks node (§5.1). 307 keeps POST + body.
    location "/api/shared-lists*" {
        block return 307 "https://decks.get-diced.com$REQUEST_URI"
    }
    location match "^/create%-list" {      # only links that carry ?shared=
        # httpd can't match on the query string; the SPA's create-list page
        # redirects client-side when ?shared= is present (or move create-list
        # to the decks site entirely and redirect unconditionally here).
        request rewrite "/index.html"
    }

    # Mobile sync: same URLs as today.
    location "/api/cards/manifest"  { request rewrite "/api/cards/manifest.json" }
    location "/api/cards/database"  { request rewrite "/api/cards/srg_cards_mobile.db" }
    location "/api/images/manifest" { request rewrite "/api/images/manifest.json" }
    location "/api/cards/manifest.json"       { pass }   # rewrite targets: see above
    location "/api/cards/srg_cards_mobile.db" { pass }
    location "/api/images/manifest.json"      { pass }
    location "/api/*" { block return 404 }     # never fall through to the SPA

    # Cards: clean URLs, no directory redirects.
    location match "^/card/([%w%-]+)$"       { request rewrite "/card/%1.html" }
    location match "^/cards/slug/([%w%-]+)$" { request rewrite "/cards/slug/%1.json" }
    location match "^/cards/(%x+)$"          { request rewrite "/cards/%1.json" }
    location match "^/browse/([%w%-]+)$"     { request rewrite "/browse/%1.html" }   # added 2026-12-11: the header links here

    # SPA routes (query strings such as ?shared= must survive the rewrite: TEST).
    # Lua patterns have no (a|b) alternation, so each route needs its own line;
    # a combined "^/(table|decks|...)" rule silently never matches (found 2026-12-12).
    location match "^/table/?$"                { request rewrite "/index.html" }
    location match "^/decks/?$"                { request rewrite "/index.html" }
    location match "^/finish%-calculator/?$"   { request rewrite "/index.html" }
    location match "^/privacy/?$"              { request rewrite "/index.html" }
    # (submit-missing-card/-image removed 2026-12-12 with the forms: they 404.)
    location match "^/decks/[%w%-]+$" { request rewrite "/index.html" }
    location match "^/run%-it%-back" { request rewrite "/run-it-back.html" }
}
```

Points to verify on the real box:

- `request rewrite` keeps the query string (`/create-list?shared=…` is what the
  app's QR codes and old links use).
- `gzip-static` is available on the installed release. The build emits `.gz`
  siblings for the search index and the SPA's `assets/*.{js,css,wasm}` (the only
  big per-visit downloads); httpd needs `gzip-static` in the server block.
- ~~`Last-Modified`/`If-Modified-Since` behaviour.~~ Confirmed: 304.
- `httpd` speaks HTTP/1.1 only, which is the requirement.
- TLS: `acme-client` must write the **full chain**. Android 8+ (the app's
  minSdk 26) trusts ISRG Root X1.

### 4.5 Certificate handover (HTTP-01 needs DNS on the new box)

Recommended: **forward ACME challenges from the old box before cutover.**

1. On the old nginx, in the port-80 server, add
   `location /.well-known/acme-challenge/ { try_files $uri @newbox; }` and
   `location @newbox { proxy_pass http://<new-ip>; }`. The old box's own certbot
   still finds its local challenge files first, so its renewals keep working.
2. `/etc/acme-client.conf` names both hosts, like the current cert
   (SAN `get-diced.com`, `www.get-diced.com`):
   `domain get-diced.com { alternative names { www.get-diced.com } domain key "/etc/ssl/private/get-diced.com.key" domain full chain certificate "/etc/ssl/get-diced.com.fullchain.pem" sign with letsencrypt }`.
   The old port-80 server already answers `www` too, so the forwarded
   challenge works for both names.
   On the new box, run `acme-client -v get-diced.com` against **staging** first,
   then production. Let's Encrypt follows DNS to the old box, which forwards the
   challenge to the new box. The new box ends up with its own key and a valid cert.
3. Cron `acme-client get-diced.com && rcctl reload httpd` daily on the new box.
4. After cutover, remove the forwarding block from the old nginx.

Alternative if touching the old nginx is unwanted: copy the current cert and
key to the new box over SSH, then let `acme-client` issue its own cert after
cutover. This moves private-key material between hosts, so it's second choice.

Never: cut over with a self-signed or staging cert. OkHttp rejects it and every
sync fails until it's fixed.

---

## 5. Decisions for you

### 5.1 Shared lists → `decks.get-diced.com` (recommended)

Shared lists are popular and may grow into deckbuilding with logins, so they
deserve a real application. That application belongs **on its own node**, the
same way PvP gets its own host. get-diced stays 100% static and never holds a
session secret or user data.

**How installed apps keep working.** They hardcode
`https://get-diced.com/api/shared-lists` and parse `shared=<id>` from links.
httpd can't proxy, but it can redirect:

| Request on get-diced (static httpd) | Response |
|---|---|
| `POST /api/shared-lists` | `307` → `https://decks.get-diced.com/api/shared-lists` (307 keeps method and body) |
| `GET /api/shared-lists/<id>` | `307` → `https://decks.get-diced.com/api/shared-lists/<id>` |
| `GET /create-list?shared=<id>` (links and QR codes already in circulation) | Served by the SPA as today, which fetches the list through the redirect above. httpd can't branch on query strings, so if `create-list` moves to the decks site, the SPA page redirects client-side when `?shared=` is present. |

httpd locations match paths, not methods. That's fine here because the two
`/api/shared-lists` paths differ, and the decks node simply doesn't implement
list-all or DELETE.

The decks node must return the **same shapes** as today (§2.1 rows 6 and 7),
including a `url` of the form `/create-list?shared=<id>`. The app prefixes that
with `https://get-diced.com`, and the 302 above carries the user on to the decks
site, so old and new links both work.

**Expected app behaviour (must be tested on an emulator before cutover):**

| Call site | HTTP client | Expected with 307 |
|---|---|---|
| Collection share, Decks share (Retrofit) | OkHttp 4.12 | follows 307, re-sends the POST body to the new host. Works. |
| Every list read: QR scan, paste link, deck import | OkHttp / `HttpURLConnection` GET | follows the redirect (https → https). Works. |
| DeckEditor share (`HttpURLConnection` POST) | Android's built-in client | likely **does not** follow 307 for POST, so the user sees the existing "Share failed" toast. **No data loss.** Fixed by an app update that calls `decks.get-diced.com` directly. |

If the emulator test shows the Retrofit POST doesn't follow, the fallback is
`relayd` (OpenBSD base) in front of httpd, forwarding just `/api/shared-lists*`
to the decks node. That works but adds a forwarding path through the static box,
so it's second choice.

**Interim, until the new decks site exists:** run the existing FastAPI
shared-lists router (only that router, nothing else) as `decks.get-diced.com`.
It can stay on the current box after Phase 3 strips RIB and the bot, or move to
a small new node. It already returns the exact shapes the app expects and
already holds every list in Postgres, so no data has to move. Fix the two
unauthenticated routes (DELETE, list-all) first.

**What get-diced no longer does:** store lists, pull them back on deploy, or
check them against `cards.yaml`. The decks node does all three; see §5.4. The
prototype's `invoke pull-lists` and `build --shared-lists` move there.

#### Decks node API: anonymous by default, accounts optional

Requirements (2026-12-10): the app stays unauthenticated, so anyone must be able
to **create a list without logging in**. Signing in is optional and adds the
ability to **maintain** a collection of lists and decks. The app can be updated
to a new API.

| Capability | Who | Mechanism |
|---|---|---|
| Create a list or deck | anyone | `POST /api/v2/lists`, returning `{id, url, edit_token}` |
| Read a list or deck | anyone holding the id | `GET /api/v2/lists/{id}`. Ids are random UUIDv4 (unguessable); there is **no** list-all or search over other people's lists |
| Edit or delete one list | whoever created it | `edit_token`: random 256-bit, shown once; the server stores only its SHA-256 (same pattern as today's RIB access keys). Sent as `Authorization: Bearer <edit_token>` on `PUT`/`DELETE /api/v2/lists/{id}` |
| Keep a collection of decks/lists across devices | signed-in user | account session (web: host-only cookie on `decks.get-diced.com`; app: bearer token from a sign-in flow) |
| Claim anonymous lists into an account | signed-in user | `POST /api/v2/me/claim` with one or more `edit_token`s. The app keeps its tokens locally, so signing in later adopts everything already shared from that device |
| v1 compatibility | installed apps | `POST /api/shared-lists` and `GET /api/shared-lists/{id}` with today's exact shapes (§2.1), reached through get-diced's 307. They create v2 lists with no `edit_token` returned (old clients can't store one). No DELETE, no list-all. |

Guardrails for anonymous writes, since they're the public attack surface:
- cap the body size and the number of cards; validate every uuid against the card mirror (§5.4)
- cap name/description lengths and escape them on render
- rate-limit per IP (pf or the app)
- keep no PII for anonymous lists

None of this touches get-diced. The migration only needs the v1 rows (the
interim router already provides them). Everything else is the decks project.

**App update (when convenient):** call `https://decks.get-diced.com/api/v2/…`
directly, store `edit_token`s, and keep parsing `shared=<id>` links. That
removes the dependency on redirects, including the DeckEditor POST that likely
doesn't follow a 307. get-diced keeps the redirects for older installs.

Alternatives considered:

- A FastCGI write shim on the static box. That puts user data on the public box,
  and you'd have to move it off later anyway.
- Dropping list creation. That breaks a popular feature.

### 5.2 Missing-card / missing-image submissions

Options:

- **Drop** and link to a GitHub issue template (the repo is public), or an email address or form.
- **Keep**, as an endpoint on the decks node (never on get-diced). It's still an unauthenticated upload surface unless it sits behind the decks login.

Recommendation: drop and link. Existing `uploads/` are archived in Phase 3.

### 5.3 Legacy card JSON (`/cards/<uuid>`, `/cards/slug/<slug>`)

18 MB, zero runtime cost, and it lets the bot or any third party keep working.
Recommendation: keep. Drop it if the Phase 2 logs show no external use.

### 5.4 How `decks.get-diced.com` gets card and image data

get-diced publishes everything as static public files, so the decks node needs
no credentials or private channel. It reads what anyone can read.

- **Images: hotlink.** Pages on the decks site use
  `<img src="https://get-diced.com/images/{thumbnails,fullsize}/xx/<uuid>.webp">`.
  Cross-origin `<img>` needs no CORS, and nothing is copied.
- **Card data: mirror it server-side, same pattern as the app.** OpenBSD `httpd`
  can't send `Access-Control-Allow-Origin`, so pages on `decks.get-diced.com`
  can't `fetch()` JSON from get-diced. Instead the decks node:
  1. polls `https://get-diced.com/data/cards/manifest.json`
     (`{version, generated, hash, card_count, file}`), on a timer and when told to;
  2. when the hash changes, downloads the referenced
     `data/cards/cards.<hash>.json` (all `cards.yaml` fields, normalized) and
     checks its SHA-256;
  3. loads it into its own DB and serves it to its own pages from its own origin.

  The build adds this export next to the search index. It's one more file of
  about the same size, using the same write-if-changed logic. Alternatively,
  `invoke deploy` could push the export to the decks node over SSH, but polling
  keeps get-diced's deploy free of a second host's credentials.
- **Integrity against card changes** (which you make often). On each import the
  decks node reports saved lists or decks that reference a uuid no longer present
  (a removed card, or a uuid that changed). The rule stays the same: never
  regenerate a `db_uuid`. The get-diced build already refuses a card without
  one, and the decks node should refuse an import that drops more than N cards
  at once.
- **Login, if added, is scoped to the decks host.** Cookies are host-only (no
  `Domain=` attribute), so they're never sent to get-diced, and its session
  secret, DB and backups live only on that node.

---

## 6. Secrets and data

### 6.1 Secrets

| Secret | Today | After |
|---|---|---|
| `RIB_SECRET_KEY` (session signing) | systemd unit env | **Gone.** RIB leaves the site. |
| `RIB_COOKIE_SECURE` | unit env | Gone (not secret) |
| `SRG_MATCH_TOKEN_SECRET` | unit env if PvP was deployed (default is a dev fallback) | **Gone from get-diced.** Lives only on the future PvP host. |
| `DISCORD_TOKEN` | `.env` on the host | **Removed from the host; reset in the Discord portal** (Phase 3) |
| Postgres password | **hardcoded in `backend/app/database.py`, in a public repo** | Treat as compromised. No Postgres on the new host. Rotate it on the old box, and read it from the environment on any machine that keeps Postgres. |
| TLS private key, ACME account key | certbot on the old box | `/etc/ssl/private` and `/etc/acme`, root 0600, created on the box. Unavoidable. |
| Deploy SSH key | — | Private half on your machine only; public half restricted in `authorized_keys` |
| Decks node (§5.1) | — | Holds its own DB credentials and, later, its session secret, **on that node only** |

Result: **no application secrets on the public host.**

### 6.2 Data

| Data | Fate |
|---|---|
| Card tables in Postgres | Derived from `cards.yaml`. Not migrated; included in the archive dump anyway. |
| `shared_lists` | Stay in Postgres and are served by the interim decks node (§5.1). Backups and integrity checks against card data happen there (§5.4). Included in the Phase 3 archive dump too. |
| `rib_users` (emails + key hashes), `rib_decks`, `rib_game_records`, `rib_matches` | **Not archived** (Q11, 2026-12-12: Run It Back dropped entirely). They stay in the old box's DB, untouched, until the box is decommissioned, and go with it. |
| `uploads/missing_cards`, `uploads/missing_images` | Tarball in the same archive |

---

## 7. Open questions

1. **Shared lists → `decks.get-diced.com`** (§5.1). This needs a new DNS name
   and cert, both of which need your approval. OK to run the existing
   FastAPI shared-lists router there as the interim? On the current box after
   Phase 3, or on a new small node? Once the emulator test passes, an app update
   pointing straight at the decks host would also fix the DeckEditor share path.
   Decks-node sign-in method (passkeys, email magic link, OAuth) can wait. It
   doesn't block this migration.
2. **Submissions:** drop and link, or keep (§5.2)? If dropping, where should the link point?
   **Answered 2026-12-12: dropped, no link** (people who use the site contact
   Brandon directly). Pages, routes and footer links removed.
3. **Legacy card JSON:** keep (§5.3)?
4. **Discord bot:** retire for good, or re-host elsewhere later? It works
   unchanged against the static JSON, with a new token.
   **Answered 2026-12-12: retired for good.** Phase 3 stops it and resets the token.
5. **`/lists/<slug>.txt|json`:** do these exist on the server (`ls` the nginx
   root)? If so, they come into the repo. If not, the code path is dead.
   **Answered 2026-12-12: dead.** No `lists/` in the old nginx root, build or
   repo, and nothing links to `?list=`. The loader is removed from CreateList.
   (The hand-written deck reviews are `frontend/public/articles/*.md` at
   `/decks/<slug>`, which work.)
6. **Hostnames:** does `www.get-diced.com` (or any other name or AAAA record)
   exist? It goes on the cert and in `httpd.conf`. **Partly answered
   2026-12-12:** `get-diced.com` has an A record only, no AAAA, and the Cloud
   Firewall blocks inbound IPv6, so cutover flips the A record alone. Don't add
   an AAAA (the new host has a SLAAC address, but v6 is firewalled).
   `www.get-diced.com` is a CNAME to the apex, so it follows the flip; it still
   needs to be on the cert and in `httpd.conf`. **Old nginx (checked
   2026-12-12):** http → `https://get-diced.com` for both names; https `www` →
   301 to the apex; the live cert's SAN is `get-diced.com, www.get-diced.com`
   (Let's Encrypt, expires 2027-01-30). §4.4 and §4.5 now do the same.
7. **Slug collisions:** is "first card in `cards.yaml` keeps the bare slug" OK
   for the 7 duplicate names?
8. **Public RIB replays** (`/api/games/public`): freeze them as static pages, or drop?
   **Answered 2026-12-12: dropped.** Run It Back isn't a web feature any more;
   it's desktop or mobile only. No replay pages, no web RIB.
9. **Answered 2026-12-12: skipped.** Forward progress; anyone affected will
   contact Brandon. (Original question kept below.)
   **Third-party API users:** before Phase 3, can you run a 30-day log summary
   on the old box? For example:
   `awk '{print $7}' /var/log/nginx/access.log* | cut -d? -f1 | sed -E 's#/[0-9a-f]{32}#/:uuid#;s#/slug/.*#/slug/:s#' | sort | uniq -c | sort -rn | head -50`,
   plus the user agents hitting `/cards`.
10. **Linode + OpenBSD:** a custom install is fine? Which OpenBSD release?
11. **RIB archive retention:** how long to keep `rib_users` emails?
    **Answered 2026-12-12: Run It Back is dropped entirely.** The Phase 3
    archive leaves out the `rib_*` tables (emails, decks, game records,
    matches); they go with the old box when it's decommissioned. The app keeps
    its own storage, and the RIB code stays under `reference/` (§1.6).
12. **"8000+ cards":** `cards.yaml` has 6,874. Is anything missing from it
    (cards not yet entered, or variants counted separately)?
13. **Is there an iOS app**, or any client besides the Android app? I only found the Android one.
    **Answered 2026-12-12:** yes, an iOS app matching the Android one is built
    but not released (waiting on a signed rights release). Before it ships,
    check that it uses the same §2.1 contract, and rerun `invoke contract`.
