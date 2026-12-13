// Deck articles index. Order is curated; competitor/author/date mirror each
// article's front matter and first [[[card]]] (public/articles/<slug>.md).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import SEO from "../components/SEO";
import { findCardByName } from "../lib/cardIndex";

const articles = [
  { slug: "citizen-x", title: "Citizen X", competitor: "Citizen X", author: "Joe Gilchrest", date: "2025-08-08" },
  { slug: "moonstar", title: "Moonstar", competitor: "Moonstar", author: "Polverino", date: "2025-09-30" },
  { slug: "d2", title: "D2", competitor: "D2 (V1)", author: "Drew Madsen", date: "2025-11-26" },
  { slug: "d3", title: "D3", competitor: "D3 (V1)", author: "Justin Pandolfi", date: "2018-06-28" },
  { slug: "belinda", title: "Belinda Single Player Deck", competitor: "Belinda", author: "SRG Universe", date: "2025-06-25" },
  { slug: "unique", title: "Unique", competitor: "Unique", author: "Johnny Korea", date: "2025-11-12" },
  { slug: "alex-kane", title: "Alex Kane", competitor: "Alex Kane", author: "Trey Cantrell", date: "2025-11-12" },
  { slug: "real-beater", title: "Real Beater", competitor: "Real Beater", author: "Drew Madsen", date: "2025-10-05" },
  { slug: "postal-nation", title: "Leader of the Postal Nation", competitor: "Leader of the Postal Nation", author: "Trey Cantrell", date: "2025-10-05" },
  { slug: "wendigo", title: "Wendigo", competitor: "Wendigo", author: "Trey Cantrell", date: "2025-10-05" },
  { slug: "mila-mai-2021", title: "2021 Deck of the Year Mila Mai", competitor: "Mila Mai (Banned)", author: "Johnathan Thew (Hold the Line Harry)", date: "2022-02-05" },
  { slug: "hiroshi", title: "Hiroshi Tanahashi", competitor: "Hiroshi Tanahashi", author: "Emma June", date: "2023-01-18" },
  { slug: "chamomile-t", title: "Chamomile T", competitor: "Chamomile T", author: "Daniel O'Connell", date: "2025-03-11" },
  { slug: "raven", title: "Raven", competitor: "Raven", author: "Chris Pagillo", date: "2023-03-24" },
  { slug: "mortician", title: "Mortician (V1)", competitor: "The Mortician (V1)", author: "Jeffrey Fox", date: "2022-10-13" },
  { slug: "effy", title: "Effy", competitor: "Effy", author: "Yaz Menchaca", date: "2024-06-08" },
  { slug: "yamatohama", title: "Yamatohama", competitor: "Yamatohama", author: "Colby Cram", date: "2026-01-07" },
  { slug: "riggs-simmons", title: "Riggs Simmons (V1)", competitor: "Riggs Simmons (V1)", author: "Keith Strader (King Kold)", date: "2019-02-18" },
  { slug: "ken-broadway", title: "Ken Broadway", competitor: "Ken Broadway", author: "Keith Strader (King Kold)", date: "2018-02-17" },
  { slug: "jurassic-juggernaut", title: "Jurassic Juggernaut", competitor: "Jurassic Juggernaut", author: "Brimer", date: "2026-01-14" },
  { slug: "numer01", title: "Numer01", competitor: "Numer01", author: "Dustin Garmon \"GPS", date: "2019-02-18" },
  { slug: "titan", title: "Titan", competitor: "Titan", author: "Keith Strader (King Kold)", date: "2019-04-05" },
  { slug: "cherie-von-danish", title: "Cherie Von Danish", competitor: "Cherie Von Danish", author: "Yaz Mean", date: "2025-08-09" },
  { slug: "big-rig-daddy-dig", title: "Big Rig Daddy Dig", competitor: "Big Rig Daddy Dig", author: "Ronnie Rombs", date: "2026-01-21" },
  { slug: "mr-hyde", title: "Mr. Hyde (Sunshine CAC)", competitor: "Mr. Hyde", author: "Bob Dunn", date: "2026-01-21" },
  { slug: "king-pink", title: "King Pink", competitor: "King Pink", author: "Hold the Line Harry", date: "2022-11-22" },
  { slug: "el-ganso-ruso", title: "El Ganso Ruso", competitor: "El Ganso Ruso", author: "Jason Fausone", date: "2026-01-28" },
  { slug: "above-average-warrior", title: "Above Average Warrior (Old School)", competitor: "The Above Average Warrior", author: "Sundown Moon", date: "2025-02-04" },
  { slug: "deerfield-bullgizer", title: "Deerfield Bullgizer", competitor: "Deerfield Bullgizer", author: "Le Penguin", date: "2026-02-11" },
];

const thumb = (uuid) => `/images/thumbnails/${uuid.slice(0, 2)}/${uuid}.webp`;
const FALLBACK_THUMB = "/images/thumbnails/im/image_unavailable.webp";

function CompetitorThumb({ name }) {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    let cancelled = false;
    findCardByName(name)
      .then((c) => !cancelled && setSrc(c ? thumb(c.db_uuid) : FALLBACK_THUMB))
      .catch(() => !cancelled && setSrc(FALLBACK_THUMB));
    return () => {
      cancelled = true;
    };
  }, [name]);
  return (
    <div className="w-20 sm:w-24 flex-none flex items-center justify-center">
      {src ? (
        <img src={src} alt="" className="max-h-28 w-full object-contain rounded-md" loading="lazy" />
      ) : (
        <div className="w-full aspect-[5/7] rounded-md bg-surface-2" />
      )}
    </div>
  );
}

const fmtDate = (d) =>
  new Date(`${d}T12:00:00`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });

export default function DeckList() {
  return (
    <div>
      <SEO
        title="SRG Supershow deck articles | get-diced.com"
        description="SRG Supershow deck write-ups with full decklists."
        canonical="https://get-diced.com/decks"
      />
      <p className="eyebrow">Deck articles · {articles.length}</p>
      <h1>Decks</h1>
      <p className="text-muted max-w-2xl mb-6">
        Write-ups from the community, each with a full decklist you can export or open in the app.
      </p>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 list-none p-0 m-0">
        {articles.map(({ slug, title, competitor, author, date }) => (
          <li key={slug}>
            <Link
              to={`/decks/${slug}`}
              className="panel flex gap-4 items-center p-3 h-full no-underline text-text hover:border-line-strong hover:bg-surface-2 transition-colors"
            >
              <CompetitorThumb name={competitor} />
              <div className="min-w-0">
                <h2 className="text-xl text-text mb-1">{title}</h2>
                <p className="text-sm text-muted m-0">{author}</p>
                <p className="text-sm text-subtle m-0">{fmtDate(date)}</p>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
