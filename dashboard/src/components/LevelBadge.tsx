import { COLOURS, isRiskLevel, SYMBOLS, TEXT_ON } from "../risk";

interface Props {
  level: string | null | undefined;
  /** Show "Not checked yet" instead of a level when there is none. */
  size?: "small" | "large";
}

/** A risk level as colour, a shape and always the word, so it reads without colour. */
export function LevelBadge({ level, size = "small" }: Props) {
  const key = isRiskLevel(level) ? level : "unknown";
  const text = isRiskLevel(level) ? level : "Not checked yet";
  return (
    <span
      className={`badge badge-${size}`}
      style={{ background: COLOURS[key], color: TEXT_ON[key] }}
      aria-label={`Risk level: ${text}`}
    >
      <span aria-hidden="true">{SYMBOLS[key]}</span> {text}
    </span>
  );
}
