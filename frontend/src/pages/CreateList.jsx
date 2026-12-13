// src/pages/CreateList.jsx
import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import DeckGridFromNames from "../components/DeckGridFromNames.jsx";
import { cardsByNames, cardsByUuids } from "../lib/cardIndex";
import { sharedListUrl } from "../lib/decksApi";

function useQuery() {
  const { search } = useLocation();
  return useMemo(() => new URLSearchParams(search), [search]);
}

// Parse one card name per non-empty, non-comment line. Supports quoted names; ignores '#'.
function parseNames(text) {
  const lines = text.split(/\r?\n/);
  const names = [];
  for (let raw of lines) {
    let line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const m = line.match(/^\s*"([^"]+)"\s*$/);
    if (m) line = m[1].trim();
    if (line) names.push(line);
  }
  return names;
}

// Fetch a shared list and hydrate its cards. Returns { notFound } for a missing
// id, otherwise { name, rows, names, missing }.
async function fetchSharedListData(sharedId) {
  const res = await fetch(sharedListUrl(sharedId));
  if (!res.ok) {
    if (res.status === 404) return { notFound: true };
    throw new Error(`HTTP ${res.status}`);
  }

  const sharedList = await res.json();

  // Convert UUIDs back to card data (client-side, from the search index)
  const cardData = await cardsByUuids(sharedList.card_uuids);

  return {
    name: sharedList.name || "",
    rows: cardData.rows,
    names: cardData.rows.map((row) => row.name),
    missing: cardData.missing || [],
  };
}

// Resolve card names to rows (client-side, from the search index).
async function buildListRows(names) {
  const data = await cardsByNames(names);
  return { rows: data.rows || [], unmatched: data.unmatched || [] };
}

// Extract shareable UUIDs from rows; returns { error } or { cardUuids, warning }.
function prepareShareUuids(rows) {
  // try both db_uuid and uuid fields
  const cardUuids = rows.map((row) => row.db_uuid || row.uuid).filter(Boolean);

  if (cardUuids.length === 0) {
    return { error: "No valid card UUIDs found. Please rebuild the list." };
  }

  const warning =
    cardUuids.length !== rows.length
      ? `Warning: Only ${cardUuids.length} of ${rows.length} cards have valid UUIDs.`
      : null;
  return { cardUuids, warning };
}

async function createSharedList(listName, cardUuids) {
  const res = await fetch(sharedListUrl(), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: listName || "Untitled List",
      card_uuids: cardUuids,
    }),
  });

  if (!res.ok) {
    const errorText = await res.text();
    console.error("API Error:", res.status, errorText);
    throw new Error(`HTTP ${res.status}: ${errorText}`);
  }
  return res.json();
}

function missingWarning(missing) {
  if (missing.length === 0) return [];
  return [`Warning: ${missing.length} cards could not be found in database`];
}

function computeExportFileName(query) {
  const shared = query.get("shared");
  if (shared) return `shared-list-${shared}.csv`;
  return "custom-list.csv";
}

function hasListParam(query) {
  return Boolean(query.get("shared"));
}

function ErrorBanner({ errors }) {
  if (!errors?.length) return null;
  const label =
    errors.length === 1 && errors[0].includes("Unmatched") ? "Unmatched names:" : "Errors:";
  return (
    <div className="panel mb-4 p-3 border-danger" role="alert">
      <span className="font-semibold text-danger">{label}</span>
      <span className="text-text ml-1">{errors.join(", ")}</span>
    </div>
  );
}

