import { useEffect, useState } from "react";
import { GitMerge, Eye, AudioLines, Clock3 } from "lucide-react";
import SectionHeader from "./SectionHeader";
import { API_BASE, apiFetch } from "../api/client";
import { prettyLabel, severityColor } from "../utils/display";

const OUTCOME_TEXT = {
  PAIRED: "Vision and audio paired",
  VISION_ONLY: "Vision only · audio absent",
  AUDIO_ONLY: "Audio only · vision absent",
  LATE: "Arrived after the lateness bound",
};

function Side({ icon, title, side }) {
  return (
    <div className={`fusion-side ${side ? "" : "is-missing"}`}>
      <span className="fusion-side-icon">{icon}</span>
      <div>
        <small>{title}</small>
        <strong>{side ? prettyLabel(side.label || "—") : "Missing"}</strong>
        {side && (
          <em style={{ color: severityColor(side.risk_level) }}>
            {side.risk_level}
            {side.confidence != null && ` · ${Math.round(side.confidence * 100)}%`}
          </em>
        )}
      </div>
    </div>
  );
}

/**
 * Event-time association outcomes (vision + audio at the same site within the
 * fusion window). Polls the backend so outcomes from every client appear.
 */
export default function FusionPanel({ refreshKey = 0 }) {
  const [state, setState] = useState(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const response = await apiFetch(`${API_BASE}/fusion/recent?limit=6`);
        if (!response.ok) throw new Error("unavailable");
        const data = await response.json();
        if (active) {
          setState(data);
          setUnavailable(false);
        }
      } catch {
        if (active) setUnavailable(true);
      }
    }
    load();
    const timer = setInterval(load, 4000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [refreshKey]);

  const latest = state?.outcomes?.[0];

  return (
    <section className="glass-panel fusion-panel" aria-label="Multimodal fusion">
      <SectionHeader
        title="Multimodal Fusion"
        subtitle={
          state
            ? `Pairs vision and audio within ${state.window_seconds}s at the same site; ${state.allowed_lateness_seconds}s lateness bound`
            : "Event-time association of camera and microphone"
        }
        icon={<GitMerge size={18} />}
      />
      {unavailable && <p className="muted">Fusion telemetry is unavailable on this backend.</p>}
      {latest ? (
        <>
          <div className="fusion-hero" style={{ "--risk": severityColor(latest.combined_risk) }}>
            <span>Combined risk</span>
            <strong>{latest.combined_risk}</strong>
            <small>
              {OUTCOME_TEXT[latest.outcome] || latest.outcome}
              {latest.time_offset_s != null && ` · Δt ${latest.time_offset_s}s`}
              {latest.degraded && " · degraded"}
            </small>
          </div>
          <div className="fusion-sides">
            <Side icon={<Eye size={16} />} title="Vision" side={latest.vision} />
            <Side icon={<AudioLines size={16} />} title="Audio" side={latest.audio} />
          </div>
          {latest.fused_alert_id && (
            <p className="fusion-escalated">Escalated to a fused incident in the security log.</p>
          )}
          <ol className="fusion-history">
            {state.outcomes.slice(1, 6).map((o, i) => (
              <li key={`${o.decided_at}-${i}`}>
                <i style={{ background: severityColor(o.combined_risk) }} />
                <span>{OUTCOME_TEXT[o.outcome] || o.outcome}</span>
                <b>{o.combined_risk}</b>
              </li>
            ))}
          </ol>
        </>
      ) : (
        !unavailable && (
          <div className="fusion-empty">
            <Clock3 size={22} />
            <span>
              Run the webcam and the microphone together. Observations at the
              same site pair here; unmatched ones close as single-modality.
            </span>
            {state?.pending?.length > 0 && (
              <small>{state.pending.length} observation(s) waiting for a partner</small>
            )}
          </div>
        )
      )}
    </section>
  );
}
