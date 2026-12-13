import { Link } from "react-router-dom";

const thumb = (uuid) => `/images/thumbnails/${uuid.slice(0, 2)}/${uuid}.webp`;
const FALLBACK_THUMB = "/images/thumbnails/im/image_unavailable.webp";

// Card thumbnails with names (styles: .tile-grid/.tile in styles/site.css,
// shared with the static browse pages).
export default function CardGrid({ cards }) {
  if (!cards || cards.length === 0) {
    return <p className="mt-4 text-subtle">No cards found.</p>;
  }

  return (
    <div className="tile-grid">
      {cards.map((card, index) => {
        // Names that didn't match a card: placeholder image, no link
        if (!card.db_uuid) {
          return (
            <div key={`notfound-${index}`} className="tile">
              <img src={FALLBACK_THUMB} alt="" className="tile__img opacity-50" loading="lazy" />
              <span className="tile__name text-subtle">{card.name}</span>
            </div>
          );
        }

        return (
          <Link to={`/card/${card.db_uuid}`} reloadDocument key={card.db_uuid} className="tile">
            <img
              src={thumb(card.db_uuid)}
              alt=""
              width="150"
              height="210"
              className="tile__img"
              loading="lazy"
              decoding="async"
              onError={(e) => {
                const img = e.currentTarget;
                img.onerror = null;
                img.src = FALLBACK_THUMB;
              }}
            />
            <span className="tile__name">{card.name}</span>
          </Link>
        );
      })}
    </div>
  );
}
