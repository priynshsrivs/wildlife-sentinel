"""Live suspicion state per camera, shared by the API routes.

Each camera node gets a ``SuspicionEngine`` (``ai_service.suspicion_policy``).
Every ingested vision or audio result feeds it, and the API reports the
resulting suspicion level, authorization status, audio wake state and the
compute level the policy would run next. Alerts are annotated with these
fields when they are broadcast; nothing here changes the stored threat level.
"""

from __future__ import annotations

import threading
import time

import sentinel_config as config
from ai_service.authorization import AuthorizationRegistry
from ai_service.suspicion_policy import LEVEL_ORDER, SuspicionEngine

AUTHORIZATION_FILE = config.ROOT / "configs" / "authorization.json"
registry = AuthorizationRegistry.from_file(AUTHORIZATION_FILE)
_engines: dict[str, SuspicionEngine] = {}
_lock = threading.Lock()


def engine_for(camera_id: str, zone: str | None = None) -> SuspicionEngine:
    with _lock:
        engine = _engines.get(camera_id)
        if engine is None:
            engine = SuspicionEngine(camera_id, zone=zone or "BUFFER", registry=registry)
            _engines[camera_id] = engine
        elif zone:
            engine.zone = zone
        return engine


def observe(
    camera_id: str, modality: str, detections: list[dict], zone: str | None = None
) -> dict:
    """Feed one ingested result and return the alert annotation fields."""
    now = time.time()
    engine = engine_for(camera_id, zone)
    with _lock:
        if modality == "Audio":
            for det in detections:
                engine.observe_audio(
                    str(det.get("label", "")), float(det.get("confidence", 0)), now
                )
        else:
            engine.observe_vision(
                [
                    {"label": d.get("label", ""), "confidence": d.get("confidence", 0)}
                    for d in detections
                ],
                now,
            )
        snap = engine.snapshot(now)
    auth = snap["authorization"]
    reasons = list(snap["policy"]["rationale"])
    if auth:
        reasons.append(auth["rationale"])
    if snap["audio_wake"]["awake"]:
        reasons.append(f"audio wake: {snap['audio_wake']['trigger_label']}")
    return {
        "suspicion_level": snap["suspicion_level"],
        "suspicion_score": snap["suspicion"],
        "suspicion_reasons": reasons,
        "authorization_status": auth["status"] if auth else "NO_HUMANS",
    }


def snapshots(camera_ids: list[str]) -> list[dict]:
    now = time.time()
    return [engine_for(camera_id).snapshot(now) for camera_id in camera_ids]


def compute_mode(camera_ids: list[str]) -> tuple[str, str]:
    """Highest compute level across cameras, with its reason."""
    snaps = snapshots(camera_ids)
    if not snaps:
        return "SKIP", "No cameras configured"
    top = max(snaps, key=lambda s: LEVEL_ORDER[s["policy"]["level"]])
    reason = "; ".join(top["policy"]["rationale"])
    return top["policy"]["level"], f"{top['sensor_id']}: {reason}"


def reset() -> None:
    with _lock:
        _engines.clear()
    registry.clear_sightings()
