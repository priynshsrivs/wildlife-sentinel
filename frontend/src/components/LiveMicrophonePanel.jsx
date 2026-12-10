import { useRef } from "react";
import { Mic, MicOff, AudioLines, Loader2, VolumeX } from "lucide-react";
import GlassButton from "./GlassButton";
import SectionHeader from "./SectionHeader";
import { useLiveMicrophone } from "../hooks/useLiveMicrophone";
import { prettyLabel, severityColor } from "../utils/display";

function entryTitle(entry) {
  if (entry.quiet) return "Quiet";
  if (entry.failed) return "Analysis failed";
  return prettyLabel(entry.label || "Unknown sound");
}

function entryColor(entry) {
  if (entry.quiet) return "#64748b";
  if (entry.failed) return "#f87171";
  return severityColor(entry.threat_level) || "#5eead4";
}

/** Continuous microphone listening with live spectrum and YAMNet results. */
export default function LiveMicrophonePanel({ canOperate, location, onResult }) {
  const canvasRef = useRef(null);
  const mic = useLiveMicrophone({
    location,
    enabled: canOperate,
    canvasRef,
    onResult,
  });
  const listening = mic.status === "listening";
  const latest = mic.latest;

  return (
    <section className="glass-panel live-mic" aria-label="Live microphone">
      <SectionHeader
        title="Live Acoustic Sensor"
        subtitle="Microphone → 3 s windows → YAMNet + environment head"
        icon={<AudioLines size={18} />}
        action={
          <GlassButton
            success={!listening}
            danger={listening}
            disabled={!canOperate || mic.status === "starting"}
            onClick={listening ? mic.stop : mic.start}
            icon={
              mic.status === "starting" ? (
                <Loader2 size={14} className="spin" />
              ) : listening ? (
                <MicOff size={14} />
              ) : (
                <Mic size={14} />
              )
            }
          >
            {listening ? "Stop" : mic.status === "starting" ? "Starting…" : "Start listening"}
          </GlassButton>
        }
      />

      <div className={`mic-visual ${listening ? "is-live" : ""}`}>
        <canvas ref={canvasRef} width={480} height={120} aria-hidden="true" />
        {!listening && (
          <div className="mic-idle">
            <Mic size={28} />
            <span>
              {canOperate
                ? "Press Start listening and allow microphone access"
                : "Operator or admin access is needed to stream audio"}
            </span>
          </div>
        )}
        {listening && (
          <span className="mic-live-chip">
            <i /> LIVE{mic.analyzing ? " · analyzing" : ""}
          </span>
        )}
      </div>

      <div className="mic-meter" role="meter" aria-label="Input level"
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(mic.level * 100)}>
        <span style={{ width: `${Math.round(mic.level * 100)}%` }} />
      </div>

      {mic.devices.length > 1 && (
        <label className="mic-device">
          <span>Input</span>
          <select value={mic.deviceId} onChange={(e) => mic.chooseDevice(e.target.value)}>
            {mic.devices.map((d, i) => (
              <option key={d.deviceId || i} value={d.deviceId}>
                {d.label || `Microphone ${i + 1}`}
              </option>
            ))}
          </select>
        </label>
      )}

      {mic.error && (
        <p className="inline-error" role="alert">
          {mic.error}
        </p>
      )}

      <div className="mic-result" aria-live="polite">
        {latest ? (
          <>
            <div className="mic-result-main">
              <strong style={{ color: entryColor(latest) }}>
                {latest.quiet && <VolumeX size={16} />} {entryTitle(latest)}
              </strong>
              {!latest.quiet && !latest.failed && (
                <span>
                  {Math.round((latest.confidence || 0) * 100)}% ·{" "}
                  <b style={{ color: entryColor(latest) }}>{latest.threat_level}</b>
                </span>
              )}
            </div>
            <small>
              {latest.quiet
                ? "Below the silence gate; no model call was made."
                : latest.failed
                  ? latest.message
                  : latest.persisted
                    ? "Threat window saved to the security log"
                    : "Not a threat; kept out of the log"}
            </small>
          </>
        ) : (
          <small>No audio windows analyzed yet.</small>
        )}
      </div>

      {mic.history.length > 0 && (
        <ol className="mic-history" aria-label="Recent audio windows">
          {mic.history.map((entry, i) => (
            <li key={`${entry.at.getTime()}-${i}`} title={entryTitle(entry)}>
              <i style={{ background: entryColor(entry) }} />
              <span>{entryTitle(entry)}</span>
              <time>{entry.at.toLocaleTimeString()}</time>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
