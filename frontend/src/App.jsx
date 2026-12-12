import { RouterProvider, createBrowserRouter, Link, Outlet, useLocation } from "react-router-dom";
import { useEffect } from "react";
import Home from "./pages/Home";
import CardDetail from "./pages/CardDetail";
import DeckList from "./pages/DeckList";
import ArticlePage from "./pages/ArticlePage";
import TableView from "./pages/TableView";

import SubmitMissingCard from "./pages/SubmitMissingCard";
import SubmitMissingImage from "./pages/SubmitMissingImage";
import CreateList from "./pages/CreateList";
import PrivacyPolicy from "./pages/PrivacyPolicy";
import FinishCalculator from "./pages/FinishCalculator";
import NotFound from "./pages/NotFound";
import { AuthProvider } from "./auth/AuthContext";
import RequireAuth from "./auth/RequireAuth";
import Login from "./pages/RunItBack/Login";
import RunItBackHome from "./pages/RunItBack/RunItBackHome";
import Play from "./pages/RunItBack/Play";
import MyDecks from "./pages/RunItBack/MyDecks";
import DeckEditor from "./pages/RunItBack/DeckEditor";
import SavedGames from "./pages/RunItBack/SavedGames";
import ReplayViewer from "./pages/RunItBack/ReplayViewer";
import PublicGames from "./pages/RunItBack/PublicGames";
import ImportGame from "./pages/RunItBack/ImportGame";
import PvpGames from "./pages/RunItBack/PvpGames";
import PvpNew from "./pages/RunItBack/PvpNew";
import PvpJoin from "./pages/RunItBack/PvpJoin";
import PvpPlay from "./pages/RunItBack/PvpPlay";

// Component to scroll to top on route change
function ScrollToTop() {
  const { pathname, key } = useLocation();

  useEffect(() => {
    console.log('Route changed to:', pathname, 'key:', key);
    window.scrollTo(0, 0);
  }, [pathname, key]);

  return null;
}

// Debug component to log route changes
function RouteLogger() {
  const location = useLocation();

  useEffect(() => {
    console.log('Location changed:', location);
  }, [location]);

  return null;
}

// Layout component that wraps all routes
function Layout() {
  return (
    <>
      <ScrollToTop />
      <RouteLogger />
      <div className="min-h-screen flex flex-col font-sans text-gray-100">
        {/* Main */}
        <main className="flex-grow w-full px-4 py-6">
          <Outlet />
        </main>

        {/* Footer */}
        <footer className="bg-srgGray text-gray-400 py-10 mt-10">
          <div className="w-full px-4 grid grid-cols-2 md:grid-cols-4 gap-6 text-sm">
            <div>
              <h3 className="text-white font-bold mb-2">Cards</h3>
              <ul className="space-y-1">
                <li><a className="hover:text-srgPurple" href="/">Search</a></li>
                <li><a className="hover:text-srgPurple" href="/create-list">Create List</a></li>
                <li><a className="hover:text-srgPurple" href="/submit-missing-card">Submit Missing Card</a></li>
                <li><a className="hover:text-srgPurple" href="/submit-missing-image">Submit Missing Image</a></li>
                <li><a className="hover:text-srgPurple" href="/finish-calculator">Finish Calculator</a></li>
                <li><a className="hover:text-srgPurple" href="/decks">Decks</a></li>
                <li><a className="hover:text-srgPurple" href="/run-it-back">Run It Back</a></li>
              </ul>
            </div>
            <div>
              <h3 className="text-white font-bold mb-2">SRG</h3>
              <ul className="space-y-1">
                <li><a className="hover:text-srgPurple" href="https://supershowthegame.com" target="_blank" rel="noreferrer">Official Site</a></li>
                <li><a className="hover:text-srgPurple" href="https://www.srgpc.net/">SRGPC Card Database</a></li>
                <li><a className="hover:text-srgPurple" href="https://supershow-scoring.app">Supershow Scoring (where Competitor rankings are)</a></li>
                <li><a className="hover:text-srgPurple" href="https://www.facebook.com/groups/824706107919586/">Supershow Facebook Group</a></li>
                <li><a className="hover:text-srgPurple" href="https://www.facebook.com/groups/1022514771216225">Card Trading Group</a></li>
                <li><a className="hover:text-srgPurple" href="https://supershowaftermarket.myshopify.com/">Supershow Aftermarket</a></li>
              </ul>
            </div>
            <div>
              <h3 className="text-white font-bold mb-2">Legal</h3>
              <ul className="space-y-1">
                <li><a className="hover:text-srgPurple" href="/privacy">Privacy Policy</a></li>
                <li><a className="hover:text-srgPurple" href="https://github.com/szarta/srg_card_search_website" target="_blank" rel="noreferrer">GitHub</a></li>
              </ul>
            </div>
          </div>
          <div className="text-center mt-6 text-xs text-gray-500">
            SRG Card Search unofficial database. All SRG Supershow card properties © SRG Universe.
          </div>
        </footer>
      </div>
    </>
  );
}

// Create the router using React Router v7 API
const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/card/:idOrSlug", element: <CardDetail /> },
      { path: "/table", element: <TableView /> },
      { path: "/decks", element: <DeckList /> },
      { path: "/decks/:slug", element: <ArticlePage /> },
      { path: "/create-list", element: <CreateList /> },
      { path: "/submit-missing-card", element: <SubmitMissingCard /> },
      { path: "/submit-missing-image", element: <SubmitMissingImage /> },
      { path: "/finish-calculator", element: <FinishCalculator /> },
      { path: "/privacy", element: <PrivacyPolicy /> },
      { path: "*", element: <NotFound /> },

      // Run It Back — the only login-gated section. AuthProvider is scoped
      // here so the public pages above never trigger an auth check. The login
      // page is public; everything under RequireAuth needs a session.
      {
        path: "run-it-back",
        element: (
          <AuthProvider>
            <Outlet />
          </AuthProvider>
        ),
        children: [
          { path: "login", element: <Login /> },
          // Public archive — no login (outside RequireAuth), consistent with
          // "login only gates your own decks/history".
          { path: "public", element: <PublicGames /> },
          { path: "public/:recordId", element: <ReplayViewer publicMode /> },
          {
            element: <RequireAuth />,
            children: [
              { index: true, element: <RunItBackHome /> },
              { path: "play", element: <Play /> },
              // Two-player (PvP), refereed by the match-server. "new"/"join"
              // precede ":matchId" so they aren't read as a match id.
              { path: "pvp", element: <PvpGames /> },
              { path: "pvp/new", element: <PvpNew /> },
              { path: "pvp/join", element: <PvpJoin /> },
              { path: "pvp/:matchId", element: <PvpPlay /> },
              { path: "decks", element: <MyDecks /> },
              { path: "decks/new", element: <DeckEditor /> },
              { path: "decks/:deckId", element: <DeckEditor /> },
              { path: "games", element: <SavedGames /> },
              // Declared before the :recordId route so "import" isn't read as an id.
              { path: "games/import", element: <ImportGame /> },
              { path: "games/:recordId", element: <ReplayViewer /> },
            ],
          },
        ],
      },
    ],
  },
]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
