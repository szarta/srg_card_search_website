"""Skill cards: requirements, kinds, competitor archetypes, who can run what.

Facts (from Brandon):
- Skill cards are Main Deck or Entrance cards with `requirements` (min stat
  values). A deck runs at most 2 skill-requirement cards in total.
- Requirements are printed for singles. Tornado stat lines are 2x normal and
  Trio stat lines 3x, and their requirements scale the same way, so stats are
  compared after dividing by the scale.
- **Iku Zo**: requires a 10 and a 9 (e.g. Colossal Smash: Power 10, Grapple 9).
  Each (10, 9) pair is a competitor archetype; see ARCHETYPES.
- **Equal 8**: requires one stat at 8 and its text compares two of *your* own
  skills ("If your Technique skill is greater than your Submission skill"),
  e.g. Llama Lock: Submission exactly 8, Technique higher (9 or 10). Not legal
  in Tornado or Trios.
- **Key stops**: The Seven Seals, Al13n Invasion and Beg for Mercy, some of the
  strongest stops; each also wants a second stat at 8+ (its stop compares that
  stat with the opponent's).
- Requirements above 10 (e.g. Strike 16) are Tornado/Trio-only cards
  (confirmed), compared with the unscaled stat.
"""
from __future__ import annotations

import re

SCALES = {"SingleCompetitorCard": 1, "TornadoCompetitorCard": 2, "TrioCompetitorCard": 3}

# (10 stat, 9 stat) -> archetype name
ARCHETYPES = {
    ("power", "grapple"): "Goliath",
    ("strike", "agility"): "Gunslinger",
    ("submission", "technique"): "Summoner",
    ("grapple", "power"): "Warrior",
    ("agility", "strike"): "Assassin",
    ("technique", "submission"): "Cyber",
}

# lower-cased card-name prefix -> the second stat it wants at 8+
KEY_STOPS = {
    "the seven seals": "power",
    "al13n invasion": "agility",
    "beg for mercy": "technique",
}
KEY_STOP_MIN = 8

_STAT = r"(power|agility|strike|submission|grapple|technique)"
_OWN_COMPARE = re.compile(
    rf"\byour {_STAT}(?: skill)? is (?:greater|higher) than your {_STAT}(?: skill)?\b(?! of)", re.I)


def label(stat: str) -> str:
    return stat.capitalize()


def requirements(card) -> list[tuple[str, int]]:
    """[(stat, value)], highest first."""
    out = []
    for req in card.get("requirements") or []:
        for k, v in req.items():
            if k.startswith("min_"):
                out.append((k[4:], int(v)))
    return sorted(out, key=lambda x: -x[1])


def key_stop_stat(card) -> str | None:
    n = card["name"].lower()
    for prefix, stat in KEY_STOPS.items():
        if n.startswith(prefix):
            return stat
    return None


def classify(card) -> dict | None:
    """Skill-card facts for a card with requirements, else None.
    kind: 'iku_zo' | 'equal8' | 'skill'."""
    reqs = requirements(card)
    if not reqs:
        return None
    info = {"reqs": reqs, "kind": "skill", "key_stop": key_stop_stat(card)}
    vals = sorted(v for _, v in reqs)
    if vals == [9, 10]:
        info["kind"] = "iku_zo"
        info["archetype"] = ARCHETYPES.get((reqs[0][0], reqs[1][0]))
    elif vals == [8]:
        m = _OWN_COMPARE.search(card.get("card_text") or "")
        if m and m.group(2).lower() == reqs[0][0]:
            info["kind"] = "equal8"
            info["high"] = m.group(1).lower()
    return info


def scale_of(comp) -> int:
    return SCALES.get(comp["card_type"], 1)


def archetype(comp) -> tuple[str, str, str] | None:
    """(name, 10-stat, 9-stat) if the competitor's stat line has the pair."""
    s = scale_of(comp)
    for (ten, nine), name in ARCHETYPES.items():
        a, b = comp.get(ten), comp.get(nine)
        if a is not None and b is not None and a >= 10 * s and b >= 9 * s:
            return name, ten, nine
    return None


def can_run(comp, info) -> bool:
    """Whether the competitor meets the card's requirements (and its format
    rules: Equal 8 is singles-only)."""
    s = scale_of(comp)
    for stat, v in info["reqs"]:
        have = comp.get(stat)
        if have is None:
            return False
        if v > 10:  # printed for Tornado/Trios already
            if s == 1 or have < v:
                return False
        elif have < v * s:
            return False
    if info["kind"] == "equal8":
        if s != 1:
            return False
        low = info["reqs"][0][0]
        hi = comp.get(info["high"])
        return comp.get(low) == 8 and hi is not None and hi > 8
    return True


def key_stop_ok(comp, info) -> bool:
    st = info.get("key_stop")
    return bool(st) and (comp.get(st) or 0) >= KEY_STOP_MIN * scale_of(comp)
