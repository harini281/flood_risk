/** The always-visible marker that the screen shows a historical replay, not live data. */
export function ReplayLabel({ label, date }: { label: string; date: string }) {
  return (
    <div className="replay-label" role="status" aria-live="polite">
      <strong>{label}</strong>
      <span>
        Showing {date}. Model estimates of the past, not today's forecast. No alerts are sent.
      </span>
    </div>
  );
}
