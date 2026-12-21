"""get-diced.com/rules: the rules pages, built from site/rules/*.md.

The Markdown is a copy of srg_sim's rules/ folder (`invoke rules`), written for
players. Turning it into HTML happens here, at build time; the host serves
plain files.

What changes on the way:
- links between pages (`faq.md#x`) become site paths (`/rules/faq#x`);
- source tags such as [RB] become small links to the Sources page;
- "(Brandon, date)" ruling marks are dropped (the [GD] tag stays), keeping
  any "awaiting confirmation" note;
- tables are wrapped so they scroll sideways on a phone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import markdown
from markupsafe import Markup, escape

# Reading order: (slug, short label, one-line summary for the index and the
# page's meta description).
ORDER = [
    (
        "how-to-play",
        "How To Play",
        "The whole match on one page: what you need, setting up, and a round of play.",
    ),
    (
        "choosing-a-competitor",
        "Choosing A Competitor",
        "Skills, gimmicks, classes, versions and divisions.",
    ),
    (
        "building-a-deck",
        "Building A Deck",
        "The 30 numbers, what each slot usually does, and the deck limits.",
    ),
    (
        "phases-of-the-game",
        "Phases Of The Game",
        "Turn rolls, bumps, your turn, the mulligan, hand size and winning.",
    ),
    (
        "understanding-stops",
        "Understanding Stops",
        "What a stop is, how stopping resolves, and the kinds of stop.",
    ),
    (
        "card-interactions",
        "Card Interactions",
        "Hitting, putting into play, if stopped, spotlights, and moving cards.",
    ),
    (
        "understanding-keywords",
        "Understanding Keywords",
        "Name keywords, and rules words such as Bind, Conjure and Download.",
    ),
    (
        "understanding-skill-cards",
        "Understanding Skill Cards",
        "Skill requirements, the limit of two, blanking, and scaling for tag teams.",
    ),
    (
        "finish-cards",
        "Finish Cards",
        "Which finishes you may use, the finish roll, breakouts and the Crowd Meter.",
    ),
    (
        "spectacles-and-turning-points",
        "Spectacles & Turning Points",
        "Newman, Valiant, and the class-based Turning Points.",
    ),
    (
        "multiplayer",
        "Multiplayer",
        "Tunnels, double teams, protecting, save rolls and match types.",
    ),
    ("glossary", "Glossary", "Rules terms and community words in one list."),
    ("faq", "FAQ", "Short answers to common interaction questions."),
    ("open-questions", "Open Questions", "Rules we are still confirming with SRG."),
    (
        "sources",
        "Sources",
        "Where each rule comes from, and what its source tag means.",
    ),
]

SOURCE_TAGS = {
    "RB": "the boxed-set rulebook",
    "SSG": "supershowthegame.com rules",
    "SSG-TAG": "supershowthegame.com tag team restrictions",
    "SSG-2020": "supershowthegame.com 20/20 Vision",
    "SSG-SPOT": "supershowthegame.com spotlight errata",
    "SSG-FIX": "supershowthegame.com card corrections",
    "PC": "srgpc.net rulings",
    "PC-MM": "srgpc.net multi-man rules",
    "PC-TERM": "srgpc.net community terminology",
    "LTS1": "srgpc.net Let's Talk Shop, part 1",
    "LTS2": "srgpc.net Let's Talk Shop, part 2",
    "LTS3": "srgpc.net Let's Talk Shop, part 3",
    "LTS4": "srgpc.net Let's Talk Shop, part 4",
    "LTS5": "srgpc.net Let's Talk Shop, part 5",
    "SRG-D": "SRG's designer, on the SRG community Discord",
    "CARD": "the card's printed text",
    "GD": "get-diced's ruling",
    "SIM": "get-diced's match engine",
}
# Rules keywords: one-word rules printed on newer cards, each explained on
# Understanding Keywords. Card text links them there (link_keywords). Keep in
# step with frontend/src/lib/ruleKeywords.js; the build checks.
KEYWORDS = (
    "Bind",
    "Break",
    "Conjure",
    "Download",
    "Recharge",
    "Recover",
    "Rush",
    "Stun",
)
KEYWORDS_PAGE = "/rules/understanding-keywords"
_KEYWORD = re.compile(r"\b(" + "|".join(KEYWORDS) + r")\b")
_KEYWORD_ROW = re.compile(r"<tr>(\s*<td><strong>(" + "|".join(KEYWORDS) + r")\b)")
# A quoted name ('with "Rush" in the name') is a name keyword, not a rule.
_QUOTED = re.compile(r'("[^"\n]*"|\u201c[^\u201d\n]*\u201d)')

_TAG = re.compile(r"\[(" + "|".join(map(re.escape, SOURCE_TAGS)) + r")\]")
_RULING = re.compile(r"\s*\(Brandon,[^)]*\)")
_PAGE_LINK = re.compile(r'href="([a-z0-9-]+)\.md(#[^"]*)?"')
_EXTERNAL = re.compile(r'<a href="(https?://[^"]+)"')


@dataclass
class Page:
    slug: str
    label: str
    title: str
    summary: str  # one line: index blurb and meta description
    html: str
    headings: list[tuple[str, str]] = field(default_factory=list)  # (id, text)


def _drop_ruling_marks(text: str) -> str:
    def repl(m: re.Match) -> str:
        return " (awaiting confirmation)" if "awaiting" in m.group(0) else ""

    return _RULING.sub(repl, text)


def _tag_link(m: re.Match) -> str:
    tag = m.group(1)
    return (
        f'<a class="rules-src" href="/rules/sources" '
        f'title="Source: {SOURCE_TAGS[tag]}">{tag}</a>'
    )


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def render(slug: str, label: str, summary: str, text: str) -> Page:
    md = markdown.Markdown(extensions=["tables", "toc", "sane_lists"])
    html = md.convert(_drop_ruling_marks(text))
    title_m = re.search(r"<h1[^>]*>(.*?)</h1>\s*", html, re.S)
    title = _plain(title_m.group(1)) if title_m else label
    if title_m:
        html = html[: title_m.start()] + html[title_m.end() :]
    html = _PAGE_LINK.sub(
        lambda m: f'href="/rules/{m.group(1)}{m.group(2) or ""}"', html
    )
    html = html.replace('href="/rules/README"', 'href="/rules"')
    html = _EXTERNAL.sub(r'<a href="\1" rel="noopener"', html)
    html = _TAG.sub(_tag_link, html)
    html = _KEYWORD_ROW.sub(
        lambda m: f'<tr id="keyword-{m.group(2).lower()}">{m.group(1)}', html
    )
    html = html.replace("<table>", '<div class="rules-table"><table>').replace(
        "</table>", "</table></div>"
    )
    headings = [
        (h_id, _plain(body))
        for h_id, body in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', html, re.S)
    ]
    return Page(slug, label, title, summary, html, headings)


def load(folder: Path) -> list[Page]:
    """The pages in reading order. A page in ORDER with no file is an error,
    and so is a file not in ORDER: a new page needs its place chosen."""
    files = {p.stem: p for p in folder.glob("*.md")}
    missing = [s for s, _, _ in ORDER if s not in files]
    extra = sorted(set(files) - {s for s, _, _ in ORDER})
    if missing or extra:
        raise SystemExit(
            f"site/rules: missing {missing or 'none'}, not in ORDER {extra or 'none'}"
            " (run `invoke rules`, or add the page to rules_pages.ORDER)"
        )
    return [render(s, label, summ, files[s].read_text()) for s, label, summ in ORDER]


def keyword_anchor(word: str) -> str:
    return f"{KEYWORDS_PAGE}#keyword-{word.lower()}"


def link_keywords(text: str | None) -> Markup:
    """Card text, HTML-escaped, with each rules keyword outside quotes linked
    to its explanation on the rules page."""
    out = []
    for i, part in enumerate(_QUOTED.split(text or "")):
        if i % 2:  # a quoted name
            out.append(str(escape(part)))
            continue
        pos = 0
        for m in _KEYWORD.finditer(part):
            out.append(str(escape(part[pos : m.start()])))
            word = m.group(1)
            out.append(
                f'<a class="rule-keyword" href="{keyword_anchor(word)}" '
                f'title="{word}: see Understanding Keywords">{word}</a>'
            )
            pos = m.end()
        out.append(str(escape(part[pos:])))
    return Markup("".join(out))


def check_js_keywords(js: Path) -> None:
    """The app's copy of KEYWORDS must match (frontend/src/lib/ruleKeywords.js)."""
    m = re.search(r"RULE_KEYWORDS = \[([^\]]*)\]", js.read_text())
    found = tuple(re.findall(r'"([A-Za-z]+)"', m.group(1))) if m else ()
    if found != KEYWORDS:
        raise SystemExit(
            f"{js}: keywords {found} differ from rules_pages.KEYWORDS {KEYWORDS}"
        )
