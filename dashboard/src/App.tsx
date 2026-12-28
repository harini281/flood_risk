import { lazy, type ReactNode, Suspense, useEffect, useRef, useState } from "react";
import { BrandProvider, useBrand } from "./brand";
import { LanguageProvider, LanguageSwitcher, TranslationNote, useI18n, type Key } from "./i18n";
import { UnitToggle } from "./units";
import { RequireSignIn } from "./components/RequireSignIn";
import { Loading } from "./components/States";
import { WarningBanner } from "./components/WarningBanner";
import { ThemeToggle } from "./theme";
import { OFFICIAL_WARNINGS } from "./risk";
import { AuthProvider, useAuth } from "./auth";
import { goTo, href, type Route, useRoute } from "./router";
import { fetchOverview, type Overview } from "./api";
import { getWarnings, type Me } from "./account";
import { freshness } from "./risk";

// Each page loads on demand: the map never downloads the chart library, and the reverse.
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
const TripReportPage = lazy(() => import("./pages/TripPlanPage").then((m) => ({ default: m.TripReportPage })));
const SharedTripPage = lazy(() => import("./pages/TripPlanPage").then((m) => ({ default: m.SharedTripPage })));
const PlacesPage = lazy(() => import("./pages/PlacesPage").then((m) => ({ default: m.PlacesPage })));
const TelegramPage = lazy(() => import("./pages/TelegramPage").then((m) => ({ default: m.TelegramPage })));
const CommandCentre = lazy(() => import("./pages/CommandCentre").then((m) => ({ default: m.CommandCentre })));
const Map3DPage = lazy(() => import("./pages/Map3DPage").then((m) => ({ default: m.Map3DPage })));
const ReplayPage = lazy(() => import("./pages/ReplayPage").then((m) => ({ default: m.ReplayPage })));
const TransparencyPage = lazy(() => import("./pages/TransparencyPage").then((m) => ({ default: m.TransparencyPage })));
const ReportPage = lazy(() => import("./pages/ReportPage").then((m) => ({ default: m.ReportPage })));
const DemoWarningsPage = lazy(() => import("./pages/DemoWarningsPage").then((m) => ({ default: m.DemoWarningsPage })));
const HomePage = lazy(() => import("./pages/HomePage").then((m) => ({ default: m.HomePage })));
const PropertyPage = lazy(() => import("./pages/PropertyPage").then((m) => ({ default: m.PropertyPage })));
const MonitorPage = lazy(() => import("./pages/MonitorPage").then((m) => ({ default: m.MonitorPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const SavedReportPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.SavedReportPage })));
const PrivacyPage = lazy(() => import("./pages/PrivacyPage").then((m) => ({ default: m.PrivacyPage })));

export default function App() {
  return (
    <BrandProvider>
      <LanguageProvider>
        <AuthProvider>
          <Shell />
        </AuthProvider>
      </LanguageProvider>
    </BrandProvider>
  );
}

/** Four places, so a first visit is an easy choice. Trips opens from My alerts, How it works from
    the footer. The places everyone can go, in this order, with the same names everywhere. */
export const NAV: { label: Key; to: string; pages: Route["page"][] }[] = [
  { label: "nav.home", to: href.home, pages: ["home", "map", "command", "map3d", "location", "explore", "report"] },
  { label: "nav.property", to: href.propertySearch, pages: ["property"] },
  { label: "nav.monitor", to: href.monitor, pages: ["monitor"] },
  { label: "nav.alerts", to: href.places, pages: ["places", "telegram", "demo-warnings", "trips", "trip", "trip-report", "shared-trip"] },
];

/** Added to the menu only for people who can use them. The server checks again on every request. */
export function navFor(user: Me | null | undefined): typeof NAV {
  return [
    ...NAV,
    ...(user ? [{ label: "nav.dashboard" as Key, to: href.dashboard, pages: ["dashboard", "property-report"] as Route["page"][] }] : []),
    ...(user?.is_admin ? [{ label: "nav.admin" as Key, to: href.admin, pages: ["admin"] as Route["page"][] }] : []),
  ];
}

function Shell() {
  const route = useRoute();
  const { user } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => setMenuOpen(false), [route]);
  const brand = useBrand();
  const { t } = useI18n();

  return (
    <div className="app">
      <a className="skip-link" href="#content">
        {t("header.skip")}
      </a>
      <header className="site-header topbar">
        <a className="brand" href={href.home}>
          {brand.logo_url ? (
            <img className="brand-logo" src={brand.logo_url} alt="" />
          ) : (
            <span className="brand-mark" aria-hidden="true" />
          )}
          {brand.name}
        </a>
        <button
          type="button"
          className="menu-button"
          aria-expanded={menuOpen}
          aria-controls="main-nav"
          onClick={() => setMenuOpen((o) => !o)}
        >
          {t("header.menu")}
        </button>
        <MainNav route={route} open={menuOpen} user={user} />
        <UserMenu route={route} />
        <StatusLine />
      </header>
      <TranslationNote />
      {route.page !== "replay" && <WarningBanner />}
      <main id="content">
        <Suspense fallback={<Loading what="the page" />}>
          <Page route={route} />
        </Suspense>
      </main>
      <footer className="site-footer">
        <p>
          <strong>{OFFICIAL_WARNINGS}.</strong> {t("footer.prototype")}
        </p>
        <nav aria-label="Footer" className="footer-links">
          <a href={href.about}>{t("nav.how")}</a>
          <a href={href.privacy}>{t("footer.privacy")}</a>
        </nav>
      </footer>
    </div>
  );
}

