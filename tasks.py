"""
get-diced publish workflow. How-to: docs/development.md; why: docs/decisions/.

Everything is built on this machine; the public host only receives files.

    invoke uuids                           # new cards get db_uuids (cards.yaml, in place)
    invoke logos [--apply]                 # finish links vs. logos; --apply rewrites them
    invoke images --src ~/scans/new        # scans -> fullsize/thumbnails/mobile
    invoke build                           # cards.yaml + SPA -> site/out
    invoke check                           # mobile-contract checks on the output
    invoke deploy                          # DRY RUN: prints what it would do
    invoke deploy --apply                  # build, check, push, switch
                                           # (--host defaults to get-diced-static-deploy)

Card data and images flow out to the host. No user data lives on it: shared
lists belong to decks.get-diced.com, which polls data/cards/manifest.json.

Requires: pip install -r site/requirements.txt
"""

from __future__ import annotations

import io
import json
import shlex
import sqlite3
import sys
import time
from pathlib import Path

from invoke import task

ROOT = Path(__file__).resolve().parent
PY = sys.executable  # the venv running invoke; works without activating it
CARDS = ROOT / "cards/cards.yaml"
IMAGES = ROOT / "cards/images"
OUT = ROOT / "site/out"
FRONTEND = ROOT / "frontend"
LISTS_BACKUP = ROOT / "site/shared-lists-backup"  # optional, gitignored
RULES = ROOT / "site/rules"  # copy of srg_sim's rules pages (`invoke rules`)
RULES_SRC = ROOT.parent / "srg_sim/rules"  # sibling checkout

# Host layout (OpenBSD httpd chroots to /var/www; paths below are host paths).
H_BASE = "/var/www/htdocs/get-diced"
H_RELEASES = f"{H_BASE}/releases"  # one dir per deploy, hardlinked to the last
H_CURRENT = f"{H_BASE}/current"  # symlink httpd serves as its root
H_IMAGES = f"{H_BASE}/images"  # separate tree: 930 MB, never per-release
KEEP_RELEASES = 5

# What installed Android apps (com.srg.inventory <= 1.0.19) deserialize.
# Mirrors api/ApiModels.kt + GetDicedApi.kt in srg_collection_manager_app.
CARDS_MANIFEST_FIELDS = {
    "version": int,
    "generated": str,
    "filename": str,
    "hash": str,
    "size_bytes": int,
    "card_count": int,
    "related_finishes_count": int,
    "related_cards_count": int,
}
MOBILE_CARDS_COLUMNS = (
    "db_uuid name card_type rules_text errata_text is_banned release_set srg_url "
    "srgpc_url comments tags power agility strike submission grapple technique "
    "division gender deck_card_number atk_type play_order synced_at"
).split()


def _py(c, args: str):
    c.run(f"{PY} site/build.py {args}", pty=False)


@task
def uuids(c):
    """Give new cards (no db_uuid) a UUID and normalize cards.yaml in place.

    Replaces the create_db.py + load_cards_from_yaml.py round trip: same
    helpers (cards/cards_yaml.py), no Postgres. The new UUIDs exist only
    in the rewritten cards.yaml, so commit it before deploying."""
    c.run(f"{PY} cards/cards_yaml.py {CARDS}", pty=False)


@task(help={"apply": "rewrite the finish links in cards.yaml from the logos"})
def logos(c, apply=False):
    """Report where finish links differ from the logos (docs/decisions/0010).

    --apply rewrites related_finishes and the competitor back-links in
    cards.yaml from each card's `logos`. Commit the result."""
    c.run(
        f"{PY} cards/card_logos.py {CARDS}" + (" --apply" if apply else ""), pty=False
    )


@task(
    help={
        "src": "folder of new scans, each named exactly as its card",
        "replace": "replace images of cards that already have one",
        "dry_run": "print actions only",
    }
)
def images(c, src, replace=False, dry_run=False):
    """Convert scans to fullsize + thumbnail + mobile WebP (tools/convert_images.py)."""
    uuids(c)  # convert_images skips cards without a db_uuid
    c.run(
        f"{PY} tools/convert_images.py --yaml {CARDS} --src {shlex.quote(src)} --out {IMAGES}"
        + (" --replace" if replace else "")
        + (" --dry-run" if dry_run else "")
    )


@task(help={"src": "the rules folder of an srg_sim checkout"})
def rules(c, src=str(RULES_SRC)):
    """Copy the rules pages from srg_sim (the source) into site/rules/.

    get-diced.com/rules is built from the copy, so a build never depends on
    another checkout. srg_sim's README.md is for its maintainers and stays
    behind. Review the diff, then commit the copy."""
    src_dir = Path(src)
    pages = sorted(p for p in src_dir.glob("*.md") if p.name != "README.md")
    if not pages:
        sys.exit(f"--src {src_dir}: no rules pages (*.md) there")
    RULES.mkdir(exist_ok=True)
    names = {p.name for p in pages}
    for old in RULES.glob("*.md"):
        if old.name not in names:
            old.unlink()
            print(f"removed {old.name}")
    for p in pages:
        dest = RULES / p.name
        if not dest.exists() or dest.read_bytes() != p.read_bytes():
            dest.write_bytes(p.read_bytes())
            print(f"copied {p.name}")


