// Shared display helpers so every page names nodes, levels and times the same way.

export const SEVERITY_COLORS = {
  CRITICAL: "#f87171",
  HIGH: "#fbbf24",
  MEDIUM: "#fcd34d",
  MONITORED: "#7dd3fc",
  LOW: "#86efac",
};

export function severityColor(level) {
  return SEVERITY_COLORS[String(level || "").toUpperCase()] || "#94a3b8";
}

/** Human name for a node id, from the backend's /api/cameras list. */
export function cameraName(id, cameras = []) {
  if (!id) return "Unknown node";
  return cameras.find((camera) => camera.id === id)?.name || id;
}

export function prettyLabel(label) {
  if (!label) return "";
  const text = String(label).replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function percent(value) {
  return Number.isFinite(value) ? `${Math.round(value * 100)}%` : "—";
}

export function relativeTime(timestamp, now = Date.now()) {
  if (!timestamp) return "Time unavailable";
  const then = new Date(timestamp).getTime();
  if (!Number.isFinite(then)) return "Time unavailable";
  const seconds = Math.round((now - then) / 1000);
  if (seconds < 45) return "Just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(timestamp).toLocaleDateString();
}

export function absoluteTime(timestamp) {
  return timestamp ? new Date(timestamp).toLocaleString() : "Time unavailable";
}

/*
 * Suspicion is reported by the backend on live alerts (suspicion_level,
 * suspicion_score). Stored alerts don't carry it, so the UI falls back to
 * the threat level and says so instead of inventing a score.
 */
const THREAT_TO_SUSPICION = {
  CRITICAL: "CRITICAL",
  HIGH: "HIGH",
  MEDIUM: "MEDIUM",
  MONITORED: "LOW",
  LOW: "LOW",
};
export const SUSPICION_LEVELS = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];

export function suspicionOf(alert = {}) {
  const reported = String(alert.suspicion_level || "").toUpperCase();
  if (SUSPICION_LEVELS.includes(reported)) {
    return {
      level: reported,
      score: Number.isFinite(alert.suspicion_score)
        ? alert.suspicion_score
        : null,
      reasons: Array.isArray(alert.suspicion_reasons)
        ? alert.suspicion_reasons
        : [],
      reported: true,
    };
  }
  return {
    level:
      THREAT_TO_SUSPICION[String(alert.threat_level || "").toUpperCase()] ||
      "LOW",
    score: null,
    reasons: [],
    reported: false,
  };
}

export const AUTHORIZATION_LABELS = {
  NO_HUMANS: "No people",
  AUTHORIZED: "Authorized",
  PARTIAL: "Partly authorized",
  UNAUTHORIZED: "Unauthorized",
};

/* Compute policy levels from the adaptive governor, lowest cost first. */
export const COMPUTE_MODES = {
  SKIP: { label: "Skip", detail: "Vision paused, sensors idle", tone: "calm" },
  SCAN: { label: "Scan", detail: "Light model, low frame rate", tone: "calm" },
  WATCH: { label: "Watch", detail: "Full model on suspicious nodes", tone: "warn" },
  ESCALATE: { label: "Escalate", detail: "Maximum model and frame rate", tone: "alert" },
};
