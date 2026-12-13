// Card image URLs. Thumbnails are 150px wide (7 KB); the mobile set is 652px
// (~50 KB), sharp enough for binder pockets and high-density screens.
export const thumbUrl = (uuid) => `/images/thumbnails/${uuid.slice(0, 2)}/${uuid}.webp`;
export const mobileUrl = (uuid) => `/images/mobile/${uuid.slice(0, 2)}/${uuid}.webp`;
export const cardSrcSet = (uuid) => `${thumbUrl(uuid)} 150w, ${mobileUrl(uuid)} 652w`;
export const FALLBACK_THUMB = "/images/thumbnails/im/image_unavailable.webp";

// onError for card <img>: show the placeholder once, and drop srcset so the
// browser doesn't retry the other size.
export function showFallbackImage(e) {
  const img = e.currentTarget;
  img.onerror = null;
  img.removeAttribute("srcset");
  img.src = FALLBACK_THUMB;
}
