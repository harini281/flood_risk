/** The always-visible marker that the screen shows a historical replay, not live data. */
export function ReplayLabel({ label, date }: { label: string; date: string }) {
  return (
    <div className="replay-label" role="status" aria-live="polite">
      <strong>{label}</strong>
      <span>
        Replay of a past flood, nothing is happening now. Showing {date}, from model estimates of the past. No alerts are sent.
      </span>
    </div>
  );
}