export default function CreateList() {
  const query = useQuery();
  const navigate = useNavigate();
  const location = useLocation(); // Add this
  const [text, setText] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState([]);
  const [shareUrl, setShareUrl] = useState("");
  const [sharing, setSharing] = useState(false);
  const [listName, setListName] = useState("");
  const [loadedFromShare, setLoadedFromShare] = useState(false);
  const textareaRef = useRef(null);

  // Load shared list from database
  const loadSharedList = async (sharedId) => {
    try {
      setLoading(true);
      const result = await fetchSharedListData(sharedId);
      if (result.notFound) {
        setErrors(["Shared list not found."]);
        return;
      }

      setListName(result.name);
      setText(result.names.join("\n"));
      setRows(result.rows);
      setLoadedFromShare(true);
      setErrors(missingWarning(result.missing));
    } catch (e) {
      console.error(e);
      setErrors(["Failed to load shared list."]);
    } finally {
      setLoading(false);
    }
  };

  // Load a shared list (?shared=<id>)
  useEffect(() => {
    const sharedId = query.get("shared");
    if (sharedId) loadSharedList(sharedId);
  }, [query]);

  const handleBuild = async () => {
    const names = parseNames(text);
    if (names.length === 0) {
      setRows([]);
      setErrors([]);
      return;
    }
    setLoading(true);
    setErrors([]);

    try {
      const { rows: builtRows, unmatched } = await buildListRows(names);
      setRows(builtRows);
      setErrors(unmatched);
    } catch (e) {
      console.error(e);
      setErrors(["Failed to build list. Check server logs."]);
    } finally {
      setLoading(false);
    }
  };

  const handleShare = async () => {
    if (rows.length === 0) {
      setErrors(["Please build a list first before sharing."]);
      return;
    }

    setSharing(true);
    try {
      const { cardUuids, error, warning } = prepareShareUuids(rows);
      if (error) {
        setErrors([error]);
        return;
      }
      if (warning) setErrors([warning]);

      const result = await createSharedList(listName, cardUuids);
      const fullUrl = `${window.location.origin}/create-list?shared=${result.id}`;
      setShareUrl(fullUrl);

      // Copy to clipboard
      await navigator.clipboard.writeText(fullUrl);
    } catch (e) {
      console.error("Share error:", e);
      setErrors([`Failed to create shareable link: ${e.message}`]);
    } finally {
      setSharing(false);
    }
  };

  const handleClear = () => {
    setText("");
    setRows([]);
    setErrors([]);
    setShareUrl("");
    setListName("");
    setLoadedFromShare(false);
    textareaRef.current?.focus();
    if (hasListParam(query)) {
      navigate("/create-list", { replace: true });
    }
  };

  const exportFileName = computeExportFileName(query);

  return (
    <div>
      <p className="eyebrow">
        {loadedFromShare ? "Shared list" : "Card lists"}
      </p>
      <h1 className="mb-2">{loadedFromShare && listName ? listName : "Create List"}</h1>
      <p className="text-muted mb-5 max-w-2xl">
        {loadedFromShare
          ? "Loaded from a shared link. Edit the names below and build again, or share it as a new list."
          : "Paste one card name per line to see the cards, export them, or share the list. Lines starting with # are ignored."}
      </p>

      <div className="panel p-4 grid gap-3 mb-4">
        <div className="grid gap-1">
          <label htmlFor="list-name" className="eyebrow">
            List name
          </label>
          <input
            id="list-name"
            type="text"
            className="field w-full"
            placeholder="Optional"
            value={listName}
            onChange={(e) => setListName(e.target.value)}
          />
        </div>

        <div className="grid gap-1">
          <label htmlFor="list-names" className="eyebrow">
            Card names
          </label>
          <textarea
            id="list-names"
            ref={textareaRef}
            className="field w-full min-h-[220px] font-[family-name:var(--font-mono)] text-sm leading-relaxed"
            placeholder={`Example:\n"3/4 Wrist Lock"\n4 Starts the Party\nAlana Antoinnette`}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>

        <div className="flex gap-2 flex-wrap">
          <button className="btn btn-primary" onClick={handleBuild} disabled={loading}>
            {loading ? "Building…" : "Build grid"}
          </button>
          <button className="btn" onClick={handleClear}>
            Clear
          </button>
        </div>
      </div>

      <ErrorBanner errors={errors} />

      {/* Add key prop to force remount when location changes */}
      <DeckGridFromNames
        key={location.search} // Force remount when URL params change
        rowsOverride={rows}
        pageSize={40}
        title="Preview"
        enableExport
        exportFileName={exportFileName}
        onShare={handleShare}
        sharing={sharing}
        shareUrl={shareUrl}
      />
    </div>
  );
}
