import { motion } from "framer-motion";
import { CheckCircle2, MapPin, X, Clock, Layers } from "lucide-react";
import AlertImage from "./AlertImage";
import GlassButton from "./GlassButton";
import SeverityBadge from "./SeverityBadge";
import SuspicionMeter, { AuthorizationChip } from "./SuspicionMeter";
import useDialogFocus from "./useDialogFocus";
import {
  absoluteTime,
  cameraName,
  prettyLabel,
  relativeTime,
  suspicionOf,
} from "../utils/display";

/** Incident summary opened from the dashboard feed. */
export default function IncidentDialog({
  alert,
  cameras,
  canOperate,
  onClose,
  onResolve,
}) {
  const dialogRef = useDialogFocus(true, onClose);
  const suspicion = suspicionOf(alert);
  const lat = alert.location?.lat ?? alert.latitude;
  const lng = alert.location?.lng ?? alert.longitude;
  return (
    <motion.div
      className="modal-backdrop"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.section
        ref={dialogRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="incident-title"
        className="glass-panel incident-dialog"
        initial={{ scale: 0.97, y: 10 }}
        animate={{ scale: 1, y: 0 }}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="incident-dialog-media">
          {alert.image_url ? (
            <AlertImage path={alert.image_url} alt="Incident evidence" />
          ) : (
            <div className="telemetry-placeholder">
              <Layers size={28} />
              <span>{alert.modality || "Sensor"} event, no image evidence</span>
            </div>
          )}
          <SeverityBadge level={alert.threat_level} resolved={alert.resolved} />
          <button
            className="dialog-close incident-dialog-close"
            onClick={onClose}
            aria-label="Close incident details"
          >
            <X size={18} />
          </button>
        </div>
        <div className="incident-dialog-body">
          <span className="eyebrow">INCIDENT DETAILS</span>
          <h2 id="incident-title">{cameraName(alert.camera_id || alert.cam, cameras)}</h2>
          <div className="incident-dialog-meta">
            <span className="mono">{alert.camera_id || alert.cam || "Unknown"}</span>
            <span>
              <Clock size={13} /> {relativeTime(alert.timestamp)} · {absoluteTime(alert.timestamp)}
            </span>
            {Number.isFinite(lat) && Number.isFinite(lng) && (
              <span>
                <MapPin size={13} /> {lat.toFixed(4)}, {lng.toFixed(4)}
              </span>
            )}
          </div>

          <div className="incident-dialog-facts">
            <div>
              <small>Threat level</small>
              <strong>{alert.threat_level || "MONITORED"}</strong>
            </div>
            <div>
              <small>Suspicion</small>
              <SuspicionMeter alert={alert} />
            </div>
            <div>
              <small>Modality</small>
              <strong>{alert.modality || "Unknown"}</strong>
            </div>
            <div>
              <small>Authorization</small>
              {alert.authorization_status ? (
                <AuthorizationChip status={alert.authorization_status} />
              ) : (
                <strong className="muted">Not checked</strong>
              )}
            </div>
          </div>

          {suspicion.reasons.length > 0 && (
            <ul className="suspicion-reasons">
              {suspicion.reasons.map((reason, index) => (
                <li key={index}>{reason}</li>
              ))}
            </ul>
          )}

          {alert.detections?.length > 0 && (
            <>
              <h3>Detections</h3>
              <div className="confidence-list">
                {alert.detections.map((detection, index) => {
                  const confidence = Number(detection.confidence) || 0;
                  return (
                    <div key={index} className="confidence-row">
                      <span>
                        {prettyLabel(detection.label)}
                        {detection.kind && <small>{detection.kind}</small>}
                      </span>
                      <span className="score-track">
                        <span style={{ width: `${Math.round(confidence * 100)}%` }} />
                      </span>
                      <strong>{Math.round(confidence * 100)}%</strong>
                    </div>
                  );
                })}
              </div>
            </>
          )}

          {!alert.resolved && (
            <GlassButton
              success
              style={{ width: "100%", marginTop: 20 }}
              disabled={!canOperate}
              title={canOperate ? undefined : "Operator or admin access needed"}
              onClick={async () => {
                if (await onResolve(alert.id)) onClose();
              }}
              icon={<CheckCircle2 size={15} />}
            >
              Intercept & Resolve
            </GlassButton>
          )}
        </div>
      </motion.section>
    </motion.div>
  );
}
