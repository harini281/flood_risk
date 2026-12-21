import { ageLabel, isStale, localTime, STALE_AFTER_HOURS } from "../risk";

interface Props {
  computedAt: string | null | undefined;
  /** For tests; defaults to the current time. */
  now?: Date;
}

/** A clear notice when the risk data is missing or over 12 hours old; nothing otherwise. */
export function StaleNotice({ computedAt, now = new Date() }: Props) {
  if (!isStale(computedAt, now)) return null;
  return (
    <div className="notice notice-warning" role="status">
      <strong>Data may be stale.</strong>{" "}
      {computedAt
        ? `The last forecast check was ${ageLabel(computedAt, now)} (${localTime(computedAt)}), more than ${STALE_AFTER_HOURS} hours ago. The risk may have changed since.`
        : "This place has not been checked yet, so there is no current risk level."}
    </div>
  );
}
