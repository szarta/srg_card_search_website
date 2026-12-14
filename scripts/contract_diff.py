#!/usr/bin/env python3
"""Diff what the Android app (and other clients) get from production against a
new deployment of the static build.

docs/mobile-sync-contract.md is the contract. Checks, in order:

  1. /api/cards/manifest   same JSON shape and counts; the target's hash and
                           size match the DB it actually serves
  2. /api/cards/database   a real SQLite file; same tables and columns (the
                           cards column list is frozen, contract hazard 1); same rows
  3. /api/images/manifest  same shape; every entry identical
     /images/...           a sample: mobile image bytes match the manifest
                           hash; thumbnails and fullsize are WebP
  4. /api/shared-lists     production serves a sample; the target 307s GET
                           and POST to decks.get-diced.com, same path
  5. legacy /cards/<uuid>  a sample of the JSON is identical
  6. guards                unknown /api/* is a 404, never the SPA

Nothing is written to production: the only POST goes to the target, and
redirects are never followed.

Usage:
  python scripts/contract_diff.py [--prod URL] [--target URL] [--sample N]
Exit status 1 if any check fails.
"""

import argparse
import gzip
import hashlib
import json
import random
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

DECKS = "https://decks.get-diced.com"

CARD_MANIFEST = {
    "version": int,
    "generated": str,
    "filename": str,
    "hash": str,
    "size_bytes": int,
    "card_count": int,
    "related_finishes_count": int,
    "related_cards_count": int,
}
IMAGE_MANIFEST = {"version": int, "generated": str, "image_count": int, "images": dict}
SHARED_LIST = {"id", "card_uuids", "list_type"}
RELATED = ("related_cards", "related_finishes")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(url, method="GET", data=None, headers=None):
    """(status, headers, body). Sends Accept-Encoding: gzip, as OkHttp does,
    and decompresses, so gzip-static is exercised. Never follows redirects."""
    h = {"Accept-Encoding": "gzip", "User-Agent": "get-diced-contract-diff"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        resp = OPENER.open(req, timeout=60)
    except urllib.error.HTTPError as e:
        resp = e
    body = resp.read()
    if resp.headers.get("Content-Encoding") == "gzip":
        body = gzip.decompress(body)
    return resp.status, resp.headers, body


class Report:
    def __init__(self):
        self.failures = 0

    def section(self, title):
        print(f"\n== {title}")

    def ok(self, msg):
        print(f"  ok    {msg}")

    def info(self, msg):
        print(f"  info  {msg}")

    def fail(self, msg, samples=()):
        self.failures += 1
        print(f"  FAIL  {msg}")
        for s in list(samples)[:5]:
            print(f"          {s}")

    def check(self, cond, msg, samples=()):
        (self.ok(msg) if cond else self.fail(msg, samples))
        return cond


def shape_errors(obj, schema):
    errs = []
    if not isinstance(obj, dict):
        return [f"not a JSON object: {type(obj).__name__}"]
    for k, t in schema.items():
        if k not in obj:
            errs.append(f"missing key {k}")
        elif not isinstance(obj[k], t) or (t is int and isinstance(obj[k], bool)):
            errs.append(f"{k}: {type(obj[k]).__name__}, expected {t.__name__}")
    errs += [f"extra key {k}" for k in obj if k not in schema]
    return errs


def get_json(r, base, path, label):
    status, headers, body = fetch(base + path)
    ctype = headers.get("Content-Type", "")
    if not r.check(
        status == 200 and "json" in ctype, f"{label} {path}: {status} {ctype}"
    ):
        return None
    try:
        return json.loads(body)
    except ValueError as e:
        r.fail(f"{label} {path}: bad JSON ({e})")
        return None


# ---------------------------------------------------------------- 1, 2: cards


def check_card_manifest(r, prod, target):
    r.section("1. /api/cards/manifest")
    p = get_json(r, prod, "/api/cards/manifest", "prod")
    t = get_json(r, target, "/api/cards/manifest", "target")
    if p is None or t is None:
        return None, None
    for label, m in (("prod", p), ("target", t)):
        errs = shape_errors(m, CARD_MANIFEST)
        r.check(not errs, f"{label} manifest shape", errs)
    for k in (
        "version",
        "filename",
        "card_count",
        "related_finishes_count",
        "related_cards_count",
    ):
        r.check(p.get(k) == t.get(k), f"{k}: prod {p.get(k)} / target {t.get(k)}")
    if p.get("hash") != t.get("hash"):
        r.info(
            f"DB hash differs (prod {p['hash'][:12]}, target {t['hash'][:12]}): "
            "every app re-downloads the DB once after cutover (contract hazard 5)"
        )
    return p, t


def load_db(r, base, label, manifest):
    status, headers, body = fetch(base + "/api/cards/database")
    ctype = headers.get("Content-Type", "")
    if not r.check(
        status == 200 and "html" not in ctype,
        f"{label} /api/cards/database: {status} {ctype}, {len(body)} bytes",
    ):
        return None
    if not r.check(
        body.startswith(b"SQLite format 3\0"), f"{label} DB has the SQLite header"
    ):
        return None
    if manifest:
        digest = hashlib.sha256(body).hexdigest()
        r.check(
            digest == manifest["hash"],
            f"{label} DB sha256 matches its manifest",
            [f"served {digest[:12]}, manifest {manifest['hash'][:12]}"],
        )
        r.check(
            len(body) == manifest["size_bytes"],
            f"{label} DB size matches its manifest ({len(body)})",
        )
    path = Path(tempfile.mkdtemp(prefix="contract-")) / f"{label}.db"
    path.write_bytes(body)
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def table_columns(db):
    names = [
        n
        for (n,) in db.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"
        )
    ]
    return {
        n: [(c[1], c[2].upper()) for c in db.execute(f'pragma table_info("{n}")')]
        for n in names
    }


