// Site header and footer. Same markup and classes (styles/site.css) as the
// static pages' site/templates/base.html: keep the two in step.
import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";

const NAV = [
  { href: "/", label: "Search" },
  { href: "/browse/main-deck", label: "Browse" },
  { href: "/rules", label: "Rules" },
  { href: "https://decks.get-diced.com/browse/", label: "Public Decks" },
  // decks.get-diced.com: sign in to build and keep decks
  { href: "https://decks.get-diced.com/decks/", label: "Manage Decks" },
  { href: "/create-list", label: "Create List" },
];

function isActive(href, pathname) {
  if (href === "/") return pathname === "/" || pathname === "/table";
  if (href.startsWith("/browse")) return pathname.startsWith("/browse") || pathname.startsWith("/card/");
  return pathname === href || pathname.startsWith(href + "/");
}

// Plain <a> links: Browse is a static page outside the app, and a full load
// for the rest keeps both kinds of page behaving the same.
function NavLinks({ pathname }) {
  return NAV.map(({ href, label }) => (
    <a key={href} href={href} aria-current={isActive(href, pathname) ? "page" : undefined}>
      {label}
    </a>
  ));
}

export function SiteHeader() {
  const { pathname } = useLocation();
  const menu = useRef(null);

  // Close the phone menu after navigating within the app
  useEffect(() => {
    if (menu.current) menu.current.open = false;
  }, [pathname]);

  return (
    <header className="site-header">
      <div className="site-header__inner">
        <a className="brand" href="/">
          Get<span>-Diced</span>
        </a>
        <nav className="site-nav" aria-label="Main">
          <NavLinks pathname={pathname} />
        </nav>
        <details className="site-menu" ref={menu}>
          <summary>Menu</summary>
          <nav aria-label="Main">
            <NavLinks pathname={pathname} />
          </nav>
        </details>
      </div>
    </header>
  );
}

const SRG_LINKS = [
  ["https://supershowthegame.com", "Official site"],
  ["https://www.srgpc.net/", "SRGPC card database"],
  ["https://supershow-scoring.app", "Supershow Scoring (competitor rankings)"],
  ["https://www.facebook.com/groups/824706107919586/", "Supershow Facebook group"],
  ["https://www.facebook.com/groups/1022514771216225", "Card trading group"],
  ["https://supershowaftermarket.myshopify.com/", "Supershow Aftermarket"],
];

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="site-footer__inner">
        <div>
          <h2>Cards</h2>
          <ul>
            {NAV.map(({ href, label }) => (
              <li key={href}>
                <a href={href}>{label}</a>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2>SRG</h2>
          <ul>
            {SRG_LINKS.map(([href, label]) => (
              <li key={href}>
                <a href={href} rel="noopener">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2>About</h2>
          <ul>
            <li>
              <a href="/browse/help-wanted">Help wanted: missing cards</a>
            </li>
            <li>
              <a href="/privacy">Privacy policy</a>
            </li>
            <li>
              <a href="https://github.com/szarta/srg_card_search_website" rel="noopener">
                GitHub
              </a>
            </li>
          </ul>
        </div>
      </div>
      <p className="site-footer__legal">
        get-diced.com is an unofficial fan database. All SRG Supershow card names, artwork and
        rules are © SRG Universe.
      </p>
    </footer>
  );
}
