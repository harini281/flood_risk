// Telegram alerts: connect with the one-time link (a button, or a QR code for phones),
// then choose which saved places and trips send alerts, and send a test message.
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import {
  getTelegramStatus,
  sendTelegramTest,
  telegramLink,
  type TelegramStatus,
  updateSavedPlace,
  updateTrip,
} from "../account";
import { useAuth } from "../auth";
import { SceneBand } from "../components/Scene";
import { RequireSignIn } from "../components/RequireSignIn";
import { Skeleton } from "../components/Panels";
import { ErrorMessage } from "../components/States";
import { browserAlertsOn, setBrowserAlerts } from "../components/WarningBanner";
import { href } from "../router";
import { useAsync } from "../useAsync";

export function TelegramPage() {
  return (
    <RequireSignIn
      signedOut={{
        title: "Telegram alerts",
        text: "Connect Telegram once, and get a message when the flood risk rises at a place you saved or a stop on your trip, and another when it is back to normal.",
      }}
    >
      {() => <Telegram />}
    </RequireSignIn>
  );
}

const message = (e: unknown) => (e instanceof Error ? e.message : "That did not work. Please try again.");

function Telegram() {
  const [state, reload] = useAsync(getTelegramStatus, []);
  return (
    <div className="page">
      <SceneBand
        level="High"
        title="Telegram alerts"
        back={<a href={href.places}>← My alerts</a>}
        lead="A message when flood risk rises at your saved places or trip stops, and another when it is back to Low."
      />
      {state.status === "ready" && state.data.ready === false && (
        <p className="notice notice-warning" role="status">
          <strong>Telegram is not switched on for this server yet.</strong> Forecasts and browser alerts work without it. The
          administrator can add the bot's token to turn it on.
        </p>
      )}
      {state.status === "loading" && <Skeleton what="your Telegram settings" blocks={["list"]} />}
      {state.status === "error" && <ErrorMessage message={state.error} onRetry={reload} />}
      {state.status === "ready" &&
        state.data.ready !== false &&
        (state.data.connected ? <Connected status={state.data} reload={reload} /> : <Connect status={state.data} reload={reload} />)}
      <BrowserAlerts />
    </div>
  );
}

