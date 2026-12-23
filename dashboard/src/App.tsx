import { lazy, Suspense, useEffect, useState } from "react";
import { UnitToggle } from "./units";
import { Loading } from "./components/States";
import { WarningBanner } from "./components/WarningBanner";
import { ThemeToggle } from "./theme";
import { OFFICIAL_WARNINGS } from "./risk";
import { AuthProvider, useAuth } from "./auth";
import { goTo, href, type Route, useRoute } from "./router";
import { fetchOverview, type Overview } from "./api";
import { getWarnings } from "./account";
import { ageLabel } from "./risk";

// Each page loads on demand: the map never downloads the chart library, and the reverse.
const MapPage = lazy(() => import("./pages/MapPage").then((m) => ({ default: m.MapPage })));
const LocationPage = lazy(() => import("./pages/LocationPage").then((m) => ({ default: m.LocationPage })));
const AboutPage = lazy(() => import("./pages/AboutPage").then((m) => ({ default: m.AboutPage })));
const AdminPage = lazy(() => import("./pages/AdminPage").then((m) => ({ default: m.AdminPage })));
const SignInPage = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.SignInPage })));
const SignUpPage = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.SignUpPage })));
const ForgotPage = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.ForgotPage })));
const ResetPage = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.ResetPage })));
const VerifyPage = lazy(() => import("./pages/AuthPages").then((m) => ({ default: m.VerifyPage })));
const AccountPage = lazy(() => import("./pages/AccountPage").then((m) => ({ default: m.AccountPage })));
const TripsPage = lazy(() => import("./pages/TripsPage").then((m) => ({ default: m.TripsPage })));
const ExplorePage = lazy(() => import("./pages/ExplorePage").then((m) => ({ default: m.ExplorePage })));
const TripPage = lazy(() => import("./pages/TripPage").then((m) => ({ default: m.TripPage })));
const LandingPage = lazy(() => import("./pages/LandingPage").then((m) => ({ default: m.LandingPage })));
const PlacesPage = lazy(() => import("./pages/PlacesPage").then((m) => ({ default: m.PlacesPage })));
const TelegramPage = lazy(() => import("./pages/TelegramPage").then((m) => ({ default: m.TelegramPage })));
const CommandCentre = lazy(() => import("./pages/CommandCentre").then((m) => ({ default: m.CommandCentre })));
const Map3DPage = lazy(() => import("./pages/Map3DPage").then((m) => ({ default: m.Map3DPage })));
const ReplayPage = lazy(() => import("./pages/ReplayPage").then((m) => ({ default: m.ReplayPage })));
const TransparencyPage = lazy(() => import("./pages/TransparencyPage").then((m) => ({ default: m.TransparencyPage })));
const DemoWarningsPage = lazy(() => import("./pages/DemoWarningsPage").then((m) => ({ default: m.DemoWarningsPage })));

/** The first page: the landing page for visitors, the app home (the map) once signed in. */
export function homeFor(user: unknown): "landing" | "app" | "checking" {
  if (user === undefined) return "checking";
  return user === null ? "landing" : "app";
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}

/** Pages that are the public landing page, shown without the app's sidebar. */
function isLanding(route: Route, user: unknown): boolean {
  return route.page === "welcome" || (route.page === "home" && homeFor(user) !== "app");
}

function Shell() {
  const route = useRoute();
  const { user } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => setMenuOpen(false), [route]);
  const landing = isLanding(route, user);

  return (
    <div className={landing ? "app app-landing" : "app"}>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="site-header topbar">
        {!landing && (
          <button
            type="button"
            className="menu-button"
            aria-expanded={menuOpen}
            aria-controls="sidebar"
            onClick={() => setMenuOpen((o) => !o)}
          >
            <span aria-hidden="true">☰</span>
            <span className="visually-hidden">Menu</span>
          </button>
        )}
        <a className="brand" href={href.home}>
          <span className="brand-mark" aria-hidden="true" />
          Flood risk
        </a>
        {landing ? <LandingNav /> : <StatusLine />}
        <div className="header-tools">
          {!landing && user && <Bell />}
          <UnitToggle />
          <ThemeToggle />
        </div>
        <UserMenu route={route} />
      </header>
      {route.page !== "replay" && <WarningBanner />}
      <div className="app-body">
        {!landing && <Sidebar route={route} open={menuOpen} />}
        <main id="content">
          <Suspense fallback={<Loading what="the page" />}>
            <Page route={route} />
          </Suspense>
        </main>
      </div>
      <footer className="site-footer">
        <p>
          <strong>{OFFICIAL_WARNINGS}.</strong> This service is a research prototype and does not replace them.
        </p>
        <nav aria-label="Footer" className="footer-links">
          <a href={href.welcome}>About this service</a>
          <a href={href.about}>How it works and results</a>
          <a href={href.demoWarnings}>What warnings look like</a>
          <a href={href.admin}>Admin</a>
        </nav>
      </footer>
    </div>
  );
}

function LandingNav() {
  return (
    <nav aria-label="Main" className="landing-nav">
      <a href={href.command}>Command Centre</a>
      <a href={href.map3d}>3D map</a>
      <a href={href.transparency}>Model Transparency</a>
    </nav>
  );
}

