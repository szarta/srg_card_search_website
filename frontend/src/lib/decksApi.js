// Shared lists live on decks.get-diced.com (plan §5.1). The site calls it
// directly: get-diced's static httpd only 307s /api/shared-lists*, and a
// browser can't follow a redirect for a JSON POST (the CORS preflight isn't
// redirected). The decks API allows any origin, without credentials.
// Override with VITE_DECKS_API (e.g. http://127.0.0.1:8010 for a local API).
export const DECKS_API = (import.meta.env?.VITE_DECKS_API ?? "https://decks.get-diced.com").replace(/\/$/, "");

export const sharedListUrl = (id) =>
  `${DECKS_API}/api/shared-lists${id ? `/${encodeURIComponent(id)}` : ""}`;