function MainNav({ route, open, user }: { route: Route; open: boolean; user: Me | null | undefined }) {
  const { t } = useI18n();
  const warnings = useWarningCount(!!user);
  return (
    <nav id="main-nav" aria-label={t("nav.main")} className={open ? "main-nav main-nav-open" : "main-nav"}>
      <ul>
        {navFor(user).map((item) => {
          const active = item.pages.includes(route.page);
          return (
            <li key={item.label}>
              <a href={item.to} aria-current={active ? "page" : undefined} className={active ? "active" : undefined}>
                {t(item.label)}
                {item.label === "nav.alerts" && warnings > 0 && (
                  <span className="nav-count" aria-label={`, ${warnings} active ${warnings === 1 ? "warning" : "warnings"}`}>
                    {warnings}
                  </span>
                )}
              </a>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** How many of the user's places, trip stops or location are at Elevated or above. */
function useWarningCount(signedIn: boolean): number {
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!signedIn) {
      setCount(0);
      return;
    }
    let live = true;
    getWarnings()
      .then((w) => live && setCount(w.items.length))
      .catch(() => live && setCount(0));
    return () => {
      live = false;
    };
  }, [signedIn]);
  return count;
}

/** How old the data is, in plain words; amber when it is more than 12 hours old. */
export function StatusLine() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [failed, setFailed] = useState(false);
  const { t } = useI18n();
  useEffect(() => {
    let live = true;
    const load = () =>
      fetchOverview()
        .then((o) => live && (setOverview(o), setFailed(false)))
        .catch(() => live && setFailed(true));
    void load();
    const timer = window.setInterval(load, 5 * 60 * 1000);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, []);
  if (failed) return <p className="status-line status-line-old">{t("status.unavailable")}</p>;
  if (!overview) return <p className="status-line" aria-hidden="true" />;
  const age = freshness(overview.last_updated);
  return (
    <p className={age.old ? "status-line status-line-old" : "status-line"}>
      <span className="status-dot" aria-hidden="true" />
      {age.text}
    </p>
  );
}

function Page({ route }: { route: Route }) {
  switch (route.page) {
    case "home":
    case "map":
    case "welcome":
      return <HomePage />;
    case "privacy":
      return <PrivacyPage />;
    case "command":
      return <CommandCentre />;
    case "map3d":
      return <Map3DPage />;
    case "replay":
      return <ReplayPage />;
    case "property":
      return <PropertyPage key={`${route.lat},${route.lon}`} route={route} />;
    case "monitor":
      return <MonitorPage />;
    case "transparency":
      return <TransparencyPage />;
    case "places":
      return <PlacesPage />;
    case "telegram":
      return <TelegramPage />;
    case "demo-warnings":
      return <DemoWarningsPage />;
    case "report":
      return <ReportPage id={route.id} print={route.print} />;
    case "location":
      return <LocationPage id={route.id} />;
    case "explore":
      return <ExplorePage key={`${route.lat},${route.lon},${route.riverLat},${route.riverLon}`} route={route} />;
    case "about":
      return <AboutPage />;
    case "admin":
      return <AdminPage />;
    case "dashboard":
      return <DashboardPage />;
    case "property-report":
      return <SavedReportPage id={route.id} reportId={route.reportId} />;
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
    case "trip-report":
      return (
        <RequireSignIn>{() => <TripReportPage id={route.id} />}</RequireSignIn>
      );
    case "shared-trip":
      return <SharedTripPage token={route.token} report={route.report} />;
    default:
      return (
        <div className="page">
          <h1>Page not found</h1>
          <p>
            <a href={href.home}>Go to the map</a>
          </p>
        </div>
      );
  }
}

/** A menu that opens only when its button is pressed, and closes on Escape or a click outside. */
function Disclosure({ label, buttonClass, children, closeOn }: { label: ReactNode; buttonClass?: string; children: ReactNode; closeOn: unknown }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => setOpen(false), [closeOn]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onClick = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onClick);
    };
  }, [open]);
  return (
    <div className="disclosure" ref={box}>
      <button type="button" className={buttonClass ?? "menu-toggle"} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {label} <span aria-hidden="true">▾</span>
      </button>
      {open && <div className="disclosure-panel">{children}</div>}
    </div>
  );
}

/** Units, theme and language: the same three settings for everyone. */
function SettingsControls() {
  const { t } = useI18n();
  return (
    <section className="settings-group" aria-label={t("nav.settings")}>
      <h2 className="settings-title">{t("nav.settings")}</h2>
      <LanguageSwitcher />
      <UnitToggle />
      <ThemeToggle />
    </section>
  );
}

function UserMenu({ route }: { route: Route }) {
  const { user, signOut } = useAuth();
  const { t } = useI18n();
  if (user === undefined) return <div className="user-menu" aria-hidden="true" />;
  if (user === null) {
    return (
      <div className="user-menu">
        <Disclosure label={t("nav.settings")} closeOn={route}>
          <SettingsControls />
        </Disclosure>
        <a href={href.signin} aria-current={route.page === "signin" ? "page" : undefined} className={route.page === "signin" ? "active" : undefined}>
          {t("header.signin")}
        </a>
        <a className="button button-small" href={href.signup}>
          {t("header.signup")}
        </a>
      </div>
    );
  }
  return (
    <div className="user-menu">
      <Disclosure
        label={
          <>
            <span className="visually-hidden">{t("header.account_menu")}, signed in as </span>
            <span className="user-email">{user.email}</span>
          </>
        }
        closeOn={route}
      >
        <a className="menu-link" href={href.account}>
          {t("nav.account")}
        </a>
        <SettingsControls />
        <button type="button" className="button button-secondary button-small" onClick={() => void signOut().then(() => goTo(href.home))}>
          {t("header.signout")}
        </button>
      </Disclosure>
    </div>
  );
}
