import { useEffect, useRef, useState } from "react";
import { getAuthConfig, type Me, type TelegramAuthData } from "../account";

declare global {
  interface Window {
    onFloodTelegramAuth?: (user: TelegramAuthData) => void;
  }
}

const WIDGET = "https://telegram.org/js/telegram-widget.js?22";

/**
 * Telegram's own login button. Shown only when the API says Telegram login is on
 * (TELEGRAM_LOGIN_DOMAIN set); Telegram only allows it on the domain set with BotFather.
 * The signed data goes to `send`, which checks it on the server.
 */
export function TelegramLogin({
  label,
  send,
  onDone,
}: {
  label: string;
  send: (data: TelegramAuthData) => Promise<Me>;
  onDone: (me: Me) => void;
}) {
  const [bot, setBot] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);
  // The latest callbacks, so typing elsewhere on the page never reloads the widget.
  const latest = useRef({ send, onDone });
  latest.current = { send, onDone };

  useEffect(() => {
    getAuthConfig().then(
      (c) => setBot(c.telegram_login ? c.telegram_bot : null),
      () => setBot(null),
    );
  }, []);

  useEffect(() => {
    if (!bot || !box.current) return;
    window.onFloodTelegramAuth = (data) => {
      setError(null);
      latest.current.send(data).then(
        (me) => latest.current.onDone(me),
        (err) => setError(err instanceof Error ? err.message : String(err)),
      );
    };
    const script = document.createElement("script");
    script.src = WIDGET;
    script.async = true;
    script.setAttribute("data-telegram-login", bot);
    script.setAttribute("data-size", "large");
    script.setAttribute("data-radius", "8");
    script.setAttribute("data-request-access", "write"); // so the bot may send trip alerts
    script.setAttribute("data-onauth", "onFloodTelegramAuth(user)");
    const target = box.current;
    target.replaceChildren(script);
    return () => {
      target.replaceChildren();
      delete window.onFloodTelegramAuth;
    };
  }, [bot]);

  if (!bot) return null;
  return (
    <div className="telegram-login">
      <p className="muted small">{label}</p>
      <div ref={box} />
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}
