// "What to do": the fixed checklist for a level, in a dialog. Marked as a draft until an
// expert has reviewed it. Focus moves into the dialog and back to the button on close.
import { useEffect, useRef } from "react";
import { fetchChecklist } from "../api";
import { OFFICIAL_WARNINGS, SYMBOLS, isRiskLevel } from "../risk";
import { useAsync } from "../useAsync";

export function ChecklistDialog({ level, onClose }: { level: string; onClose: () => void }) {
  const [state] = useAsync(fetchChecklist, []);
  const heading = useRef<HTMLHeadingElement>(null);
  const opener = useRef<Element | null>(typeof document !== "undefined" ? document.activeElement : null);
  const lvl = isRiskLevel(level) ? level : "Elevated";

  useEffect(() => {
    heading.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const back = opener.current;
    return () => {
      window.removeEventListener("keydown", onKey);
      if (back instanceof HTMLElement) back.focus();
    };
  }, [onClose]);

  return (
    <div className="dialog-backdrop" onClick={onClose}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="checklist-heading" onClick={(e) => e.stopPropagation()}>
        <h2 id="checklist-heading" tabIndex={-1} ref={heading}>
          <span aria-hidden="true">{SYMBOLS[lvl]}</span> What to do at {lvl}
        </h2>
        {state.status === "loading" && <p>Loading the checklist…</p>}
        {state.status === "error" && <p role="alert">The checklist could not be loaded. {state.error}</p>}
        {state.status === "ready" && (
          <>
            {!state.data.reviewed_by && (
              <p className="notice notice-warning">
                Draft: this checklist has not yet been reviewed by a disaster-management expert.
              </p>
            )}
            <ul className="checklist">
              {(state.data.levels[lvl] ?? []).map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ul>
          </>
        )}
        <p className="official-line">
          <strong>{OFFICIAL_WARNINGS}.</strong> They come first.
        </p>
        <button type="button" className="button" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}
