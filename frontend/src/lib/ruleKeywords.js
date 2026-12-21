// Rules keywords: one-word rules printed on newer cards, each explained on
// get-diced.com/rules/understanding-keywords. Same list and matching as
// site/rules_pages.py (KEYWORDS, link_keywords); the static build fails if the
// two lists differ.
export const RULE_KEYWORDS = ["Bind", "Break", "Conjure", "Download", "Recharge", "Recover", "Rush", "Stun"];

const KEYWORD = new RegExp(`\\b(${RULE_KEYWORDS.join("|")})\\b`, "g");
// A quoted name ('with "Rush" in the name') is a name keyword, not a rule.
const QUOTED = /("[^"\n]*"|\u201c[^\u201d\n]*\u201d)/;

export const keywordHref = (word) => `/rules/understanding-keywords#keyword-${word.toLowerCase()}`;

// Split card text into plain strings and {keyword} pieces, in order.
export function splitKeywords(text) {
  const out = [];
  (text || "").split(QUOTED).forEach((part, i) => {
    if (i % 2) {
      out.push(part);
      return;
    }
    let pos = 0;
    for (const m of part.matchAll(KEYWORD)) {
      out.push(part.slice(pos, m.index), { keyword: m[1] });
      pos = m.index + m[1].length;
    }
    out.push(part.slice(pos));
  });
  return out.filter((p) => p !== "");
}
