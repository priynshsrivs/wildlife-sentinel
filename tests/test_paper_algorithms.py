"""Algorithms specified in the manuscript and implemented in the application.

* Queue bridge with PENDING / IN_FLIGHT / ACKNOWLEDGED / QUARANTINED states,
  bounded jittered backoff, lease recovery and conflicting-duplicate detection.
* Event-time association of vision and audio with bounded lateness.
* Bounded trust-region TDOA localization with covariance-based uncertainty.
* Idempotent edge telemetry, live fusion and localization endpoints.
* A failure matrix varying one fault at a time (manuscript Sec. VI).
"""

import math
import random

import numpy as np
import pytest

from ai_service.acoustic_localization import (
    AcousticSensorNode,
    AcousticTriangulationSolver,
    simulate_arrivals,
)
from ai_service.association import EventAssociator, Observation
from ai_service.offline_queue import (
    ACKNOWLEDGED,
    IN_FLIGHT,
    PENDING,
    QUARANTINED,
    DelayTolerantQueue,
    InvalidPayloadError,
    QueueBridge,
    RetryableDeliveryError,
    backoff_delay,
)
from ai_service.risk_engine import calculate_combined_risk


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


# --------------------------------------------------------------- queue bridge
def make_queue(tmp_path, **kw):
    clock = Clock()
    queue = DelayTolerantQueue(tmp_path / "q.db", clock=clock, rng=random.Random(1), **kw)
    return queue, clock


def test_backoff_is_bounded_and_grows():
    rng = random.Random(3)
    for attempt in range(1, 20):
        delay = backoff_delay(attempt, base_seconds=2, cap_seconds=60, rng=rng)
        assert 0 <= delay <= min(60, 2 * 2 ** (attempt - 1))


def test_claim_ack_moves_through_states(tmp_path):
    queue, _ = make_queue(tmp_path)
    item_id = queue.enqueue({"a": 1}, "HIGH")
    [item] = queue.claim()
    assert item.status == IN_FLIGHT and item.attempts == 1
    assert queue.claim() == []  # leased items are not handed out twice
    queue.acknowledge(item_id)
    assert queue.get(item_id).status == ACKNOWLEDGED
    assert queue.counts()[ACKNOWLEDGED] == 1


def test_expired_lease_returns_to_pending(tmp_path):
    queue, clock = make_queue(tmp_path, lease_seconds=10)
    item_id = queue.enqueue({"a": 1}, "HIGH")
    queue.claim()
    clock.t += 11  # worker crashed without acknowledging
    [again] = queue.claim()
    assert again.item_id == item_id and again.attempts == 2


def test_retry_backoff_then_quarantine(tmp_path):
    queue, clock = make_queue(tmp_path, max_attempts=3, base_backoff_seconds=5)
    item_id = queue.enqueue({"a": 1}, "HIGH")
    for _ in range(2):
        [item] = queue.claim()
        assert queue.retry_later(item.item_id, "uplink down") == PENDING
        assert queue.claim() == [] or queue.get(item_id).next_attempt_at <= clock.t
        clock.t += 1000
    [item] = queue.claim()
    assert queue.retry_later(item.item_id, "uplink down") == QUARANTINED
    stored = queue.get(item_id)
    assert stored.status == QUARANTINED and "exhausted" in stored.last_error
    assert queue.requeue_quarantined(item_id)
    assert queue.get(item_id).status == PENDING


def test_conflicting_duplicate_is_reported_not_overwritten(tmp_path):
    queue, _ = make_queue(tmp_path)
    first = queue.submit({"label": "person"}, "HIGH", "KEY")
    same = queue.submit({"label": "person"}, "HIGH", "KEY")
    other = queue.submit({"label": "vehicle"}, "HIGH", "KEY")
    assert first.created and not same.created and not same.conflict
    assert other.conflict and queue.get("KEY").payload == {"label": "person"}
    assert queue.counts()["CONFLICTS"] == 1


