import { type FormEvent, useState } from "react";
import {
  changePassword,
  deleteAccount,
  MIN_PASSWORD_LENGTH,
  type Me,
  resendVerification,
  telegramLink,
  telegramUnlink,
  telegramWidgetLink,
} from "../account";
import { useAuth } from "../auth";
import { PasswordField } from "../components/PasswordField";
import { RequireSignIn } from "../components/RequireSignIn";
import { SceneBand } from "../components/Scene";
import { Tabs } from "../components/Tabs";
import { TelegramLogin } from "../components/TelegramLogin";
import { goTo, href } from "../router";

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

type Note = { ok: boolean; text: string } | null;

function Notice({ note }: { note: Note }) {
  if (!note) return null;
  return (
    <div className={`notice ${note.ok ? "notice-ok" : "notice-error"}`} role={note.ok ? "status" : "alert"}>
      {note.text}
    </div>
  );
}

export function AccountPage() {
  return <RequireSignIn>{(user) => <Account user={user} />}</RequireSignIn>;
}

function Account({ user }: { user: Me }) {
  return (
    <div className="page page-narrow">
      <SceneBand title="Your account" lead={user.email} />
      <section className="card">
        <h2>Email</h2>
        <p>
          <strong>{user.email}</strong>{" "}
          {user.email_verified ? <span className="tag tag-ok">Confirmed</span> : <span className="tag">Not confirmed yet</span>}
        </p>
        {!user.email_verified && <ResendVerification />}
      </section>
      <TelegramSection user={user} />
      <Tabs
        label="Account settings"
        tabs={[
          { id: "password", label: "Change password", content: <ChangePassword /> },
          { id: "delete", label: "Delete account", content: <DeleteAccount /> },
        ]}
      />
    </div>
  );
}

function ResendVerification() {
  const [note, setNote] = useState<Note>(null);
  return (
    <>
      <p className="muted">Confirm your email address to link Telegram for trip alerts.</p>
      <Notice note={note} />
      <button
        type="button"
        className="button button-secondary"
        onClick={() =>
          resendVerification().then(
            (r) => setNote({ ok: true, text: r.message }),
            (err) => setNote({ ok: false, text: message(err) }),
          )
        }
      >
        Send the link again
      </button>
    </>
  );
}

function TelegramSection({ user }: { user: Me }) {
  const { refresh, signedIn } = useAuth();
  const [note, setNote] = useState<Note>(null);
  const [link, setLink] = useState<string | null>(null);

  async function startLink() {
    setNote(null);
    try {
      const r = await telegramLink();
      setLink(r.url);
      window.open(r.url, "_blank", "noopener");
    } catch (err) {
      setNote({ ok: false, text: message(err) });
    }
  }

  async function unlink() {
    try {
      setNote({ ok: true, text: (await telegramUnlink()).message });
      await refresh();
    } catch (err) {
      setNote({ ok: false, text: message(err) });
    }
  }

  return (
    <section className="card">
      <h2>Telegram</h2>
      <Notice note={note} />
      {user.telegram_linked ? (
        <>
          <p>
            <span className="tag tag-ok">Connected</span> Alerts for your saved places and trips are sent to your Telegram
            chat. <a href={href.telegram}>Choose which places and trips send alerts</a>.
          </p>
          <button type="button" className="button button-secondary" onClick={unlink}>
            Unlink Telegram
          </button>
        </>
      ) : (
        <>
          <p>
            <span className="tag">Not connected</span> Connect Telegram to get alerts if flood risk rises at your saved
            places or trip stops. On a phone? <a href={href.telegram}>The Telegram alerts page</a> has a QR code.
          </p>
          <button type="button" className="button button-telegram" onClick={startLink} disabled={!user.email_verified}>
            Link Telegram
          </button>
          {!user.email_verified && <p className="hint">Confirm your email address first.</p>}
          {user.email_verified && (
            <TelegramLogin label="Or link it here with Telegram's own button:" send={telegramWidgetLink} onDone={signedIn} />
          )}
          {link && (
            <div className="notice notice-important">
              <p>
                Telegram should open the bot. Press <strong>Start</strong> there. The link works once, for 30 minutes. If
                Telegram did not open, <a href={link} target="_blank" rel="noopener noreferrer">open the link</a>.
              </p>
              <button type="button" className="button button-secondary" onClick={() => void refresh()}>
                I pressed Start: check again
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function ChangePassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [note, setNote] = useState<Note>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (next.length < MIN_PASSWORD_LENGTH) {
      setNote({ ok: false, text: `Your new password needs at least ${MIN_PASSWORD_LENGTH} characters.` });
      return;
    }
    setBusy(true);
    try {
      setNote({ ok: true, text: (await changePassword(current, next)).message });
      setCurrent("");
      setNext("");
    } catch (err) {
      setNote({ ok: false, text: message(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Change password</h2>
      <form onSubmit={submit}>
        <Notice note={note} />
        <PasswordField label="Current password" value={current} onChange={setCurrent} autoComplete="current-password" />
        <PasswordField label="New password" value={next} onChange={setNext} autoComplete="new-password" showHint />
        <button className="button" type="submit" disabled={busy}>
          Change password
        </button>
      </form>
    </section>
  );
}

function DeleteAccount() {
  const { refresh } = useAuth();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [note, setNote] = useState<Note>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await deleteAccount(password);
      await refresh();
      goTo(href.home);
    } catch (err) {
      setNote({ ok: false, text: message(err) });
      setBusy(false);
    }
  }

  return (
    <section className="card card-danger">
      <h2>Delete my account and data</h2>
      <p>
        This deletes your account, all your trips, and the Telegram alerts of your linked chat. It cannot be undone.
      </p>
      <form onSubmit={submit}>
        <Notice note={note} />
        <PasswordField label="Your password" value={password} onChange={setPassword} autoComplete="current-password" />
        <div className="field field-check">
          <input id="confirm-delete" type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />
          <label htmlFor="confirm-delete">I understand that this deletes everything</label>
        </div>
        <button className="button button-danger" type="submit" disabled={busy || !confirm || !password}>
          Delete my account and data
        </button>
      </form>
    </section>
  );
}
