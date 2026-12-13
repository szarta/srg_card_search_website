import React, { useEffect, useMemo, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import {
  appendInt,
  computeColumns,
  toCSV,
  toHTMLNoCSS,
  triggerDownload,
} from "../lib/cardExport";
import { searchCards } from "../lib/cardIndex";


const STAT_KEYS = ["power", "agility", "strike", "submission", "grapple", "technique"];

// Translate UI filters into the backend's /cards query string.
function buildQuery(filters, limit, offset) {
  const q = new URLSearchParams();

  if (filters.query) q.append("q", filters.query);
  if (filters.cardType) q.append("card_type", filters.cardType);
  if (filters.division) q.append("division", filters.division);
  // Only Main Deck and Entrance cards have skill requirements
  if (filters.skillReq && ["", "MainDeckCard", "EntranceCard"].includes(filters.cardType || ""))
    q.append("has_requirements", filters.skillReq);

  // Attack type, play order and deck number exist only on Main Deck cards
  if (filters.cardType === "MainDeckCard") {
    if (filters.atkType) q.append("atk_type", filters.atkType);
    if (filters.playOrder) {
      const po = filters.playOrder === "Follow Up" ? "Followup" : filters.playOrder;
      q.append("play_order", po);
    }
    appendInt(q, "deck_card_number_min", filters.deckCardNumberMin);
    appendInt(q, "deck_card_number_max", filters.deckCardNumberMax);
  }

  STAT_KEYS.forEach((k) => {
    appendInt(q, k, filters[k]);
    const op = filters[`${k}_op`];
    if (op) q.append(`${k}_op`, op);
  });

  q.append("limit", String(limit));
  q.append("offset", String(offset));
  return q;
}

// Wide free-text columns get room to wrap; the rest stay on one line.
const WIDE = new Set(["card_text", "errata_text", "comments"]);
const CELL = "px-3 py-2 border-b border-line align-top";

const prettyHeader = (c) => (c === "db_uuid" ? "ID" : c.replace(/_/g, " "));

function renderCell(r, c) {
  let v = r?.[c];
  if (v === null || v === undefined) v = "";

  // Name links to the card page
  if (c === "name" && r?.db_uuid) {
    return (
      <td key={c} className={`${CELL} min-w-48 font-semibold`}>
        <Link className="text-link hover:text-text" to={`/card/${r.db_uuid}`} reloadDocument>
          {String(v)}
        </Link>
      </td>
    );
  }

  // Links: short label, full address on hover
  if ((c === "srg_url" || c === "srgpc_url") && typeof v === "string" && v) {
    return (
      <td key={c} className={`${CELL} whitespace-nowrap`}>
        <a href={v} target="_blank" rel="noopener noreferrer" title={v} className="text-link hover:text-text">
          Open ↗
        </a>
      </td>
    );
  }

  if (Array.isArray(v)) {
    v = v.join(", ");
  } else if (typeof v === "object") {
    try {
      v = JSON.stringify(v);
    } catch {
      v = String(v);
    }
  }

  return (
    <td
      key={c}
      className={`${CELL} ${WIDE.has(c) ? "min-w-[26rem] whitespace-pre-line" : "whitespace-nowrap"} ${
        c === "db_uuid" ? "font-[family-name:var(--font-mono)] text-xs text-subtle" : ""
      }`}
    >
      {String(v)}
    </td>
  );
}

// Read UI filters out of the URL search params.
function parseFilters(searchParams) {
  const obj = Object.fromEntries(searchParams.entries());
  const filters = {
    query: obj.query || "",
    cardType: obj.cardType || "",
    atkType: obj.atkType || "",
    playOrder: obj.playOrder || "",
    deckCardNumberMin: obj.deckCardNumberMin || "1",
    deckCardNumberMax: obj.deckCardNumberMax || "27",
    division: obj.division || "",
    skillReq: obj.skillReq || "",
  };
  STAT_KEYS.forEach((k) => {
    filters[k] = obj[k] || "";
    filters[`${k}_op`] = obj[`${k}_op`] || "";
  });
  return filters;
}

// Every matching row at once (the search runs client-side, so no paging
// against a server limit). Returns null if cancelled.
async function fetchAllRows(filters, isCancelled) {
  const data = await searchCards(buildQuery(filters, Number.MAX_SAFE_INTEGER, 0));
  if (isCancelled()) return null;
  return { rows: data.items, total: data.total_count };
}

// Scrollable results table with sticky header.
function ResultsTable({ rows, columns, totalCount, hasOverride }) {
  const summary = hasOverride
    ? `Showing ${rows.length.toLocaleString()} items`
    : `Showing ${rows.length.toLocaleString()} of ${totalCount.toLocaleString()} matches`;

  return (
    <>
      <p className="text-sm text-subtle mb-2">{summary}</p>

      <div className="overflow-auto max-h-[75vh] panel">
        <table className="w-max min-w-full border-collapse text-sm">
          <thead className="bg-surface-2 sticky top-0 z-10">
            <tr>
              {columns.map((c) => (
                <th
                  key={c}
                  scope="col"
                  className="text-left px-3 py-2 border-b border-line-strong whitespace-nowrap capitalize font-semibold"
                >
                  {prettyHeader(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, idx) => (
              <tr key={r?.db_uuid || `${idx}`} className={idx % 2 ? "bg-surface" : "bg-bg"}>
                {columns.map((c) => renderCell(r, c))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function TableView(props) {
  const {
    rowsOverride = null,
    enableExport = true,
    exportFileName = "srg_cards_results.csv",
  } = props;

  const [searchParams] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const filters = useMemo(() => parseFilters(searchParams), [searchParams]);

  useEffect(() => {
    let cancelled = false;

    // If rowsOverride is provided, bypass fetching entirely.
    if (Array.isArray(rowsOverride)) {
      setLoading(false);
      setError("");
      setRows(rowsOverride);
      setTotalCount(rowsOverride.length);
      return () => {
        cancelled = true;
      };
    }

    const run = async () => {
      setLoading(true);
      setError("");
      setRows([]);
      setTotalCount(0);

      try {
        const result = await fetchAllRows(filters, () => cancelled);
        if (!result) return;
        setRows(result.rows);
        setTotalCount(result.total);
      } catch (e) {
        console.error(e);
        setError(e?.message || "Failed to load table");
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    run();
    return () => {
      cancelled = true;
    };
  }, [filters, rowsOverride]);

  const columns = useMemo(() => computeColumns(rows), [rows]);

  const handleDownloadCSV = () => {
    triggerDownload(exportFileName, toCSV(rows, columns), "text/csv;charset=utf-8;");
  };

  const handleDownloadHTML = () => {
    const base = exportFileName.replace(/\.csv$/i, "").replace(/\.html$/i, "");
    triggerDownload(`${base}.html`, toHTMLNoCSS(rows, columns, "SRG Card List"), "text/html;charset=utf-8");
  };

  const hasOverride = Array.isArray(rowsOverride);

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3 mb-4">
        <div>
          <p className="eyebrow">Search results</p>
          <h1 className="mb-0">Table view</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to={`/?${searchParams.toString()}`} className="btn">
            ← Back to cards
          </Link>
          {enableExport && (
            <>
              <button
                onClick={handleDownloadCSV}
                className="btn"
                disabled={loading || rows.length === 0}
                title="Download all rows as CSV"
              >
                Download CSV
              </button>
              <button
                onClick={handleDownloadHTML}
                className="btn"
                disabled={loading || rows.length === 0}
                title="Download all rows as a plain HTML table"
              >
                Download HTML
              </button>
            </>
          )}
        </div>
      </div>

      {loading ? (
        <p className="text-subtle">Loading all matching cards…</p>
      ) : error ? (
        <p className="text-danger" role="alert">
          {error}
        </p>
      ) : (
        <ResultsTable rows={rows} columns={columns} totalCount={totalCount} hasOverride={hasOverride} />
      )}
    </div>
  );
}
