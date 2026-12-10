"""Event-time association of vision and audio observations.

The manuscript (Sec. IV-A) notes that real deployments need "an explicit
event-time association policy, bounded lateness, and a recorded outcome when
one modality is absent". This module is that policy.

* Observations are grouped by *site*: a ~110 m lat/lon cell, so a webcam and a
  microphone at the same place pair even though their sensor IDs differ.
* An observation pairs with the nearest-in-time unmatched observation of the
  other modality at the same site when ``|t_v - t_a| <= window_s``. The pair is
  fused with the ordinal policy in :mod:`ai_service.risk_engine`.
* A watermark ``W = max_event_time - allowed_lateness_s`` advances with the
  newest event time seen. An unmatched observation older than
  ``W - window_s`` can no longer find a partner and is closed as
  ``VISION_ONLY`` / ``AUDIO_ONLY`` with the missing modality recorded; fusion
  then runs with the absent side marked ``UNAVAILABLE`` so missing evidence
  never becomes LOW.
* An observation that arrives with an event time already behind the watermark
  is recorded as ``LATE`` and fused on its own instead of being silently
  dropped.

Ordering by arrival is never assumed: the same outcomes result whichever
modality's message reaches the server first.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import threading
import time
from typing import Literal
from uuid import uuid4

from ai_service.risk_engine import calculate_combined_risk

Modality = Literal["vision", "audio"]
Outcome = Literal["PAIRED", "VISION_ONLY", "AUDIO_ONLY", "LATE"]


@dataclass
class Observation:
    modality: Modality
    observed_at: float  # event time, epoch seconds
    risk_level: str
    confidence: float | None
    latitude: float
    longitude: float
    sensor_id: str = ""
    label: str | None = None
    detections: list[dict] = field(default_factory=list)
    model_version: str | None = None
    provenance: str = "model"
    obs_id: str = field(default_factory=lambda: uuid4().hex[:12])

    @property
    def site(self) -> tuple[float, float]:
        return round(self.latitude, 3), round(self.longitude, 3)

    def as_risk_input(self) -> dict:
        return {
            "risk_level": self.risk_level,
            "confidence": self.confidence,
            "label": self.label,
            "detections": self.detections,
        }

    def summary(self) -> dict:
        return {
            "obs_id": self.obs_id,
            "modality": self.modality,
            "sensor_id": self.sensor_id,
            "observed_at": self.observed_at,
            "risk_level": self.risk_level,
            "confidence": self.confidence,
            "label": self.label,
            "detections": self.detections,
            "model_version": self.model_version,
            "provenance": self.provenance,
        }


@dataclass
class FusionOutcome:
    outcome: Outcome
    site: tuple[float, float]
    fusion: dict
    vision: dict | None
    audio: dict | None
    missing_modality: Modality | None
    time_offset_s: float | None
    decided_at: float

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome,
            "site": list(self.site),
            "combined_risk": self.fusion["combined_risk"],
            "degraded": self.fusion["degraded"],
            "fusion": self.fusion,
            "vision": self.vision,
            "audio": self.audio,
            "missing_modality": self.missing_modality,
            "time_offset_s": self.time_offset_s,
            "decided_at": self.decided_at,
        }


_ABSENT = {"risk_level": "UNAVAILABLE", "confidence": None, "label": None}


class EventAssociator:
    def __init__(
        self,
        window_s: float = 6.0,
        allowed_lateness_s: float = 4.0,
        history: int = 200,
        clock=time.time,
    ):
        if window_s <= 0 or allowed_lateness_s < 0:
            raise ValueError("window must be positive and lateness non-negative")
        self.window_s = window_s
        self.allowed_lateness_s = allowed_lateness_s
        self.clock = clock
        self._open: list[Observation] = []
        self._max_event_time = float("-inf")
        self._lock = threading.Lock()
        self.outcomes: deque[FusionOutcome] = deque(maxlen=history)

    @property
    def watermark(self) -> float:
        return self._max_event_time - self.allowed_lateness_s

    def _fuse(self, vision: Observation | None, audio: Observation | None, outcome: Outcome, missing=None):
        fusion = calculate_combined_risk(
            vision.as_risk_input() if vision else dict(_ABSENT),
            audio.as_risk_input() if audio else dict(_ABSENT),
        )
        offset = (
            round(abs(vision.observed_at - audio.observed_at), 3)
            if vision and audio
            else None
        )
        site = (vision or audio).site
        result = FusionOutcome(
            outcome=outcome,
            site=site,
            fusion=fusion,
            vision=vision.summary() if vision else None,
            audio=audio.summary() if audio else None,
            missing_modality=missing,
            time_offset_s=offset,
            decided_at=self.clock(),
        )
        self.outcomes.append(result)
        return result

    def _close_expired(self) -> list[FusionOutcome]:
        horizon = self.watermark - self.window_s
        closed, keep = [], []
        for obs in self._open:
            if obs.observed_at < horizon:
                if obs.modality == "vision":
                    closed.append(self._fuse(obs, None, "VISION_ONLY", "audio"))
                else:
                    closed.append(self._fuse(None, obs, "AUDIO_ONLY", "vision"))
            else:
                keep.append(obs)
        self._open = keep
        return closed

    def observe(self, obs: Observation) -> list[FusionOutcome]:
        """Add one observation; return every outcome it decided (possibly none)."""
        if obs.modality not in ("vision", "audio"):
            raise ValueError("modality must be vision or audio")
        with self._lock:
            if obs.observed_at < self.watermark - self.window_s:
                late = (
                    self._fuse(obs, None, "LATE", "audio")
                    if obs.modality == "vision"
                    else self._fuse(None, obs, "LATE", "vision")
                )
                return [late, *self._close_expired()]
            self._max_event_time = max(self._max_event_time, obs.observed_at)
            partner = None
            for cand in self._open:
                if (
                    cand.modality != obs.modality
                    and cand.site == obs.site
                    and abs(cand.observed_at - obs.observed_at) <= self.window_s
                    and (
                        partner is None
                        or abs(cand.observed_at - obs.observed_at)
                        < abs(partner.observed_at - obs.observed_at)
                    )
                ):
                    partner = cand
            decided = []
            if partner is not None:
                self._open.remove(partner)
                vision, audio = (obs, partner) if obs.modality == "vision" else (partner, obs)
                decided.append(self._fuse(vision, audio, "PAIRED"))
            else:
                self._open.append(obs)
            decided.extend(self._close_expired())
            return decided

    def flush(self, now_event_time: float | None = None) -> list[FusionOutcome]:
        """Advance the watermark (e.g. on a timer) and close stale observations."""
        with self._lock:
            if now_event_time is not None:
                self._max_event_time = max(self._max_event_time, now_event_time)
            return self._close_expired()

    def pending(self) -> list[dict]:
        with self._lock:
            return [o.summary() for o in self._open]

    def recent(self, limit: int = 50) -> list[dict]:
        with self._lock:
            return [o.to_dict() for o in list(self.outcomes)[-limit:]][::-1]
