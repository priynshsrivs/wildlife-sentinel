"""Cross-modal triggering between the audio and vision branches.

Audio runs continuously because it is cheap. Vision is the expensive branch,
so the camera pipeline sleeps (or scans at low resolution) until something
worth looking at happens. This module implements both directions:

* **Audio wakes vision.** An audio window whose suspicious-sound probability
  ``p_a`` reaches the wake threshold ``theta_a(t)`` opens a wake window of
  ``hold_seconds``. While it is open the suspicion policy runs the camera at
  least at the WATCH level, even without motion.
* **Vision lowers the audio threshold.** Recent visual suspicion ``S_v`` makes
  quieter or less certain sounds count:
  ``theta_a(t) = max(theta_min, theta_0 - gamma * S_v(t))``.

Only labels in ``SUSPICIOUS_AUDIO`` can wake the camera. Rain, wind, birds and
insects never do, whatever their confidence.
"""

from __future__ import annotations

from dataclasses import dataclass

# Sound categories that justify spending vision compute. Names follow both the
# YAMNet/AudioSet display names used by the audio service (lower-cased) and the
# ESC-50 categories used by the benchmark.
SUSPICIOUS_AUDIO = frozenset(
    {
        "gunshot, gunfire",
        "gunshot",
        "explosion",
        "chainsaw",
        "sawing",
        "hand_saw",
        "vehicle",
        "engine",
        "car_horn",
        "speech",
        "footsteps",
        "suspicious_sound",
    }
)


@dataclass
class WakeState:
    awake: bool
    threshold: float
    remaining_seconds: float
    trigger_label: str | None
    trigger_confidence: float


class AudioWakeController:
    def __init__(
        self,
        base_threshold: float = 0.70,
        min_threshold: float = 0.30,
        vision_gain: float = 0.30,
        hold_seconds: float = 15.0,
    ):
        self.base_threshold = base_threshold
        self.min_threshold = min_threshold
        self.vision_gain = vision_gain
        self.hold_seconds = hold_seconds
        self._wake_until = float("-inf")
        self._trigger_label: str | None = None
        self._trigger_confidence = 0.0
        self._vision_suspicion = 0.0

    def threshold(self) -> float:
        """theta_a(t) = max(theta_min, theta_0 - gamma * S_v)."""
        return max(
            self.min_threshold,
            self.base_threshold - self.vision_gain * self._vision_suspicion,
        )

    def update_vision_suspicion(self, suspicion: float) -> None:
        self._vision_suspicion = min(1.0, max(0.0, float(suspicion)))

    def observe_audio(self, label: str, confidence: float, now: float) -> bool:
        """Feed one classified audio window. Returns True if it woke the camera."""
        if label.lower() not in SUSPICIOUS_AUDIO:
            return False
        if confidence < self.threshold():
            return False
        self._wake_until = max(self._wake_until, now + self.hold_seconds)
        self._trigger_label = label
        self._trigger_confidence = float(confidence)
        return True

    def is_awake(self, now: float) -> bool:
        return now < self._wake_until

    def state(self, now: float) -> WakeState:
        awake = self.is_awake(now)
        return WakeState(
            awake=awake,
            threshold=round(self.threshold(), 3),
            remaining_seconds=round(max(0.0, self._wake_until - now), 1)
            if awake
            else 0.0,
            trigger_label=self._trigger_label if awake else None,
            trigger_confidence=round(self._trigger_confidence, 3) if awake else 0.0,
        )

    def reset(self) -> None:
        self._wake_until = float("-inf")
        self._trigger_label = None
        self._trigger_confidence = 0.0
        self._vision_suspicion = 0.0
