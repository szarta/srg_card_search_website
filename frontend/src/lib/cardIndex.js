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
};
const SINGLE = "SingleCompetitorCard";
const TORNADO_TRIO = new Set(["TornadoCompetitorCard", "TrioCompetitorCard"]);
const MAIN = "MainDeckCard";
const OTHER = new Set(["EntranceCard", "SpectacleCard", "CrowdMeterCard"]);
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

function decode(fields, rows) {
  const col = (name) => {
    const i = fields.findIndex((f) => f === name || f.startsWith(`${name}(`));
    if (i < 0) throw new Error(`search index has no "${name}" column`);
    return i;
  };
  const statOrder = fields[col("stats")].replace(/^stats\(|\)$/g, "").split(",");
  const C = {};
  for (const name of [
    "uuid", "name", "slug", "type", "text", "tags", "stats", "division", "deck_no",
    "atk_type", "play_order", "banned", "requirements", "release_set", "errata",
    "related_cards", "related_finishes", "srg_url", "srgpc_url", "comments", "spotlight",
  ]) C[name] = col(name);

  const cards = [];
  const byUuid = new Map();
  const bySlug = new Map();
  const slugOf = new Map();
  const byNorm = new Map();
  const text = new Map(); // uuid -> lowercased search haystacks
  for (const r of rows) {
    const stats = r[C.stats];
    // Same keys and order as safe_serialize_card(include_relationships=False).
    const card = {
      db_uuid: r[C.uuid],
      name: r[C.name],
      card_type: r[C.type],
      atk_type: r[C.atk_type] ?? null,
      play_order: r[C.play_order] ?? null,
      deck_card_number: r[C.deck_no] ?? null,
      is_banned: !!r[C.banned],
      spotlight: !!r[C.spotlight],
      card_text: r[C.text] ?? null,
      errata_text: r[C.errata] ?? null,
      tags: r[C.tags] || [],
      requirements: r[C.requirements] || [],
      comments: r[C.comments] ?? null,
      srg_url: r[C.srg_url] ?? null,
      srgpc_url: r[C.srgpc_url] ?? null,
      release_set: r[C.release_set] ?? null,
      power: null, agility: null, strike: null, submission: null, grapple: null, technique: null,
      division: r[C.division] ?? null,
      related_cards: [],
      related_finishes: [],
    };
    if (stats) statOrder.forEach((s, i) => { card[s] = stats[i] ?? null; });
    cards.push(card);
    byUuid.set(card.db_uuid, { card, related: r[C.related_cards] || [], finishes: r[C.related_finishes] || [] });
    bySlug.set(r[C.slug], card);
    slugOf.set(card.db_uuid, r[C.slug]);
    const norm = normalizeForMatching(card.name);
    if (norm) {
      if (!byNorm.has(norm)) byNorm.set(norm, []);
      byNorm.get(norm).push(card);
    }
    text.set(card.db_uuid, [
      card.name.toLowerCase(),
      (card.card_text || "").toLowerCase(),
      card.tags.join(" ").toLowerCase(),
      (card.errata_text || "").toLowerCase(),
      card.tags.map((t) => t.toLowerCase()),
    ]);
  }
  return { cards, byUuid, bySlug, slugOf, byNorm, text };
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
// The search box's operators: in-title:word, in-text:word and tag:word, or a
// quoted phrase (in-text:"draw 2 cards", tag:"old school"). Each must match
// (tag: matches part of any one tag); whatever is left is
// matched as one phrase against name, rules text and tags, as before.
// in-text also looks in errata, which replaces the printed text.
const OPERATOR = /\b(in-title|in-text|tag):(?:"([^"]*)"?|(\S+))/gi;
const HAY = { name: 0, text: 1, tags: 2, errata: 3, tagList: 4 };

export function parseQuery(raw) {
  const ops = [];
  const rest = (raw || "").replace(OPERATOR, (_, op, quoted, word) => {
    const value = (quoted ?? word ?? "").trim().toLowerCase();
    const field = { "in-title": "title", "in-text": "text", tag: "tag" }[op.toLowerCase()];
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
    return hay[HAY.text].includes(value) || hay[HAY.errata].includes(value);
  });
}

// power_op…, has_requirements, limit, offset, sort_order.
export async function searchCards(params) {
  const p = params instanceof URLSearchParams ? params : new URLSearchParams(params);
  const get = (k) => {
    const v = p.get(k);
    return v === null || v === "" ? null : v;
  };
  const { cards, text } = await loadCardIndex();

  const q = get("q") === null ? null : parseQuery(get("q"));
  const cardType = get("card_type");
  const atkType = ATK_TYPES.has(get("atk_type")) ? get("atk_type") : null;
  const playOrder = PLAY_ORDERS.has(get("play_order")) ? get("play_order") : null;
  const deckMin = toInt(get("deck_card_number_min"));
  const deckMax = toInt(get("deck_card_number_max"));
  const bannedRaw = get("is_banned");
  const banned = bannedRaw === null ? null : ["true", "1", "yes", "on"].includes(bannedRaw.toLowerCase());
  const releaseSet = get("release_set");
  const divisions = (get("division") || "").split(",").map((d) => d.trim()).filter(Boolean);
  const statFilters = STATS
    .map((s) => [s, toInt(get(s)), STAT_OPS[get(`${s}_op`) || "eq"] || STAT_OPS.eq])
    .filter(([, v]) => v !== null);
  const hasReq = get("has_requirements");

  const typeOk = (t) => {
    if (cardType === null) return t in CATEGORY_ORDER;
    return t === cardType;
  };

  const items = cards.filter((c) => {
    const t = c.card_type;
    if (!typeOk(t)) return false;
    // common filters (_apply_common_filters)
    if (q !== null && !matchesQuery(text.get(c.db_uuid), q)) return false;
    if (banned !== null && c.is_banned !== banned) return false;
    if (releaseSet !== null && c.release_set !== releaseSet) return false;
    if (!requirementsMatch(c, hasReq)) return false;
    // per-category filters; other categories ignore them, as the backend does
    if (t === SINGLE || TORNADO_TRIO.has(t)) {
      if (divisions.length && !divisions.includes(c.division)) return false;
      for (const [s, v, op] of statFilters) {
        if (c[s] === null || !op(c[s], v)) return false; // SQL NULL never matches
      }
    } else if (t === MAIN) {
      if (atkType && c.atk_type !== atkType) return false;
      if (playOrder && c.play_order !== playOrder) return false;
      if (deckMin !== null && !(c.deck_card_number !== null && c.deck_card_number >= deckMin)) return false;
      if (deckMax !== null && !(c.deck_card_number !== null && c.deck_card_number <= deckMax)) return false;
    } else if (!OTHER.has(t)) {
      return false;
    }
    return true;
  });

  const key = (c) => [
    CATEGORY_ORDER[c.card_type] ?? 999,
    c.card_type === MAIN ? (c.deck_card_number ?? 9999) : 0,
    (c.name || "").toLowerCase(),
  ];
  const cmp = (a, b) => {
    const ka = key(a);
    const kb = key(b);
    for (let i = 0; i < 3; i++) {
      if (ka[i] < kb[i]) return -1;
      if (ka[i] > kb[i]) return 1;
    }
    return 0;
  };
  items.sort(get("sort_order") === "desc" ? (a, b) => cmp(b, a) : cmp);

  const limit = Math.max(1, toInt(get("limit")) ?? 20);
  const offset = Math.max(0, toInt(get("offset")) ?? 0);
  return {
    total_count: items.length,
    items: items.slice(offset, offset + limit).map((c) => ({ ...c, tags: [...c.tags] })),
  };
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
