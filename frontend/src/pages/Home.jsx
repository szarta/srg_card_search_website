import React, { useState, useEffect } from "react";
import BinderGrid from "../components/BinderGrid";
import useMediaQuery from "../lib/useMediaQuery";
import { useSearchParams } from "react-router-dom";
import SearchBar from "../components/SearchBar";
import CardGrid from "../components/CardGrid";
import { appendInt } from "../lib/cardExport";
import { searchCards } from "../lib/cardIndex";
import {
  LAYOUTS,
  LAYOUT_KEYS,
  DEFAULT_LAYOUT,
  pickLayout,
  rememberLayout,
  pageSizeFor,
} from "../lib/pageSizes";

const STAT_KEYS = ["power", "agility", "strike", "submission", "grapple", "technique"];
const STAT_OP_KEYS = STAT_KEYS.map((k) => `${k}_op`);

const FILTER_KEYS = [
  "query",
  "cardType",
  "atkType",
  "playOrder",
  "deckCardNumberMin",
  "deckCardNumberMax",
  ...STAT_KEYS,
  ...STAT_OP_KEYS, // per-stat comparison operators
  "division",
  "skillReq", // skill-requirement filter ("any" or a stat name)
];

// Read filters + pagination out of the URL search params.
function readFromURL(searchParams) {
  const obj = Object.fromEntries(searchParams.entries());
  // start from empty values so missing params reset correctly
  const empty = FILTER_KEYS.reduce((acc, k) => ((acc[k] = ""), acc), {});
  const f = { ...empty };
  FILTER_KEYS.forEach((k) => {
    if (obj[k] !== undefined) f[k] = obj[k];
  });
  const p = parseInt(obj.page || "1", 10);
  const layout = pickLayout(obj.layout);
  const l = pageSizeFor(layout, parseInt(obj.limit ?? "", 10));
  return { f, p: Number.isNaN(p) || p < 1 ? 1 : p, l, layout };
}

// Serialize filters + pagination into URLSearchParams (omitting defaults/blanks).
function filtersToSearchParams(f, pageVal, limitVal, layout) {
  const sp = new URLSearchParams();
  FILTER_KEYS.forEach((k) => {
    const v = f[k];
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      sp.set(k, String(v));
    }
  });
  if (pageVal && pageVal !== 1) sp.set("page", String(pageVal));
  if (layout && layout !== DEFAULT_LAYOUT) sp.set("layout", layout);
  if (limitVal && limitVal !== LAYOUTS[layout || DEFAULT_LAYOUT].def) sp.set("limit", String(limitVal));
  return sp;
}

// Translate UI filters into /cards query parameters (searched client-side).
function buildFetchParams(f, pNum, lNum) {
  const params = new URLSearchParams();

  if (f.query) params.append("q", f.query);
  if (f.cardType) params.append("card_type", f.cardType);
  // Attack type, play order and deck number exist only on Main Deck cards
  if (f.cardType === "MainDeckCard") {
    if (f.atkType) params.append("atk_type", f.atkType);
    if (f.playOrder) params.append("play_order", f.playOrder);
  }

  if (f.cardType === "MainDeckCard") {
    appendInt(params, "deck_card_number_min", f.deckCardNumberMin);
    appendInt(params, "deck_card_number_max", f.deckCardNumberMax);
  }

  STAT_KEYS.forEach((k) => appendInt(params, k, f?.[k]));

  // Forward per-stat comparison operators (backend defaults to "eq" when absent)
  STAT_OP_KEYS.forEach((k) => {
    if (f?.[k]) params.append(k, f[k]);
  });

  // Forward division (comma-separated multi-select) to backend
  if (f.division) params.append("division", f.division);

  // Forward skill-requirement filter ("any" or a specific stat name)
  // Only Main Deck and Entrance cards have skill requirements
  if (f.skillReq && ["MainDeckCard", "EntranceCard"].includes(f.cardType))
    params.append("has_requirements", f.skillReq);

  params.append("limit", String(lNum));
  params.append("offset", String((pNum - 1) * lNum));
  return params;
}

// Fetch a page of cards; returns { items, totalCount } or throws.
async function fetchCardsData(f, pNum, lNum) {
  const data = await searchCards(buildFetchParams(f, pNum, lNum));
  return {
    items: Array.isArray(data?.items) ? data.items : [],
    totalCount: Number.isFinite(data?.total_count) ? data.total_count : 0,
  };
}

