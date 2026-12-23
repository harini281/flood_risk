import { useId, useState } from "react";
import { passwordHint } from "../account";

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: "current-password" | "new-password";
  /** Show the length hint under the field (for new passwords). */
  showHint?: boolean;
}

/** A password input with a Show/Hide button and, for new passwords, a length hint. */
export function PasswordField({ label, value, onChange, autoComplete, showHint = false }: Props) {
  const id = useId();
  const hintId = `${id}-hint`;
  const [visible, setVisible] = useState(false);
  const hint = passwordHint(value);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="password-row">
        <input
          id={id}
          type={visible ? "text" : "password"}
          autoComplete={autoComplete}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required
          maxLength={128}
          aria-describedby={showHint ? hintId : undefined}
        />
        <button
          type="button"
          className="button button-secondary"
          onClick={() => setVisible((v) => !v)}
          aria-pressed={visible}
          aria-label={visible ? "Hide password" : "Show password"}
        >
          {visible ? "Hide" : "Show"}
        </button>
      </div>
      {showHint && (
        <p id={hintId} className={`hint ${hint.ok ? "hint-ok" : ""}`} aria-live="polite">
          {hint.text}
        </p>
      )}
    </div>
  );
}
