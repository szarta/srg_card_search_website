import { RouterProvider, createBrowserRouter, Outlet, useLocation, useParams } from "react-router-dom";
import { useEffect } from "react";
import Home from "./pages/Home";
import CardDetail from "./pages/CardDetail";
import TableView from "./pages/TableView";

import CreateList from "./pages/CreateList";
import PrivacyPolicy from "./pages/PrivacyPolicy";
import NotFound from "./pages/NotFound";
import { SiteHeader, SiteFooter } from "./components/SiteChrome";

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

    ],
  },
]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
