#!/usr/bin/env python3
"""Compare a Supershow App competitor export with cards.yaml.

Steve Resk's Supershow App (supershow-scoring.app) is the record of origin
for competitor divisions and formats; its competitor list also names the
shared logos ("Additional Logos"). It has no API, only Export to Excel. This
reads that export and reports, for a person to apply:

  divisions  divisions that differ from cards.yaml, and missing ones
  versions   competitors whose versions the app puts in different divisions,
             where the export can't tell which app row is which version
  logos      the shared logos and the competitors carrying them
  unmatched  export rows with no card, and competitors with no export row

It changes nothing (decision 0005). App names often differ from ours ("Ace
Austin" is "Inevitable Ace Austin"; versions are told apart by hints such as
"(roll sub)"), so rows are matched by name, then hint text against the card
text, then containment, then a close spelling. Confirmed pairings and rows to
skip live in tools/supershow_app_map.yaml and win over every rule.

    python tools/supershow_app.py EXPORT.xlsx [--out report.md]

Keep exports out of git: they come from the app, not from this project.
"""

from __future__ import annotations

import argparse
import collections
import difflib
import re
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cards"))
import cards_yaml  # noqa: E402

MAP_FILE = ROOT / "tools" / "supershow_app_map.yaml"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TEAM_DIVISIONS = {"Tornado", "Trios", "No Division", "BOOKED"}
STOPWORDS = set(
    "a an the of on in to your you and or for with from is are be when card cards".split()
)
VERSION = re.compile(r"\s*\((V\d+|Banned|ALT-\d+)\)\s*$")
HINTED = re.compile(r"^(.*?)\s*\((.*)\)\s*$")


# ------------------------------------------------------------- the export
def _shared_strings(z: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    return [
        "".join(t.text or "" for t in si.iter(NS + "t")) for si in root.iter(NS + "si")
    ]


def _cell(c, strings: list[str]):
    v = c.find(NS + "v")
    kind = c.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in c.iter(NS + "t"))
    if v is None:
        return None
    return strings[int(v.text)] if kind == "s" else v.text


def read_export(path: Path) -> list[dict]:
    """The first sheet as dicts keyed by the header row (an .xlsx is zipped
    XML, so no spreadsheet package is needed)."""
    with zipfile.ZipFile(path) as z:
        strings = _shared_strings(z)
        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for r in root.iter(NS + "row"):
        cells = {re.match(r"[A-Z]+", c.get("r")).group(0): _cell(c, strings) for c in r}
        rows.append(cells)
    header = rows[0]
    out = [{header[k]: v for k, v in r.items() if k in header} for r in rows[1:]]
    return [r for r in out if r.get("Name") and not r["Name"].startswith("~")]


# ------------------------------------------------------------- matching
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"['’\".,!]", "", s).replace("&", " and ")
    s = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()
    return re.sub(r"^the ", "", s)


def words(s: str) -> set[str]:
    return {w for w in norm(s).split() if w not in STOPWORDS and len(w) > 2}


class Matcher:
    def __init__(self, competitors: list[dict], pinned: dict):
        self.pinned = pinned
        self.by_uuid = {c["db_uuid"]: c for c in competitors}
        self.index = collections.defaultdict(dict)
        for c in competitors:
            for key in (norm(VERSION.sub("", c["name"])), norm(c["name"])):
                self.index[key][c["db_uuid"]] = c

    def _named(self, key: str) -> list[dict]:
        return list(self.index.get(key, {}).values())

    def _by_hint(self, hint: str, cands: list[dict]):
        hw = words(hint)
        for field in ("text", "name"):

            def score(c):
                if field == "text":
                    return len(hw & words(c.get("card_text") or ""))
                return len(
                    hw & (words(c["name"]) | words(" ".join(c.get("tags") or [])))
                )

            ranked = sorted(cands, key=score, reverse=True)
            best = score(ranked[0])
            if best and (len(ranked) == 1 or best > score(ranked[1])):
                return ranked[0], f"hint-{field}"
        return None, None

    def _loose(self, key: str):
        kt = set(key.split())
        sub = {
            u: c
            for k, v in self.index.items()
            if kt <= set(k.split())
            for u, c in v.items()
        }
        if len(sub) == 1:
            return next(iter(sub.values())), "contains", []
        close = difflib.get_close_matches(key, list(self.index), n=2, cutoff=0.86)
        if close and len(self.index[close[0]]) == 1:
            r0 = difflib.SequenceMatcher(None, key, close[0]).ratio()
            r1 = (
                difflib.SequenceMatcher(None, key, close[1]).ratio()
                if len(close) > 1
                else 0
            )
            if r0 - r1 > 0.03:
                return next(iter(self.index[close[0]].values())), "fuzzy", []
        return None, None, list(sub.values())

    def match(self, name: str):
        """(card or None, how, candidates)."""
        if name in self.pinned:
            u = self.pinned[name]
            return (self.by_uuid.get(u), "map" if u else "skip", [])
        cands = self._named(norm(name))
        m = HINTED.match(name)
        if not cands and m:
            cands = self._named(norm(m.group(1)))
        if not cands and "," in name:  # "Matt Cardona, The Complete"
            head, _, tail = name.partition(",")
            cands = self._named(norm(f"{tail} {head}"))
        if len(cands) == 1:
            return cands[0], "name", cands
        if len(cands) > 1 and m:
            card, how = self._by_hint(m.group(2), cands)
            if card:
                return card, how, cands
        if not cands:
            card, how, cands = self._loose(norm(m.group(1) if m else name))
            if card:
                return card, how, [card]
        return None, "ambiguous" if cands else "none", cands


