from datetime import UTC, datetime

import pytest

from ai_service.authorization import AuthorizationRegistry, Permit, Ranger
from ai_service.cross_modal import AudioWakeController
from ai_service.suspicion_policy import (
    PolicyConfig,
    PolicyInputs,
    SuspicionEngine,
    decide,
    suspicion_score,
)

NOON = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def roster(ttl=60.0):
    return AuthorizationRegistry(
        rangers=[Ranger("R1", "Patrol", "TAG-1", ["CORE"], "06:00", "18:00")],
        permits=[
            Permit(
                "P1",
                "Researchers",
                ["BUFFER"],
                "2026-12-01T00:00:00+00:00",
                "2026-12-31T00:00:00+00:00",
                max_people=2,
            )
        ],
        tag_ttl_seconds=ttl,
    )


# ------------------------------------------------------------- decision rule
def test_quiet_forest_skips_vision():
    d = decide(PolicyInputs(0.0, 0.0, seconds_since_scan=1.0))
    assert d.level == "SKIP" and d.fps == 0 and not d.alert


def test_idle_scan_and_motion_use_cheapest_model():
    for inputs in (
        PolicyInputs(0.0, 0.0, seconds_since_scan=10.0),
        PolicyInputs(0.0, 0.0, motion=True, seconds_since_scan=1.0),
    ):
        d = decide(inputs)
        assert (d.level, d.model, d.input_size) == ("SCAN", "nano", 320)


def test_audio_wake_raises_to_watch_without_motion():
    d = decide(PolicyInputs(0.0, 0.0, audio_wake=True, seconds_since_scan=1.0))
    assert d.level == "WATCH"
    off = decide(
        PolicyInputs(0.0, 0.0, audio_wake=True, seconds_since_scan=1.0),
        PolicyConfig(use_audio_wake=False),
    )
    assert off.level == "SKIP"


def test_escalation_needs_a_visual_candidate():
    strong = PolicyInputs(0.0, 2.0, seconds_since_scan=1.0)
    assert decide(strong).level == "WATCH"  # audio-only suspicion
    d = decide(PolicyInputs(0.0, 2.0, seconds_since_scan=1.0, visual_candidate=True))
    assert d.level == "ESCALATE" and d.model == "small" and d.alert


def test_uncertainty_escalates_ambiguous_candidate():
    inputs = PolicyInputs(
        0.0, 0.35, uncertainty=0.30, visual_candidate=True, seconds_since_scan=1.0
    )
    assert decide(inputs).level == "ESCALATE"
    assert decide(inputs, PolicyConfig(use_uncertainty=False)).level == "WATCH"


def test_low_battery_raises_thresholds_and_blocks_escalation():
    inputs = PolicyInputs(
        0.0, 0.9, visual_candidate=True, seconds_since_scan=1.0, battery=1.0
    )
    assert decide(inputs).level == "ESCALATE"
    inputs.battery = 0.10
    d = decide(inputs)
    assert d.thresholds["tau_escalate"] > PolicyConfig().tau_escalate
    assert d.level == "WATCH"


def test_suspicion_score_properties():
    cfg = PolicyConfig()
    assert suspicion_score(0, 0, 0, cfg) == 0
    assert suspicion_score(0, 1, 0, cfg) < suspicion_score(0, 2, 0, cfg) < 1
    # Authorization discounts soft evidence only.
    assert suspicion_score(0, 2, 1.0, cfg) == 0
    assert suspicion_score(1, 2, 1.0, cfg) == pytest.approx(suspicion_score(1, 0, 0, cfg))


# ------------------------------------------------------------- authorization
def test_tagged_ranger_on_shift_is_authorized():
    reg = roster()
    reg.record_sighting("TAG-1", "CORE", timestamp=100.0)
    a = reg.assess("CORE", ["person"], now=NOON, now_ts=110.0)
    assert a.status == "AUTHORIZED" and a.factor == 1.0


def test_extra_person_outside_shift_or_zone_is_not():
    reg = roster()
    reg.record_sighting("TAG-1", "CORE", timestamp=100.0)
    assert reg.assess("CORE", ["person", "person"], now=NOON, now_ts=110).status == "PARTIAL"
    night = NOON.replace(hour=23)
    assert reg.assess("CORE", ["person"], now=night, now_ts=110).status == "UNAUTHORIZED"
    assert reg.assess("BUFFER", ["person", "person", "person"], now=NOON, now_ts=110).factor == pytest.approx(2 / 3, abs=1e-3)
    # The tag expires.
    assert reg.assess("CORE", ["person"], now=NOON, now_ts=500).status == "UNAUTHORIZED"


def test_hard_cue_is_never_authorized():
    reg = roster()
    reg.record_sighting("TAG-1", "CORE", timestamp=100.0)
    a = reg.assess("CORE", ["person", "chainsaw"], now=NOON, now_ts=105)
    assert a.factor == 0 and a.hard_cue == "chainsaw"


# ----------------------------------------------------------------- cross-modal
def test_vision_lowers_audio_wake_threshold():
    wake = AudioWakeController(base_threshold=0.7, min_threshold=0.3, vision_gain=0.3)
    assert not wake.observe_audio("chainsaw", 0.6, now=0)
    wake.update_vision_suspicion(0.5)
    assert wake.threshold() == pytest.approx(0.55)
    assert wake.observe_audio("chainsaw", 0.6, now=0)
    assert wake.is_awake(10) and not wake.is_awake(100)


def test_background_sounds_never_wake():
    wake = AudioWakeController()
    assert not wake.observe_audio("Rain", 0.99, now=0)
    assert not wake.is_awake(0)


# --------------------------------------------------------------------- engine
def test_engine_ranger_leaves_no_suspicion_behind():
    reg = roster(ttl=30)
    engine = SuspicionEngine("CAM", zone="CORE", registry=reg)
    for t in range(30):
        if t % 10 == 0:
            reg.record_sighting("TAG-1", "CORE", timestamp=float(t))
        engine.observe_vision([{"label": "person", "confidence": 0.9}], float(t), wall_time=NOON)
    assert engine.snapshot(30.0)["authorization"]["status"] == "AUTHORIZED"
    # Long after the tag left range, the ranger's evidence is still discounted.
    assert engine.suspicion(80.0) < 0.05


def test_engine_stranger_alerts_and_escalates():
    engine = SuspicionEngine("CAM", zone="CORE", registry=roster())
    for t in range(3):
        engine.observe_vision([{"label": "person", "confidence": 0.9}], float(t), wall_time=NOON)
    d = engine.step(3.0)
    assert d.alert and d.level == "ESCALATE"
    snap = engine.snapshot(3.0)
    assert snap["suspicion_level"] in {"HIGH", "CRITICAL"}
    assert snap["authorization"]["status"] == "UNAUTHORIZED"


def test_engine_audio_wake_then_alert_from_sustained_chainsaw():
    engine = SuspicionEngine("CAM", zone="CORE", registry=roster())
    assert engine.observe_audio("chainsaw", 0.9, 0.0)
    assert engine.step(1.0).level == "WATCH"  # hard cue, no visual candidate yet
    assert engine.suspicion(1.0) < PolicyConfig().tau_alert  # one window is not enough
    engine.observe_audio("chainsaw", 0.9, 5.0)
    assert engine.suspicion(5.0) >= PolicyConfig().tau_alert
