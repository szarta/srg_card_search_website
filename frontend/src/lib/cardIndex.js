// Client-side card data, replacing the FastAPI /cards endpoints.
//
// The static build publishes data/index.json -> {index, fields, card_count},
// where `index` is a content-hashed JSON array of positional rows (column
// names in `fields`). It is fetched once per page load and cached by the
// browser forever, since its name changes whenever the cards do.
//
// Every function here returns the same JSON shapes the backend did
// (backend/app/routers/cards.py), so pages only swap fetch() for a call:
//   searchCards(params)  GET  /cards?…          -> {total_count, items}
//   cardsByUuids(uuids)  POST /cards/by-uuids   -> {rows, missing}
//   cardsByNames(names)  POST /cards/by-names   -> {rows, unmatched}
//   findCardByName(name) slug, then exact-name lookup (CardLink/CardImage)
// Full single cards still come from the static compat JSON
// (/cards/<uuid>.json, /cards/slug/<slug>.json), via cardJsonUrl().

const STATS = ["power", "agility", "strike", "submission", "grapple", "technique"];

const CATEGORY_ORDER = {
  EntranceCard: 0,
  SingleCompetitorCard: 1,
  TornadoCompetitorCard: 2,
  TrioCompetitorCard: 3,
  MainDeckCard: 4,
  SpectacleCard: 5,
  CrowdMeterCard: 6,
  TurningPointCard: 7,
};
const SINGLE = "SingleCompetitorCard";
const TORNADO_TRIO = new Set(["TornadoCompetitorCard", "TrioCompetitorCard"]);
const MAIN = "MainDeckCard";
const OTHER = new Set(["EntranceCard", "SpectacleCard", "CrowdMeterCard", "TurningPointCard"]);
const ATK_TYPES = new Set(["Strike", "Grapple", "Submission"]);
const PLAY_ORDERS = new Set(["Lead", "Followup", "Finish"]);
const STAT_OPS = {
  lt: (a, b) => a < b,
  eq: (a, b) => a === b,
  gt: (a, b) => a > b,
  ne: (a, b) => a !== b,
};

let loading = null;

// Load and decode the index once. Resolves to
// {cards, byUuid, bySlug, slugOf, byNorm, text}.
export function loadCardIndex() {
  if (!loading) {
    loading = (async () => {
      const metaRes = await fetch("/data/index.json");
      if (!metaRes.ok) throw new Error(`index.json: HTTP ${metaRes.status}`);
      const meta = await metaRes.json();
      const res = await fetch(meta.index);
      if (!res.ok) throw new Error(`${meta.index}: HTTP ${res.status}`);
      return decode(meta.fields, await res.json());
    })();
    loading.catch(() => {
      loading = null; // let a later call retry after a network error
    });
  }
  return loading;
}

// How each card key is read from an index row: [key, column, kind]. Kinds:
// "value" (missing -> null), "flag" (0/1 -> boolean), "list" (missing -> []),
// "none" (always null or [] here; stats and relations are filled in later).
// Same keys and order as safe_serialize_card(include_relationships=False).
const CARD_KEYS = [
  ["db_uuid", "uuid", "value"], ["name", "name", "value"], ["card_type", "type", "value"],
  ["atk_type", "atk_type", "value"], ["play_order", "play_order", "value"],
  ["deck_card_number", "deck_no", "value"], ["is_banned", "banned", "flag"],
  ["spotlight", "spotlight", "flag"], ["card_text", "text", "value"],
  ["errata_text", "errata", "value"], ["tags", "tags", "list"],
  ["requirements", "requirements", "list"], ["comments", "comments", "value"],
  ["srg_url", "srg_url", "value"], ["srgpc_url", "srgpc_url", "value"],
  ["release_set", "release_set", "value"], ["artist", "artist", "value"],
  ["art_year", "art_year", "value"], ["art_photo", "art_photo", "flag"],
  ["power"], ["agility"], ["strike"], ["submission"], ["grapple"], ["technique"],
  ["division", "division", "value"], ["related_cards", null, "list"], ["related_finishes", null, "list"],
];
const READ = {
  value: (v) => v ?? null,
  flag: (v) => !!v,
  list: (v) => v || [],
};

// Lowercased haystacks the search box matches against (see HAY).
function haystacks(card) {
  const lower = (v) => (v || "").toLowerCase();
  return [
    lower(card.name), lower(card.card_text), lower(card.tags.join(" ")),
    lower(card.errata_text), card.tags.map(lower), lower(card.artist),
  ];
}

function decode(fields, rows) {
  const col = (name) => {
    const i = fields.findIndex((f) => f === name || f.startsWith(`${name}(`));
    if (i < 0) throw new Error(`search index has no "${name}" column`);
    return i;
  };
  const statOrder = fields[col("stats")].replace(/^stats\(|\)$/g, "").split(",");
  const at = Object.fromEntries(CARD_KEYS.filter(([, c]) => c).map(([, c]) => [c, col(c)]));
  for (const c of ["slug", "stats", "related_cards", "related_finishes"]) at[c] = col(c);

  const index = { cards: [], byUuid: new Map(), bySlug: new Map(), slugOf: new Map(), byNorm: new Map(), text: new Map() };
  for (const r of rows) {
    const card = Object.fromEntries(
      CARD_KEYS.map(([key, c, kind]) => [key, c ? READ[kind](r[at[c]]) : READ[kind || "value"](undefined)]),
    );
    (r[at.stats] || []).forEach((v, i) => { card[statOrder[i]] = v ?? null; });
    add(index, card, r[at.slug], r[at.related_cards], r[at.related_finishes]);
  }
  return index;
}

