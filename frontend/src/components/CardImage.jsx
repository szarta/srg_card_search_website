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
        className="my-4 block mx-auto w-full max-w-xs rounded-xl shadow-[0_12px_32px_rgb(0_0_0/0.5)]"
      />
    );
  }

  if (!card) return <div className="my-4 mx-auto max-w-xs aspect-[5/7] rounded-xl bg-surface" aria-label={`Loading ${name}`} />;

  return (
    <img
      src={`/images/fullsize/${card.db_uuid.slice(0, 2)}/${card.db_uuid}.webp`}
      alt={name}
      className="my-4 block mx-auto w-full max-w-xs rounded-xl shadow-[0_12px_32px_rgb(0_0_0/0.5)]"
      onError={(e) => {
        e.currentTarget.onerror = null;
        e.currentTarget.src = FALLBACK_FULL;
      }}
    />
  );
}

