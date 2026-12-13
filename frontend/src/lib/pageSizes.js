// Search result layouts and their page sizes.
//
// "grid" is the dense auto-fill view with names. The binder layouts show
// fixed sheets of pockets (columns x rows, like a real binder page); their
// page sizes are whole sheets, never more than MAX_PAGE_SIZE. Phones always
// get two cards across, whatever the layout.
export const MAX_PAGE_SIZE = 96;

export const LAYOUTS = {
  grid: { label: "Grid", title: "Grid with names", sizes: [24, 48, 96], def: 24 },
  "3x3": { label: "3×3", title: "Binder, 3 by 3", cols: 3, rows: 3, sizes: [9, 18, 36, 72], def: 18 },
  "4x3": { label: "4×3", title: "Binder, 4 by 3", cols: 4, rows: 3, sizes: [12, 24, 48, 96], def: 24 },
  "4x6": { label: "4×6", title: "Binder, 4 by 6", cols: 4, rows: 6, sizes: [24, 48, 96], def: 24 },
};
export const LAYOUT_KEYS = Object.keys(LAYOUTS);
export const DEFAULT_LAYOUT = "grid";
export const DEFAULT_PAGE_SIZE = LAYOUTS[DEFAULT_LAYOUT].def;

const PREF_KEY = "get-diced.layout";

export const isLayout = (v) => Object.prototype.hasOwnProperty.call(LAYOUTS, v);

// Layout from the URL, else the one this browser last chose, else the default.
export function pickLayout(fromUrl) {
  if (isLayout(fromUrl)) return fromUrl;
  try {
    const saved = window.localStorage.getItem(PREF_KEY);
    if (isLayout(saved)) return saved;
  } catch {
    /* storage blocked: use the default */
  }
  return DEFAULT_LAYOUT;
}

export function rememberLayout(layout) {
  try {
    window.localStorage.setItem(PREF_KEY, layout);
  } catch {
    /* storage blocked: the URL still carries it */
  }
}

// A page size that suits the layout. The grid keeps any size up to the max
// (old links carry 20/50/100); binder layouts need whole sheets.
export function pageSizeFor(layout, n) {
  const L = LAYOUTS[layout] || LAYOUTS[DEFAULT_LAYOUT];
  if (!Number.isFinite(n) || n < 1) return L.def;
  if (L.sizes.includes(n)) return n;
  if (!L.cols) return Math.min(n, MAX_PAGE_SIZE);
  return L.def;
}
