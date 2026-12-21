#!/usr/bin/env python3
"""
Static site generator for get-diced.com.

Reads cards.yaml (the source of truth) and
writes a self-contained tree that any plain file server can host:

  card/<slug>.html            per-card page, OG/Twitter/JSON-LD baked in
  card/<uuid>.html            stub redirecting to the slug URL
  cards/<uuid>.json           legacy GET /cards/{uuid} shape (compat)
  cards/slug/<slug>.json      legacy GET /cards/slug/{slug} shape (compat)
  data/search-index.<h>.json  client-side search index (content-hashed name)
  data/index.json             pointer to the current index file + counts
  data/cards/manifest.json    full card export manifest (decks node polls this)
  browse/<type>.html          browse pages per card type
  browse/help-wanted.html     known gaps, cards missing a picture or finishes (/browse/help-wanted)
  rules/index.html, rules/<section>.html  the rules pages, from site/rules/*.md (/rules, /rules/<section>)
  sitemap.xml
  api/cards/manifest.json     mobile: DB manifest   (served at /api/cards/manifest)
  api/cards/srg_cards_mobile.db  mobile: SQLite DB  (served at /api/cards/database)
  api/images/manifest.json    mobile: image manifest (served at /api/images/manifest)

Images are NOT copied: they are synced as their own tree (see the plan).

Incremental: every file is written only if its bytes changed, so mtimes of
unchanged files survive and a plain `rsync -a` ships only real changes.

Usage:
  python site/build.py [--cards cards/cards.yaml]
                               [--images cards/images] [--out site/out]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

import rules_pages  # noqa: E402  (site/ is on sys.path)
import skill_cards as sk  # noqa: E402  (site/ is on sys.path)

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://get-diced.com"

# The mobile app's merge copies `cards` columns BY NAME into its Room DB and
# ignores insert errors, so any column drift silently empties users' card
# tables. This set is frozen to what shipped app versions expect.
MOBILE_CARDS_COLUMNS = (
    "db_uuid name card_type rules_text errata_text is_banned release_set srg_url "
    "srgpc_url comments tags power agility strike submission grapple technique "
    "division gender deck_card_number atk_type play_order synced_at"
).split()

TYPE_LABELS = {
    "EntranceCard": "Entrance",
    "SingleCompetitorCard": "Single Competitor",
    "TornadoCompetitorCard": "Tornado Competitor",
    "TrioCompetitorCard": "Trio Competitor",
    "MainDeckCard": "Main Deck",
    "SpectacleCard": "Spectacle",
    "CrowdMeterCard": "Crowd Meter",
    "TurningPointCard": "Turning Point",
}
COMPETITOR_TYPES = {
    "SingleCompetitorCard",
    "TornadoCompetitorCard",
    "TrioCompetitorCard",
}
STATS = ("power", "technique", "agility", "strike", "submission", "grapple")


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def first_sentence(s: str | None) -> str:
    if not s:
        return ""
    m = re.match(r".+?(?:[.!?](?=\s|$)|$)", s.strip(), re.S)
    return (m.group(0) if m else s).strip()


class Writer:
    """Write-if-changed, with counters for the build report."""

    def __init__(self, out: Path):
        self.out = out
        self.written = 0
        self.unchanged = 0
        self.paths: set[str] = set()

    def write(self, rel: str, data: bytes | str) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.paths.add(rel)
        path = self.out / rel
        if path.exists() and path.stat().st_size == len(data):
            if path.read_bytes() == data:
                self.unchanged += 1
                return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)  # atomic: a reader never sees a partial file
        self.written += 1

    def prune(self) -> int:
        """Delete files in out/ that this build did not produce."""
        removed = 0
        for p in self.out.rglob("*"):
            if p.is_file() and str(p.relative_to(self.out)) not in self.paths:
                p.unlink()
                removed += 1
        return removed


def compact_json(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


# ---------------------------------------------------------------- card model
def load_cards(path: Path) -> list[dict]:
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # libyaml: ~10x faster
    with open(path) as f:
        cards = yaml.load(f, Loader=loader)
    missing = [c.get("name") for c in cards if not c.get("db_uuid")]
    if missing:
        sys.exit(f"cards without db_uuid (fix cards.yaml first): {missing[:5]}")
    return cards


def assign_slugs(cards: list[dict]) -> dict[str, str]:
    """uuid -> URL slug. First card (yaml order) keeps the bare slug; later
    cards whose names collide get `<slug>-<uuid8>` so every URL is unique."""
    taken: dict[str, str] = {}
    out: dict[str, str] = {}
    for c in cards:
        base = slugify(c["name"]) or c["db_uuid"]
        slug = base if base not in taken else f"{base}-{c['db_uuid'][:8]}"
        taken[slug] = c["db_uuid"]
        out[c["db_uuid"]] = slug
    return out


def api_card(c: dict, by_uuid: dict, depth: int = 0) -> dict:
    """Mirror backend routers/cards.py safe_serialize_card output."""
    d = {
        "db_uuid": c["db_uuid"],
        "name": c["name"],
        "card_type": c["card_type"],
        "atk_type": c.get("atk_type"),
        "play_order": c.get("play_order"),
        "deck_card_number": c.get("deck_card_number"),
        "is_banned": bool(c.get("is_banned", False)),
        "spotlight": bool(c.get("spotlight", False)),
        "card_text": c.get("card_text"),
        "errata_text": c.get("errata_text"),
        "tags": c.get("tags") or [],
        "requirements": c.get("requirements") or [],
        "comments": c.get("comments"),
        "srg_url": c.get("srg_url"),
        "srgpc_url": c.get("srgpc_url"),
        "release_set": c.get("release_set"),
        "artist": c.get("artist"),
        "art_year": c.get("art_year"),
        "art_photo": bool(c.get("art_photo", False)),
        **{s: c.get(s) for s in STATS},
        "division": c.get("division"),
        "class": c.get("class"),
        "related_cards": [],
        "related_finishes": [],
    }
    if depth == 0:
        for key, cap in (("related_cards", 10), ("related_finishes", 20)):
            d[key] = [
                api_card(by_uuid[u], by_uuid, 1)
                for u in (c.get(key) or [])[:cap]
                if u in by_uuid
            ]
    return d


def index_row(c: dict, slug: str) -> list:
    """One compact search-index row. Positional to keep the file small; the
    column order is published in data/index.json as `fields`."""
    return [
        c["db_uuid"],
        c["name"],
        slug,
        c["card_type"],
        c.get("card_text"),
        c.get("tags") or [],
        [c.get(s) for s in STATS] if c["card_type"] in COMPETITOR_TYPES else None,
        c.get("division"),
        c.get("deck_card_number"),
        c.get("atk_type"),
        c.get("play_order"),
        1 if c.get("is_banned") else 0,
        c.get("requirements") or None,
        c.get("release_set"),
        c.get("errata_text"),
        (c.get("related_cards") or []) or None,
        (c.get("related_finishes") or []) or None,
        c.get("srg_url"),
        c.get("srgpc_url"),
        c.get("comments"),
        1 if c.get("spotlight") else 0,
        c.get("artist"),
        c.get("art_year"),
        1 if c.get("art_photo") else 0,
    ]


INDEX_FIELDS = (
    "uuid name slug type text tags stats(power,technique,agility,strike,submission,grapple) "
    "division deck_no atk_type play_order banned requirements release_set errata "
    "related_cards related_finishes srg_url srgpc_url comments spotlight "
    "artist art_year art_photo"
).split()


# ------------------------------------------------------------- mobile outputs
def build_mobile_db(cards_yaml: Path) -> bytes:
    """Build the mobile SQLite exactly as mobile/create_mobile_db.py does,
    then verify the frozen column contract."""
    sys.path.insert(0, str(ROOT / "mobile"))
    import create_mobile_db as cmd  # noqa: E402  (reuse, don't fork, the schema)

    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "srg_cards_mobile.db"
        conn = sqlite3.connect(db)
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()):
            cmd.create_mobile_schema(conn)
            cmd.load_cards_from_yaml(conn, str(cards_yaml))
        cols = [r[1] for r in conn.execute("PRAGMA table_info(cards)")]
        n = conn.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        conn.execute("VACUUM")
        conn.close()
        if cols != MOBILE_CARDS_COLUMNS:
            sys.exit(f"mobile DB column drift -- would break installed apps: {cols}")
        if n == 0:
            sys.exit("mobile DB has zero cards -- refusing to publish")
        return db.read_bytes()


def mobile_db_manifest(db_bytes: bytes, previous: dict | None) -> dict:
    digest = hashlib.sha256(db_bytes).hexdigest()
    if previous and previous.get("hash") == digest:
        return previous  # unchanged: keep `generated` so the file is byte-stable
    with tempfile.NamedTemporaryFile(suffix=".db") as t:
        t.write(db_bytes)
        t.flush()
        conn = sqlite3.connect(t.name)
        q = lambda s: conn.execute(s).fetchone()[0]  # noqa: E731
        counts = (
            q("SELECT COUNT(*) FROM cards"),
            q("SELECT COUNT(*) FROM card_related_finishes"),
            q("SELECT COUNT(*) FROM card_related_cards"),
        )
        conn.close()
    return {
        "version": 1,
        "generated": datetime.now().isoformat(),
        "filename": "srg_cards_mobile.db",
        "hash": digest,
        "size_bytes": len(db_bytes),
        "card_count": counts[0],
        "related_finishes_count": counts[1],
        "related_cards_count": counts[2],
    }


def image_manifest(mobile_dir: Path, cache_path: Path, previous: dict | None) -> dict:
    """Same shape as the old backend/app/generate_image_manifest.py (tag pre-static-migration). Hashes are cached
    by (size, mtime_ns) so a rebuild only re-hashes images that changed."""
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    images, new_cache = {}, {}
    for p in sorted(mobile_dir.rglob("*.webp")):
        st = p.stat()
        key = str(p.relative_to(mobile_dir))
        stamp = f"{st.st_size}:{st.st_mtime_ns}"
        hit = cache.get(key)
        h = (
            hit[1]
            if hit and hit[0] == stamp
            else hashlib.sha256(p.read_bytes()).hexdigest()
        )
        new_cache[key] = [stamp, h]
        images[p.stem] = {"path": key, "hash": h}
    cache_path.write_text(json.dumps(new_cache))
    images = dict(sorted(images.items()))
    if previous and previous.get("images") == images:
        return previous
    return {
        "version": 1,
        "generated": datetime.now().isoformat(),
        "image_count": len(images),
        "images": images,
    }


def check_mobile_images(images: Path) -> list[str]:
    """Return uuids whose fullsize image changed but whose mobile copy did not.

    tools/convert_images.py writes fullsize + thumbnail + mobile together
    (and is what produced today's mobile set), so a rescan should change both.
    If only the fullsize changed, the app would never be offered the new image
    (it syncs by mobile-image hash). mtimes are unreliable -- copying the tree
    resets them -- so state is kept as {rel: [fullsize_sha, mobile_sha]} in
    images/.image_pairs.json; the first run seeds it from the current tree."""
    full, mobile = images / "fullsize", images / "mobile"
    state_file = images / ".image_pairs.json"
    seeded = not state_file.exists()
    state = {} if seeded else json.loads(state_file.read_text())
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    stale, new_state = [], {}
    for src in sorted(full.rglob("*.webp")):
        rel = str(src.relative_to(full))
        dst = mobile / rel
        pair = [sha(src), sha(dst) if dst.exists() else None]
        old = state.get(rel)
        if pair[1] is None or (
            not seeded and old and old[0] != pair[0] and old[1] == pair[1]
        ):
            stale.append(src.stem)
            if old:
                new_state[rel] = old  # keep flagging until mobile is rebuilt
            continue
        new_state[rel] = pair
    if new_state != state:
        state_file.write_text(json.dumps(dict(sorted(new_state.items()))))
    if seeded:
        print(f"seeded {state_file} ({len(new_state)} image pairs)")
    return stale


def check_shared_lists(lists_dir: Path, by_uuid: dict) -> list[str]:
    """Saved shared lists are user data created on the server; a publish must
    not orphan them. Report lists that reference uuids no longer in
    cards.yaml (a removed card, or a uuid that was regenerated)."""
    problems = []
    for f in sorted(lists_dir.glob("*.json")):
        try:
            lst = json.loads(f.read_text())
        except ValueError:
            problems.append(f"{f.name}: unreadable JSON")
            continue
        gone = [u for u in lst.get("card_uuids", []) if u not in by_uuid]
        if gone:
            problems.append(f"{f.name}: {len(gone)} missing card(s) {gone[:3]}")
    return problems


def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


# ---------------------------------------------------------------------- main
def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cards", type=Path, default=ROOT / "cards/cards.yaml")
    ap.add_argument("--images", type=Path, default=ROOT / "cards/images")
    ap.add_argument("--out", type=Path, default=ROOT / "site/out")
    ap.add_argument("--skip-mobile", action="store_true")
    ap.add_argument(
        "--spa",
        type=Path,
        help="Vite build output (frontend/dist) to publish at the site root",
    )
    ap.add_argument(
        "--shared-lists",
        type=Path,
        help="dir of saved shared-list JSON (pulled from the server) "
        "to check against cards.yaml",
    )
    return ap.parse_args()


def make_env(w: Writer) -> Environment:
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["tojson_compact"] = compact_json

    # Shared site stylesheet (also imported by the React app), content-hashed
    # under assets/ so it can be cached like the SPA's own bundles.
    env.filters["link_keywords"] = rules_pages.link_keywords
    rules_pages.check_js_keywords(ROOT / "frontend/src/lib/ruleKeywords.js")
    site_css = (ROOT / "frontend/src/styles/site.css").read_bytes()
    css_name = f"assets/site.{hashlib.sha256(site_css).hexdigest()[:12]}.css"
    w.write(css_name, site_css)
    env.globals["site_css"] = "/" + css_name
    return env


def report_shared_lists(folder: Path, by_uuid: dict) -> None:
    problems = check_shared_lists(folder, by_uuid)
    for p in problems:
        print(f"WARNING shared list {p}")
    print(
        f"shared lists checked: {len(list(folder.glob('*.json')))}, "
        f"with missing cards: {len(problems)}"
    )


class SkillContext:
    """Template data for a card page's skill / stop sections (skill_cards.py)."""

    def __init__(self, cards: list[dict], by_uuid: dict, slugs: dict):
        self.by_uuid = by_uuid
        self.slugs = slugs
        self.skill_info = {
            c["db_uuid"]: sk.classify(c) for c in cards if c.get("requirements")
        }
        self.competitors = sorted(
            (c for c in cards if c["card_type"] in COMPETITOR_TYPES),
            key=lambda c: c["name"].lower(),
        )

    def link(self, c: dict) -> dict:
        return {"name": c["name"], "slug": self.slugs[c["db_uuid"]]}

    def __call__(self, c: dict) -> dict | None:
        info = self.skill_info.get(c["db_uuid"])
        if info:
            return self.skill_card(info)
        cs = sk.compare_stop(c)
        if cs:
            return self.compare_stop(cs)
        if c["card_type"] in COMPETITOR_TYPES:
            return self.competitor(c)
        return None

    def skill_card(self, info: dict) -> dict:
        """A skill card: its requirement and who can run it."""
        runs = [x for x in self.competitors if sk.can_run(x, info)]
        ctx = {"card": info, "label": sk.label, "count": len(runs)}
        if info["kind"] in ("iku_zo", "equal8"):
            ctx["competitors"] = [self.link(x) for x in runs]
        if info["compares"]:
            ctx["compare_ok"] = sum(sk.compare_ok(x, info["compares"]) for x in runs)
        return ctx

    def compare_stop(self, cs) -> dict:
        """A compare stop without requirements."""
        return {
            "stop": cs,
            "label": sk.label,
            "compare_ok": sum(sk.compare_ok(x, cs[0]) for x in self.competitors),
            "count": len(self.competitors),
        }

    def competitor(self, c: dict) -> dict:
        """What this competitor can run."""
        ok = [(u, i) for u, i in self.skill_info.items() if sk.worth_running(c, i)]

        def pick(kind):
            return sorted(
                (self.link(self.by_uuid[u]) for u, i in ok if i["kind"] == kind),
                key=lambda x: x["name"],
            )

        stops = sorted(
            (
                {**self.link(self.by_uuid[u]), "stat": i["key_stop"]}
                for u, i in ok
                if i["key_stop"]
            ),
            key=lambda x: x["name"],
        )
        return {
            "label": sk.label,
            "scale": sk.scale_of(c),
            "archetype": sk.archetype(c),
            "iku_zo": pick("iku_zo"),
            "equal8": pick("equal8"),
            "stops": stops,
            "others": sum(
                1 for _, i in ok if i["kind"] == "skill" and not i["key_stop"]
            ),
            "lines": sk.stop_lines(c),
        }


def card_jsonld(c: dict, canonical: str, image: str, description: str) -> dict:
    props = []
    if c["card_type"] in COMPETITOR_TYPES:
        props = [
            {"@type": "PropertyValue", "name": s.capitalize(), "value": str(c[s])}
            for s in STATS
            if c.get(s) is not None
        ]
    if c["card_type"] == "MainDeckCard" and c.get("deck_card_number") is not None:
        props.append(
            {
                "@type": "PropertyValue",
                "name": "Deck Card #",
                "value": str(c["deck_card_number"]),
            }
        )
    return {
        "@context": "https://schema.org",
        "@type": "Game",
        "name": c["name"],
        "url": canonical,
        "description": description,
        "identifier": c["db_uuid"],
        "image": image,
        **({"additionalProperty": props} if props else {}),
    }


def related_cards(c: dict, key: str, by_uuid: dict, slugs: dict) -> list[dict]:
    return sorted(
        (
            {
                "name": by_uuid[r]["name"],
                "slug": slugs[r],
                "uuid": r,
                "num": by_uuid[r].get("deck_card_number"),
                "atk": by_uuid[r].get("atk_type"),
                "stop": bool(by_uuid[r].get("is_stop")),
                "spotlight": bool(by_uuid[r].get("spotlight")),
            }
            for r in (c.get(key) or [])
            if r in by_uuid
        ),
        # finishes in deck order (#28 Strike, #29 Grapple, #30 Submission)
        key=lambda x: (x["num"] is None, x["num"] or 0)
        if key == "related_finishes"
        else 0,
    )


def write_card_pages(w: Writer, env: Environment, cards, by_uuid, slugs) -> None:
    """Per-card pages, /card/<uuid> stubs and the compat JSON."""
    skill_context = SkillContext(cards, by_uuid, slugs)
    card_tpl = env.get_template("card.html")
    redirect_tpl = env.get_template("redirect.html")
    for c in cards:
        slug = slugs[c["db_uuid"]]
        u = c["db_uuid"]
        canonical = f"{SITE}/card/{slug}"
        image = f"{SITE}/images/fullsize/{u[:2]}/{u}.webp"
        bits = [c["name"], TYPE_LABELS.get(c["card_type"], c["card_type"])]
        if first_sentence(c.get("card_text")):
            bits.append(f"Rules: {first_sentence(c.get('card_text'))}")
        description = " — ".join(bits)[:300]
        html = card_tpl.render(
            c=c,
            slug=slug,
            canonical=canonical,
            image=image,
            description=description,
            jsonld=card_jsonld(c, canonical, image, description),
            type_label=TYPE_LABELS.get(c["card_type"], c["card_type"]),
            is_competitor=c["card_type"] in COMPETITOR_TYPES,
            stats=STATS,
            related_cards=related_cards(c, "related_cards", by_uuid, slugs),
            related_finishes=related_cards(c, "related_finishes", by_uuid, slugs),
            skill=skill_context(c),
            compare_min=sk.COMPARE_MIN,
            active="Browse",
        )
        w.write(f"card/{slug}.html", html)
        # /card/<uuid> keeps working: a tiny stub pointing at the canonical URL
        w.write(
            f"card/{u}.html",
            redirect_tpl.render(name=c["name"], slug=slug, canonical=canonical),
        )
        body = compact_json(api_card(c, by_uuid))
        w.write(f"cards/{u}.json", body)
        w.write(f"cards/slug/{slug}.json", body)


def write_search_index(w: Writer, cards, slugs) -> None:
    """Search index (content-hashed so it can be cached forever)."""
    rows = [index_row(c, slugs[c["db_uuid"]]) for c in cards]
    idx = compact_json(rows).encode()
    idx_hash = hashlib.sha256(idx).hexdigest()[:12]
    idx_name = f"data/search-index.{idx_hash}.json"
    w.write(idx_name, idx)
    w.write(
        "data/index.json",
        compact_json(
            {"index": "/" + idx_name, "fields": INDEX_FIELDS, "card_count": len(cards)}
        ),
    )


def write_card_export(w: Writer, out: Path, cards, slugs) -> None:
    """Full card export for machine consumers (decks.get-diced.com, srg_sim).

    Every cards.yaml field verbatim, including ones the website never reads
    (wants_keywords, text_lines_count, ...), plus the URL slug. Same
    manifest-with-hash pattern as the mobile sync: poll the manifest, fetch
    the hashed file only when the hash changes."""
    export = compact_json([c | {"slug": slugs[c["db_uuid"]]} for c in cards]).encode()
    ex_hash = hashlib.sha256(export).hexdigest()
    ex_name = f"data/cards/cards.{ex_hash[:12]}.json"
    w.write(ex_name, export)
    prev = read_json(out / "data/cards/manifest.json")
    if not (prev and prev.get("hash") == ex_hash):
        prev = {
            "version": 1,
            "generated": datetime.now().isoformat(),
            "hash": ex_hash,
            "card_count": len(cards),
            "file": "/" + ex_name,
        }
    w.write("data/cards/manifest.json", json.dumps(prev, indent=2))


def browse_groups(ctype: str, group: list[dict], slugs: dict) -> list[dict]:
    def tile(c):
        return {"name": c["name"], "slug": slugs[c["db_uuid"]], "uuid": c["db_uuid"]}

    if ctype != "MainDeckCard":
        return [
            {
                "label": "",
                "short": "",
                "anchor": "cards",
                "cards": [tile(c) for c in group],
            }
        ]
    # One section per deck card number, with a jump bar
    by_num = defaultdict(list)
    for c in group:
        by_num[c.get("deck_card_number")].append(tile(c))
    return [
        {
            "label": f"Deck #{n}" if n is not None else "No number",
            "short": str(n) if n is not None else "–",
            "anchor": f"n{n}" if n is not None else "none",
            "cards": by_num[n],
        }
        for n in sorted(by_num, key=lambda n: (n is None, n or 0))
    ]


def write_browse_pages(w: Writer, env: Environment, cards, slugs) -> None:
    by_type = defaultdict(list)
    for c in cards:
        by_type[c["card_type"]].append(c)
    browse_tpl = env.get_template("browse.html")
    types = [
        {"label": label, "slug": slugify(label)}
        for ctype, label in TYPE_LABELS.items()
        if ctype in by_type
    ]
    for ctype, group in by_type.items():
        group.sort(key=lambda c: (c.get("deck_card_number") or 0, c["name"].lower()))
        label = TYPE_LABELS.get(ctype, ctype)
        w.write(
            f"browse/{slugify(label)}.html",
            browse_tpl.render(
                title=label,
                slug=slugify(label),
                count=len(group),
                types=types,
                groups=browse_groups(ctype, group, slugs),
                active="Browse",
            ),
        )


# Where the help-wanted page asks people to send photos.
HELP_CONTACT = (
    "Send photos or corrections to Brandon Arrendondo in a Facebook message, or post "
    'them in the <a href="https://www.facebook.com/groups/824706107919586/" '
    'rel="noopener">Supershow Facebook group</a>.'
)
FINISH_SET = {28: "Strike", 29: "Grapple", 30: "Submission"}


def missing_finishes(c: dict, by_uuid: dict) -> str | None:
    """What a single competitor lacks of #28 Strike, #29 Grapple, #30 Submission."""
    nums = {
        by_uuid[u].get("deck_card_number")
        for u in c.get("related_finishes") or []
        if u in by_uuid
    }
    gaps = [f"#{n} {a}" for n, a in FINISH_SET.items() if n not in nums]
    if not gaps:
        return None
    return "no finishes" if len(gaps) == 3 else "no " + ", ".join(gaps)


def write_help_wanted(
    w: Writer, env: Environment, cards, by_uuid, slugs, images: Path
) -> None:
    """A public list of the gaps in the card data, so players can fill them."""

    def row(c, note=""):
        return {"name": c["name"], "slug": slugs[c["db_uuid"]], "note": note}

    finishes = [
        row(c, gap)
        for c in cards
        if c["card_type"] == "SingleCompetitorCard"
        and (gap := missing_finishes(c, by_uuid))
    ]
    no_image = [
        row(c, TYPE_LABELS.get(c["card_type"], c["card_type"]))
        for c in cards
        if not (
            images / "fullsize" / c["db_uuid"][:2] / f"{c['db_uuid']}.webp"
        ).exists()
    ]
    notes = [row(c, c["help_wanted"]) for c in cards if c.get("help_wanted")]
    sections = [
        {
            "anchor": "known",
            "short": "Known gaps",
            "title": "Known gaps",
            "blurb": "Cards we know something is missing from.",
            "rows": sorted(notes, key=lambda r: r["name"].lower()),
        },
        {
            "anchor": "finishes",
            "short": "Finishes",
            "title": "Competitors missing finishes",
            "blurb": "Each single competitor has a #28 Strike, #29 Grapple and #30 Submission "
            "finish. Our data doesn't list these ones' finishes yet.",
            "rows": sorted(finishes, key=lambda r: r["name"].lower()),
        },
        {
            "anchor": "pictures",
            "short": "Pictures",
            "title": "Cards with no picture",
            "blurb": "We have these cards' details, but no image of the card.",
            "rows": sorted(no_image, key=lambda r: r["name"].lower()),
        },
    ]
    w.write(
        "browse/help-wanted.html",
        env.get_template("help_wanted.html").render(
            sections=sections,
            total=len({r["slug"] for s in sections for r in s["rows"]}),
            contact=HELP_CONTACT,
            active="",
        ),
    )


def write_rules_pages(w: Writer, env: Environment) -> list[str]:
    """get-diced.com/rules and one page per section (site/rules_pages.py).
    Returns the section slugs, for the sitemap."""
    pages = rules_pages.load(ROOT / "site/rules")
    w.write(
        "rules/index.html",
        env.get_template("rules_index.html").render(pages=pages, active="Rules"),
    )
    tpl = env.get_template("rules.html")
    for i, page in enumerate(pages):
        w.write(
            f"rules/{page.slug}.html",
            tpl.render(
                page=page,
                pages=pages,
                prev=pages[i - 1] if i else None,
                next=pages[i + 1] if i + 1 < len(pages) else None,
                active="Rules",
            ),
        )
    return [p.slug for p in pages]


def write_error_pages(w: Writer, env: Environment) -> None:
    """httpd error documents (`errdocs "/htdocs/get-diced/current/errdocs"`).

    Outside the SPA, so they work even when the app's assets don't."""
    error_tpl = env.get_template("error.html")
    w.write(
        "errdocs/404.html",
        error_tpl.render(
            heading="Page not found",
            not_found=True,
            message="There's no page at this address. Card pages are named after "
            "the card, so a renamed card's old link ends up here.",
        ),
    )
    w.write(
        "errdocs/err.html",
        error_tpl.render(
            heading="$RESPONSE_CODE $HTTP_ERROR",
            not_found=False,
            message="Something went wrong loading this page. Try again, or start "
            "from the search page.",
        ),
    )


def write_mobile(w: Writer, args: argparse.Namespace) -> None:
    """Mobile sync outputs: the SQLite DB and the two manifests."""
    stale = check_mobile_images(args.images)
    if stale:
        sys.exit(
            f"{len(stale)} mobile images missing or older than their "
            f"fullsize (e.g. {stale[:3]}); run tools/convert_images.py "
            "(`invoke images`) first"
        )
    db = build_mobile_db(args.cards)
    w.write("api/cards/srg_cards_mobile.db", db)
    prev = read_json(args.out / "api/cards/manifest.json")
    w.write(
        "api/cards/manifest.json",
        json.dumps(mobile_db_manifest(db, prev), indent=2),
    )
    prev = read_json(args.out / "api/images/manifest.json")
    im = image_manifest(
        args.images / "mobile", args.out.parent / ".image-hash-cache.json", prev
    )
    w.write("api/images/manifest.json", json.dumps(im, indent=2))


def keep_mobile_outputs(w: Writer, out: Path) -> None:
    """With --skip-mobile, keep the previous mobile outputs: pruning them would
    404 the app's sync endpoints on the next deploy."""
    for rel in (
        "api/cards/srg_cards_mobile.db",
        "api/cards/manifest.json",
        "api/images/manifest.json",
    ):
        if (out / rel).exists():
            w.paths.add(rel)


def copy_spa(w: Writer, spa: Path) -> None:
    """The SPA (search, table, create-list, ...). Copied through the writer so
    unchanged files keep their mtimes, and pruned like the rest."""
    if not (spa / "index.html").exists():
        sys.exit(f"--spa {spa}: no index.html (run `npm run build` in frontend/)")
    for p in sorted(spa.rglob("*")):
        if p.is_file():
            w.write(p.relative_to(spa).as_posix(), p.read_bytes())


def write_gzip_siblings(w: Writer, out: Path) -> None:
    """Pre-compressed siblings for httpd's `gzip-static` (it serves foo.gz when
    the client accepts gzip). Only the big text assets the SPA loads on every
    visit; mtime=0 keeps the bytes identical across rebuilds."""
    for rel in sorted(w.paths):
        if re.fullmatch(
            r"data/search-index\.[0-9a-f]+\.json|assets/.+\.(js|css|wasm)"
            r"|(browse|rules)/.+\.html",
            rel,
        ):
            w.write(rel + ".gz", gzip.compress((out / rel).read_bytes(), 9, mtime=0))


def main() -> None:
    args = parse_args()
    t0 = time.perf_counter()
    args.out.mkdir(parents=True, exist_ok=True)
    w = Writer(args.out)
    env = make_env(w)

    cards = load_cards(args.cards)
    by_uuid = {c["db_uuid"]: c for c in cards}
    slugs = assign_slugs(cards)
    if args.shared_lists:
        report_shared_lists(args.shared_lists, by_uuid)
    t_load = time.perf_counter()

    write_card_pages(w, env, cards, by_uuid, slugs)
    t_pages = time.perf_counter()

    write_search_index(w, cards, slugs)
    write_card_export(w, args.out, cards, slugs)
    write_browse_pages(w, env, cards, slugs)
    write_help_wanted(w, env, cards, by_uuid, slugs, args.images)
    rules = write_rules_pages(w, env)
    write_error_pages(w, env)
    w.write(
        "sitemap.xml",
        env.get_template("sitemap.xml").render(
            site=SITE, slugs=[slugs[c["db_uuid"]] for c in cards], rules=rules
        ),
    )
    t_index = time.perf_counter()

    t_mobile = t_index
    if not args.skip_mobile:
        write_mobile(w, args)
        t_mobile = time.perf_counter()
    if args.spa:
        copy_spa(w, args.spa)
    write_gzip_siblings(w, args.out)
    if args.skip_mobile:
        keep_mobile_outputs(w, args.out)
    removed = w.prune()
    print(
        f"cards={len(cards)} files={len(w.paths)} written={w.written} "
        f"unchanged={w.unchanged} pruned={removed}\n"
        f"timing: load={t_load - t0:.2f}s pages={t_pages - t_load:.2f}s "
        f"index+browse+sitemap={t_index - t_pages:.2f}s "
        f"mobile={t_mobile - t_index:.2f}s total={time.perf_counter() - t0:.2f}s"
    )


if __name__ == "__main__":
    main()
