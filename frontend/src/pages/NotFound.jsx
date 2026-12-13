import { Link, useLocation } from "react-router-dom";

// Catch-all for paths that reach the SPA but match no route. Paths httpd
// doesn't send to the SPA get the static errdocs/404.html instead.
export default function NotFound() {
  const { pathname } = useLocation();
  return (
    <div className="max-w-3xl">
      <h1>Page not found</h1>
      <p className="text-muted mb-6">
        There's no page at <code className="text-text">{pathname}</code>.
      </p>
      <p className="flex flex-wrap gap-2">
        <Link className="btn btn-primary" to="/">
          Search all cards
        </Link>
        <a className="btn" href="/browse/main-deck">
          Browse by card type
        </a>
      </p>
    </div>
  );
}