def check_database(r, prod, target, pm, tm):
    r.section("2. /api/cards/database")
    pdb = load_db(r, prod, "prod", pm)
    tdb = load_db(r, target, "target", tm)
    if pdb is None or tdb is None:
        return
    pcols, tcols = table_columns(pdb), table_columns(tdb)
    r.check(
        set(pcols) == set(tcols),
        f"tables: {', '.join(sorted(tcols))}",
        [
            f"only prod: {sorted(set(pcols) - set(tcols))}",
            f"only target: {sorted(set(tcols) - set(pcols))}",
        ],
    )
    for name in sorted(set(pcols) & set(tcols)):
        # Column names, order and types: the app copies cards columns by name,
        # and a mismatch silently empties users' card tables (contract hazard 1).
        r.check(
            pcols[name] == tcols[name],
            f"{name}: columns identical ({len(tcols[name])})",
            [f"prod   {pcols[name]}", f"target {tcols[name]}"],
        )
        cols = ", ".join(f'"{c}"' for c, _ in pcols[name])
        if pcols[name] != tcols[name]:
            continue
        prow = set(pdb.execute(f'select {cols} from "{name}"'))
        trow = set(tdb.execute(f'select {cols} from "{name}"'))
        only_p, only_t = prow - trow, trow - prow
        r.check(
            not only_p and not only_t,
            f"{name}: rows identical ({len(trow)})",
            [
                f"only prod ({len(only_p)}): {sorted(only_p)[:3]}",
                f"only target ({len(only_t)}): {sorted(only_t)[:3]}",
            ],
        )
    n = (
        tdb.execute("select count(*) from cards").fetchone()[0]
        if "cards" in tcols
        else 0
    )
    r.check(n > 0, f"target cards table not empty ({n})")


# ---------------------------------------------------------------- 3: images


def check_images(r, prod, target, sample):
    r.section("3. /api/images/manifest and image files")
    p = get_json(r, prod, "/api/images/manifest", "prod")
    t = get_json(r, target, "/api/images/manifest", "target")
    if p is None or t is None:
        return
    for label, m in (("prod", p), ("target", t)):
        errs = shape_errors(m, IMAGE_MANIFEST)
        r.check(not errs, f"{label} manifest shape", errs)
    pi, ti = p.get("images", {}), t.get("images", {})
    r.check(
        t.get("image_count") == len(ti),
        f"target image_count {t.get('image_count')} = entries {len(ti)}",
    )
    r.check(
        p.get("image_count") == t.get("image_count"),
        f"image_count: prod {p.get('image_count')} / target {t.get('image_count')}",
    )
    bad_shape = [
        u
        for u, e in ti.items()
        if not isinstance(e, dict) or set(e) != {"path", "hash"}
    ]
    r.check(not bad_shape, "every target entry is {path, hash}", bad_shape)
    missing, extra = sorted(set(pi) - set(ti)), sorted(set(ti) - set(pi))
    changed = sorted(u for u in set(pi) & set(ti) if pi[u] != ti[u])
    r.check(not missing, "no entries missing from target", missing)
    r.check(not extra, "no extra entries on target", extra)
    r.check(
        not changed,
        "every shared entry identical (path and hash)",
        [f"{u}: prod {pi[u]} target {ti[u]}" for u in changed],
    )

    uuids = sorted(ti)
    picks = random.Random(0).sample(uuids, min(sample, len(uuids)))
    errs = []
    for u in picks:
        path = ti[u]["path"]
        status, headers, body = fetch(f"{target}/images/mobile/{path}")
        if status != 200 or headers.get("Content-Type") != "image/webp":
            errs.append(f"mobile/{path}: {status} {headers.get('Content-Type')}")
        elif hashlib.sha256(body).hexdigest() != ti[u]["hash"]:
            errs.append(f"mobile/{path}: bytes don't match the manifest hash")
        for size in ("thumbnails", "fullsize"):
            status, headers, _ = fetch(f"{target}/images/{size}/{path}", method="HEAD")
            if status != 200 or headers.get("Content-Type") != "image/webp":
                errs.append(f"{size}/{path}: {status} {headers.get('Content-Type')}")
    r.check(
        not errs,
        f"{len(picks)} sampled images: mobile hash matches, "
        "thumbnails and fullsize are WebP",
        errs,
    )


