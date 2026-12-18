#!/usr/bin/env python3
"""
Logos decide which finishes a competitor can use (docs/decisions/0010).

Every competitor and every finish in cards.yaml lists the `logos` it counts
as having; cards/logos.yaml names each logo id. A competitor can use every
finish that shares a logo with it, so its `related_finishes` (and the
competitor back-links in each finish's `related_cards`) follow from the logos.

    python card_logos.py cards.yaml            # report problems and drift
    python card_logos.py cards.yaml --apply    # rewrite the links from the logos

validate_cards.py runs `problems` on every build, so a hand edit to the links
that the logos don't back, or a logo id missing from logos.yaml, stops it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

COMPETITOR_TYPES = {"SingleCompetitorCard", "TornadoCompetitorCard", "TrioCompetitorCard"}
LOGOLESS_TAG = "Logoless"  # a finish printed with no logo: nobody's finish


def registry_path(cards_path) -> Path:
    return Path(cards_path).with_name("logos.yaml")


def load_registry(path) -> dict:
    """{'logos': {id: name}, 'tags': {tag: id}} from logos.yaml."""
    with open(path) as f:
        data = yaml.safe_load(f) or {}
    return {"logos": data.get("logos") or {}, "tags": data.get("tags") or {}}


def is_competitor(c: dict) -> bool:
    return c.get("card_type") in COMPETITOR_TYPES


def is_finish(c: dict) -> bool:
    return c.get("play_order") == "Finish"


def derive(cards: list[dict]) -> dict[str, list[str]]:
    """{competitor uuid: finish uuids it can use}. Keeps the order of today's
    related_finishes; newly allowed finishes follow in cards.yaml order."""
    by_logo: dict[str, list[str]] = {}
    for f in cards:
        if is_finish(f):
            for lg in f.get("logos") or []:
                by_logo.setdefault(lg, []).append(f["db_uuid"])
    out = {}
    for c in cards:
        if not is_competitor(c):
            continue
        allowed = {u for lg in c.get("logos") or [] for u in by_logo.get(lg, [])}
        keep = [u for u in c.get("related_finishes") or [] if u in allowed]
        seen = set(keep)
        for f in cards:
            u = f["db_uuid"]
            if u in allowed and u not in seen:
                keep.append(u)
                seen.add(u)
        out[c["db_uuid"]] = keep
    return out


def drift(cards: list[dict]) -> list[tuple[dict, set[str], set[str]]]:
    """(competitor, finishes the logos add, finishes they remove) where the
    links differ from the logos, including one-sided back-links."""
    by_uuid = {c["db_uuid"]: c for c in cards}
    want = derive(cards)
    back = {}
    for f in cards:
        if is_finish(f):
            for u in f.get("related_cards") or []:
                if u in by_uuid and is_competitor(by_uuid[u]):
                    back.setdefault(u, set()).add(f["db_uuid"])
    out = []
    for u, fins in want.items():
        have = set(by_uuid[u].get("related_finishes") or [])
        w = set(fins)
        if w != have or w != back.get(u, set()):
            out.append((by_uuid[u], w - have, (have | back.get(u, set())) - w))
    return out


def apply(cards: list[dict]) -> int:
    """Rewrite related_finishes and the competitor back-links from the logos.
    Other related_cards entries are kept. Returns the competitors changed."""
    by_uuid = {c["db_uuid"]: c for c in cards}
    want = derive(cards)
    users: dict[str, list[str]] = {}
    for c in cards:
        if is_competitor(c):
            for u in want[c["db_uuid"]]:
                users.setdefault(u, []).append(c["db_uuid"])
    changed = 0
    for c in cards:
        if is_competitor(c):
            new = want[c["db_uuid"]]
            if new != (c.get("related_finishes") or []):
                changed += 1
            if new:
                c["related_finishes"] = new
            else:
                c.pop("related_finishes", None)
        elif is_finish(c):
            old = c.get("related_cards") or []
            others = [u for u in old if not (u in by_uuid and is_competitor(by_uuid[u]))]
            comps = [u for u in old if u in users.get(c["db_uuid"], [])]
            comps += [u for u in users.get(c["db_uuid"], []) if u not in comps]
            c["related_cards"] = comps + others
    return changed


def problems(cards: list[dict], registry: dict) -> list[str]:
    """Everything that stops a build: unknown logo ids, competitors or
    finishes without logos, a finish with more than one, logos on other cards, a tag whose logo is missing,
    and links that the logos don't back."""
    known = registry["logos"]
    tags = registry["tags"]
    errs = []
    for c in cards:
        logos = c.get("logos")
        where = f"{c['name']} ({c['db_uuid']})"
        if logos is None:
            logos = []
        elif not isinstance(logos, list) or len(set(logos)) != len(logos):
            errs.append(f"{where}: logos must be a list without repeats")
            continue
        for lg in logos:
            if lg not in known:
                errs.append(f"{where}: logo '{lg}' is not in logos.yaml")
        if is_competitor(c):
            if not logos and not c.get("help_wanted"):
                errs.append(f"{where}: a competitor needs logos (or a help_wanted note)")
            for t in c.get("tags") or []:
                if t in tags and tags[t] not in logos:
                    errs.append(f"{where}: tagged '{t}' but doesn't list the '{tags[t]}' logo")
        elif is_finish(c):
            if not logos and LOGOLESS_TAG not in (c.get("tags") or []):
                errs.append(f"{where}: a finish needs logos (or the '{LOGOLESS_TAG}' tag)")
            if len(logos) > 1:
                errs.append(f"{where}: a finish prints at most one logo")
        elif logos:
            errs.append(f"{where}: only competitors and finishes carry logos")
    for c, gain, lose in drift(cards):
        errs.append(
            f"{c['name']} ({c['db_uuid']}): related_finishes differ from its logos "
            f"(+{len(gain)} -{len(lose)}); run `invoke logos --apply`"
        )
    return errs


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import cards_yaml as cy

    path = next((a for a in argv if not a.startswith("--")), "cards.yaml")
    cards = cy.read_yaml(path)
    by_uuid = {c["db_uuid"]: c for c in cards}
    if "--apply" in argv:
        n = apply(cards)
        cy.normalize_entries(cards)
        cy.write_yaml(cards, path)
        print(f"logos: rewrote the finish links of {n} competitor(s)")
        return 0
    errs = [e for e in problems(cards, load_registry(registry_path(path))) if "differ from its logos" not in e]
    for e in errs:
        print("FAIL", e)
    d = drift(cards)
    for c, gain, lose in d:
        print(f"{c['name']}: +{len(gain)} -{len(lose)}")
        for u in sorted(lose, key=lambda u: by_uuid[u]["name"]):
            print(f"    - {by_uuid[u]['name']}")
    print(
        f"logos: {len(errs)} problem(s); {len(d)} competitor(s) whose links differ "
        f"(+{sum(len(g) for _, g, _ in d)} -{sum(len(lo) for _, _, lo in d)})"
        + ("; `--apply` rewrites them" if d else "")
    )
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
