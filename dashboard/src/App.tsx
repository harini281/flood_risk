import { lazy, Suspense } from "react";
import { Loading } from "./components/States";
import { OFFICIAL_WARNINGS } from "./risk";
import { href, type Route, useRoute } from "./router";

// Each page loads on demand: the map never downloads the chart library, and the reverse.
const MapPage = lazy(() => import("./pages/MapPage").then((m) => ({ default: m.MapPage })));
const LocationPage = lazy(() => import("./pages/LocationPage").then((m) => ({ default: m.LocationPage })));
const AboutPage = lazy(() => import("./pages/AboutPage").then((m) => ({ default: m.AboutPage })));
const AdminPage = lazy(() => import("./pages/AdminPage").then((m) => ({ default: m.AdminPage })));

export default function App() {
  const route = useRoute();
  return (
    <>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="site-header">
        <a className="brand" href={href.map}>
          Flood risk
        </a>
        <nav aria-label="Main">
          <NavLink to={href.map} active={route.page === "map" || route.page === "location"}>
            Map
          </NavLink>
          <NavLink to={href.about} active={route.page === "about"}>
            About
          </NavLink>
          <NavLink to={href.admin} active={route.page === "admin"}>
            Admin
          </NavLink>
        </nav>
      </header>
      <main id="content">
        <Suspense fallback={<Loading what="the page" />}>
          <Page route={route} />
        </Suspense>
      </main>
      <footer className="site-footer">
        <p>
          <strong>{OFFICIAL_WARNINGS}.</strong> This map is a research prototype and does not replace them.
        </p>
      </footer>
    </>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.page) {
    case "map":
      return <MapPage />;
    case "location":
      return <LocationPage id={route.id} />;
    case "about":
      return <AboutPage />;
    case "admin":
      return <AdminPage />;
    default:
      return (
        <div className="page">
          <h1>Page not found</h1>
          <p>
            <a href={href.map}>Go to the map</a>
          </p>
        </div>
      );
  }
}

function NavLink({ to, active, children }: { to: string; active: boolean; children: string }) {
  return (
    <a href={to} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}>
      {children}
    </a>
  );
}
