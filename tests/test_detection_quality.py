"""Regressions for evidence competition, upload blind spots and escalation losses."""
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from ai_service.audio.yamnet_classifier import AudioClassifier
from ai_service.vision import CascadedVisionEngine
from ai_service.audio.environment_head import EnvironmentHead
import sentinel_config as config


class Tensor:
    def __init__(self, values):
        self.values = np.asarray(values)

    def numpy(self):
        return self.values


def audio(names, scores, head=None):
    classifier = AudioClassifier()
    classifier.names = names
    classifier.model = lambda wave: (Tensor(scores), Tensor(np.zeros((2, 1024))), None)
    classifier.environment_head = head
    return classifier.predict(np.zeros(16000))


def head(label, confidence=.99):
    return SimpleNamespace(minimum_probability=.85, predict=lambda values: (label, confidence))


def test_stronger_rain_beats_weak_vehicle_in_same_window():
    result = audio(["Vehicle", "Rain"], [[.45, .95], [.4, .9]])
    assert (result.label, result.risk_level) == ("Rain", "LOW")


def test_event_not_erased_by_silence_in_another_window():
    result = audio(["Engine", "Silence"], [[.9, .1], [.1, .999]])
    assert result.label == "Engine" and result.risk_level == "HIGH"


def test_gunfire_never_vetoed_by_environmental_head():
    result = audio(["Gunshot, gunfire", "Wind"], [[.35, .99]], head("Wind"))
    assert result.label == "Gunshot, gunfire" and result.risk_level == "CRITICAL"


def test_strong_explosion_never_vetoed_by_environmental_head():
    result = audio(["Explosion", "Wind"], [[.9, .99]], head("Wind"))
    assert result.label == "Explosion" and result.risk_level == "CRITICAL"


def test_learned_wind_corrects_machine_confusion():
    result = audio(["Vehicle", "Wind"], [[.9, .2]], head("Wind"))
    assert result.label == "Wind" and result.risk_level == "LOW"


def test_weak_saw_recovered_only_with_original_model_support():
    assert audio(["Sawing", "Wood"], [[.15, .9]], head("Sawing")).label == "Sawing"
    assert audio(["Sawing", "Music"], [[.01, .9]], head("Sawing")).risk_level == "UNKNOWN"


def test_head_does_not_replace_speech_or_low_confidence_predictions():
    assert audio(["Speech", "Wind"], [[.95, .1]], head("Wind")).label == "Speech"
    assert audio(["Vehicle", "Wind"], [[.9, .1]], head("Wind", .6)).label == "Vehicle"
    assert audio(["Music"], [[.99]], head("Wind")).risk_level == "UNKNOWN"


def test_head_backbone_and_embedding_validation():
    with pytest.raises(ValueError, match="backbone"):
        EnvironmentHead("not-the-backbone")
    # The feature validator must reject malformed model output before matrix math.
    h = object.__new__(EnvironmentHead)
    with pytest.raises(ValueError, match="embeddings"):
        h.predict(np.zeros((2, 10)))


def detection(label="person", confidence=.8, box=None):
    return {"label": label, "confidence": confidence, "bbox": box or [10, 10, 50, 80], "kind": "object"}


def engine(monkeypatch, nano, stronger):
    value = CascadedVisionEngine()
    value.nano_model = "nano"
    value.escalation_model = "stronger"
    value.ready = True
    calls = []

    def detect(model, image, threshold, classes, input_size=None):
        calls.append(model)
        return [d for d in (nano if model == "nano" else stronger) if d["confidence"] >= threshold]

    monkeypatch.setattr(value, "_detect", detect)
    monkeypatch.setattr(config, "LOW_LIGHT_ENHANCEMENT", False)
    monkeypatch.setattr(config, "VISION_ACCURATE_UPLOADS", True)
    monkeypatch.setattr(config, "VISION_DETAIL_INPUT_SIZE", config.INPUT_SIZE)
    return value, calls


def test_upload_uses_one_strong_pass_even_if_nano_would_be_empty(monkeypatch):
    value, calls = engine(monkeypatch, [], [detection()])
    result = value.predict(Image.new("RGB", (100, 100)), skip_motion_check=True)
    assert calls == ["stronger"]
    assert result["stage"] == "STAGE_2_DIRECT" and result["detections"][0]["label"] == "person"
    assert result["timings"]["nano_ms"] == 0


