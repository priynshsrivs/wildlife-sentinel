"""Suspicion-adaptive compute policy.

Compute is spent in proportion to suspicion. The node stays cheap while the
forest is quiet and escalates sensing and model size only as multimodal
evidence and context accumulate.

Notation (one decision per control step t, default 1 s)
-------------------------------------------------------
E_h(t)  hard evidence: decayed sum of weapon, gunshot and chainsaw cues
E_s(t)  soft evidence: decayed sum of person, vehicle, footsteps, engine cues
        Both use E(t) = sum_i w_i * c_i * exp(-lambda (t - t_i)) from
        ``ai_service.evidence`` (lambda = ln 2 / half-life).
A_i     authorization factor in [0, 1] (``ai_service.authorization``) at the
        time t_i soft cue i was observed: the share of the people and vehicles
        in view explained by authorized rangers or permits.
S(t)    suspicion in [0, 1):
            S(t) = 1 - exp(-(E_h(t) + sum_i (1 - alpha A_i) w_i c_i
                                          exp(-lambda (t - t_i))) / E_0)
        Hard cues are never discounted.
U(t)    uncertainty of the newest detection (``ai_service.uncertainty``).
B       battery fraction in [0, 1].
W(t)    audio wake flag (``ai_service.cross_modal``).
V(t)    visual candidate flag: the last vision pass found a person or vehicle.
        The heavy model is only worth running when there is something to
        verify, so audio alone can raise S and wake the camera but cannot
        trigger ESCALATE.
M(t)    motion flag from frame differencing.

Battery-aware thresholds: tau_k(B) = tau_k + beta (1 - B).

Decision rule, evaluated top-down, picks the compute level L(t):
    ESCALATE  if V and (S >= tau_esc(B), or L would be WATCH and U >= tau_U)
    WATCH     if S >= tau_watch(B) or W
    SCAN      if M, or the idle scan period has elapsed
    SKIP      otherwise
At critical battery (B < B_crit) ESCALATE is allowed only when S >= tau_alert.

Each level maps to a model, input size and frame rate (``LEVELS``); its cost
is fps * GFLOPs(model, size), which the benchmark integrates into GFLOPs per
hour. An alert for human review is raised when S >= tau_alert. The output is a
suspicion level, never a guilt label.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Literal

from ai_service.authorization import HARD_CUES, AuthorizationRegistry
from ai_service.cross_modal import AudioWakeController
from ai_service.evidence import CATEGORY_WEIGHTS, EvidenceTimeline
from ai_service.uncertainty import UncertaintyEngine

ComputeLevel = Literal["SKIP", "SCAN", "WATCH", "ESCALATE"]
SuspicionLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

LEVEL_ORDER: dict[str, int] = {"SKIP": 0, "SCAN": 1, "WATCH": 2, "ESCALATE": 3}


@dataclass(frozen=True)
class LevelSpec:
    model: str | None  # "nano", "small" or None
    input_size: int
    fps: float
    tracking: bool


LEVELS: dict[str, LevelSpec] = {
    "SKIP": LevelSpec(None, 0, 0.0, False),
    "SCAN": LevelSpec("nano", 320, 1.0, False),
    "WATCH": LevelSpec("nano", 640, 1.0, True),
    "ESCALATE": LevelSpec("small", 640, 3.0, True),
}

# Soft cues: human presence that an authorized patrol can explain.
SOFT_CUES = frozenset(
    {
        "person",
        "car",
        "truck",
        "motorcycle",
        "bus",
        "boat",
        "footsteps",
        "engine",
        "vehicle",
        "speech",
        "car_horn",
        "hand_saw",
        "sawing",
        "suspicious_sound",
    }
)
EXTRA_WEIGHTS = {
    "footsteps": 0.45,
    "engine": 0.60,
    "vehicle": 0.60,
    "speech": 0.50,
    "car_horn": 0.50,
    "hand_saw": 0.80,
    "sawing": 0.80,
    # A generic "suspicious sound" from a small audio model is weak on its
    # own: several windows in a row are needed before audio alone alerts.
    "suspicious_sound": 0.35,
    "bus": 0.60,
}


def cue_weight(label: str) -> float:
    label = label.lower()
    return CATEGORY_WEIGHTS.get(label, EXTRA_WEIGHTS.get(label, 0.5))


@dataclass
class PolicyConfig:
    e0: float = 1.0
    alpha_auth: float = 1.0
    beta_battery: float = 0.25
    tau_watch: float = 0.25
    tau_escalate: float = 0.55
    tau_alert: float = 0.60
    tau_uncertainty: float = 0.25
    audio_evidence_threshold: float = 0.75
    # Only confident detections count as separate people when matching tags.
    headcount_confidence: float = 0.50
    idle_scan_period_s: float = 10.0
    critical_battery: float = 0.15
    use_motion: bool = True
    use_audio_wake: bool = True
    use_uncertainty: bool = True
    use_authorization: bool = True
    use_battery: bool = True
    # WATCH level operating point (the level that runs most often).
    watch_fps: float = 1.0
    watch_input_size: int = 640


@dataclass
class PolicyInputs:
    hard_evidence: float
    soft_evidence: float
    authorization: float = 0.0
    uncertainty: float = 0.0
    battery: float | None = None
    motion: bool = False
    audio_wake: bool = False
    seconds_since_scan: float = float("inf")
    visual_candidate: bool = False


@dataclass
class PolicyDecision:
    level: ComputeLevel
    model: str | None
    input_size: int
    fps: float
    tracking: bool
    suspicion: float
    suspicion_level: SuspicionLevel
    alert: bool
    thresholds: dict[str, float]
    rationale: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def suspicion_score(
    hard_evidence: float, soft_evidence: float, authorization: float, cfg: PolicyConfig
) -> float:
    a = authorization if cfg.use_authorization else 0.0
    effective = max(0.0, hard_evidence) + (1.0 - cfg.alpha_auth * a) * max(
        0.0, soft_evidence
    )
    return 1.0 - math.exp(-effective / max(cfg.e0, 1e-6))


def suspicion_level(s: float) -> SuspicionLevel:
    if s >= 0.80:
        return "CRITICAL"
    if s >= 0.60:
        return "HIGH"
    if s >= 0.25:
        return "MEDIUM"
    return "LOW"


def decide(inputs: PolicyInputs, cfg: PolicyConfig | None = None) -> PolicyDecision:
    """Pure decision rule; see the module docstring for the equations."""
    cfg = cfg or PolicyConfig()
    s = suspicion_score(
        inputs.hard_evidence, inputs.soft_evidence, inputs.authorization, cfg
    )
    b = (
        1.0
        if inputs.battery is None or not cfg.use_battery
        else min(1.0, max(0.0, inputs.battery))
    )
    shift = cfg.beta_battery * (1.0 - b)
    tau_watch = cfg.tau_watch + shift
    tau_esc = cfg.tau_escalate + shift
    notes: list[str] = []

    level: ComputeLevel = "SKIP"
    if (
        cfg.use_motion and inputs.motion
    ) or inputs.seconds_since_scan >= cfg.idle_scan_period_s:
        level = "SCAN"
        notes.append("motion" if inputs.motion and cfg.use_motion else "idle scan")
    if s >= tau_watch:
        level = "WATCH"
        notes.append(f"S={s:.2f} >= tau_watch={tau_watch:.2f}")
    elif cfg.use_audio_wake and inputs.audio_wake:
        level = "WATCH"
        notes.append("audio wake")
    if s >= tau_esc and inputs.visual_candidate:
        level = "ESCALATE"
        notes.append(f"S={s:.2f} >= tau_esc={tau_esc:.2f}")
    elif (
        cfg.use_uncertainty
        and inputs.visual_candidate
        and level == "WATCH"
        and inputs.uncertainty >= cfg.tau_uncertainty
    ):
        level = "ESCALATE"
        notes.append(f"U={inputs.uncertainty:.2f} >= tau_U={cfg.tau_uncertainty:.2f}")
    if level == "ESCALATE" and b < cfg.critical_battery and s < cfg.tau_alert:
        level = "WATCH"
        notes.append("critical battery: escalation held back")

    spec = LEVELS[level]
    if level == "WATCH":
        spec = LevelSpec(spec.model, cfg.watch_input_size, cfg.watch_fps, spec.tracking)
    return PolicyDecision(
        level=level,
        model=spec.model,
        input_size=spec.input_size,
        fps=spec.fps,
        tracking=spec.tracking,
        suspicion=round(s, 4),
        suspicion_level=suspicion_level(s),
        alert=s >= cfg.tau_alert,
        thresholds={
            "tau_watch": round(tau_watch, 3),
            "tau_escalate": round(tau_esc, 3),
            "tau_alert": cfg.tau_alert,
            "tau_uncertainty": cfg.tau_uncertainty,
        },
        rationale=notes or ["quiet"],
    )


class SuspicionEngine:
    """Stateful wrapper used by the API and the benchmark for one camera node.

    Holds the hard and soft evidence timelines, the audio wake controller and
    the authorization state, and produces a ``PolicyDecision`` per control
    step.

    Authorization is applied when evidence arrives, not afterwards: a soft cue
    observed at t_i enters E_s with weight (1 - alpha A(t_i)) w_i. A ranger who
    walks past therefore leaves no unexplained evidence behind once their tag
    goes out of range, and a later stranger is not hidden by an earlier ranger.
    The engine passes this already-discounted E_s to ``decide`` with A = 0.
    """

    def __init__(
        self,
        sensor_id: str,
        zone: str = "BUFFER",
        cfg: PolicyConfig | None = None,
        registry: AuthorizationRegistry | None = None,
        wake: AudioWakeController | None = None,
        half_life_seconds: float = 20.0,
        window_seconds: float = 90.0,
    ):
        self.sensor_id = sensor_id
        self.zone = zone
        self.cfg = cfg or PolicyConfig()
        self.registry = registry or AuthorizationRegistry()
        self.wake = wake or AudioWakeController()
        self.hard = EvidenceTimeline(window_seconds, half_life_seconds)
        self.soft = EvidenceTimeline(window_seconds, half_life_seconds)
        self.uncertainty_engine = UncertaintyEngine()
        self.last_uncertainty = 0.0
        self.visual_candidate = False
        self.last_authorization = 0.0
        self.last_assessment: dict | None = None
        self._last_vision_auth_time = float("-inf")
        self._last_scan = float("-inf")
        self.half_life_seconds = half_life_seconds

    # ------------------------------------------------------------ observations
    def _discount(self, factor: float) -> float:
        if not self.cfg.use_authorization:
            return 1.0
        return max(0.0, 1.0 - self.cfg.alpha_auth * factor)

    def observe_vision(
        self,
        detections: list[dict],
        now: float,
        wall_time=None,
        previous_label: str | None = None,
    ) -> None:
        cues = []
        for det in detections:
            label = str(det["label"]).lower()
            if label in SOFT_CUES or label in HARD_CUES:
                cues.append((label, float(det["confidence"])))
        self.visual_candidate = bool(cues)
        if not cues:
            self.last_uncertainty = 0.0
            self.wake.update_vision_suspicion(self.suspicion(now))
            return

        factor = 0.0
        if self.cfg.use_authorization:
            headcount = [
                label for label, conf in cues if conf >= self.cfg.headcount_confidence
            ]
            assessment = self.registry.assess(
                self.zone, headcount or [cues[0][0]], now=wall_time, now_ts=now
            )
            factor = assessment.factor
            self.last_authorization = factor
            self.last_assessment = assessment.to_dict()
            self._last_vision_auth_time = now
        for label, conf in cues:
            if label in HARD_CUES:
                self.hard.add(
                    self.sensor_id,
                    "vision",
                    label,
                    conf,
                    timestamp=now,
                    weight=cue_weight(label),
                )
            else:
                self.soft.add(
                    self.sensor_id,
                    "vision",
                    label,
                    conf,
                    timestamp=now,
                    weight=cue_weight(label) * self._discount(factor),
                )
        best = max(cues, key=lambda c: c[1])
        self.last_uncertainty = self.uncertainty_engine.evaluate(
            best[1], best[0], previous_label=previous_label
        ).score
        self.wake.update_vision_suspicion(self.suspicion(now))

    def _audio_authorization(self, now: float) -> float:
        """Audio cannot count people: use the latest visual assessment if it
        is recent, otherwise whether an authorized tag is in range."""
        if not self.cfg.use_authorization:
            return 0.0
        if now - self._last_vision_auth_time <= self.half_life_seconds:
            return self.last_authorization
        return 1.0 if self.registry.recent_tags(self.zone, now) else 0.0

    def observe_audio(
        self, label: str, confidence: float, now: float, wall_time=None
    ) -> bool:
        key = label.lower()
        woke = (
            self.wake.observe_audio(key, confidence, now)
            if self.cfg.use_audio_wake
            else False
        )
        if key in HARD_CUES or key == "gunshot, gunfire":
            self.hard.add(
                self.sensor_id, "audio", key, confidence, timestamp=now, weight=1.0
            )
        elif key in SOFT_CUES and confidence >= self.audio_evidence_threshold():
            factor = self._audio_authorization(now)
            self.soft.add(
                self.sensor_id,
                "audio",
                key,
                confidence,
                timestamp=now,
                weight=cue_weight(key) * self._discount(factor),
            )
        return woke

    def audio_evidence_threshold(self) -> float:
        """Audio counts as evidence above this; vision lowers it like the wake threshold."""
        lowered = self.cfg.audio_evidence_threshold - (
            self.wake.base_threshold - self.wake.threshold()
        )
        return max(self.wake.min_threshold, lowered)

    # ---------------------------------------------------------------- decision
    def suspicion(self, now: float) -> float:
        return suspicion_score(
            self.hard.compute_cumulative_score(now),
            self.soft.compute_cumulative_score(now),
            0.0,
            self.cfg,
        )

    def _inputs(
        self, now: float, motion: bool, battery: float | None, since_scan: float
    ) -> PolicyInputs:
        return PolicyInputs(
            hard_evidence=self.hard.compute_cumulative_score(now),
            soft_evidence=self.soft.compute_cumulative_score(now),
            authorization=0.0,  # already applied per observation
            uncertainty=self.last_uncertainty,
            battery=battery,
            motion=motion,
            audio_wake=self.wake.is_awake(now),
            seconds_since_scan=since_scan,
            visual_candidate=self.visual_candidate,
        )

    def step(
        self, now: float, motion: bool = False, battery: float | None = None
    ) -> PolicyDecision:
        decision = decide(
            self._inputs(now, motion, battery, now - self._last_scan), self.cfg
        )
        if decision.level != "SKIP":
            self._last_scan = now
        return decision

    def snapshot(self, now: float, battery: float | None = None) -> dict:
        s = self.suspicion(now)
        recent = now - self._last_vision_auth_time <= self.soft.window_seconds
        return {
            "sensor_id": self.sensor_id,
            "zone": self.zone,
            "suspicion": round(s, 4),
            "suspicion_level": suspicion_level(s),
            "hard_evidence": self.hard.compute_cumulative_score(now),
            "soft_evidence": self.soft.compute_cumulative_score(now),
            "authorization_factor": self.last_authorization if recent else 0.0,
            "authorization": self.last_assessment if recent else None,
            "uncertainty": self.last_uncertainty,
            "audio_wake": asdict(self.wake.state(now)),
            "policy": decide(
                self._inputs(now, False, battery, 0.0), self.cfg
            ).to_dict(),
        }

    def reset(self) -> None:
        self.hard.clear()
        self.soft.clear()
        self.wake.reset()
        self.last_uncertainty = 0.0
        self.visual_candidate = False
        self.last_authorization = 0.0
        self.last_assessment = None
        self._last_vision_auth_time = float("-inf")
        self._last_scan = float("-inf")
