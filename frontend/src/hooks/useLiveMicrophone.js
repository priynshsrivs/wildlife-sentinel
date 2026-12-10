import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, apiFetch, responseError } from "../api/client";
import {
  concatChunks,
  encodeWav,
  microphoneErrorMessage,
  resample,
  rms,
} from "../utils/wav";

const TARGET_RATE = 16000; // YAMNet input rate
const SILENCE_RMS = 0.004; // about -48 dBFS: skip the model for a quiet room

// Inline AudioWorklet: forwards each 128-sample render quantum to the page.
const WORKLET = `
class SentinelTap extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (channel) this.port.postMessage(channel.slice(0));
    return true;
  }
}
registerProcessor("sentinel-tap", SentinelTap);
`;

/**
 * Live microphone listening: captures raw audio, cuts it into fixed windows,
 * encodes each as a 16 kHz mono WAV and sends it to the backend audio
 * classifier. Quiet windows are reported locally without a model call.
 */
export function useLiveMicrophone({
  location,
  windowSeconds = 3,
  enabled = true,
  canvasRef,
  onResult,
} = {}) {
  const [status, setStatus] = useState("idle"); // idle | starting | listening | error
  const [error, setError] = useState("");
  const [level, setLevel] = useState(0);
  const [devices, setDevices] = useState([]);
  const [deviceId, setDeviceId] = useState("");
  const [latest, setLatest] = useState(null);
  const [history, setHistory] = useState([]);
  const [analyzing, setAnalyzing] = useState(false);

  const resources = useRef(null);
  const deviceIdRef = useRef("");
  const busy = useRef(false);
  const locationRef = useRef(location);
  const onResultRef = useRef(onResult);
  useEffect(() => {
    locationRef.current = location;
    onResultRef.current = onResult;
  });

  const record = useCallback((entry) => {
    setLatest(entry);
    setHistory((prev) => [entry, ...prev].slice(0, 12));
  }, []);

  const classify = useCallback(
    async (samples, sampleRate) => {
      const level16 = rms(samples);
      const at = new Date();
      if (level16 < SILENCE_RMS) {
        record({ at, quiet: true, level: level16 });
        return;
      }
      if (busy.current) return; // drop the window rather than queue a backlog
      busy.current = true;
      setAnalyzing(true);
      try {
        const pcm = resample(samples, sampleRate, TARGET_RATE);
        const blob = new Blob([encodeWav(pcm, TARGET_RATE)], { type: "audio/wav" });
        const form = new FormData();
        form.append("audio", blob, "live-microphone.wav");
        form.append("camera_id", "BROWSER_MICROPHONE");
        form.append("persist_mode", "threats");
        const where = locationRef.current;
        if (where) {
          form.append("latitude", where.lat);
          form.append("longitude", where.lng);
        }
        const response = await apiFetch(`${API_BASE}/detect/audio`, {
          method: "POST",
          body: form,
          timeoutMs: 30000,
        });
        if (!response.ok)
          throw new Error(await responseError(response, "Audio analysis failed"));
        const result = await response.json();
        const entry = { at, level: level16, ...result };
        record(entry);
        onResultRef.current?.(entry);
        setError("");
      } catch (failure) {
        if (failure.name === "AbortError") return;
        setError(failure.message || "Audio analysis failed");
        record({ at, failed: true, level: level16, message: failure.message });
      } finally {
        busy.current = false;
        setAnalyzing(false);
      }
    },
    [record],
  );

  const stop = useCallback(() => {
    const r = resources.current;
    resources.current = null;
    if (r) {
      cancelAnimationFrame(r.frame);
      clearInterval(r.levelTimer);
      try {
        r.node?.disconnect();
        r.source?.disconnect();
      } catch {
        /* already disconnected */
      }
      r.stream?.getTracks().forEach((track) => track.stop());
      r.context?.close().catch(() => {});
    }
    setLevel(0);
    setStatus("idle");
  }, []);

  const start = useCallback(async () => {
    if (resources.current || !enabled) return;
    setError("");
    setStatus("starting");
    try {
      if (!window.isSecureContext)
        throw Object.assign(new Error("insecure"), { name: "InsecureContext" });
      if (!navigator.mediaDevices?.getUserMedia)
        throw new Error("This browser does not support microphone capture.");
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          deviceId: deviceIdRef.current
            ? { exact: deviceIdRef.current }
            : undefined,
          channelCount: 1,
          // Raw field sound: processing tuned for voice calls hides gunshots
          // and engines, so switch it off.
          echoCancellation: false,
          noiseSuppression: false,
          autoGainControl: false,
        },
        video: false,
      });
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const context = new AudioCtx();
      if (context.state === "suspended") await context.resume();
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      analyser.fftSize = 512;
      analyser.smoothingTimeConstant = 0.75;
      source.connect(analyser);

      const chunks = [];
      let collected = 0;
      const windowSize = Math.round(context.sampleRate * windowSeconds);
      const push = (block) => {
        chunks.push(block);
        collected += block.length;
        if (collected >= windowSize) {
          const all = concatChunks(chunks.splice(0));
          collected = 0;
          classify(all.subarray(0, windowSize), context.sampleRate);
        }
      };

      let node;
      if (context.audioWorklet) {
        const url = URL.createObjectURL(
          new Blob([WORKLET], { type: "application/javascript" }),
        );
        try {
          await context.audioWorklet.addModule(url);
        } finally {
          URL.revokeObjectURL(url);
        }
        node = new AudioWorkletNode(context, "sentinel-tap");
        node.port.onmessage = (event) => push(event.data);
        source.connect(node);
        // Keep the graph pulling without playing the microphone aloud.
        const mute = context.createGain();
        mute.gain.value = 0;
        node.connect(mute).connect(context.destination);
      } else {
        node = context.createScriptProcessor(4096, 1, 1);
        node.onaudioprocess = (event) =>
          push(new Float32Array(event.inputBuffer.getChannelData(0)));
        source.connect(node);
        node.connect(context.destination);
      }

      const freq = new Uint8Array(analyser.frequencyBinCount);
      const wave = new Float32Array(analyser.fftSize);
      const draw = () => {
        const canvas = canvasRef?.current;
        if (canvas) {
          analyser.getByteFrequencyData(freq);
          const ctx = canvas.getContext("2d");
          const { width, height } = canvas;
          ctx.clearRect(0, 0, width, height);
          const bars = 48;
          const step = Math.floor(freq.length / bars);
          const barWidth = width / bars;
          for (let i = 0; i < bars; i++) {
            const value = freq[i * step] / 255;
            const h = Math.max(2, value * height);
            const gradient = ctx.createLinearGradient(0, height - h, 0, height);
            gradient.addColorStop(0, value > 0.7 ? "#f97316" : "#5eead4");
            gradient.addColorStop(1, "rgba(74,222,128,0.25)");
            ctx.fillStyle = gradient;
            ctx.fillRect(i * barWidth + 1, height - h, barWidth - 2, h);
          }
        }
        if (resources.current) resources.current.frame = requestAnimationFrame(draw);
      };
      const levelTimer = setInterval(() => {
        analyser.getFloatTimeDomainData(wave);
        setLevel(Math.min(1, rms(wave) * 4));
      }, 120);

      resources.current = { stream, context, source, node, levelTimer, frame: 0 };
      resources.current.frame = requestAnimationFrame(draw);
      stream.getAudioTracks()[0]?.addEventListener("ended", () => {
        setError("The microphone was disconnected.");
        stop();
        setStatus("error");
      });
      setStatus("listening");

      const all = await navigator.mediaDevices.enumerateDevices();
      const inputs = all.filter((d) => d.kind === "audioinput");
      setDevices(inputs);
      const active = stream.getAudioTracks()[0]?.getSettings?.().deviceId;
      if (active) {
        deviceIdRef.current = active;
        setDeviceId(active);
      }
    } catch (failure) {
      stop();
      setError(microphoneErrorMessage(failure));
      setStatus("error");
    }
  }, [canvasRef, classify, enabled, stop, windowSeconds]);

  const startRef = useRef(null);
  useEffect(() => {
    startRef.current = start;
  }, [start]);

  // Switching device while listening restarts capture on the new input.
  const chooseDevice = useCallback(
    (id) => {
      deviceIdRef.current = id;
      setDeviceId(id);
      if (resources.current) {
        stop();
        setTimeout(() => startRef.current?.(), 0);
      }
    },
    [stop],
  );
  useEffect(() => stop, [stop]);

  return {
    status,
    error,
    level,
    devices,
    deviceId,
    chooseDevice,
    latest,
    history,
    analyzing,
    start,
    stop,
  };
}
