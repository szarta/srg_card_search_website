"""
get-diced publish workflow (PROTOTYPE -- see docs/static-migration-plan.md).

Replaces "git push, ssh in, run backend/app/workflow.sh". Everything is built
on this machine; the public host only receives files.

    invoke images --src ~/scans/new        # scans -> fullsize/thumbnails/mobile
    invoke build                           # cards.yaml + images -> static_build/out
    invoke check                           # mobile-contract checks on the output
    invoke deploy --host H                 # DRY RUN: prints what it would do
    invoke deploy --host H --apply         # pull lists, build, check, push, switch

Card data and images flow out to the host; saved shared lists (user data,
created on the host) flow back and are never overwritten by a deploy.

Requires: pip install -r static_build/requirements.txt
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from invoke import task

ROOT = Path(__file__).resolve().parent
CARDS = ROOT / "backend/app/cards.yaml"
IMAGES = ROOT / "backend/app/images"
OUT = ROOT / "static_build/out"
LISTS_BACKUP = ROOT / "static_build/shared-lists-backup"  # gitignored

# Host layout (OpenBSD httpd chroots to /var/www; paths below are host paths).
H_BASE = "/var/www/htdocs/get-diced"
H_RELEASES = f"{H_BASE}/releases"   # one dir per deploy, hardlinked to the last
H_CURRENT = f"{H_BASE}/current"     # symlink httpd serves as its root
H_IMAGES = f"{H_BASE}/images"       # separate tree: 930 MB, never per-release
H_LISTS = f"{H_BASE}/shared-lists"  # USER DATA written on the host: pull only
KEEP_RELEASES = 5

# What installed Android apps (com.srg.inventory <= 1.0.19) deserialize.
# Mirrors api/ApiModels.kt + GetDicedApi.kt in srg_collection_manager_app.
CARDS_MANIFEST_FIELDS = {
    "version": int, "generated": str, "filename": str, "hash": str,
    "size_bytes": int, "card_count": int, "related_finishes_count": int,
    "related_cards_count": int,
}
MOBILE_CARDS_COLUMNS = (
    "db_uuid name card_type rules_text errata_text is_banned release_set srg_url "
    "srgpc_url comments tags power agility strike submission grapple technique "
    "division gender deck_card_number atk_type play_order synced_at"
).split()


def _py(c, args: str):
    c.run(f"python static_build/build.py {args}", pty=False)


@task(help={"src": "folder of new scans", "dry_run": "print actions only"})
def images(c, src, dry_run=False):
    """Convert scans to fullsize + thumbnail + mobile WebP (helpers/convert_images.py)."""
    c.run(
        f"python helpers/convert_images.py --yaml {CARDS} --src {src} --out {IMAGES}"
        + (" --dry-run" if dry_run else "")
    )


@task(help={"skip_mobile": "skip the SQLite/manifests (faster page iteration)"})
def build(c, skip_mobile=False):
    """Build static_build/out from cards.yaml (+ check saved lists if backed up)."""
    args = "--skip-mobile" if skip_mobile else ""
    if LISTS_BACKUP.exists():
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
    missing = [u for u, i in im["images"].items()
               if not (IMAGES / "mobile" / i["path"]).exists()]
    if missing:
        errors.append(f"{len(missing)} manifest images not on disk: {missing[:3]}")
    if im["image_count"] != len(im["images"]):
        errors.append("image_count does not match images")
    for e in errors:
        print("FAIL", e)
    if errors:
        raise SystemExit(1)
    print(f"ok: {man['card_count']} cards, {im['image_count']} mobile images, "
          f"db {man['hash'][:12]}")


def _run(c, cmd, apply):
    print(("+ " if apply else "[dry-run] ") + cmd)
    if apply:
        c.run(cmd)


@task(help={"host": "ssh destination, e.g. deploy@new-box", "apply": "actually run"})
def pull_lists(c, host, apply=False):
    """Back up saved shared lists from the host (never pushes)."""
    LISTS_BACKUP.mkdir(parents=True, exist_ok=True)
    _run(c, f"rsync -a {host}:{H_LISTS}/ {LISTS_BACKUP}/", apply)


@task(help={"host": "ssh destination, e.g. deploy@new-box", "apply": "actually run"})
def deploy(c, host, apply=False):
    """Pull lists -> build -> check -> push images -> push release -> switch.

    Order matters for installed apps: images land before the manifest that
    lists them, and the DB + its manifest switch together (same release dir),
    so a client never sees a hash for a DB that isn't there yet. rsync writes
    to temp files and renames (never --inplace), so no file is ever partial."""
    pull_lists(c, host, apply)
    if apply:
        build(c)
        check(c)
    rel = time.strftime("%Y%m%d-%H%M%S")
    # No --delete: an incomplete local images folder must never remove images
    # the app may still need. Pruning images is a deliberate, separate step.
    _run(c, f"rsync -a {IMAGES}/fullsize {IMAGES}/thumbnails "
            f"{IMAGES}/mobile {host}:{H_IMAGES}/", apply)
    _run(c, f"rsync -a --delete --link-dest={H_CURRENT}/ "
            f"{OUT}/ {host}:{H_RELEASES}/{rel}/", apply)
    # BSD ln: -h stops it following the existing symlink into the old release.
    _run(c, f"ssh {host} 'ln -sfh releases/{rel} {H_CURRENT} && "
            f"ls -1d {H_RELEASES}/* | sort -r | tail -n +{KEEP_RELEASES + 1} "
            f"| xargs rm -rf'",  # POSIX only: OpenBSD has no `head -n -N`
         apply)
