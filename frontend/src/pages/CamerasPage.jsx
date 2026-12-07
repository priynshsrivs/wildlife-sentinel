import StatCard from "../components/StatCard";
import {
  Video,
  Wifi,
  Radio,
  Map as MapIcon,
  Server,
  Gauge,
  Timer,
  Activity,
  Battery,
  Upload,
  Mic,
  Camera,
} from "lucide-react";
import StatusBadge from "../components/StatusBadge";

// Upload and browser endpoints are logical inputs, not field hardware.
const VIRTUAL_INPUTS = new Set([
  "LAPTOP_WEBCAM_EDGE",
  "CAM_MANUAL_FEED",
  "CAM_VIDEO_CCTV",
  "ACOUSTIC_EDGE_SENSOR_01",
]);

const inputIcon = (id) =>
  id.includes("ACOUSTIC") ? Mic : id.includes("WEBCAM") ? Camera : Upload;

function Metric({ icon: Icon, label, value }) {
  return (
    <div className="node-metric">
      <small>{label}</small>
      <span>
        <Icon size={13} aria-hidden="true" />
        {value}
      </span>
    </div>
  );
}

function NodeCard({ camera }) {
  const reported = camera.status === "ONLINE" || camera.status === "DEGRADED";
  return (
    <article className={`glass-panel node-card node-${String(camera.status || "unknown").toLowerCase()}`}>
      <div className="node-card-top">
        <div>
          <strong>{camera.name || camera.id}</strong>
          <small className="mono">{camera.id}</small>
        </div>
        <StatusBadge status={camera.status} />
      </div>
      <div className="node-metrics">
        <Metric
          icon={Gauge}
          label="Frame rate"
          value={reported ? `${Number(camera.fps || 0).toFixed(1)} fps` : "—"}
        />
        <Metric
          icon={Timer}
          label="Inference"
          value={
            reported && camera.inference_latency_ms
              ? `${Math.round(camera.inference_latency_ms)} ms`
              : "—"
          }
        />
        <Metric
          icon={Activity}
          label="Activity"
          value={reported ? camera.activity_mode || "IDLE" : "—"}
        />
        <Metric
          icon={Video}
          label="Dropped frames"
          value={reported ? camera.dropped_frames ?? 0 : "—"}
        />
      </div>
      {(camera.battery_pct != null || camera.signal_dbm != null) && (
        <div className="node-metrics node-metrics-power">
          <Metric
            icon={Battery}
            label="Battery"
            value={camera.battery_pct == null ? "—" : `${camera.battery_pct}%`}
          />
          <Metric
            icon={Wifi}
            label="Signal"
            value={camera.signal_dbm == null ? "—" : `${camera.signal_dbm} dBm`}
          />
        </div>
      )}
      {camera.location && (
        <small className="node-location">
          {camera.location.lat.toFixed(4)}, {camera.location.lng.toFixed(4)}
          {camera.stream_configured ? " · stream provisioned" : ""}
        </small>
      )}
    </article>
  );
}

export default function CamerasPage({ cameras, geofenceRadius }) {
  const fieldNodes = cameras.filter((camera) => !VIRTUAL_INPUTS.has(camera.id));
  const inputs = cameras.filter((camera) => VIRTUAL_INPUTS.has(camera.id));
  const online = cameras.filter((c) => c.status === "ONLINE").length;
  const reporting = cameras.filter((c) =>
    ["ONLINE", "DEGRADED"].includes(c.status),
  ).length;
  return (
    <div className="cameras-page">
      <div className="dashboard-grid metrics-grid">
        <StatCard
          label="Registered nodes"
          value={cameras.length}
          icon={<Video />}
          color="#7dd3fc"
        />
        <StatCard label="Online nodes" value={online} icon={<Wifi />} />
        <StatCard
          label="Reporting telemetry"
          value={
            cameras.length ? Math.round((reporting / cameras.length) * 100) : "—"
          }
          suffix={cameras.length ? "%" : ""}
          icon={<Radio />}
        />
        <StatCard
          label="Core geofence radius"
          value={geofenceRadius}
          suffix="m"
          icon={<MapIcon />}
          color="#fbbf24"
        />
      </div>

      {cameras.length === 0 ? (
        <div className="glass-panel empty-state">
          <Server size={30} />
          <h3>No camera nodes returned by the backend</h3>
          <p>Register nodes in the backend camera configuration.</p>
        </div>
      ) : (
        <>
          {fieldNodes.length > 0 && (
            <>
              <h2 className="group-title">Field nodes</h2>
              <div className="node-grid">
                {fieldNodes.map((camera) => (
                  <NodeCard key={camera.id} camera={camera} />
                ))}
              </div>
            </>
          )}
          {inputs.length > 0 && (
            <>
              <h2 className="group-title">Ingestion inputs</h2>
              <div className="input-grid">
                {inputs.map((camera) => {
                  const Icon = inputIcon(camera.id);
                  return (
                    <div key={camera.id} className="glass-panel input-card">
                      <span className="quick-action-icon">
                        <Icon size={18} />
                      </span>
                      <span>
                        <strong>{camera.name || camera.id}</strong>
                        <small className="mono">{camera.id}</small>
                      </span>
                      <StatusBadge status={camera.status} />
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
