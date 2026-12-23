import { lazy, Suspense } from "react";
import { UnitToggle } from "./units";
import { Loading } from "./components/States";
import { WarningBanner } from "./components/WarningBanner";
import { ThemeToggle } from "./theme";
import { OFFICIAL_WARNINGS } from "./risk";
import { AuthProvider, useAuth } from "./auth";
import { goTo, href, type Route, useRoute } from "./router";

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

function Shell() {
  const route = useRoute();
  return (
    <>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="site-header">
        <a className="brand" href={href.home}>
          Flood risk
        </a>
        <MainNav route={route} />
        <div className="header-tools">
          <UnitToggle />
          <ThemeToggle />
        </div>
        <UserMenu route={route} />
      </header>
      <WarningBanner />
      <main id="content">
        <Suspense fallback={<Loading what="the page" />}>
          <Page route={route} />
        </Suspense>
      </main>
      <footer className="site-footer">
        <p>
          <strong>{OFFICIAL_WARNINGS}.</strong> This map is a research prototype and does not replace them.
        </p>
        <nav aria-label="Footer" className="footer-links">
          <a href={href.welcome}>About this service</a>
          <a href={href.about}>How it works and results</a>
          <a href={href.demoWarnings}>What warnings look like</a>
          <a href={href.admin}>Admin</a>
        </nav>
      </footer>
    </>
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
  return which === "landing" ? <LandingPage /> : <MapPage />;
}

function MainNav({ route }: { route: Route }) {
  const { user } = useAuth();
  const onMap = route.page === "map" || route.page === "location" || route.page === "explore" || (route.page === "home" && !!user);
  return (
    <nav aria-label="Main">
      <NavLink to={href.map} active={onMap}>
        Map
      </NavLink>
      {user && (
        <>
          <NavLink to={href.places} active={route.page === "places"}>
            My places
          </NavLink>
          <NavLink to={href.trips} active={route.page === "trips" || route.page === "trip"}>
            My trips
          </NavLink>
          <NavLink to={href.telegram} active={route.page === "telegram"}>
            Alerts
          </NavLink>
        </>
      )}
      <NavLink to={href.about} active={route.page === "about"}>
        About
      </NavLink>
    </nav>
  );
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