@task
def spa(c):
    """Build the Vite SPA (search, table, create-list, ...) into frontend/dist."""
    with c.cd(str(FRONTEND)):
        if not (FRONTEND / "node_modules").exists():
            c.run("npm ci", pty=False)
        c.run("npm run build", pty=False)


@task(
    help={
        "skip_mobile": "skip the SQLite/manifests (faster page iteration)",
        "skip_spa": "reuse the last frontend/dist instead of rebuilding it",
    }
)
def build(c, skip_mobile=False, skip_spa=False):
    """Assign new UUIDs, validate cards.yaml, build the SPA, then site/out."""
    uuids(c)
    # Runs first and stops the build (and so deploy) on failure. It is the only
    # duplicate-db_uuid check: build.py's uuid maps are last-wins, so a
    # copy/paste duplicate would silently drop a card from pages and the DB.
    c.run(f"{PY} tools/validate_cards.py {CARDS}", pty=False)
    if not skip_spa:
        spa(c)
    args = f"--spa {FRONTEND / 'dist'}"
    if skip_mobile:
        args += " --skip-mobile"
    if LISTS_BACKUP.exists():  # e.g. a dump from the decks node
        args += f" --shared-lists {LISTS_BACKUP}"
    _py(c, args)


@task
def check(c):
    """Verify the output still honours the mobile sync contract."""
    errors = []
    man = json.loads((OUT / "api/cards/manifest.json").read_text())
    for k, t in CARDS_MANIFEST_FIELDS.items():
        if not isinstance(man.get(k), t):
            errors.append(f"cards manifest: {k} missing or not {t.__name__}")
    db = OUT / "api/cards/srg_cards_mobile.db"
    import hashlib

    if hashlib.sha256(db.read_bytes()).hexdigest() != man["hash"]:
        errors.append("cards manifest hash does not match the DB file")
    conn = sqlite3.connect(db)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(cards)")]
    if cols != MOBILE_CARDS_COLUMNS:
        errors.append(f"mobile DB columns drifted: {cols}")
    if conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0] != man["card_count"]:
        errors.append("card_count does not match the DB")
    conn.close()
    im = json.loads((OUT / "api/images/manifest.json").read_text())
    missing = [
        u
        for u, i in im["images"].items()
        if not (IMAGES / "mobile" / i["path"]).exists()
    ]
    if missing:
        errors.append(f"{len(missing)} manifest images not on disk: {missing[:3]}")
    if im["image_count"] != len(im["images"]):
        errors.append("image_count does not match images")
    for e in errors:
        print("FAIL", e)
    if errors:
        raise SystemExit(1)
    print(
        f"ok: {man['card_count']} cards, {im['image_count']} mobile images, "
        f"db {man['hash'][:12]}"
    )


@task(
    help={
        "target": "base URL of the deployment to test (default the new host by IP)",
        "prod": "base URL of production (default https://get-diced.com)",
        "sample": "images and cards to sample (default 25)",
    }
)
def contract(c, target="http://172.239.53.61", prod="https://get-diced.com", sample=25):
    """Diff the mobile/API contract of a deployment against production (docs/mobile-sync-contract.md).

    Read-only against production; its one POST goes to the target, unfollowed."""
    c.run(
        f"{PY} mobile/contract_diff.py --target {target} --prod {prod} --sample {sample}"
    )


@task(
    help={
        "out": "also write the report as Markdown to this file",
        "only": "comma-separated checks: images,capitals,relations,finishes,divisions,stats,fields",
    }
)
def validate(c, out=None, only=None):
    """Card data and image report (tools/validate_data.py lists the checks).
    Changes nothing: docs/decisions/0005-data-problems-are-reported.md."""
    args = (f" --out {out}" if out else "") + (f" --only {only}" if only else "")
    c.run(f"{PY} tools/validate_data.py{args}")


def _run(c, cmd, apply):
    print(("+ " if apply else "[dry-run] ") + cmd)
    if apply:
        c.run(cmd)


# OpenBSD ships only openrsync: no `rsync` in PATH on the host and no
# --link-dest. Every rsync names the remote binary explicitly.
RSYNC = "rsync -a --rsync-path=openrsync"
DEFAULT_HOST = "get-diced-static-deploy"  # ssh alias: non-wheel user owning the docroot


IMAGE_DIRS = ("fullsize", "thumbnails", "mobile")


def _host_images(c, host) -> dict[str, tuple[int, int]]:
    """{path under images/: (mtime, size)} for every image on the host, in
    one ssh call (BSD stat)."""
    out = c.run(
        f"ssh {host} 'cd {H_IMAGES} && find {' '.join(IMAGE_DIRS)} "
        f"-type f -name \\*.webp -exec stat -f \"%m %z %N\" {{}} +'",
        hide=True,
    ).stdout
    remote = {}
    for line in out.splitlines():
        m, z, n = line.split(" ", 2)
        remote[n] = (int(m), int(z))
    return remote


