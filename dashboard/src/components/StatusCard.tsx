// The large status card above a place's chart: "Warning on Fri 25 Dec" and what the
// forecast found, in plain words. Colour always comes with the level's symbol and name.
import { useState } from "react";
import { COLOURS, isRiskLevel, SYMBOLS, TEXT_ON } from "../risk";
import { isUrgent, statusLine, statusTitle } from "../warnings";
import { ChecklistDialog } from "./ChecklistDialog";

export function StatusCard({
  level,
  day,
  sample = false,
}: {
  level: string;
  day: { date: string; p2: number; p5: number; p20: number };
  sample?: boolean;
}) {
  const [open, setOpen] = useState(false);
  if (!isRiskLevel(level) || level === "Low") return null;
  return (
    <section
      className={`status-card${isUrgent(level) ? " status-urgent" : ""}`}
      style={{ ["--level-colour" as string]: COLOURS[level], ["--level-text" as string]: TEXT_ON[level] }}
      aria-label={`${statusTitle(level, day.date)}${sample ? " (sample)" : ""}`}
    >
      <span className="status-icon" aria-hidden="true">
        {SYMBOLS[level]}
      </span>
      <div>
        <p className="status-title">
          {sample && <span className="sample-tag">Sample: </span>}
          {statusTitle(level, day.date)}
        </p>
        <p>{statusLine(level, day)}</p>
      </div>
      <button type="button" className="button warning-action" onClick={() => setOpen(true)}>
        What to do
      </button>
      {open && <ChecklistDialog level={level} onClose={() => setOpen(false)} />}
    </section>
  );
}
