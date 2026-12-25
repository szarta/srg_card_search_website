// Search filters shared by the search form (SearchBar) and the applied-filter
// chips on the results page (Home): which filters a card type allows, and the
// readable labels for each applied filter. Keys match the URL parameters.

export const STAT_NAMES = ["power", "agility", "strike", "submission", "grapple", "technique"];

export const COMPETITOR_TYPES = [
  "SingleCompetitorCard",
  "TornadoCompetitorCard",
  "TrioCompetitorCard",
];

// Only Main Deck and Entrance cards have skill requirements.
export const SKILL_REQ_TYPES = ["MainDeckCard", "EntranceCard"];

export const DECK_NUMBER_MIN = "1";
export const DECK_NUMBER_MAX = "27";

export const CARD_TYPES = [
  ["MainDeckCard", "Main Deck"],
  ["SingleCompetitorCard", "Single Competitor"],
  ["TornadoCompetitorCard", "Tornado Competitor"],
  ["TrioCompetitorCard", "Trio Competitor"],
  ["EntranceCard", "Entrance"],
  ["SpectacleCard", "Spectacle"],
  ["CrowdMeterCard", "Crowd Meter"],
  ["TurningPointCard", "Turning Point"],
];
const CARD_TYPE_LABEL = Object.fromEntries(CARD_TYPES);

// Comparison operators for stat filters: URL token -> what the user sees.
export const STAT_OPS = [
  { value: "eq", label: "=" },
  { value: "lt", label: "<" },
  { value: "gt", label: ">" },
  { value: "ne", label: "≠" },
];
const STAT_OP_LABEL = Object.fromEntries(STAT_OPS.map((o) => [o.value, o.label]));

const PLAY_ORDER_LABEL = { Lead: "Lead", Followup: "Follow Up", Finish: "Finish" };

const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export const SKILL_REQ_OPTIONS = [
  { value: "", label: "Any requirement" },
  { value: "any", label: "Has skill requirement" },
  { value: "none", label: "No skill requirement" },
  ...STAT_NAMES.map((s) => ({ value: s, label: `Requires ${capital(s)}` })),
];
const SKILL_REQ_LABEL = Object.fromEntries(SKILL_REQ_OPTIONS.map((o) => [o.value, o.label]));

// Split the comma-separated `division` value into names.
export function parseDivisions(value) {
  if (!value) return [];
  return value
    .split(",")
    .map((d) => d.trim())
    .filter(Boolean);
}

// The filters to reset when the card type becomes `cardType`, as URL keys and
// their blank/default values. Used when the type is changed in the form and
// when its chip is removed.
export function filtersClearedFor(cardType) {
  const out = {};
  if (!SKILL_REQ_TYPES.includes(cardType)) out.skillReq = "";
  if (cardType !== "MainDeckCard") {
    out.deckCardNumberMin = DECK_NUMBER_MIN;
    out.deckCardNumberMax = DECK_NUMBER_MAX;
    out.atkType = "";
    out.playOrder = "";
  }
  if (!COMPETITOR_TYPES.includes(cardType)) {
    STAT_NAMES.forEach((s) => {
      out[s] = "";
      out[`${s}_op`] = "";
    });
    out.division = "";
  }
  return out;
}

const isSet = (v) => v !== undefined && v !== null && String(v).trim() !== "";

// One chip per applied filter in `f` (URL keys), each with a key, a readable
// label and remove(f) -> the filters without it. Lists only filters the
// search actually applies (see buildFetchParams in pages/Home.jsx).
export function appliedFilterChips(f) {
  const chips = [];
  const without = (patch) => (cur) => ({ ...cur, ...patch });

  if (isSet(f.query)) {
    chips.push({ key: "query", label: `Search: ${f.query.trim()}`, remove: without({ query: "" }) });
  }
  if (isSet(f.cardType)) {
    chips.push({
      key: "cardType",
      label: CARD_TYPE_LABEL[f.cardType] ?? f.cardType,
      remove: without({ cardType: "", ...filtersClearedFor("") }),
    });
  }
  if (f.cardType === "MainDeckCard") {
    if (isSet(f.atkType)) {
      chips.push({ key: "atkType", label: `Attack: ${f.atkType}`, remove: without({ atkType: "" }) });
    }
    if (isSet(f.playOrder)) {
      chips.push({
        key: "playOrder",
        label: `Play order: ${PLAY_ORDER_LABEL[f.playOrder] ?? f.playOrder}`,
        remove: without({ playOrder: "" }),
      });
    }
    const min = isSet(f.deckCardNumberMin) ? String(f.deckCardNumberMin).trim() : DECK_NUMBER_MIN;
    const max = isSet(f.deckCardNumberMax) ? String(f.deckCardNumberMax).trim() : DECK_NUMBER_MAX;
    if (min !== DECK_NUMBER_MIN || max !== DECK_NUMBER_MAX) {
      chips.push({
        key: "deckRange",
        label: min === max ? `Deck #${min}` : `Deck #${min}–${max}`,
        remove: without({ deckCardNumberMin: DECK_NUMBER_MIN, deckCardNumberMax: DECK_NUMBER_MAX }),
      });
    }
  }
  if (SKILL_REQ_TYPES.includes(f.cardType) && isSet(f.skillReq)) {
    chips.push({
      key: "skillReq",
      label: SKILL_REQ_LABEL[f.skillReq] ?? `Requires ${f.skillReq}`,
      remove: without({ skillReq: "" }),
    });
  }
  STAT_NAMES.forEach((s) => {
    if (!isSet(f[s])) return;
    const op = STAT_OP_LABEL[f[`${s}_op`]] ?? "=";
    chips.push({
      key: s,
      label: `${capital(s)} ${op} ${String(f[s]).trim()}`,
      remove: without({ [s]: "", [`${s}_op`]: "" }),
    });
  });
  parseDivisions(f.division).forEach((d) => {
    chips.push({
      key: `division:${d}`,
      label: `Division: ${d}`,
      remove: (cur) => ({
        ...cur,
        division: parseDivisions(cur.division).filter((x) => x !== d).join(","),
      }),
    });
  });
  return chips;
}