// File one decoded card under every lookup the pages use.
function add(index, card, slug, related, finishes) {
  index.cards.push(card);
  index.byUuid.set(card.db_uuid, { card, related: related || [], finishes: finishes || [] });
  index.bySlug.set(slug, card);
  index.slugOf.set(card.db_uuid, slug);
  const norm = normalizeForMatching(card.name);
  if (norm) {
    if (!index.byNorm.has(norm)) index.byNorm.set(norm, []);
    index.byNorm.get(norm).push(card);
  }
  index.text.set(card.db_uuid, haystacks(card));
}

// Port of normalize_for_matching: lowercase, drop punctuation, collapse spaces.
export function normalizeForMatching(s) {
  if (!s) return "";
  return s.toLowerCase().replace(/[^a-z0-9\s]/g, "").replace(/\s+/g, " ").trim();
}

const toInt = (v) => {
  if (v === undefined || v === null || v === "") return null;
  const n = parseInt(v, 10);
  return Number.isNaN(n) ? null : n;
};

function requirementsMatch(card, want) {
  if (!want) return true;
  const reqs = card.requirements || [];
  if (want === "any") return reqs.length > 0;
  if (want === "none") return reqs.length === 0;
  if (STATS.includes(want)) return reqs.some((r) => r && `min_${want}` in r);
  return true; // unknown value: no filter, like the backend
}

// GET /cards. `params` is a URLSearchParams (or plain object) with the
// backend's query names: q, card_type, atk_type, play_order,
// deck_card_number_min/max, is_banned, release_set, division, power…technique,
// The search box's operators: in-title:word, in-text:word, tag:word and
// artist:word, or a quoted phrase (in-text:"draw 2 cards", tag:"old school",
// artist:"juan pablo"). Each must match (tag: matches part of any one tag;
// artist: part of the credited artist); whatever is left is
// matched as one phrase against name, rules text and tags, as before.
// in-text also looks in errata, which replaces the printed text.
const OPERATOR = /\b(in-title|in-text|tag|artist):(?:"([^"]*)"?|(\S+))/gi;
const HAY = { name: 0, text: 1, tags: 2, errata: 3, tagList: 4, artist: 5 };

export function parseQuery(raw) {
  const ops = [];
  const rest = (raw || "").replace(OPERATOR, (_, op, quoted, word) => {
    const value = (quoted ?? word ?? "").trim().toLowerCase();
    const field = { "in-title": "title", "in-text": "text", tag: "tag", artist: "artist" }[op.toLowerCase()];
    if (value) ops.push({ field, value });
    return " ";
  });
  const free = rest.replace(/\s+/g, " ").trim().toLowerCase();
  return { free: free || null, ops };
}

function matchesQuery(hay, { free, ops }) {
  if (free !== null && ![hay[HAY.name], hay[HAY.text], hay[HAY.tags]].some((h) => h.includes(free))) return false;
  return ops.every(({ field, value }) => {
    if (field === "title") return hay[HAY.name].includes(value);
    if (field === "tag") return hay[HAY.tagList].some((t) => t.includes(value));
    if (field === "artist") return hay[HAY.artist].includes(value);
    return hay[HAY.text].includes(value) || hay[HAY.errata].includes(value);
  });
}

// power_op…, has_requirements, limit, offset, sort_order.
export async function searchCards(params) {
  const p = params instanceof URLSearchParams ? params : new URLSearchParams(params);
  const f = readFilters(p);
  const { cards, text } = await loadCardIndex();
  const items = cards.filter(
    (c) => typeOk(c, f) && commonOk(c, f, text) && categoryOk(c, f),
  );
  items.sort(p.get("sort_order") === "desc" ? (a, b) => compareCards(b, a) : compareCards);

  const limit = Math.max(1, toInt(p.get("limit")) ?? 20);
  const offset = Math.max(0, toInt(p.get("offset")) ?? 0);
  return {
    total_count: items.length,
    items: items.slice(offset, offset + limit).map((c) => ({ ...c, tags: [...c.tags] })),
  };
}

