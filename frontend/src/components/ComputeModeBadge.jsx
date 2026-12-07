import { Cpu } from "lucide-react";
import { COMPUTE_MODES } from "../utils/display";

/** Adaptive compute policy level reported by GET /health (compute_mode). */
export default function ComputeModeBadge({ mode, reason, variant = "pill" }) {
  const key = String(mode || "").toUpperCase();
  const info = COMPUTE_MODES[key];
  const label = info ? info.label : "Not reported";
  const tone = info ? info.tone : "none";
  const detail = reason || info?.detail || "The backend does not report a compute mode yet.";
  if (variant === "panel")
    return (
      <div className={`compute-panel compute-${tone}`}>
        <div className="compute-panel-top">
          <Cpu size={14} aria-hidden="true" />
          <span>Compute mode</span>
        </div>
        <strong>{label}</strong>
        <small>{detail}</small>
        <div className="compute-steps" aria-hidden="true">
          {Object.keys(COMPUTE_MODES).map((name) => (
            <span
              key={name}
              className={name === key ? "on" : ""}
              title={COMPUTE_MODES[name].label}
            />
          ))}
        </div>
      </div>
    );
  return (
    <span
      className={`compute-pill compute-${tone}`}
      title={`Compute mode: ${label}. ${detail}`}
    >
      <Cpu size={13} aria-hidden="true" />
      <span>{info ? label.toUpperCase() : "COMPUTE N/A"}</span>
    </span>
  );
}