# ---------------------------------------------------------------- 4: shared lists


def check_shared_lists(r, prod, target, ids, sample):
    r.section("4. /api/shared-lists")
    if not ids:
        lst = get_json(r, prod, f"/api/shared-lists?limit={sample}", "prod")
        ids = [x["id"] for x in lst or [] if isinstance(x, dict) and "id" in x]
    r.check(bool(ids), f"{len(ids)} shared-list ids to sample")
    for sid in ids:
        path = f"/api/shared-lists/{sid}"
        body = get_json(r, prod, path, "prod")
        if body is not None:
            missing = SHARED_LIST - set(body)
            r.check(not missing, f"prod {sid}: has {sorted(SHARED_LIST)}", missing)
        status, headers, _ = fetch(target + path)
        loc = headers.get("Location")
        r.check(
            status == 307 and loc == DECKS + path,
            f"target GET {path}: {status} -> {loc}",
        )
    # The app POSTs here to share. 307 keeps the method and body.
    payload = json.dumps({"name": "contract-diff probe", "card_uuids": []}).encode()
    status, headers, _ = fetch(
        target + "/api/shared-lists",
        method="POST",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    loc = headers.get("Location")
    r.check(
        status == 307 and loc == DECKS + "/api/shared-lists",
        f"target POST /api/shared-lists: {status} -> {loc} (not followed)",
    )


# ---------------------------------------------------------------- 5: legacy JSON


def check_legacy_json(r, prod, target, sample):
    r.section("5. legacy /cards/<uuid> JSON")
    status, _, body = fetch(f"{target}/api/images/manifest")
    uuids = sorted(json.loads(body).get("images", {})) if status == 200 else []
    if not r.check(bool(uuids), "uuids to sample"):
        return
    errs, reordered = [], 0
    for u in random.Random(1).sample(uuids, min(sample, len(uuids))):
        ps, _, pb = fetch(f"{prod}/cards/{u}")
        ts, th, tb = fetch(f"{target}/cards/{u}")
        if ps != 200 or ts != 200 or "json" not in th.get("Content-Type", ""):
            errs.append(f"{u}: prod {ps}, target {ts} {th.get('Content-Type')}")
            continue
        pj, tj = json.loads(pb), json.loads(tb)
        # Production's related_* order is Postgres row order (the ORM has no
        # ORDER BY); the build keeps cards.yaml order. Compare those as sets.
        for key in RELATED:
            if isinstance(pj.get(key), list) and isinstance(tj.get(key), list):
                ps = sorted(pj[key], key=lambda x: x.get("db_uuid", ""))
                ts = sorted(tj[key], key=lambda x: x.get("db_uuid", ""))
                if ps == ts and pj[key] != tj[key]:
                    reordered += 1
                    pj[key], tj[key] = ps, ts
        if pj != tj:
            keys = sorted(k for k in set(pj) | set(tj) if pj.get(k) != tj.get(k))
            errs.append(f"{u}: differs in {keys}")
    r.check(not errs, f"{min(sample, len(uuids))} sampled cards identical", errs)
    if reordered:
        r.info(
            f"{reordered} related_* list(s) in a different order, same members "
            "(the build uses cards.yaml order)"
        )


# ---------------------------------------------------------------- 6: guards


def check_guards(r, target):
    r.section("6. guards on the target")
    for path in ("/api/nope", "/api/cards/nope", "/api/cards/database/x"):
        status, headers, _ = fetch(target + path)
        r.check(status == 404, f"{path}: {status} {headers.get('Content-Type')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--prod", default="https://get-diced.com")
    ap.add_argument("--target", default="http://172.239.53.61")
    ap.add_argument(
        "--sample", type=int, default=25, help="images and cards to sample (default 25)"
    )
    ap.add_argument(
        "--shared-id",
        action="append",
        default=[],
        help="shared-list id to check (default: production's 5 newest)",
    )
    args = ap.parse_args()
    prod, target = args.prod.rstrip("/"), args.target.rstrip("/")
    print(f"prod   {prod}\ntarget {target}")

    r = Report()
    pm, tm = check_card_manifest(r, prod, target)
    check_database(r, prod, target, pm, tm)
    check_images(r, prod, target, args.sample)
    check_shared_lists(r, prod, target, args.shared_id, 5)
    check_legacy_json(r, prod, target, args.sample)
    check_guards(r, target)

    print(
        f"\n{'FAILED: ' + str(r.failures) + ' check(s)' if r.failures else 'all checks passed'}"
    )
    sys.exit(1 if r.failures else 0)


if __name__ == "__main__":
    main()