def test_bridge_drains_and_classifies_failures(tmp_path):
    queue, clock = make_queue(tmp_path)
    ok = queue.enqueue({"kind": "ok"}, "HIGH", "OK")
    flaky = queue.enqueue({"kind": "flaky"}, "HIGH", "FLAKY")
    bad = queue.enqueue({"kind": "bad"}, "HIGH", "BAD")
    calls = {"FLAKY": 0}

    def send(item):
        if item.item_id == "BAD":
            raise InvalidPayloadError("schema rejected")
        if item.item_id == "FLAKY":
            calls["FLAKY"] += 1
            if calls["FLAKY"] == 1:
                raise RetryableDeliveryError("timeout")

    bridge = QueueBridge(queue, send)
    report = bridge.drain_once()
    assert (report.acknowledged, report.retried, report.quarantined) == (1, 1, 1)
    clock.t += 10_000
    assert bridge.drain_once().acknowledged == 1
    assert {queue.get(i).status for i in (ok, flaky)} == {ACKNOWLEDGED}
    assert queue.get(bad).status == QUARANTINED


def test_queue_reopen_recovers_every_unique_record(tmp_path):
    path = tmp_path / "reopen.db"
    queue = DelayTolerantQueue(path)
    for i in range(300):
        queue.enqueue({"i": i}, "HIGH", f"E{i}")
        queue.enqueue({"i": i}, "HIGH", f"E{i}")  # duplicate delivery attempt
    reopened = DelayTolerantQueue(path)
    pending = reopened.get_pending(limit=1000)
    assert len(pending) == 300
    assert sorted(p.payload["i"] for p in pending) == list(range(300))


# ---------------------------------------------------------------- association
def obs(modality, t, risk="HIGH", conf=0.9, lat=12.9698, lng=79.1559):
    return Observation(
        modality=modality, observed_at=t, risk_level=risk, confidence=conf,
        latitude=lat, longitude=lng, label=f"{modality}-label",
        detections=[{"label": f"{modality}-label", "confidence": conf,
                     "kind": "audio" if modality == "audio" else "object"}],
    )


@pytest.mark.parametrize("order", [("vision", "audio"), ("audio", "vision")])
def test_pairing_independent_of_arrival_order(order):
    assoc = EventAssociator(window_s=5, allowed_lateness_s=2)
    times = {"vision": 100.0, "audio": 102.0}
    assert assoc.observe(obs(order[0], times[order[0]])) == []
    [out] = assoc.observe(obs(order[1], times[order[1]]))
    assert out.outcome == "PAIRED"
    assert out.fusion["combined_risk"] == "CRITICAL"
    assert out.time_offset_s == 2.0


def test_different_sites_do_not_pair():
    assoc = EventAssociator(window_s=5)
    assoc.observe(obs("vision", 100))
    assert assoc.observe(obs("audio", 100, lat=13.5)) == []
    assert len(assoc.pending()) == 2


def test_unpaired_observation_closes_with_missing_modality():
    assoc = EventAssociator(window_s=5, allowed_lateness_s=2)
    assoc.observe(obs("vision", 100))
    [closed] = assoc.observe(obs("vision", 120, risk="LOW", conf=0.9))
    assert closed.outcome == "VISION_ONLY" and closed.missing_modality == "audio"
    # The absent modality is UNAVAILABLE, never silently LOW.
    assert closed.fusion["audio_risk"] == "UNAVAILABLE"
    assert closed.fusion["combined_risk"] == "HIGH" and closed.fusion["degraded"]


def test_late_observation_is_recorded_not_dropped():
    assoc = EventAssociator(window_s=2, allowed_lateness_s=1)
    assoc.observe(obs("vision", 200))
    [late, *_] = assoc.observe(obs("audio", 150))
    assert late.outcome == "LATE" and late.missing_modality == "vision"


def test_nearest_partner_wins():
    assoc = EventAssociator(window_s=10, allowed_lateness_s=20)
    assoc.observe(obs("audio", 100, risk="MEDIUM"))
    assoc.observe(obs("audio", 104, risk="HIGH"))
    [out] = assoc.observe(obs("vision", 105))
    assert out.audio["observed_at"] == 104


# --------------------------------------------------------------- localization
ORIGIN = (12.9698, 79.1559)
M_LON = 111_000.0 * math.cos(math.radians(ORIGIN[0]))


def square_nodes(half=100.0):
    corners = {"A": (-half, -half), "B": (half, -half), "C": (half, half), "D": (-half, half)}
    return [
        AcousticSensorNode(k, ORIGIN[0] + y / 111_000.0, ORIGIN[1] + x / M_LON)
        for k, (x, y) in corners.items()
    ]


