import { useEffect, useState } from "react";
import { findCardByName } from "../lib/cardIndex";

export default function CardImage({ name }) {
  const [card, setCard] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const FALLBACK_FULL = "/images/fullsize/im/image_unavailable.webp";

  useEffect(() => {
    let cancelled = false;
    setNotFound(false);
    setCard(null);

    // Exact slug, then exact name (case-insensitive), from the search index.
    findCardByName(name)
      .then((c) => {
        if (cancelled) return;
        if (c) setCard(c);
        else setNotFound(true);
      })
      .catch(() => {
        if (!cancelled) setNotFound(true);
      });

    return () => {
      cancelled = true;
    };
  }, [name]);

  if (notFound) {
    return (
      <img
        src={FALLBACK_FULL}
        alt={name}
        className="my-4 block mx-auto max-w-xs rounded shadow-lg"
      />
    );
  }

  if (!card) return <div>Loading {name}…</div>;

  return (
    <img
      src={`/images/fullsize/${card.db_uuid.slice(0, 2)}/${card.db_uuid}.webp`}
      alt={name}
      className="my-4 block mx-auto max-w-xs rounded shadow-lg"
      onError={(e) => {
        e.currentTarget.onerror = null;
        e.currentTarget.src = FALLBACK_FULL;
      }}
    />
  );
}

