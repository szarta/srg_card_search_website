import { RouterProvider, createBrowserRouter, Outlet, useLocation, useParams } from "react-router-dom";
import { useEffect } from "react";
import Home from "./pages/Home";
import CardDetail from "./pages/CardDetail";
import TableView from "./pages/TableView";

import CreateList from "./pages/CreateList";
import PrivacyPolicy from "./pages/PrivacyPolicy";
import NotFound from "./pages/NotFound";
import { SiteHeader, SiteFooter } from "./components/SiteChrome";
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

// Scroll to top on route change
function ScrollToTop() {
  const { pathname, key } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname, key]);
  return null;
}

// Layout component that wraps all routes
function Layout() {
  return (
    <>
      <ScrollToTop />
      <div className="min-h-screen flex flex-col">
        <SiteHeader />
        <main className="page flex-grow">
          <Outlet />
        </main>
        <SiteFooter />
      </div>
    </>
  );
}

// Leave for another site (old links to pages that moved).
function GoTo({ href }) {
  window.location.replace(href);
  return null;
}

function ArticleMoved() {
  const { slug } = useParams();
  return <GoTo href={`https://decks.get-diced.com/deck/?article=${encodeURIComponent(slug)}`} />;
}

// Create the router using React Router v7 API
const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/card/:idOrSlug", element: <CardDetail /> },
      { path: "/table", element: <TableView /> },
      // Deck articles moved to decks.get-diced.com as public decks
      { path: "/decks", element: <GoTo href="https://decks.get-diced.com/browse/" /> },
      { path: "/decks/:slug", element: <ArticleMoved /> },
      { path: "/create-list", element: <CreateList /> },
      // The Finish Calculator moved into decks (each deck's finish odds)
      { path: "/finish-calculator", element: <GoTo href="https://decks.get-diced.com/" /> },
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