def run_disk_experiment(jitter_s, trials=60, seed=20261005):
    """Manuscript Sec. V-B: sources uniform in a 150 m disk, 200 m square array."""
    rng = np.random.default_rng(seed)
    nodes = square_nodes()
    solver = AcousticTriangulationSolver(nodes)
    errors, covered = [], 0
    for _ in range(trials):
        r = 150 * math.sqrt(rng.uniform())
        a = rng.uniform(0, 2 * math.pi)
        sx, sy = r * math.cos(a), r * math.sin(a)
        lat, lng = ORIGIN[0] + sy / 111_000.0, ORIGIN[1] + sx / M_LON
        arrivals = simulate_arrivals(nodes, lat, lng, jitter_s, rng)
        est = solver.triangulate(arrivals, ORIGIN, bounds_m=150, timing_sigma_s=max(jitter_s, 1e-6))
        err = math.hypot(
            (est.estimated_latitude - lat) * 111_000.0,
            (est.estimated_longitude - lng) * M_LON,
        )
        errors.append(err)
        covered += err <= est.uncertainty_radius_m
    return float(np.mean(errors)), covered / trials, est


def test_bounded_solver_meets_objective_o2():
    mean_err, coverage, est = run_disk_experiment(0.001)
    assert est.solver == "bounded_trf" and est.gdop is not None
    assert mean_err < 0.6  # paper: 0.472 m at 1 ms jitter
    assert coverage >= 0.85  # 95% radius should cover most errors


def test_bounded_solver_is_exact_without_jitter():
    mean_err, _, _ = run_disk_experiment(0.0, trials=20)
    assert mean_err < 0.01


def test_unbounded_solver_still_available():
    nodes = square_nodes()
    arrivals = simulate_arrivals(nodes, ORIGIN[0] + 0.0003, ORIGIN[1], 0.0, np.random.default_rng(1))
    est = AcousticTriangulationSolver(nodes).triangulate(arrivals, ORIGIN)
    assert est.solver == "multistart_lm"
    assert abs(est.estimated_latitude - (ORIGIN[0] + 0.0003)) < 1e-5


def test_too_few_nodes_returns_none():
    nodes = square_nodes()[:2]
    assert AcousticTriangulationSolver(nodes).triangulate({"A": 1.0, "B": 1.1}) is None


# ---------------------------------------------------------------- API layer
def telemetry_body(**over):
    body = {
        "camera_id": "COMPUTER_1", "latitude": 12.97, "longitude": 79.15,
        "threat_level": "HIGH",
        "detections": [{"label": "person", "confidence": 0.9}],
    }
    return {**body, **over}


def test_edge_telemetry_idempotency(client, auth):
    headers = {**auth, "Idempotency-Key": "edge-1-evt-42"}
    first = client.post("/api/edge/telemetry", json=telemetry_body(), headers=headers)
    assert first.status_code == 200 and first.json()["persisted"]
    again = client.post("/api/edge/telemetry", json=telemetry_body(), headers=headers)
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert again.json()["alert_id"] == first.json()["alert_id"]
    conflict = client.post(
        "/api/edge/telemetry", json=telemetry_body(threat_level="CRITICAL"), headers=headers
    )
    assert conflict.status_code == 409
    assert len(client.get("/api/alerts", headers=auth).json()) == 1


