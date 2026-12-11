import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { findCardByName, cardSlug } from "../lib/cardIndex";

export default function CardLink({ name }) {
  const [card, setCard] = useState(null);

  useEffect(() => {
    let cancelled = false;

    // Exact slug, then exact name (case-insensitive), from the search index.
    // The link uses the build's slug, which is unique even when names collide.
    findCardByName(name)
      .then(async (c) => {
        if (!c) return null;
        return { name: c.name, slug: await cardSlug(c.db_uuid) };
      })
      .then((c) => {
        if (!cancelled) setCard(c);
      })
      .catch(() => {
        if (!cancelled) setCard(null);
      });

    return () => {
      cancelled = true;
    };
  }, [name]);

  if (!card) return <span className="italic">{name}</span>;

  return (
    <Link
      to={`/card/${card.slug}`}
      className="text-cyan-300 hover:text-cyan-200 underline underline-offset-2"
    >
      {card.name}
    </Link>
  );
}
