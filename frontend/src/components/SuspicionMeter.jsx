import { ShieldCheck, ShieldAlert, ShieldQuestion, Users } from "lucide-react";
import {
  AUTHORIZATION_LABELS,
  SUSPICION_LEVELS,
  suspicionOf,
} from "../utils/display";

/** Four-step suspicion gauge. Says when the level is derived, not reported. */
export default function SuspicionMeter({
  alert,
  compact = false,
  reportedOnly = false,
}) {
  const { level, score, reported } = suspicionOf(alert);
  // Lists already show the threat level, so a derived copy would only repeat it.
  if (reportedOnly && !reported) return null;
  const step = SUSPICION_LEVELS.indexOf(level);
  const title = reported
    ? `Suspicion ${level}${score != null ? ` (${Math.round(score * 100)}%)` : ""}`
    : `Suspicion ${level}, derived from the threat level`;
  return (
    <span
      className={`suspicion-meter suspicion-${level.toLowerCase()}${compact ? " suspicion-compact" : ""}`}
      title={title}
      aria-label={title}
      role="img"
    >
      <span className="suspicion-bars" aria-hidden="true">
        {SUSPICION_LEVELS.map((name, index) => (
          <span key={name} className={index <= step ? "on" : ""} />
        ))}
      </span>
      {!compact && (
        <span className="suspicion-text">
          {level}
          {score != null && <small>{Math.round(score * 100)}%</small>}
          {!reported && <small className="suspicion-derived">derived</small>}
        </span>
      )}
    </span>
  );
}

export function AuthorizationChip({ status }) {
  const key = String(status || "").toUpperCase();
  if (!AUTHORIZATION_LABELS[key]) return null;
  const Icon =
    key === "AUTHORIZED"
      ? ShieldCheck
      : key === "UNAUTHORIZED"
        ? ShieldAlert
        : key === "NO_HUMANS"
          ? Users
          : ShieldQuestion;
  return (
    <span className={`auth-chip auth-${key.toLowerCase()}`}>
      <Icon size={12} aria-hidden="true" />
      {AUTHORIZATION_LABELS[key]}
    </span>
  );
}
