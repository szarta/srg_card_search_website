import React, { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import SearchBar from "../components/SearchBar";
import CardGrid from "../components/CardGrid";
import { appendInt } from "../lib/cardExport";
import { searchCards } from "../lib/cardIndex";
import { DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE } from "../lib/pageSizes";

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

const DEFAULT_LIMIT = DEFAULT_PAGE_SIZE;
const MAX_LIMIT = MAX_PAGE_SIZE;

// Old links may carry limit=20/50/100: keep any size from 1 to the max.
const clampLimit = (n) =>
  Number.isNaN(n) || n < 1 ? DEFAULT_LIMIT : Math.min(n, MAX_LIMIT);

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
  const l = parseInt(obj.limit || String(DEFAULT_LIMIT), 10);
  return { f, p: Number.isNaN(p) || p < 1 ? 1 : p, l: clampLimit(l) };
}

// Serialize filters + pagination into URLSearchParams (omitting defaults/blanks).
function filtersToSearchParams(f, pageVal, limitVal) {
  const sp = new URLSearchParams();
  FILTER_KEYS.forEach((k) => {
    const v = f[k];
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      sp.set(k, String(v));
    }
  });
  if (pageVal && pageVal !== 1) sp.set("page", String(pageVal));
  if (limitVal && limitVal !== DEFAULT_LIMIT) sp.set("limit", String(limitVal));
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
  if (f.skillReq && ["", "MainDeckCard", "EntranceCard"].includes(f.cardType || ""))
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
  const [limit, setLimit] = useState(DEFAULT_LIMIT);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(false);

  const writeToURL = (f, p, l) => {
    setSearchParams(filtersToSearchParams(f ?? filters, p ?? page, l ?? limit), {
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
    const { f, p, l } = readFromURL(searchParams);
    setFilters(f);
    setPage(p);
    setLimit(l);
    fetchCards(f, p, l);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // Accept limit coming from SearchBar
  const handleSearch = (nextFilters) => {
    const newLimit = parseInt(nextFilters?.limit ?? limit, 10);
    writeToURL(nextFilters, 1, Number.isNaN(newLimit) ? limit : clampLimit(newLimit));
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

      {/* pass limit via defaultValues so the SearchBar selector initializes correctly */}
      <SearchBar onSearch={handleSearch} defaultValues={{ ...filters, limit }} />

      <p className="mt-5 mb-3 text-sm text-subtle" aria-live="polite">
        {loading
          ? "Searching…"
          : totalCount === 0
            ? ""
            : `Showing ${first.toLocaleString()}–${last.toLocaleString()} of ${totalCount.toLocaleString()} cards`}
      </p>

      {loading ? null : cards.length === 0 ? (
        <p className="py-12 text-center text-muted">No cards match these filters.</p>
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
