# Mobile sync contract

The Android app (and the unreleased iOS app, which must use the same contract)
syncs cards and images from get-diced.com. The base URL is hardcoded as
`https://get-diced.com/`, so these paths and formats are permanent. **Read this
before changing anything the build writes under `api/` or `images/`, the
`cards` table, or how deploys order their uploads.**

`invoke check` enforces the parts a machine can check (manifest fields, DB
hash, frozen `cards` columns, every listed image present) and runs on every
deploy. `invoke contract --target URL --prod URL` diffs two deployments.

Verified from the app source (`GetDicedApi.kt`, `ApiModels.kt`,
`CardSyncRepository.kt`, `ImageSyncRepository.kt`, `ImageUtils.kt`,
`QRCodeScanScreen.kt`, `DeckEditorScreen.kt`, `DecksScreen.kt`,
`CollectionViewModel.kt`) in December 2026, while planning the static
migration ([archived plan](archive/static-migration-plan.md) §2).

## What the app calls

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

## How change detection works

- **Cards:** the app compares the manifest `hash` string with the last hash it
  stored. If they differ it downloads the DB, then **deletes every card and
  re-inserts the cards table, copying columns by name**. `folder_cards` is
  backed up and restored for uuids that still exist. The hash is never checked
  against the downloaded bytes. Only a string inequality triggers a sync.
- **Images:** per uuid, the app downloads when its local hash differs from the
  manifest or the file is missing (bundled assets count). Each image downloads
  separately; a failure is logged and retried on the next sync.

## Hazards every build must respect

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
  , so every install re-syncs
   once. Rebuilds with no card changes are byte-identical, so they cause no syncs.
6. **POST to a static server fails gracefully.** The app shows "Share failed:
   …", and no data is touched. That's the failure mode if shared-list creation
   is dropped (see [architecture](architecture.md)).

## How get-diced serves it

| # | Served from (host path under the httpd root) | Mechanism |
|---|---|---|
| 1 | `api/cards/manifest.json` | `request rewrite`; `.json` → `application/json` |
| 2 | `api/cards/srg_cards_mobile.db` | `request rewrite`; `.db` → `application/octet-stream` |
| 3 | `api/images/manifest.json` | `request rewrite` |
| 4, 5 | `images/…` (separate tree, not per-release) | plain files |
| 7 | `decks.get-diced.com` | `307` redirect (see [architecture](architecture.md)) |
| 6 | `decks.get-diced.com` | `307` redirect (see [architecture](architecture.md)); the only write path, and it's off this host |

Versioning and caching: the **manifest is the version**. It's small, always
revalidated, and carries the SHA-256 of the DB and of every image. Bulky files
are only fetched when a hash changes, which is exactly how the app works today,
so it needs no HTTP ETags. `httpd` sends `Last-Modified` and honours
`If-Modified-Since` and rsync preserves mtimes.
Browsers revalidate cheaply as a result. Anything content-hashed in its name
(the search index, Vite assets) is cacheable forever.
