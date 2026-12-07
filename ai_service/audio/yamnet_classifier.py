"""One YAMNet interface; no heuristic fallback or implicit network downloads."""

import csv
import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
import numpy as np
from fastapi import HTTPException
from sentinel_config import YAMNET_MODEL_PATH, FUSION_CONFIDENCE_THRESHOLD

log = logging.getLogger(__name__)
LABEL_RISKS = {
    "Gunshot, gunfire": "CRITICAL",
    "Explosion": "CRITICAL",
    "Chainsaw": "HIGH",
    "Sawing": "HIGH",
    "Vehicle": "HIGH",
    "Engine": "HIGH",
    "Speech": "MEDIUM",
    "Animal": "MONITORED",
    "Bird": "MONITORED",
    "Wild animals": "MONITORED",
    "Wind": "LOW",
    "Rain": "LOW",
    "Rustling leaves": "LOW",
    "Silence": "LOW",
}


@dataclass(frozen=True)
class AudioPrediction:
    label: str
    confidence: float
    risk_level: str
    model_version: str

    def to_dict(self):
        return asdict(self)


class AudioClassifier:
    def __init__(self):
        self.model = None
        self.names = []
        self.version = "unavailable"
        self.environment_head = None
        self.lock = threading.Lock()

    def initialize(self):
        try:
            if (
                not YAMNET_MODEL_PATH
                or not Path(YAMNET_MODEL_PATH, "saved_model.pb").is_file()
            ):
                raise FileNotFoundError("Configure an extracted YAMNET_MODEL_PATH")
            import tensorflow as tf
            import hashlib

            self.model = tf.saved_model.load(YAMNET_MODEL_PATH)
            path = self.model.class_map_path().numpy().decode("utf-8")
            with open(path, encoding="utf-8") as f:
                self.names = [row["display_name"] for row in csv.DictReader(f)]
            with open(Path(YAMNET_MODEL_PATH, "saved_model.pb"), "rb") as f:
                backbone_hash = hashlib.file_digest(f, "sha256").hexdigest()
            self.version = "yamnet-" + backbone_hash[:16]
            self.environment_head = None
            try:
                from ai_service.audio.environment_head import EnvironmentHead

                self.environment_head = EnvironmentHead(backbone_hash)
                self.version += "-env-" + self.environment_head.version
            except (OSError, ValueError, KeyError):
                # A custom backbone can still run, but cannot use mismatched weights.
                log.warning("environment_head_unavailable_or_incompatible", exc_info=True)
            log.info("audio_model_ready model=%s", self.version)
        except Exception:
            self.model = None
            log.exception("audio_initialization_failed")

    def predict(self, waveform):
        if self.model is None:
            raise HTTPException(503, "MODEL_ERROR: audio model unavailable")
        try:
            with self.lock:
                scores, embeddings, _ = self.model(waveform)
                frames = scores.numpy()
                values = np.max(frames, axis=0)
            if (
                frames.ndim != 2
                or values.shape != (len(self.names),)
                or not np.isfinite(frames).all()
                or np.min(frames) < 0
                or np.max(frames) > 1
            ):
                raise ValueError("Invalid model output")
            from ai_service.risk_engine import PRIORITY

            # Compare evidence in the same time window; clip-wide silence or rain
            # must not erase an actual event in another window, nor may a weak
            # hazardous score outrank a much stronger benign score by severity alone.
            strongest = np.max(frames, axis=1)
            candidates = []
            for i, name in enumerate(self.names):
                if name not in LABEL_RISKS:
                    continue
                competitive = (frames[:, i] >= FUSION_CONFIDENCE_THRESHOLD) & (
                    frames[:, i] >= strongest * (0.0 if name == "Gunshot, gunfire" else 0.8)
                )
                if np.any(competitive):
                    candidates.append((name, float(np.max(frames[competitive, i])), LABEL_RISKS[name]))
            if candidates:
                label, confidence, risk = max(
                    candidates, key=lambda p: (PRIORITY[p[2]], p[1])
                )
            else:
                index = int(np.argmax(values))
                label, confidence, risk = (
                    self.names[index],
                    float(values[index]),
                    "UNKNOWN",
                )
            if self.environment_head is not None and embeddings is not None:
                env_label, env_confidence = self.environment_head.predict(embeddings.numpy())
                by_name = dict(zip(self.names, values))
                # Never let the six-class head veto gunfire evidence. It was not
                # trained on gunshots. Strong explosions retain the same protection.
                protected = (by_name.get("Gunshot, gunfire", 0) >= FUSION_CONFIDENCE_THRESHOLD
                             or by_name.get("Explosion", 0) >= 0.85)
                compatible = label in {
                    "Vehicle", "Engine", "Chainsaw", "Sawing", "Rain", "Wind",
                    "Bird", "Animal", "Wild animals", "Explosion", "Silence",
                    "Wind noise (microphone)", "Rain on surface", "Water", "Ocean",
                } or (risk == "UNKNOWN" and env_label in {"Chainsaw", "Engine", "Sawing"})
                # Require some original model support before recovering a weak
                # machine/tool event. Benign corrections use the learned features.
                supported = env_label in {"Wind", "Rain", "Bird"} or by_name.get(env_label, 0) >= 0.1
                if (not protected and compatible and supported
                        and env_confidence >= self.environment_head.minimum_probability):
                    label, confidence, risk = env_label, env_confidence, LABEL_RISKS[env_label]
            return AudioPrediction(label, confidence, risk, self.version)
        except Exception:
            log.exception("audio_inference_failed model=%s", self.version)
            raise HTTPException(503, "MODEL_ERROR: audio inference failed") from None


classifier = AudioClassifier()


def predict_yamnet_threat(audio_path):
    from backend.media import decode_audio

    result = classifier.predict(decode_audio(Path(audio_path).read_bytes()))
    return result.label, result.confidence, result.risk_level