// The query parameters as filters; empty values mean "no filter".
function readFilters(p) {
  const get = (k) => {
    const v = p.get(k);
    return v === null || v === "" ? null : v;
  };
  const banned = get("is_banned");
  const q = get("q");
  return {
    q: q === null ? null : parseQuery(q),
    cardType: get("card_type"),
    atkType: ATK_TYPES.has(get("atk_type")) ? get("atk_type") : null,
    playOrder: PLAY_ORDERS.has(get("play_order")) ? get("play_order") : null,
    deckMin: toInt(get("deck_card_number_min")),
    deckMax: toInt(get("deck_card_number_max")),
    banned: banned === null ? null : ["true", "1", "yes", "on"].includes(banned.toLowerCase()),
    releaseSet: get("release_set"),
    divisions: (get("division") || "").split(",").map((d) => d.trim()).filter(Boolean),
    statFilters: STATS
      .map((s) => [s, toInt(get(s)), STAT_OPS[get(`${s}_op`) || "eq"] || STAT_OPS.eq])
      .filter(([, v]) => v !== null),
    hasReq: get("has_requirements"),
  };
}

function typeOk(c, f) {
  return f.cardType === null ? c.card_type in CATEGORY_ORDER : c.card_type === f.cardType;
}

// Filters every card type shares (_apply_common_filters).
function commonOk(c, f, text) {
  if (f.q !== null && !matchesQuery(text.get(c.db_uuid), f.q)) return false;
  if (f.banned !== null && c.is_banned !== f.banned) return false;
  if (f.releaseSet !== null && c.release_set !== f.releaseSet) return false;
  return requirementsMatch(c, f.hasReq);
}

// Per-category filters; other categories ignore them, as the backend does.
function categoryOk(c, f) {
  const t = c.card_type;
  if (t === SINGLE || TORNADO_TRIO.has(t)) return competitorOk(c, f);
  if (t === MAIN) return mainOk(c, f);
  return OTHER.has(t);
}

function competitorOk(c, f) {
  if (f.divisions.length && !f.divisions.includes(c.division)) return false;
  // SQL NULL never matches
  return f.statFilters.every(([s, v, op]) => c[s] !== null && op(c[s], v));
}

function mainOk(c, f) {
  if (f.atkType && c.atk_type !== f.atkType) return false;
  if (f.playOrder && c.play_order !== f.playOrder) return false;
  const n = c.deck_card_number;
  if (f.deckMin !== null && !(n !== null && n >= f.deckMin)) return false;
  return f.deckMax === null || (n !== null && n <= f.deckMax);
}

// Category, then deck number for main deck cards, then name.
function compareCards(a, b) {
  const key = (c) => [
    CATEGORY_ORDER[c.card_type] ?? 999,
    c.card_type === MAIN ? (c.deck_card_number ?? 9999) : 0,
    (c.name || "").toLowerCase(),
  ];
  const ka = key(a);
  const kb = key(b);
  for (let i = 0; i < 3; i++) {
    if (ka[i] !== kb[i]) return ka[i] < kb[i] ? -1 : 1;
  }
  return 0;
}

// A card with its related cards/finishes filled in, as by-uuids and
// by-names return them (capped at 10 and 20, like safe_serialize_card).
function withRelations(index, uuid) {
  const entry = index.byUuid.get(uuid);
  const shallow = (u) => {
    const e = index.byUuid.get(u);
    return e ? { ...e.card, tags: [...e.card.tags] } : null;
  };
  return {
    ...entry.card,
    tags: [...entry.card.tags],
    related_cards: entry.related.slice(0, 10).map(shallow).filter(Boolean),
    related_finishes: entry.finishes.slice(0, 20).map(shallow).filter(Boolean),
  };
}

// POST /cards/by-uuids: rows in input order (duplicates dropped), plus missing.
export async function cardsByUuids(uuids) {
  const index = await loadCardIndex();
  const rows = [];
  const missing = [];
  for (const u of [...new Set(uuids || [])]) {
    if (index.byUuid.has(u)) rows.push(withRelations(index, u));
    else missing.push(u);
  }
  return { rows, missing };
}

// POST /cards/by-names: for each input name in order, every card whose
// normalized name matches it; names that match nothing go in `unmatched`.
export async function cardsByNames(names) {
  const index = await loadCardIndex();
  const rows = [];
  const unmatched = [];
  for (const raw of names || []) {
    const name = (raw || "").trim();
    if (!name) continue;
    const hits = index.byNorm.get(normalizeForMatching(name));
    if (hits) hits.forEach((c) => rows.push(withRelations(index, c.db_uuid)));
    else unmatched.push(name);
  }
  return { rows, unmatched };
}

// Name -> card: exact slug first, then an exact case-insensitive name.
export async function findCardByName(name) {
  if (!name) return null;
  const index = await loadCardIndex();
  const s = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
  const hit =
    index.bySlug.get(s) ||
    index.cards.find((c) => c.name.toLowerCase() === name.toLowerCase());
  return hit ? withRelations(index, hit.db_uuid) : null;
}

// The card's canonical URL slug (collisions get "<slug>-<uuid8>" in the build).
export async function cardSlug(uuid) {
  const index = await loadCardIndex();
  return index.slugOf.get(uuid) || null;
}

// Static compat JSON for one card (the old GET /cards/{uuid} and /cards/slug/{slug}).
export function cardJsonUrl(idOrSlug) {
  return /^[0-9a-f]{32}$/i.test(idOrSlug)
    ? `/cards/${idOrSlug}.json`
    : `/cards/slug/${idOrSlug}.json`;
}