export default function Home() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [cards, setCards] = useState([]);
  const [filters, setFilters] = useState({
    query: "",
    cardType: "",
    atkType: "",
    playOrder: "",
    deckCardNumberMin: "1",
    deckCardNumberMax: "27",
    power: "",
    agility: "",
    strike: "",
    submission: "",
    grapple: "",
    technique: "",
    division: "",   // NEW
    skillReq: "",
  });

  const [page, setPage] = useState(1);
  const [layout, setLayout] = useState(() => pickLayout(searchParams.get("layout")));
  const [limit, setLimit] = useState(() => LAYOUTS[layout].def);
  // Binder sheets need desktop width; phones get two across
  const wide = useMediaQuery("(min-width: 768px)");
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(false);

  const writeToURL = (f, p, l, lay = layout) => {
    setSearchParams(filtersToSearchParams(f ?? filters, p ?? page, l ?? limit, lay), {
      replace: false,
    });
  };

  const fetchCards = async (f, pNum = 1, lNum = limit) => {
    setLoading(true);
    setCards([]);
    setTotalCount(0);

    try {
      const { items, totalCount: tc } = await fetchCardsData(f, pNum, lNum);
      setCards(items);
      setTotalCount(tc);
      setPage(pNum);
      setLimit(lNum);
      setFilters(f);
    } catch (e) {
      console.error("Search failed:", e);
    } finally {
      setLoading(false);
    }
  };

  // Hydrate from URL & refetch on Back/Forward
  useEffect(() => {
    const { f, p, l, layout: lay } = readFromURL(searchParams);
    setFilters(f);
    setPage(p);
    setLimit(l);
    setLayout(lay);
    fetchCards(f, p, l);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // A new search starts at page 1 and keeps the layout and page size
  const handleSearch = (nextFilters) => {
    writeToURL(nextFilters, 1, limit);
  };

  const handleLayout = (lay) => {
    if (lay === layout) return;
    rememberLayout(lay);
    writeToURL(filters, 1, LAYOUTS[lay].def, lay);
  };

  const handleLimit = (e) => {
    writeToURL(filters, 1, pageSizeFor(layout, parseInt(e.target.value, 10)));
  };

  const handlePrev = () => {
    if (page > 1) writeToURL(filters, page - 1, limit);
  };

  const handleNext = () => {
    if (page * limit < totalCount) writeToURL(filters, page + 1, limit);
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / limit));

  const first = totalCount === 0 ? 0 : (page - 1) * limit + 1;
  const last = Math.min(page * limit, totalCount);

  return (
    <div>
      <h1 className="sr-only">SRG Supershow card search</h1>

      <SearchBar onSearch={handleSearch} defaultValues={filters} />

      {/* Results bar: count, layout, page size */}
      <div className="mt-5 mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="m-0 text-sm text-subtle" aria-live="polite">
          {loading
            ? "Searching…"
            : totalCount === 0
              ? ""
              : `Showing ${first.toLocaleString()}–${last.toLocaleString()} of ${totalCount.toLocaleString()} cards`}
        </p>
        <div className="flex flex-wrap items-center gap-3">
          {wide && (
            <div className="segmented" role="group" aria-label="Layout">
              {LAYOUT_KEYS.map((k) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={layout === k}
                  title={LAYOUTS[k].title}
                  onClick={() => handleLayout(k)}
                >
                  {LAYOUTS[k].label}
                </button>
              ))}
            </div>
          )}
          <label className="flex items-center gap-2 text-sm text-muted">
            Per page
            <select value={limit} onChange={handleLimit} className="field py-1 min-h-[38px]">
              {(LAYOUTS[layout].sizes.includes(limit)
                ? LAYOUTS[layout].sizes
                : [...LAYOUTS[layout].sizes, limit].sort((a, b) => a - b)
              ).map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {loading ? null : cards.length === 0 ? (
        <p className="py-12 text-center text-muted">No cards match these filters.</p>
      ) : wide && LAYOUTS[layout].cols ? (
        <BinderGrid cards={cards} cols={LAYOUTS[layout].cols} rows={LAYOUTS[layout].rows} />
      ) : (
        <CardGrid cards={cards} />
      )}

      {totalPages > 1 && (
        <nav className="flex items-center justify-center gap-3 mt-8" aria-label="Pages">
          <button onClick={handlePrev} disabled={loading || page === 1} className="btn">
            ← Previous
          </button>
          <span className="text-muted tabular-nums">
            Page {page} of {totalPages}
          </span>
          <button
            onClick={handleNext}
            disabled={loading || page * limit >= totalCount}
            className="btn"
          >
            Next →
          </button>
        </nav>
      )}
    </div>
  );
}