function Connect({ status, reload }: { status: TelegramStatus; reload: () => void }) {
  const { refresh } = useAuth();
  const [link, setLink] = useState<string | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  // After the link is made, check every few seconds whether the bot has seen Start.
  useEffect(() => {
    if (!link) return;
    let tries = 0;
    const timer = window.setInterval(async () => {
      tries += 1;
      try {
        if ((await getTelegramStatus()).connected) {
          window.clearInterval(timer);
          await refresh();
          reload();
        }
      } catch {
        // keep waiting; the button below checks again on demand
      }
      if (tries >= 40) window.clearInterval(timer);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [link, refresh, reload]);

  const start = async () => {
    setProblem(null);
    try {
      const r = await telegramLink();
      setLink(r.url);
      setQr(await QRCode.toDataURL(r.url, { margin: 1, width: 220, errorCorrectionLevel: "M" }));
    } catch (e) {
      setProblem(message(e));
    }
  };

  return (
    <section className="card" aria-labelledby="tg-status">
      <h2 id="tg-status">
        <span className="tag tag-muted">Not connected</span>
      </h2>
      {!status.email_verified ? (
        <p>
          Confirm your email address first; the link is in the email we sent when you signed up. <a href={href.account}>Your account</a> can
          send it again.
        </p>
      ) : !link ? (
        <>
          <p>Connecting takes one tap in Telegram. The link works once, for 30 minutes.</p>
          <button type="button" className="button button-telegram" onClick={() => void start()}>
            Connect Telegram
          </button>
        </>
      ) : (
        <div className="connect-steps">
          <div>
            <p>
              <a className="button button-telegram" href={link} target="_blank" rel="noopener noreferrer">
                Open Telegram
              </a>
            </p>
            <p>
              Then press <strong>Start</strong> in the chat with the bot. This page notices on its own; or{" "}
              <button type="button" className="link-button" onClick={reload}>
                check now
              </button>
              .
            </p>
          </div>
          {qr && (
            <figure className="qr">
              <img src={qr} alt="QR code that opens the bot in Telegram to connect your account" width={220} height={220} />
              <figcaption className="small">On a phone? Scan this with the camera.</figcaption>
            </figure>
          )}
        </div>
      )}
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

function Connected({ status, reload }: { status: TelegramStatus; reload: () => void }) {
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const act = async (work: () => Promise<unknown>, done?: string) => {
    setNote(null);
    try {
      await work();
      if (done) setNote({ ok: true, text: done });
      reload();
    } catch (e) {
      setNote({ ok: false, text: message(e) });
    }
  };
  const test = async () => {
    setBusy(true);
    setNote(null);
    try {
      setNote({ ok: true, text: (await sendTelegramTest()).message });
    } catch (e) {
      setNote({ ok: false, text: message(e) });
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <section className="card" aria-labelledby="tg-status">
        <h2 id="tg-status">
          <span className="tag tag-ok">Connected</span>
          {status.first_name && <span className="small"> to {status.first_name}'s chat</span>}
        </h2>
        <button type="button" className="button button-secondary" onClick={() => void test()} disabled={busy}>
          {busy ? "Sending…" : "Send test message"}
        </button>
        {note && (
          <p role={note.ok ? "status" : "alert"} className={note.ok ? "notice notice-ok" : "notice notice-error"}>
            {note.text}
          </p>
        )}
      </section>

      <section className="card" aria-labelledby="tg-places">
        <h2 id="tg-places">Saved places</h2>
        {status.places.length === 0 ? (
          <p>
            No saved places yet. <a href={href.home}>Search for a place</a>, then choose Save this place.
          </p>
        ) : (
          <ul className="toggle-list">
            {status.places.map((p) => (
              <li key={p.id}>
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={p.alerts_enabled}
                    onChange={(e) => void act(() => updateSavedPlace(p.id, { alerts_enabled: e.target.checked }))}
                  />
                  {p.label}
                </label>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card" aria-labelledby="tg-trips">
        <h2 id="tg-trips">Trips</h2>
        <p className="muted small">Trip alerts are sent only while the trip is on.</p>
        {status.trips.length === 0 ? (
          <p>
            No trips yet. <a href={href.trips}>Plan a trip</a>.
          </p>
        ) : (
          <ul className="toggle-list">
            {status.trips.map((t) => (
              <li key={t.id}>
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={t.alerts_enabled}
                    onChange={(e) => void act(() => updateTrip(t.id, { alerts_enabled: e.target.checked }))}
                  />
                  {t.name}
                </label>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

/** Optional browser notifications. Permission is asked only after this button is pressed. */
export function BrowserAlerts() {
  const supported = typeof window !== "undefined" && "Notification" in window;
  const [on, setOn] = useState(browserAlertsOn);
  const [note, setNote] = useState<string | null>(null);
  if (!supported) return null;
  const enable = async () => {
    const permission = await Notification.requestPermission();
    if (permission === "granted") {
      setBrowserAlerts(true);
      setOn(true);
      setNote("Browser alerts are on for High and Severe, while this site is open.");
    } else {
      setBrowserAlerts(false);
      setNote("Your browser blocked notifications. You can allow them in its site settings, or rely on Telegram.");
    }
  };
  return (
    <section className="card" aria-labelledby="browser-alerts">
      <h2 id="browser-alerts">Browser alerts</h2>
      <p>A notification from this browser when a saved place, trip stop or your location reaches High or Severe.</p>
      {on ? (
        <button
          type="button"
          className="button button-secondary"
          onClick={() => {
            setBrowserAlerts(false);
            setOn(false);
            setNote("Browser alerts are off.");
          }}
        >
          Turn off browser alerts
        </button>
      ) : (
        <button type="button" className="button" onClick={() => void enable()}>
          Enable browser alerts
        </button>
      )}
      {note && <p role="status">{note}</p>}
    </section>
  );
}
