import { Gauge, Ear, EarOff } from "lucide-react";
import SectionHeader from "./SectionHeader";
import { AuthorizationChip } from "./SuspicionMeter";
import { COMPUTE_MODES, cameraName, percent, prettyLabel } from "../utils/display";

/*
 * Per-node suspicion, authorization and compute policy from GET /api/suspicion.
 * `nodes` is null when the backend does not offer the endpoint yet.
 */
export default function SuspicionBoard({ nodes, cameras }) {
  return (
    <section className="glass-panel suspicion-board" aria-label="Adaptive surveillance">
      <SectionHeader
        title="Adaptive surveillance"
        subtitle="Suspicion per node and the compute each node is given"
        icon={<Gauge size={18} />}
      />
      {!nodes ? (
        <p className="board-empty">
          The suspicion engine is not reported by this backend yet. Nodes will
          appear here with their suspicion level, authorization check and
          compute policy once it is available.
        </p>
      ) : nodes.length === 0 ? (
        <p className="board-empty">No node has reported suspicion yet.</p>
      ) : (
        <div className="suspicion-rows" role="table" aria-label="Suspicion by node">
          <div className="suspicion-row suspicion-head" role="row">
            <span role="columnheader">Node</span>
            <span role="columnheader">Suspicion</span>
            <span role="columnheader">Authorization</span>
            <span role="columnheader">Audio wake</span>
            <span role="columnheader">Compute</span>
          </div>
          {nodes.map((node) => {
            const level = String(node.suspicion_level || "LOW").toUpperCase();
            const policy = String(node.policy?.level || "").toUpperCase();
            const score = Number(node.suspicion);
            return (
              <div className="suspicion-row" role="row" key={node.sensor_id}>
                <span role="cell" className="suspicion-node" title={node.sensor_id}>
                  <strong>{cameraName(node.sensor_id, cameras)}</strong>
                  {node.zone && <small>{prettyLabel(node.zone)}</small>}
                </span>
                <span role="cell" className={`suspicion-score suspicion-${level.toLowerCase()}`}>
                  <span className="score-track">
                    <span style={{ width: `${Math.max(4, Math.min(100, (Number.isFinite(score) ? score : 0) * 100))}%` }} />
                  </span>
                  <small>
                    {level} · {percent(score)}
                  </small>
                </span>
                <span role="cell">
                  {node.authorization ? (
                    <AuthorizationChip status={node.authorization.status} />
                  ) : (
                    <small className="muted">Not checked</small>
                  )}
                </span>
                <span role="cell">
                  {node.audio_wake?.awake ? (
                    <span className="wake-chip wake-on" title={node.audio_wake.trigger_label || "Awake"}>
                      <Ear size={12} /> {node.audio_wake.trigger_label || "Awake"}
                    </span>
                  ) : (
                    <span className="wake-chip">
                      <EarOff size={12} /> Listening
                    </span>
                  )}
                </span>
                <span role="cell">
                  <span
                    className={`policy-chip compute-${COMPUTE_MODES[policy]?.tone || "none"}`}
                    title={(node.policy?.rationale || []).join("; ")}
                  >
                    {COMPUTE_MODES[policy]?.label || "—"}
                    {Number.isFinite(node.policy?.fps) && <small>{node.policy.fps} fps</small>}
                  </span>
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