def test_live_empty_nano_gets_periodic_stronger_probe(monkeypatch):
    value, calls = engine(monkeypatch, [], [detection()])
    value.predict(Image.new("RGB", (100, 100)), timestamp=100)
    assert calls == ["nano", "stronger"]


def test_escalation_preserves_confident_nano_target(monkeypatch):
    nano = [detection(), detection("car", .5, [60, 10, 90, 40])]
    value, calls = engine(monkeypatch, nano, [detection("car", .85, [60, 10, 90, 40])])
    result = value.predict(Image.new("RGB", (100, 100)), timestamp=100)
    assert calls == ["nano", "stronger"]
    assert sorted(d["label"] for d in result["detections"]) == ["car", "person"]


def test_stream_reuses_stronger_model_during_active_track_cooldown(monkeypatch):
    value, calls = engine(monkeypatch, [detection(confidence=.5)], [detection()])
    frame = Image.new("RGB", (100, 100))
    value.predict(frame, timestamp=100)
    calls.clear()
    value.predict(frame, timestamp=101)
    assert calls == ["stronger"]
    assert value.last_escalation_time["CAM_DEFAULT"] == 100


def test_merge_is_class_aware_and_keeps_distinct_targets():
    out = CascadedVisionEngine._merge_detections(
        [detection(), detection("car")],
        [detection(confidence=.9), detection(box=[100, 100, 150, 180])],
    )
    assert len(out) == 3 and out[0]["confidence"] == .9


def test_missing_stronger_model_falls_back_to_nano(monkeypatch):
    value, calls = engine(monkeypatch, [detection()], [])
    value.escalation_model = None
    result = value.predict(Image.new("RGB", (100, 100)), skip_motion_check=True)
    assert calls == ["nano"] and len(result["detections"]) == 1


def test_high_detail_upload_and_video_opt_out_use_distinct_sizes(monkeypatch):
    value, _ = engine(monkeypatch, [], [detection()])
    sizes = []

    def detect(model, image, threshold, classes, input_size=None):
        sizes.append(input_size)
        return [detection()]

    monkeypatch.setattr(value, "_detect", detect)
    monkeypatch.setattr(config, "INPUT_SIZE", 640)
    monkeypatch.setattr(config, "VISION_DETAIL_INPUT_SIZE", 1280)
    frame = Image.new("RGB", (320, 240))
    image_result = value.predict(frame, skip_motion_check=True)
    video_result = value.predict(frame, skip_motion_check=True, high_detail=False)
    assert sizes == [640, 1280, 640]
    assert image_result["inference_input_size"] == 1280
    assert video_result["inference_input_size"] == 640


def test_detail_inference_preserves_original_coordinates_and_threshold(monkeypatch):
    value = CascadedVisionEngine()
    seen = {}

    class Scalar:
        def __init__(self, value):
            self.value = value

        def item(self):
            return self.value

    box = SimpleNamespace(cls=[Scalar(0)], conf=[Scalar(.7)],
                          xyxy=[np.asarray([12., 20., 88., 100.])])

    class Model:
        names = {0: "person"}

        def __call__(self, image, **kwargs):
            seen.update(kwargs)
            return [SimpleNamespace(boxes=[box])]

    out = value._detect(Model(), Image.new("RGB", (320, 240)), .45,
                        {"person"}, input_size=1280)
    assert seen["imgsz"] == 1280 and seen["conf"] == .45
    assert out[0]["bbox"] == [12., 20., 88., 100.]


def test_image_api_forwards_detail_preference(client, auth, monkeypatch):
    from backend.main import vision
    from tests.test_api import image_bytes

    seen = []

    def predict(image, **kwargs):
        seen.append(kwargs)
        return {"risk_level": "LOW", "confidence": 0.,
                "model_version": "fixture", "detections": []}

    monkeypatch.setattr(vision, "predict", predict)
    for preference, expected in [(None, True), ("false", False)]:
        data = {"persist": "false"}
        if preference is not None:
            data["high_detail"] = preference
        response = client.post("/api/detect", headers=auth, data=data,
                               files={"image": ("sample.jpg", image_bytes(), "image/jpeg")})
        assert response.status_code == 200, response.text
        assert seen[-1]["high_detail"] is expected