/** Real facts only: when the data was last updated, and how the latest alert check went. */
export function StatusLine() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    const load = () =>
      fetchOverview()
        .then((o) => live && (setOverview(o), setFailed(false)))
        .catch(() => live && setFailed(true));
    void load();
    const t = window.setInterval(load, 5 * 60 * 1000);
    return () => {
      live = false;
      window.clearInterval(t);
    };
  }, []);
  if (failed) return <p className="status-line">Status unavailable</p>;
  if (!overview) return <p className="status-line" aria-hidden="true" />;
  const check = overview.latest_check;
  return (
    <p className="status-line">
      <span className={overview.stale ? "status-dot status-dot-warn" : "status-dot"} aria-hidden="true" />
      {overview.last_updated ? <>Last updated {ageLabel(overview.last_updated)}</> : "Not updated yet"}
      {check && (
        <span className="status-check">
          {" · "}Latest check: {CHECK_WORDS[check.status] ?? check.status}
        </span>
      )}
    </p>
  );
}

const CHECK_WORDS: Record<string, string> = {
  success: "succeeded",
  failed: "failed",
  running: "running now",
  skipped_locked: "skipped (another check was running)",
};

/** The number of the user's places, trip stops or location at Watch or above. */
function Bell() {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    getWarnings()
      .then((w) => live && setCount(w.items.length))
      .catch(() => live && setCount(null));
    return () => {
      live = false;
    };
  }, []);
  const n = count ?? 0;
  return (
    <a className="bell" href={href.places} title={`${n} active ${n === 1 ? "warning" : "warnings"} for your places and trips`}>
      <span aria-hidden="true">🔔</span>
      <span className="visually-hidden">Active warnings for your places and trips: </span>
      <span className={n > 0 ? "bell-count bell-count-on" : "bell-count"}>{n}</span>
    </a>
  );
}

const SIDEBAR: { label: string; to: string; pages: Route["page"][] }[] = [
  { label: "Command Centre", to: href.command, pages: ["command"] },
  { label: "3D Map Explorer", to: href.map3d, pages: ["map3d"] },
  { label: "Forecasts", to: href.map, pages: ["map", "location", "explore"] },
  { label: "Alerts", to: href.telegram, pages: ["telegram", "places"] },
  { label: "Trips", to: href.trips, pages: ["trips", "trip"] },
  { label: "Historical Replay", to: href.replay, pages: ["replay"] },
  { label: "Model Transparency", to: href.transparency, pages: ["transparency"] },
  { label: "Settings", to: href.account, pages: ["account"] },
  { label: "Help", to: href.about, pages: ["about"] },
];

function Sidebar({ route, open }: { route: Route; open: boolean }) {
  const { user } = useAuth();
  const current = route.page === "home" && user ? "command" : route.page;
  return (
    <nav id="sidebar" aria-label="Main" className={open ? "sidebar sidebar-open" : "sidebar"}>
      <ul>
        {SIDEBAR.map((item) => {
          const active = item.pages.includes(current);
          return (
            <li key={item.label}>
              <a href={item.to} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}>
                {item.label}
              </a>
            </li>
          );
        })}
        {user && (
          <li>
            <a href={href.places} aria-current={route.page === "places" ? "page" : undefined}>
              My places
            </a>
          </li>
        )}
      </ul>
    </nav>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.page) {
    case "home":
      return <Home />;
    case "welcome":
      return <LandingPage />;
    case "map":
      return <MapPage />;
    case "command":
      return <CommandCentre />;
    case "map3d":
      return <Map3DPage />;
    case "replay":
      return <ReplayPage />;
    case "transparency":
      return <TransparencyPage />;
    case "places":
      return <PlacesPage />;
    case "telegram":
      return <TelegramPage />;
    case "demo-warnings":
      return <DemoWarningsPage />;
    case "location":
      return <LocationPage id={route.id} />;
    case "explore":
      return <ExplorePage key={`${route.lat},${route.lon},${route.riverLat},${route.riverLon}`} route={route} />;
    case "about":
      return <AboutPage />;
    case "admin":
      return <AdminPage />;
    case "signin":
      return <SignInPage />;
    case "signup":
      return <SignUpPage />;
    case "forgot":
      return <ForgotPage />;
    case "reset":
      return <ResetPage token={route.token} />;
    case "verify":
      return <VerifyPage token={route.token} />;
    case "account":
      return <AccountPage />;
    case "trips":
      return <TripsPage />;
    case "trip":
      return <TripPage id={route.id} />;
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

function Home() {
  const { user } = useAuth();
  const which = homeFor(user);
  if (which === "checking") return <Loading what="the page" />;
  return which === "landing" ? <LandingPage /> : <CommandCentre />;
}

function NavLink({ to, active, children }: { to: string; active: boolean; children: string }) {
  return (
    <a href={to} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}>
      {children}
    </a>
  );
}

function UserMenu({ route }: { route: Route }) {
  const { user, signOut } = useAuth();
  if (user === undefined) return <div className="user-menu" aria-hidden="true" />;
  if (user === null) {
    return (
      <div className="user-menu">
        <NavLink to={href.signin} active={route.page === "signin"}>
          Sign in
        </NavLink>
        <a className="button button-small" href={href.signup}>
          Sign up
        </a>
      </div>
    );
  }
  return (
    <div className="user-menu">
      <a href={href.account} className={route.page === "account" ? "active" : undefined} title="Your account">
        <span className="visually-hidden">Signed in as </span>
        {user.email}
      </a>
      <button
        type="button"
        className="button button-secondary button-small"
        onClick={() => void signOut().then(() => goTo(href.home))}
      >
        Sign out
      </button>
    </div>
  );
}