# ------------------------------------------------------------- report
def match_all(rows, matcher):
    results = [(r, *matcher.match(r["Name"])) for r in rows]
    counts = collections.Counter(c["db_uuid"] for _, c, *_ in results if c)
    # a card two rows claim is not a match for either
    return [
        (
            r,
            c if c and counts[c["db_uuid"]] == 1 else None,
            h if not c or counts[c["db_uuid"]] == 1 else "claimed twice",
            k,
        )
        for r, c, h, k in results
    ]


def division_lines(results):
    change, fill = [], []
    for r, c, how, _ in results:
        a = r.get("Division")
        if not c or a in TEAM_DIVISIONS or c["card_type"] != "SingleCompetitorCard":
            continue
        if c.get("is_banned"):  # banned competitors have no division
            continue
        line = f"`{c['db_uuid']}` {c['name']}: {{}} · app: {r['Name']} ({how})"
        if not c.get("division"):
            fill.append(line.format(f"→ {a}"))
        elif c["division"] != a:
            change.append(line.format(f"{c['division']} → {a}"))
    return change, fill


def version_lines(results, matched):
    groups = collections.defaultdict(lambda: ([], {}))
    for r, c, how, cands in results:
        if c or how != "ambiguous":
            continue
        key = norm(
            HINTED.match(r["Name"]).group(1) if HINTED.match(r["Name"]) else r["Name"]
        )
        rows, cs = groups[key]
        rows.append(r)
        cs.update({x["db_uuid"]: x for x in cands if x["db_uuid"] not in matched})
    fill, split = [], []
    for rows, cs in groups.values():
        divs = {r.get("Division") for r in rows} - TEAM_DIVISIONS
        singles = [
            c
            for c in cs.values()
            if c["card_type"] == "SingleCompetitorCard" and not c.get("is_banned")
        ]
        if len(divs) == 1:
            d = divs.pop()
            fill += [
                f"`{c['db_uuid']}` {c['name']}: {c.get('division') or 'none'} → {d} (every app version agrees)"
                for c in singles
                if c.get("division") != d
            ]
        elif divs:
            app = "; ".join(f"{r['Name']} = {r.get('Division')}" for r in rows)
            ours = "; ".join(
                f"{c['name']} ({c.get('division') or 'none'})" for c in singles
            )
            split.append(f"app: {app}\n  ours: {ours}")
    return fill, split


def logo_lines(results):
    logos = collections.defaultdict(lambda: ([], []))
    for r, c, _, _ in results:
        for lg in (x.strip() for x in (r.get("Additional Logos") or "").split(",")):
            if lg:
                logos[lg][0 if c else 1].append(c["name"] if c else r["Name"])
    return [
        f"**{lg}**: {', '.join(sorted(hit))}"
        + (f"\n  not matched: {', '.join(miss)}" if miss else "")
        for lg, (hit, miss) in sorted(logos.items())
    ]


def report(rows, competitors, pinned) -> str:
    results = match_all(rows, Matcher(competitors, pinned))
    matched = {c["db_uuid"] for _, c, *_ in results if c}
    change, fill = division_lines(results)
    vfill, split = version_lines(results, matched)
    how = collections.Counter(h for _, _, h, _ in results)
    unmatched = sorted(r["Name"] for r, c, h, _ in results if not c and h == "none")
    missing = sorted(
        c["name"]
        for c in competitors
        if c["db_uuid"] not in matched and not c.get("is_banned")
    )
    sections = [
        ("Division changes", change),
        ("Missing divisions", fill + vfill),
        ("Versions the app splits across divisions (pin them in the map)", split),
        ("Shared logos (Additional Logos)", logo_lines(results)),
        ("Export rows with no card", unmatched),
        ("Competitors with no export row (or an ambiguous one)", missing),
    ]
    out = [
        "# Supershow App comparison",
        "",
        f"{len(rows)} export rows; matched by: "
        + ", ".join(f"{k} {v}" for k, v in how.most_common()),
        "",
    ]
    for title, lines in sections:
        out += [f"## {title}: {len(lines)}", ""] + [f"- {x}" for x in lines] + [""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("export", type=Path, help="the app's Export to Excel file (.xlsx)")
    ap.add_argument("--yaml", type=Path, default=ROOT / "cards" / "cards.yaml")
    ap.add_argument("--map", type=Path, default=MAP_FILE)
    ap.add_argument("--out", type=Path, help="also write the report here")
    a = ap.parse_args(argv)
    competitors = [
        c for c in cards_yaml.read_yaml(str(a.yaml)) if "Competitor" in c["card_type"]
    ]
    pinned = (yaml.safe_load(a.map.read_text()) or {}) if a.map.exists() else {}
    text = report(read_export(a.export), competitors, pinned)
    print(text)
    if a.out:
        a.out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
