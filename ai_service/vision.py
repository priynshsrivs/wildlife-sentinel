"""Cascaded Edge AI Vision Classifier with Adaptive Escalation and Context.

Live streams use a nano model with adaptive escalation. Uploads use the stronger
available model directly, avoiding both nano blind spots and duplicate inference.
Integrates motion filtering, multi-target tracking, temporal confirmation, and diurnal/ROI context.
"""

import hashlib
from collections import OrderedDict
import logging
import threading
import time
from datetime import datetime, timezone
import numpy as np
from PIL import Image
from fastapi import HTTPException

import sentinel_config as config
from ai_service.context import (
    evaluate_contextual_threat,
    evaluate_roi_matches,
    get_time_of_day,
)
from ai_service.low_light import analyze_and_enhance_low_light
from ai_service.motion import MotionDetector
from ai_service.taxonomy import ALL_THREAT_CLASSES, WILDLIFE_CLASSES, get_active_classes
from ai_service.temporal import TemporalVerifier
from ai_service.tracker import ObjectTracker

log = logging.getLogger(__name__)


class CascadedVisionEngine:
    def __init__(self):
        self.nano_model = None
        self.escalation_model = None
        self.nano_version = "unavailable"
        self.escalation_version = "unavailable"
        self.hardware_backend = "CPU"
        self.lock = threading.Lock()
        self.processing_lock = threading.RLock()
        self.camera_states = OrderedDict()

        self.motion_detector = MotionDetector(threshold=config.MOTION_THRESHOLD)
        self.tracker = ObjectTracker(
            confirmation_hits=config.TEMPORAL_CONFIRMATION_FRAMES,
            window_seconds=config.TEMPORAL_CONFIRMATION_WINDOW_SECONDS,
        )
        self.temporal_verifier = TemporalVerifier(
            min_frames=config.TEMPORAL_CONFIRMATION_FRAMES,
            window_seconds=config.TEMPORAL_CONFIRMATION_WINDOW_SECONDS,
        )

        self.last_escalation_time: dict[str, float] = {}
        self.ready = False

    @property
    def model(self):
        """Backward-compatibility alias."""
        return self.nano_model

    @model.setter
    def model(self, value):
        self.nano_model = value
        self.ready = value is not None

    @property
    def version(self):
        """Backward-compatibility alias."""
        return self.nano_version

    @version.setter
    def version(self, value):
        self.nano_version = value

    def initialize(self):
        """Load nano and escalation models once with warmup forward pass."""
        try:
            import torch
            from ultralytics import YOLO

            if torch.cuda.is_available():
                self.hardware_backend = f"CUDA ({torch.cuda.get_device_name(0)})"
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                self.hardware_backend = "Apple MPS"
            else:
                self.hardware_backend = "CPU"
                torch.set_num_threads(config.INFERENCE_CPU_THREADS)

            # Stage 1: Nano Model
            nano_path = (
                config.NANO_MODEL_PATH
                if config.NANO_MODEL_PATH.is_file()
                else config.VISION_MODEL_PATH
            )
            if not nano_path.is_file():
                raise FileNotFoundError(f"Nano model not found at {nano_path}")

            self.nano_model = YOLO(str(nano_path))
            with nano_path.open("rb") as f:
                self.nano_version = (
                    "yolo-" + hashlib.file_digest(f, "sha256").hexdigest()[:16]
                )

            # Stage 2: Escalation Model
            if config.ESCALATION_MODEL_PATH.is_file():
                self.escalation_model = YOLO(str(config.ESCALATION_MODEL_PATH))
                with config.ESCALATION_MODEL_PATH.open("rb") as f:
                    self.escalation_version = (
                        "yolo-" + hashlib.file_digest(f, "sha256").hexdigest()[:16]
                    )
            else:
                self.escalation_model = None
                self.escalation_version = "none"

            # Model Warmup: perform dummy inference to eliminate cold-start lag
            dummy = np.zeros((config.INPUT_SIZE, config.INPUT_SIZE, 3), dtype=np.uint8)
            self.nano_model(dummy, verbose=False)
            if self.escalation_model is not None:
                self.escalation_model(dummy, verbose=False)
                if config.VISION_DETAIL_INPUT_SIZE != config.INPUT_SIZE:
                    detail_dummy = np.zeros(
                        (config.VISION_DETAIL_INPUT_SIZE, config.VISION_DETAIL_INPUT_SIZE, 3),
                        dtype=np.uint8,
                    )
                    self.escalation_model(
                        detail_dummy, imgsz=config.VISION_DETAIL_INPUT_SIZE, verbose=False
                    )

            self.ready = True
            log.info(
                "vision_engine_initialized backend=%s nano=%s escalation=%s mode=%s",
                self.hardware_backend,
                self.nano_version,
                self.escalation_version,
                config.VISION_MODE,
            )
        except Exception:
            self.nano_model = None
            self.escalation_model = None
            self.ready = False
            log.exception("vision_initialization_failed")

    def active_track_count(self):
        with self.processing_lock:
            return sum(
                len(tracker.get_active_tracks())
                for _, tracker in self.camera_states.values()
            )

    def predict(self, *args, **kwargs):
        # Tracking and motion state mutate across the full pipeline, not just the model call.
        with self.processing_lock:
            return self._predict(*args, **kwargs)

    def _detect(self, model, image, threshold, target_classes, input_size=None):
        with self.lock:
            result = model(
                image, conf=threshold, imgsz=input_size or config.INPUT_SIZE, verbose=False
            )[0]
        detections = []
        for box in result.boxes:
            label = model.names[int(box.cls[0].item())]
            confidence = float(box.conf[0].item())
            if label in target_classes and confidence >= threshold:
                detections.append({
                    "label": label,
                    "confidence": confidence,
                    "bbox": [float(v) for v in box.xyxy[0].tolist()],
                    "kind": "species" if label in WILDLIFE_CLASSES else "object",
                })
        return detections

    def _detect_with_detail(self, model, image, threshold, target_classes, input_size):
        base = self._detect(model, image, threshold, target_classes,
                            input_size=config.INPUT_SIZE)
        if input_size <= config.INPUT_SIZE:
            return base
        detailed = self._detect(model, image, threshold, target_classes,
                                input_size=input_size)
        # A closer view can miss a target that the full-view detector recognized.
        # Keep independent detections from both scales, without duplicate boxes.
        return self._merge_detections(base, detailed)

    @staticmethod
    def _merge_detections(first, second, iou_threshold=0.6):
        """Preserve independent targets while suppressing same-class duplicates."""
        kept = []
        for detection in sorted(first + second, key=lambda d: -d["confidence"]):
            a = detection["bbox"]
            duplicate = False
            for previous in kept:
                if previous["label"] != detection["label"]:
                    continue
                b = previous["bbox"]
                intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
                    0, min(a[3], b[3]) - max(a[1], b[1])
                )
                union = ((a[2]-a[0])*(a[3]-a[1]) +
                         (b[2]-b[0])*(b[3]-b[1]) - intersection)
                if union > 0 and intersection / union >= iou_threshold:
                    duplicate = True
                    break
            if not duplicate:
                kept.append(detection)
        return kept

    def _predict(
        self,
        image: Image.Image | np.ndarray,
        threshold: float | None = None,
        camera_id: str = "CAM_DEFAULT",
        geofence_status: str = "BUFFER",
        camera_rois: list[dict] | None = None,
        skip_motion_check: bool = False,
        force_escalation: bool = False,
        timestamp: float | None = None,
        high_detail: bool | None = None,
    ) -> dict:
        """Run cascaded anti-poaching inference on an input frame."""
        if not self.ready or self.nano_model is None:
            raise HTTPException(503, "MODEL_ERROR: vision model unavailable")

        conf_threshold = (
            threshold
            if threshold is not None
            else config.DEFAULT_SETTINGS["confidence_threshold"]
        )
        # Independent image uploads favour small-object recall. Video callers
        # explicitly opt out so every sampled frame does not pay this CPU cost.
        detail = skip_motion_check if high_detail is None else high_detail
        input_size = config.VISION_DETAIL_INPUT_SIZE if detail else config.INPUT_SIZE
        now = time.monotonic() if timestamp is None else timestamp
        timings = {}
        if camera_id not in self.camera_states:
            if len(self.camera_states) >= 128:
                expired, _ = self.camera_states.popitem(last=False)
                self.last_escalation_time.pop(expired, None)
            self.camera_states[camera_id] = (
                MotionDetector(threshold=config.MOTION_THRESHOLD),
                ObjectTracker(
                    confirmation_hits=config.TEMPORAL_CONFIRMATION_FRAMES,
                    window_seconds=config.TEMPORAL_CONFIRMATION_WINDOW_SECONDS,
                ),
            )
        self.camera_states.move_to_end(camera_id)
        motion_detector, tracker = self.camera_states[camera_id]
        t_start = time.perf_counter()

        # Step 1: Low-Light Analysis & Selective Enhancement
        t0 = time.perf_counter()
        if config.LOW_LIGHT_ENHANCEMENT:
            processed_image, low_light_enhanced, _luminance = (
                analyze_and_enhance_low_light(image)
            )
        else:
            processed_image, low_light_enhanced, _luminance = image, False, 100.0
        timings["preprocess_ms"] = round((time.perf_counter() - t0) * 1000, 2)

        # Step 2: Motion Detection (Skip compute on static camera scenes)
        t0 = time.perf_counter()
        if config.MOTION_FILTER_ENABLED and not skip_motion_check:
            motion = motion_detector.evaluate(processed_image)
            timings["motion_ms"] = motion.duration_ms
            if not motion.has_motion and not tracker.get_active_tracks():
                # Static scene with no active tracks: return empty immediately
                total_ms = round((time.perf_counter() - t_start) * 1000, 2)
                timings["total_ms"] = total_ms
                return {
                    "label": "NO_DETECTION",
                    "risk_level": "LOW",
                    "detection_level": "BENIGN",
                    "confidence": 0.0,
                    "detections": [],
                    "model_version": self.nano_version,
                    "stage": "STAGE_0_MOTION_FILTER",
                    "skipped_motion": True,
                    "motion_score": motion.score,
                    "low_light_enhanced": low_light_enhanced,
                    "timings": timings,
                }
        else:
            timings["motion_ms"] = 0.0

        # Uploads need one strong pass even when the nano model would see nothing.
        t0 = time.perf_counter()
        target_classes = get_active_classes(config.VISION_MODE)
        escalated = False
        active_model_version = self.nano_version
        stage_name = "STAGE_1_NANO"
        last_esc = self.last_escalation_time.get(camera_id, 0.0)
        cooldown_ok = (now - last_esc) >= config.ESCALATION_COOLDOWN_SECONDS
        direct = self.escalation_model is not None and (
            force_escalation
            or (skip_motion_check and config.VISION_ACCURATE_UPLOADS)
            or (camera_id in self.last_escalation_time and not cooldown_ok
                and tracker.get_active_tracks())
        )
        if direct:
            raw_detections = self._detect_with_detail(
                self.escalation_model, processed_image, conf_threshold, target_classes,
                input_size=input_size,
            )
            timings["nano_ms"] = 0.0
            timings["escalation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            escalated = True
            active_model_version = self.escalation_version
            stage_name = "STAGE_2_DIRECT"
            # Do not extend the live-stream cooldown forever on every direct pass.
            if cooldown_ok or skip_motion_check or force_escalation:
                self.last_escalation_time[camera_id] = now
        else:
            raw = self._detect_with_detail(
                self.nano_model, processed_image,
                min(conf_threshold, config.NANO_CONFIDENCE_LOW), target_classes,
                input_size=input_size,
            )
            timings["nano_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            timings["escalation_ms"] = 0.0
            raw_detections = [d for d in raw if d["confidence"] >= conf_threshold]
            uncertain = not raw_detections or any(
                d["confidence"] < config.NANO_CONFIDENCE_HIGH and d["kind"] == "object"
                for d in raw
            )
            if self.escalation_model is not None and cooldown_ok and uncertain:
                t0 = time.perf_counter()
                stronger = self._detect_with_detail(
                    self.escalation_model, processed_image, conf_threshold, target_classes,
                    input_size=input_size,
                )
                raw_detections = self._merge_detections(raw_detections, stronger)
                timings["escalation_ms"] = round((time.perf_counter() - t0) * 1000, 2)
                escalated = True
                active_model_version = f"{self.nano_version}+{self.escalation_version}"
                stage_name = "STAGE_2_ESCALATION"
                self.last_escalation_time[camera_id] = now

        # Step 5: Object Tracking
        t0 = time.perf_counter()
        if config.TRACKING_ENABLED:
            tracks = tracker.update(raw_detections, timestamp=now)
            timings["tracking_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            if escalated:
                for t in tracks:
                    t.escalated_once = True
        else:
            timings["tracking_ms"] = 0.0

        # Step 6: Spatial Context, Time-of-Day & ROI Evaluation
        tod = get_time_of_day(datetime.now(timezone.utc))
        rois = camera_rois or config.CAMERA_ROIS.get(camera_id, [])
        contextual_detections = evaluate_roi_matches(raw_detections, rois)

        detected_labels = {d["label"] for d in contextual_detections}
        matched_rois = [
            roi for d in contextual_detections for roi in d.get("matched_rois", [])
        ]

        detection_level, risk_level = evaluate_contextual_threat(
            detected_labels,
            time_of_day=tod,
            geofence_status=geofence_status,
            matched_rois=matched_rois,
        )

        if (
            config.VISION_MODE == "WILDLIFE_MONITORING"
            and detected_labels & WILDLIFE_CLASSES
            and not detected_labels & ALL_THREAT_CLASSES
        ):
            risk_level = "MONITORED"
        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        timings["total_ms"] = total_ms

        peak_conf = max((d["confidence"] for d in contextual_detections), default=0.0)
        label_summary = ", ".join(sorted(detected_labels)) or "NO_DETECTION"

        return {
            "label": label_summary,
            "risk_level": risk_level,
            "detection_level": detection_level,
            "confidence": round(peak_conf, 4),
            "detections": contextual_detections,
            "model_version": active_model_version,
            "stage": stage_name,
            "escalated": escalated,
            "time_of_day": tod,
            "low_light_enhanced": low_light_enhanced,
            "hardware_backend": self.hardware_backend,
            "inference_input_size": input_size,
            "inference_scales": ([config.INPUT_SIZE, input_size]
                                 if input_size > config.INPUT_SIZE else [config.INPUT_SIZE]),
            "timings": timings,
        }


vision = CascadedVisionEngine()
