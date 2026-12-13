import { Link } from "react-router-dom";
import { cardSrcSet, thumbUrl, FALLBACK_THUMB, showFallbackImage } from "../lib/cardImages";

// Cards as binder sheets: `cols` x `rows` pockets per sheet, sheets side by
// side when there's room (a 3x3 spread on a wide screen). A part-filled last
// sheet shows its empty pockets. Styles: .binder* / .pocket* in site.css.
export default function BinderGrid({ cards, cols, rows }) {
  const per = cols * rows;
  const sheets = [];
  for (let i = 0; i < cards.length; i += per) {
    const sheet = cards.slice(i, i + per);
    while (sheet.length < per) sheet.push(null);
    sheets.push(sheet);
  }
  // Pocket width, for picking the image size: sheet width / columns
  const sizes = cols === 3 ? "(min-width: 1100px) 190px, 30vw" : "(min-width: 1100px) 240px, 23vw";

  return (
    <div className={`binder binder--${cols}x${rows}`}>
      {sheets.map((sheet, s) => (
        <section
          key={s}
          className="binder-sheet"
          style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
          aria-label={`Binder page ${s + 1}`}
        >
          {sheet.map((card, i) =>
            !card ? (
              <div key={`empty-${i}`} className="pocket" aria-hidden="true">
                <span className="pocket__slot pocket__slot--empty" />
              </div>
            ) : !card.db_uuid ? (
              <div key={`missing-${i}`} className="pocket" title={card.name}>
                <span className="pocket__slot">
                  <img className="pocket__img opacity-50" src={FALLBACK_THUMB} alt="" />
                </span>
                <span className="pocket__name">{card.name}</span>
              </div>
            ) : (
              <Link
                key={card.db_uuid}
                to={`/card/${card.db_uuid}`}
                reloadDocument
                className="pocket"
                title={card.name}
              >
                <span className="pocket__slot">
                  <img
                    className="pocket__img"
                    src={thumbUrl(card.db_uuid)}
                    srcSet={cardSrcSet(card.db_uuid)}
                    sizes={sizes}
                    alt={card.name}
                    loading="lazy"
                    decoding="async"
                    onError={showFallbackImage}
                  />
                </span>
                <span className="pocket__name">{card.name}</span>
              </Link>
            )
          )}
        </section>
      ))}
    </div>
  );
}