def test_localize_simulate_endpoint(client, auth):
    response = client.post(
        "/api/localize/simulate", headers=auth,
        json={"latitude": 12.9700, "longitude": 79.1580, "jitter_ms": 0.1},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["solver"] == "bounded_trf" and len(data["nodes"]) >= 3
    assert data["error_m"] < 5


def test_localize_validation(client, auth):
    assert client.post("/api/localize/simulate", headers=auth, json={"latitude": "x"}).status_code == 422
    assert client.post("/api/localize/acoustic", headers=auth, json={"arrivals": {"COMPUTER_1": 1}}).status_code == 422


def test_live_vision_and_audio_fuse_into_critical(client, auth, monkeypatch):
    import httpx
    from backend import main
    from tests.test_api import image_bytes
    from tests.test_audio_video import wav

    monkeypatch.setattr(main.vision, "predict", lambda *a, **k: {
        "label": "person", "risk_level": "HIGH", "confidence": 0.92,
        "detections": [{"label": "person", "confidence": 0.92, "bbox": [1, 1, 20, 20], "kind": "object"}],
        "model_version": "fixture",
    })
    original = httpx.AsyncClient
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={
            "label": "Gunshot, gunfire", "risk_level": "HIGH", "confidence": 0.88,
            "model_version": "yamnet-fixture",
        }))))
    where = {"latitude": "12.9698", "longitude": "79.1559"}
    v = client.post("/api/detect", headers=auth, data={**where, "camera_id": "LAPTOP_WEBCAM_EDGE"},
                    files={"image": ("a.jpg", image_bytes(), "image/jpeg")})
    assert v.status_code == 200, v.text
    assert v.json()["fusion"] is None
    a = client.post("/api/detect/audio", headers=auth,
                    data={**where, "camera_id": "BROWSER_MICROPHONE", "persist_mode": "threats"},
                    files={"audio": ("live.wav", wav(), "audio/wav")})
    assert a.status_code == 200, a.text
    fusion = a.json()["fusion"]
    assert fusion["outcome"] == "PAIRED" and fusion["combined_risk"] == "CRITICAL"
    assert fusion["fused_alert_id"]
    modalities = {x["modality"] for x in client.get("/api/alerts", headers=auth).json()}
    assert "Fused" in modalities
    recent = client.get("/api/fusion/recent", headers=auth).json()
    assert recent["outcomes"][0]["outcome"] == "PAIRED"


def test_live_microphone_quiet_window_not_persisted(client, auth, monkeypatch):
    import httpx
    from backend import main
    from tests.test_audio_video import wav

    original = httpx.AsyncClient
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={
            "label": "Silence", "risk_level": "LOW", "confidence": 0.97,
            "model_version": "yamnet-fixture",
        }))))
    response = client.post(
        "/api/detect/audio", headers=auth,
        data={"camera_id": "BROWSER_MICROPHONE", "persist_mode": "threats"},
        files={"audio": ("live.wav", wav(), "audio/wav")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["persisted"] is False
    assert client.get("/api/alerts", headers=auth).json() == []
    bad = client.post(
        "/api/detect/audio", headers=auth, data={"persist_mode": "sometimes"},
        files={"audio": ("live.wav", wav(), "audio/wav")},
    )
    assert bad.status_code == 422


# ------------------------------------------------------------- failure matrix
@pytest.mark.parametrize(
    "vision,audio,expected,degraded",
    [
        ({"risk_level": "HIGH", "confidence": 0.9}, {"risk_level": "HIGH", "confidence": 0.9}, "CRITICAL", False),
        ({"risk_level": "HIGH", "confidence": 0.9}, {"risk_level": "MODEL_ERROR", "confidence": None}, "HIGH", True),
        ({"risk_level": "MODEL_ERROR", "confidence": None}, {"risk_level": "HIGH", "confidence": 0.9}, "HIGH", True),
        ({"risk_level": "LOW", "confidence": 0.9, "detections": []}, {"risk_level": "UNAVAILABLE", "confidence": None}, "UNAVAILABLE", True),
        ({"risk_level": "LOW", "confidence": 0.9, "detections": []}, {"risk_level": "LOW", "confidence": 0.9, "detections": []}, "LOW", False),
        ({"risk_level": "HIGH", "confidence": 0.1}, {"risk_level": "LOW", "confidence": 0.9, "detections": []}, "UNKNOWN", True),
        ({"risk_level": "CRITICAL", "confidence": 0.95}, {"risk_level": "SENSOR_ERROR", "confidence": None}, "CRITICAL", True),
    ],
)
def test_failure_matrix_one_fault_at_a_time(vision, audio, expected, degraded):
    result = calculate_combined_risk(vision, audio)
    assert result["combined_risk"] == expected
    assert result["degraded"] is degraded


@pytest.mark.parametrize("bad", [
    {"latitude": 999},
    {"detections": [{"label": "person", "confidence": 1.5}]},
    {"threat_level": "HIGH", "detections": []},
    {"camera_id": "UNREGISTERED"},
])
def test_failure_matrix_malformed_telemetry_rejected(client, auth, bad):
    response = client.post("/api/edge/telemetry", json=telemetry_body(**bad), headers=auth)
    assert response.status_code == 422
    assert client.get("/api/alerts", headers=auth).json() == []


def test_failure_matrix_rejected_authentication(client):
    response = client.post("/api/edge/telemetry", json=telemetry_body(),
                           headers={"Authorization": "Bearer wrong"})
    assert response.status_code in (401, 403)
