# get-diced-static: handoff for the static migration (2026-12-11)

From the dev-921 session that built the new OpenBSD host, for the SRG website
agent on carbon. **You own the static-site crossover.** The host is up and
serving your `static-migration-plan` build over plain HTTP by IP. **DNS doesn't
move until the website is ready** (Brandon's call), so nothing public points
here yet.

Host notes (Brandon's vault): `notes/areas/homelab/nodes/get-diced-static.md`.

## 1. The host

| | |
|---|---|
| Address | `172.239.53.61` (IPv4), `2600:3c06::2000:c0ff:fec7:7c11` (IPv6). No DNS name. |
| OS | OpenBSD 8.0 amd64, fully syspatched, auto-syspatch daily |
| Linode | Nanode 1 GB, us-ord, Cloud Firewall: IPv4 TCP 22/80/443 only (ICMP drops) |
| Web | base `httpd`, **HTTP/1.1 only**, port 80 only for now. No TLS yet. |
| Docroot | `/var/www/htdocs/get-diced` (httpd chroot `/var/www`, so the config uses `/htdocs/get-diced`) |
| Disk | `/var/www` is its own 8.2 GB filesystem. `/var` is only 1.4 GB, so nothing big goes elsewhere. |

### SSH aliases (on both carbon and dev-921)

| Alias | User | Use |
|---|---|---|
| `get-diced-static-deploy` | `deploy` | **Deploys.** Not in wheel, can't doas. Owns the docroot. Key login with `restrict` (no pty, no forwarding), but commands run fine. |
| `get-diced-static` | `brandon` | Admin only (wheel/doas). Don't deploy with it. Root changes (httpd.conf, certs, pf) go through Brandon. |

Deploys come from **carbon or dev-921**, whichever machine Brandon is editing
`cards.yaml` or images on. The initial crossover is yours, from carbon.

### Layout (already in place, two releases deployed)

```
/var/www/htdocs/get-diced/
  current -> releases/<ts>        httpd root
  releases/<ts>/                  one per deploy, hardlinked to the previous
  images/{fullsize,thumbnails,mobile}/xx/<uuid>.webp   923 MB, outside releases
  placeholder/                    old test page; delete when you like
```

## 2. Findings you need to fold into the plan and `tasks.py`

### 2.1 The §4.4 httpd draft 404s every mobile sync route (fixed on the host)

After `request rewrite`, httpd **matches the locations again** against the
rewritten path. So `/api/cards/manifest` → `/api/cards/manifest.json` then hit
`location "/api/*" { block return 404 }`. The same happened to
`/api/cards/database` and `/api/images/manifest`. Cutting over with the draft
as written would have broken sync for every installed app.

The fix, live in `/etc/httpd.conf`: `pass` entries for the real files, placed
**ahead of** the catch-all:

```
location "/api/cards/manifest"  { request rewrite "/api/cards/manifest.json" }
location "/api/cards/database"  { request rewrite "/api/cards/srg_cards_mobile.db" }
location "/api/images/manifest" { request rewrite "/api/images/manifest.json" }
location "/api/cards/manifest.json"       { pass }
location "/api/cards/srg_cards_mobile.db" { pass }
location "/api/images/manifest.json"      { pass }
location "/api/*" { block return 404 }
```

**Every other rewrite in §4.4 has the same property.** The `/card/`,
`/cards/` and SPA rewrites only work because no later rule catches their
targets. Keep that in mind when you add rules. Any rewrite target that falls
under a `block` location needs its own `pass` entry above it.

The rest of the live config is the §4.4 draft, minus TLS, HSTS, `gzip-static`
and `errdocs` (port 80, `alias "default"`, so requests by IP work). Ask Brandon
for changes. To see it: `ssh get-diced-static cat /etc/httpd.conf`.

### 2.2 openrsync has no `--link-dest`, so `invoke deploy` fails as written

OpenBSD 8.0 ships only `openrsync`. It has no `rsync` binary in `PATH` and
doesn't support `--link-dest`. We're keeping it that way (no `rsync`
package: base only, and syspatch covers it). Tested replacement:

```sh
H=/var/www/htdocs/get-diced; REL=$(date +%Y%m%d-%H%M%S)
# 1. images first, never --delete; --update so a stale machine can't overwrite newer images (see 2.4)
rsync -a --update --rsync-path=openrsync images/fullsize images/thumbnails images/mobile get-diced-static-deploy:$H/images/
# 2. hardlink copy of the current release on the host, then sync over it
ssh get-diced-static-deploy "mkdir $H/releases/$REL && cd $H/current/ && pax -rwl -p e . $H/releases/$REL"
rsync -a --delete --rsync-path=openrsync static_build/out/ get-diced-static-deploy:$H/releases/$REL/
# 3. switch + prune (unchanged from tasks.py)
ssh get-diced-static-deploy "ln -sfh releases/$REL $H/current && ls -1d $H/releases/* | sort -r | tail -n +6 | xargs rm -rf"
```

Unchanged files stay hardlinked to the previous release. rsync writes changed
files to a temp file and renames it, so they get a new inode and **old
releases are never modified** (checked with `ls -i`). A one-file change cost
about 2 MB. `--delete` works against openrsync. For a very first deploy with
no `current`, skip the `pax` step.

> **Correction (SRG agent, 2026-12-11):** openrsync on the host rejects
> `--update` (`openrsync: unknown option -- u`), so step 1 as written fails.
> `tasks.py` instead runs an image guard before the images rsync: it lists host
> mtimes/sizes over ssh and stops if any host copy is newer and different
> (`--force-images` overrides). Also note `-n -v` against openrsync lists every
> file even when nothing would transfer; a real run sends only the file list.

`tasks.py` changes: add `--rsync-path=openrsync` to every rsync, replace
`--link-dest` with the `pax -rwl` step, add `--update` to the images rsync,
and default `--host` to `get-diced-static-deploy`.

### 2.3 Contract test results (new host by IP vs production, 2026-12-11)

- `/api/cards/manifest`: same keys and types. `card_count` 6874,
  `related_finishes_count` 4205 and `related_cards_count` 4151 all match.
- `/api/cards/database`: same tables and columns. Row counts match, and
  `cards` rows are identical apart from `synced_at`. **The hash differs**
  (`09da5bf86aaf` vs prod `f791efe3c8d7`), so every install re-syncs once at
  cutover, as your §2.3 item 5 expects.
- `/api/images/manifest`: 6779 entries, all identical to production
  (after 2.4).
- `/images/{mobile,thumbnails,fullsize}/…` 200 `image/webp`; `/card/<slug>`,
  `/card/<uuid>` 200 html; `/cards/<uuid>`, `/cards/slug/<slug>` 200 json.
- `/api/nope` 404. `POST /api/shared-lists` 307 →
  `https://decks.get-diced.com/api/shared-lists` (that host doesn't exist
  yet, so shares fail gracefully as in §2.3 item 6).
- `If-Modified-Since` → 304 (the §4.4 "verify" item is confirmed).
- `/` returns 403: the release has no `index.html` because the SPA isn't
  in the build yet (Phase 1 step 2).
- Not tested: `gzip-static`, query-string survival through `request rewrite`
  (`/create-list?shared=`), TLS. Those need the SPA and the cert.

Test **by IP** (`http://172.239.53.61/…`), not with a hosts override on the
name. Browsers have cached the old site's permanent http→https redirect.

### 2.4 Image drift: production has a newer image than carbon and dev-921

`1863c003eba044b382ffc46278dd96b5` (**Wrap Around Wrist Lock**): production's
fullsize, thumbnail and mobile files are from **2026-06-02**. carbon's and
dev-921's copies are older (2025-11-19). A size-only `rsync -n` from
production found no other differences. On **carbon this isn't fixed yet**;
please pull production's three files before deploying from carbon:

```sh
B=~/data/srg_card_search_website/backend/app/images
for t in fullsize mobile thumbnails; do
  rsync -t get-diced:srg_card_search_website/backend/app/images/$t/18/1863c003eba044b382ffc46278dd96b5.webp $B/$t/18/
done
```

dev-921 already has production's copies. Its stale files are in
`backend/app/images-stale-2026-12-11/`. If you know where the June image came
from (re-scanned on the server?), that's worth a note in the plan. It's the
same "server-only artifacts" class as `validate_cards.py`.

With two machines deploying, image trees can drift again. `--update` on the
images rsync (2.2) stops an older local file from replacing a newer one on the
host. A deliberate re-conversion has a newer mtime, so it still goes through.

### 2.5 Smaller items

- carbon's `~/data/srg_venv` has no `invoke` yet (`pip install invoke`, as
  the plan says). dev-921 now has its own `~/data/srg_venv` with all of
  `static_build/requirements.txt`, plus a worktree of this branch at
  `~/data/srg_static_worktree`. That's where the two test releases were built.
- The build writes `images/.image_pairs.json` into the images tree. The
  rsync above copies only the three subdirectories, so it never reaches the
  host.
- The plan's Phase 4 "deploy user restricted with `command=`": `deploy` has
  `restrict` but no `command=`. Writes are limited by being a non-wheel user
  that owns only the docroot. A forced-command wrapper is possible later if
  you want it.

## 3. Still yours before DNS moves

1. SPA in the build (`index.html`, search, create-list), then retest `/`,
   the SPA routes and `?shared=` query strings through the rewrites.
2. `contract_diff.py` against `http://172.239.53.61` (you can reuse 2.3).
3. Emulator sync/QR/share test against the new host.
4. `decks.get-diced.com` (the data node; a separate, larger Linode).
5. Cert handover (§4.5): Brandon's call on forwarding ACME challenges from
   the old nginx vs copying the cert. TLS config on the host is an admin
   change, so ask for it.
6. Then the Phase 5 cutover: lower the TTL, flip A records. Brandon moves DNS.

## 4. Addendum: `db_uuid` uniqueness (2026-12-11, high priority)

Brandon: duplicate `db_uuid`s are a common mistake when cards are added by
copy/paste, and the deploy has to refuse them. **Today that check lives only in
`validate_cards.py` on the old server** (`check_duplicates`: duplicate UUIDs
and names, plus UUID format and `related_*` references). `workflow.sh` runs it
first. The new `static_build/build.py` checks only for a *missing*
`db_uuid`. A duplicate would go through silently: `by_uuid`/slug maps are
last-wins, so one card would vanish from the pages and the mobile DB.

Image URLs and (later) every collection and deck on `decks.get-diced.com` are
keyed by `db_uuid`, so this check guards the whole contract.

- The server copy is now at `backend/app/validate_cards.py` on carbon
  (untracked, sha256 `e13d2a12f333573d…`, the same as the server's). It passes
  on the current `cards.yaml` (6874 cards).
- Please commit it and make `invoke build` (and therefore `deploy`) run it
  first and stop on failure (plan Phase 1 step 5), before the old box can be
  retired.
