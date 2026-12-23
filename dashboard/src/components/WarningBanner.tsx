// The warning banner at the top of every page: the user's saved places, trip stops and
// current location at Watch or above in the next 7 days. Level, place, date and a
// "What to do" button; Warning and Severe are bold, with an icon and text, and pulse
// gently unless the visitor prefers reduced motion.
import { useCallback, useEffect, useState } from "react";
import { getWarnings, type WarningItem } from "../account";
import { useAuth } from "../auth";
import { COLOURS, dayLabel, isRiskLevel, SYMBOLS, TEXT_ON } from "../risk";
import { href } from "../router";
import { bannerItems, isUrgent, notificationKey, readCurrent } from "../warnings";
import { ChecklistDialog } from "./ChecklistDialog";

const REFRESH_MS = 30 * 60 * 1000;

function linkFor(item: WarningItem): string {
  if (item.source === "trip" && item.id) return href.trip(item.id);
  return href.explore(item.lat, item.lon, {
    riverLat: item.river_lat,
    riverLon: item.river_lon,
    name: item.source === "location" ? "Your location" : item.name,
  });
}

const SOURCE: Record<WarningItem["source"], string> = {
  place: "Saved place",
  trip: "Trip stop",
  location: "Your location",
};

/** The banner itself, given the items. Used by every page and by the demo page. */
export function WarningBannerView({ items, sample = false }: { items: WarningItem[]; sample?: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const close = useCallback(() => setOpen(null), []);
  if (!items.length) return null;
  const [top, ...rest] = items;
  const level = isRiskLevel(top.level) ? top.level : "Watch";
  return (
    <section
      className={`warning-banner${isUrgent(level) ? " warning-urgent" : ""}`}
      style={{ ["--level-colour" as string]: COLOURS[level], ["--level-text" as string]: TEXT_ON[level] }}
      aria-labelledby="warning-banner-title"
      role="region"
    >
      <div className="warning-main">
        <span className="warning-icon" aria-hidden="true">
          {SYMBOLS[level]}
        </span>
        <p id="warning-banner-title" className="warning-text">
          {sample && <strong className="sample-tag">Sample data, not a real warning. </strong>}
          <strong>{level}</strong> forecast for <a href={linkFor(top)}>{top.name}</a> on {dayLabel(top.date)}
          <span className="warning-source"> ({SOURCE[top.source]})</span>
        </p>
        <button type="button" className="button warning-action" onClick={() => setOpen(level)}>
          What to do
        </button>
      </div>
      {rest.length > 0 && (
        <div className="warning-more">
          <button type="button" className="link-button" aria-expanded={expanded} onClick={() => setExpanded((e) => !e)}>
            {expanded ? "Hide" : "Show"} {rest.length} more {rest.length === 1 ? "place" : "places"}
          </button>
          {expanded && (
            <ul>
              {rest.map((i) => (
                <li key={notificationKey(i)}>
                  <span aria-hidden="true">{SYMBOLS[isRiskLevel(i.level) ? i.level : "unknown"]}</span> <strong>{i.level}</strong>{" "}
                  for <a href={linkFor(i)}>{i.name}</a> on {dayLabel(i.date)} ({SOURCE[i.source].toLowerCase()})
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {open && <ChecklistDialog level={open} onClose={close} />}
    </section>
  );
}

const NOTIFY_PREF = "flood-browser-alerts";
const NOTIFIED = "flood-notified";

export function browserAlertsOn(): boolean {
  try {
    return localStorage.getItem(NOTIFY_PREF) === "on" && typeof Notification !== "undefined" && Notification.permission === "granted";
  } catch {
    return false;
  }
}

export function setBrowserAlerts(on: boolean): void {
  try {
    localStorage.setItem(NOTIFY_PREF, on ? "on" : "off");
  } catch {
    // Storage blocked: browser alerts stay off.
  }
}

/** One browser notification per place, level and day, for Warning and Severe only. */
function notify(items: WarningItem[]): void {
  if (!browserAlertsOn()) return;
  let seen: string[] = [];
  try {
    seen = JSON.parse(localStorage.getItem(NOTIFIED) ?? "[]");
  } catch {
    seen = [];
  }
  for (const item of items.filter((i) => isUrgent(i.level))) {
    const key = notificationKey(item);
    if (seen.includes(key)) continue;
    new Notification(`${SYMBOLS[item.level as "Warning"]} ${item.level}: ${item.name}`, {
      body: `Forecast for ${dayLabel(item.date)}. Follow official warnings from your national disaster authority.`,
      tag: key,
    });
    seen.push(key);
  }
  try {
    localStorage.setItem(NOTIFIED, JSON.stringify(seen.slice(-50)));
  } catch {
    // Without storage the same notification may show again on the next visit.
  }
}

/** The banner for the current visitor: their warnings when signed in, plus the current location. */
export function WarningBanner() {
  const { user } = useAuth();
  const [saved, setSaved] = useState<WarningItem[]>([]);
  const [current, setCurrent] = useState<WarningItem | null>(readCurrent);

  useEffect(() => {
    const update = () => setCurrent(readCurrent());
    window.addEventListener("flood-current", update);
    return () => window.removeEventListener("flood-current", update);
  }, []);

  useEffect(() => {
    if (!user) {
      setSaved([]);
      return;
    }
    let alive = true;
    const load = () =>
      getWarnings()
        .then((w) => alive && setSaved(w.items))
        .catch(() => undefined); // the banner never blocks a page; it just stays quiet
    void load();
    const timer = window.setInterval(load, REFRESH_MS);
    window.addEventListener("flood-places-changed", load);
    return () => {
      alive = false;
      window.clearInterval(timer);
      window.removeEventListener("flood-places-changed", load);
    };
  }, [user]);

  const items = bannerItems(saved, current);
  useEffect(() => notify(items), [items.map(notificationKey).join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  return <WarningBannerView items={items} />;
}
