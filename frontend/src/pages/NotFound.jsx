import { Link, useLocation } from "react-router-dom";

// Catch-all for paths that reach the SPA but match no route. Paths httpd
// doesn't send to the SPA get the static errdocs/404.html instead.
export default function NotFound() {
  const { pathname } = useLocation();
  return (
    <div className="max-w-3xl mx-auto">
      <h1 className="text-3xl font-bold text-white mb-4">Page not found</h1>
      <p className="text-gray-300 mb-6">
        There's no page at <code className="text-gray-100">{pathname}</code>.
      </p>
      <p className="text-gray-300">
        <Link className="text-purple-300 hover:underline" to="/">Search all cards</Link>
        {" · "}
        <a className="text-purple-300 hover:underline" href="/browse/main-deck">Browse by card type</a>
      </p>
    </div>
  );
}
