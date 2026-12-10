# Software-only scope

Wildlife Sentinel is developed, evaluated and written up as a software system. The team has no
field hardware, and the paper reports no hardware results.

## In scope (paper and evaluation)

| Part | Code | Evidence |
| --- | --- | --- |
| Vision pipeline (motion filter, YOLO11n/YOLO11s cascade, tracker, temporal confirmation) | `ai_service/vision.py`, `motion.py`, `tracker.py`, `temporal.py` | `scripts/benchmark_vision.py` (laptop CPU) |
| Audio classification (YAMNet) | `ai_service/audio/` | ESC-50 in `evaluation/` |
| Suspicion-adaptive compute policy, audio wake, authorization | `ai_service/suspicion_policy.py`, `cross_modal.py`, `authorization.py` | `python -m evaluation.benchmark` |
| Risk fusion, governor, uncertainty, evidence | `ai_service/risk_engine.py`, `governor.py`, `uncertainty.py`, `evidence.py` | unit tests, benchmark baselines |
| Acoustic TDOA localization | `ai_service/acoustic_localization.py` | simulated arrivals only |
| Backend API, persistence, WebSocket, dispatch outbox | `backend/` | `pytest` |
| Dashboard | `frontend/` | `npm test` |

Inputs are uploaded files, public datasets (ENA24 camera traps, ESC-50 audio, COCO people) and
the team's own consented video clips. A "camera node" in the docs is a simulated sensor stream.

## Optional, not claimed

| Part | Where | Status |
| --- | --- | --- |
| ESP32 alarm bridge (buzzer and LEDs over USB serial) | `optional/hardware/` | Demo only; can be deleted |
| Local webcam stream | `mjpeg_server.py`, `start.bat --camera` | Optional live input from a laptop webcam; uses no special hardware |

## Out of scope

Edge boards (Raspberry Pi, Jetson), PIR sensors, microphone arrays, GPS-synchronized clocks,
solar power and field deployment. The paper names these as future work only.
