import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { forgotPassword, MIN_PASSWORD_LENGTH, resetPassword, signUp, telegramLogin, verifyEmail } from "../account";
import { useAuth } from "../auth";
import { PasswordField } from "../components/PasswordField";
import { SceneCanvas } from "../components/Scene";
import { TelegramLogin } from "../components/TelegramLogin";
import { goTo, href } from "../router";

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

const REASONS = ["See the flood risk for your rivers, 7 days ahead", "Check every river on your route before you travel", "Get a message when the risk rises"];

/** The form beside the 3D river. The picture carries nothing the form needs. */
function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth-form">
        <h1>{title}</h1>
        {children}
      </div>
      <div className="auth-picture">
        <SceneCanvas level="Elevated" />
        <div className="scene-shade" aria-hidden="true" />
        <ul aria-label="What an account gives you">
          {REASONS.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function FormError({ text }: { text: string | null }) {
  return text ? (
    <div className="notice notice-error" role="alert">
      {text}
    </div>
  ) : null;
}

function EmailField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="field">
      <label htmlFor="email">Email</label>
      <input
        id="email"
        type="email"
        autoComplete="email"
        inputMode="email"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required
        maxLength={320}
      />
    </div>
  );
}

export function SignInPage() {
  const { signIn, signedIn, user } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) goTo(href.dashboard);
  }, [user]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
      goTo(href.dashboard);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Sign in">
      <form onSubmit={submit} noValidate={false}>
        <FormError text={error} />
        <EmailField value={email} onChange={setEmail} />
        <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="current-password" />
        <button className="button" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="form-links">
        <a href={href.forgot}>Forgot password?</a> · No account yet? <a href={href.signup}>Sign up</a>
      </p>
      <TelegramLogin
        label="Or, if you have linked Telegram on your account page:"
        send={telegramLogin}
        onDone={(me) => {
          signedIn(me);
          goTo(href.dashboard);
        }}
      />
    </AuthCard>
  );
}

export function SignUpPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`Your password needs at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setDone((await signUp(email.trim(), password)).message);
      setPassword("");
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  if (done) {
    return (
      <AuthCard title="Check your email">
        <div className="notice notice-ok" role="status">
          {done}
        </div>
        <p>
          <a className="button" href={href.signin}>
            Sign in
          </a>
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard title="Create an account">
      <p className="muted">
        Free. We store only your email, a scrambled form of your password, and the places and trips you add.
      </p>
      <form onSubmit={submit}>
        <FormError text={error} />
        <EmailField value={email} onChange={setEmail} />
        <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="new-password" showHint />
        <button className="button" type="submit" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </button>
      </form>
      <p className="form-links">
        Already have an account? <a href={href.signin}>Sign in</a>
      </p>
    </AuthCard>
  );
}

export function ForgotPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setDone((await forgotPassword(email.trim())).message);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Reset your password">
      {done ? (
        <div className="notice notice-ok" role="status">
          {done}
        </div>
      ) : (
        <form onSubmit={submit}>
          <FormError text={error} />
          <EmailField value={email} onChange={setEmail} />
          <button className="button" type="submit" disabled={busy}>
            {busy ? "Sending…" : "Send reset link"}
          </button>
        </form>
      )}
      <p className="form-links">
        <a href={href.signin}>Back to sign in</a>
      </p>
    </AuthCard>
  );
}

export function ResetPage({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password.length < MIN_PASSWORD_LENGTH) {
      setError(`Your password needs at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setDone((await resetPassword(token, password)).message);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <AuthCard title="Choose a new password">
        <FormError text="This link is incomplete. Open the link from your email again." />
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Choose a new password">
      {done ? (
        <>
          <div className="notice notice-ok" role="status">
            {done}
          </div>
          <a className="button" href={href.signin}>
            Sign in
          </a>
        </>
      ) : (
        <form onSubmit={submit}>
          <FormError text={error} />
          <PasswordField label="New password" value={password} onChange={setPassword} autoComplete="new-password" showHint />
          <button className="button" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save new password"}
          </button>
        </form>
      )}
    </AuthCard>
  );
}

export function VerifyPage({ token }: { token: string }) {
  const { refresh } = useAuth();
  const [state, setState] = useState<{ ok: boolean; text: string } | null>(null);
  const started = useRef(false);

  useEffect(() => {
    // The link works once: do not send it twice (React runs effects twice in development).
    if (started.current) return;
    started.current = true;
    if (!token) {
      setState({ ok: false, text: "This link is incomplete. Open the link from your email again." });
      return;
    }
    verifyEmail(token).then(
      (r) => {
        setState({ ok: true, text: r.message });
        void refresh();
      },
      (err) => setState({ ok: false, text: message(err) }),
    );
  }, [token, refresh]);

  return (
    <AuthCard title="Confirm your email">
      {state === null ? (
        <p role="status">Checking your link…</p>
      ) : (
        <div className={`notice ${state.ok ? "notice-ok" : "notice-error"}`} role={state.ok ? "status" : "alert"}>
          {state.text}
        </div>
      )}
      <p className="form-links">
        <a href={href.trips}>Go to my trips</a>
      </p>
    </AuthCard>
  );
}