def _compare_images(remote):
    """(missing here, newer on the host and different) image paths."""
    missing, newer = [], []
    for rel, r in remote.items():
        f = IMAGES / rel
        if not f.exists():
            missing.append(rel)
            continue
        st = f.stat()
        if r[0] > int(st.st_mtime) and r != (int(st.st_mtime), st.st_size):
            newer.append(rel)
    return sorted(missing), sorted(newer)


def _guard_images(c, host, force):
    """Stop if the host has an image this machine lacks (the image manifest
    is built from the local folder, so it would drop it), or a newer,
    different copy of one we'd push."""
    remote = _host_images(c, host)
    missing, newer = _compare_images(remote)
    print(
        f"image guard: {len(remote)} on host, {len(missing)} missing here, "
        f"{len(newer)} newer there than here"
    )
    for n in (missing + newer)[:20]:
        print("  host has:", n)
    if missing or (newer and not force):
        raise SystemExit(
            "the host has images this machine lacks or has older: run "
            "`invoke pull-images` first"
            + ("" if missing else " (or --force-images if the local ones are right)")
        )


@task(
    help={"host": f"ssh destination (default {DEFAULT_HOST})", "apply": "actually copy"}
)
def pull_images(c, host=DEFAULT_HOST, apply=False):
    """Copy images the host has and this machine lacks, or has older.

    Never deletes or touches images that are newer here. Keeps the host's
    modification times (the deploy's image guard relies on them). Dry run
    unless --apply."""
    missing, newer = _compare_images(_host_images(c, host))
    want = missing + newer
    print(f"pull-images: {len(missing)} missing here, {len(newer)} newer on the host")
    for n in want[:20]:
        print("  ", n)
    if not want or not apply:
        return
    # openrsync can't send with --update, so: the exact list, as an archive.
    c.run(
        f"ssh {host} 'cd {H_IMAGES} && pax -w -x ustar' | tar -xf - -C {IMAGES}",
        in_stream=io.StringIO("\n".join(want) + "\n"),
    )
    print(f"pulled {len(want)} image(s) into {IMAGES}")


@task(
    help={
        "host": f"ssh destination (default {DEFAULT_HOST})",
        "apply": "actually run",
        "force_images": "push images even where the host copy is newer",
        "allow_dirty": "deploy even if cards.yaml isn't committed",
    }
)
def deploy(c, host=DEFAULT_HOST, apply=False, force_images=False, allow_dirty=False):
    """Build -> check -> push images -> push release -> switch.

    Order matters for installed apps: images land before the manifest that
    lists them, and the DB + its manifest switch together (same release dir),
    so a client never sees a hash for a DB that isn't there yet. rsync writes
    to temp files and renames (never --inplace), so no file is ever partial
    and files shared by hardlink with older releases are never modified."""
    if apply:
        build(c)
        check(c)
        # Published UUIDs are permanent: images, the mobile DB and saved
        # collections/decks key on them. Don't ship ones that exist only in
        # an uncommitted cards.yaml, where a checkout or reset would lose them.
        if (
            c.run(f"git diff --quiet HEAD -- {CARDS}", warn=True).failed
            and not allow_dirty
        ):
            raise SystemExit(
                "cards.yaml has uncommitted changes (new UUIDs?): "
                "commit it first, or pass --allow-dirty"
            )
    rel = time.strftime("%Y%m%d-%H%M%S")
    new = f"{H_RELEASES}/{rel}"
    # Deploys come from more than one machine, so an older local copy must never
    # replace a newer one on the host. openrsync has no --update, hence
    # _guard_images. It relies on real local mtimes: copy images with
    # rsync -a / cp -p, never plain cp.
    _guard_images(c, host, force_images)
    # No --delete: an incomplete local images folder must never remove images
    # the app may still need. Pruning images is a deliberate, separate step.
    # Only the three subdirs go: build.py's images/.image_pairs.json stays local.
    _run(
        c,
        f"{RSYNC} {IMAGES}/fullsize {IMAGES}/thumbnails "
        f"{IMAGES}/mobile {host}:{H_IMAGES}/",
        apply,
    )
    # Stand-in for --link-dest: hardlink-copy the live release on the host,
    # then sync over it. Unchanged files stay shared; changed ones get new
    # inodes. On the very first deploy there is no `current` to copy.
    _run(
        c,
        f"ssh {host} 'mkdir {new} && if [ -d {H_CURRENT}/ ]; then "
        f"cd {H_CURRENT}/ && pax -rwl -p e . {new}; fi'",
        apply,
    )
    _run(c, f"{RSYNC} --delete {OUT}/ {host}:{new}/", apply)
    # BSD ln: -h stops it following the existing symlink into the old release.
    _run(
        c,
        f"ssh {host} 'ln -sfh releases/{rel} {H_CURRENT} && "
        f"ls -1d {H_RELEASES}/* | sort -r | tail -n +{KEEP_RELEASES + 1} "
        f"| xargs rm -rf'",  # POSIX only: OpenBSD has no `head -n -N`
        apply,
    )
