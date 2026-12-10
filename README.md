# Wildlife Sentinel 🦁

**A software framework for suspicion-adaptive multimodal threat detection, fusion and ranger alerting in wildlife reserves.**

Wildlife Sentinel combines real-time **computer vision (YOLOv8)** and **acoustic event classification (YAMNet)** into an ordinal fused risk score — automatically detecting poachers, unauthorized vehicles, gunshots, chainsaws, or distressed wildlife, and dispatching alerts to field rangers with straight-line response time estimates.

> **Scope: software only.** Wildlife Sentinel is developed and evaluated as software. Inputs are
> uploaded images, video and audio, public datasets (ENA24 camera traps, ESC-50 audio) and,
> optionally, a laptop webcam. No field hardware, edge board or sensor deployment is part of the
> project or its paper. The one hardware integration (an ESP32 alarm bridge) lives in
> [`optional/hardware/`](optional/hardware/README.md) and is not needed to run, test or evaluate
> the system. See [docs/software-scope.md](docs/software-scope.md).

---

**New for the final presentation:** see [the final upgrade notes](docs/final-upgrade.md) for the live microphone sensor, the keyless reserve map, vision–audio fusion, bounded TDOA triangulation, the offline queue bridge, the glass interface and a 5-minute demo script.

See [the interface refresh notes](docs/ui-refresh.md) for changed files, run commands and verification details.
See [the reliability and security audit](docs/audit-fixes.md) for verified fixes, regression tests and backend restart notes.
See [the object-recall improvement report](docs/recall-improvement.md) for the detailed still-image scan, measured gains and processing tradeoffs.

## 1. System Architecture

```
                                  ┌────────────────────────┐
                                  │ Local webcam (optional)│
                                  │   MJPEG Stream (:8080) │
                                  └───────────┬────────────┘
                                              │ (Allowlisted IP)
                                              ▼
Camera Trap (Image/Video)  ──→  YOLO Backend (:8000)   ──→  Vision Result ──┐
                                                                            ├──→ Risk Engine ──→ Combined Risk
Microphone (Audio WAV)     ──→  Audio API    (:5001)   ──→  Audio Result  ──┘
                                                                                  │
                                                                   if HIGH / CRITICAL
                                                                                  ↓
                                                         Backend WebSocket Broadcast (:8000/ws/alerts)
                                                         + Discord Dispatch Outbox (Async Worker)
                                                                                  ↓
                                                               React Frontend Dashboard (:5174)
```

### Services & Port Assignments

- **Backend API**: `http://127.0.0.1:8000` (FastAPI, YOLOv8 vision, incident persistence, rate limits, WebSocket)
- **Audio AI Service**: `http://127.0.0.1:5001` (FastAPI, YAMNet acoustic classifier, paired fusion runner)
- **Frontend Dashboard**: `http://127.0.0.1:5174` (Vite, React, Leaflet maps, live alert feeds, telemetry stats)
- **Camera MJPEG Server**: `http://127.0.0.1:8080` (optional; authenticated local webcam stream)

---

## 2. Project Structure

```
wildlife-sentinel/
├── backend/                    # FastAPI core service
│   ├── cameras.py              # Allowlisted camera connections & health monitoring
│   ├── database.py             # SQLite WAL repository, migrations, incident clustering
│   ├── dispatch.py             # Circular Haversine geofence & Discord dispatch worker
│   ├── main.py                 # REST & WebSocket endpoints
│   ├── media.py                # Upload bounds & decoded media validation
│   ├── middleware.py           # Upload size limiters
│   ├── realtime.py             # WebSocket connection manager with ACK tracking
│   ├── schemas.py              # Pydantic models & GPS validation
│   ├── security.py             # Role-based Bearer auth & single-use WS tickets
│   └── requirements.txt        # Pinned runtime dependencies
│
├── ai_service/                 # Multimodal AI fusion service
│   ├── audio/
│   │   ├── audio_api.py        # FastAPI microservice (port 5001)
│   │   ├── audio_simulator.py  # Standalone audio monitoring runner
│   │   ├── classifier.py       # Unified compatibility classifier interface
│   │   ├── test_yamnet.py      # YAMNet smoke test
│   │   ├── yamnet_classifier.py# TensorFlow / YAMNet acoustic inference
│   │   └── test.wav            # Sample WAV audio fixture
│   ├── pipeline.py             # Paired test-fixture runner
│   ├── risk_engine.py          # Ordinal risk fusion (preserves separate confidences)
│   ├── stream_simulator.py     # Loop test fixtures through fusion pipeline
│   ├── vision.py               # YOLOv8 classifier with explicit failure handling
│   └── test_samples/           # Test fixtures (poachers, wildlife)
│
├── frontend/                   # React + Vite dashboard
│   ├── src/
│   │   ├── api/client.js       # Authenticated HTTP & WebSocket client
│   │   ├── components/         # Reusable UI (AuthGate, CameraFeed, GlassButton, etc.)
│   │   ├── constants/          # Themes, colors, animations
│   │   ├── pages/              # Modular views (Dashboard, Alerts, Map, Analytics, Settings)
│   │   └── utils/              # Alert merging & deduplication utilities
│   ├── tests/                  # Frontend unit tests
│   └── package.json
│
├── scripts/                    # Development, supervisor & testing tooling
│   ├── init_env.py             # Generates secure local .env tokens
│   ├── launch.py               # Process supervisor for all local services
│   └── smoke_system.py         # End-to-end integration smoke runner
│
├── tests/                      # Pytest automated test suite (111+ tests)
│   ├── test_api.py             # API validation, endpoints, RBAC, WS tickets
│   ├── test_audio_video.py     # Audio decoding, video sampling, pipeline errors
│   ├── test_incidents.py       # Deduplication, temporal aggregation, migrations
│   ├── test_policy.py          # Risk matrix, Haversine boundaries, ETA calculations
│   └── test_security_dispatch.py# SSRF checks, rate limits, Discord retry logic
│
├── docs/
│   └── api_contract.md         # Full API specifications, schemas & contracts
├── optional/hardware/          # Optional ESP32 alarm bridge (not part of the software study)
├── mjpeg_server.py             # Optional authenticated local webcam streamer
├── sentinel_config.py          # Centralized configuration & environment loader
├── start.bat                   # Windows one-click service launcher
└── pyproject.toml              # Pytest configuration
```

---

## 3. Vision Pipeline & Model Cascade

```
Camera Frame
     │
     ▼
[Stage 0: Pre-Inference Motion Filter (0.24ms)]
     │
     ├── No Motion (Static Scene) ──→ Discard / Skip Compute (95% compute saved on idle)
     │
     └── Motion Detected / Tracking Active
              │
              ▼
     [Stage 1: Nano Detector (YOLO11n, 33.5ms CPU)]
              │
              ├── High Confidence Known Target ──→ Accept immediately
              ├── No Threat Classes ──────────────→ Filter / Discard
              └── Ambiguous / Medium Confidence Target
                       │
                       ▼
              [Stage 2: Escalation Detector (YOLO11s, 77.4ms CPU)]
                       │
                       ▼
              [Stage 3: Multi-Target Tracker (IoU + Centroid)]
                       │
                       ▼
              [Stage 4: Temporal Confirmation (>=3 frames in 5s)]
                       │
                       ▼
              [Stage 5: Contextual Threat Logic (Diurnal + Geofence + ROI)]
                       │
                       ▼
              Alert Dispatch (Only on Confirmed & Contextual Threats)
```

### Empirical Benchmark Results (Laptop CPU)

Measured on a laptop Intel/AMD x86_64 CPU (PyTorch 2.14 / Ultralytics 8.4):

| Pipeline Stage / Model | Params | Binary Size | Mean Latency | P95 Latency | Throughput | Process RAM |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Stage 0: Motion Filter** | — | — | **0.24 ms** | **0.28 ms** | **4,230 FPS** | < 1 MB |
| **Low-Light CLAHE** | — | — | **2.90 ms** | **3.17 ms** | **345 FPS** | < 2 MB |
| **Stage 1: YOLO11n (Default)** | **2.62M** | **5.4 MB** | **33.5 ms** | **37.4 ms** | **29.9 FPS** | **157 MB** |
| **Stage 2: YOLO11s (Escalation)** | **9.46M** | **18.4 MB** | **77.4 ms** | **86.2 ms** | **12.9 FPS** | **128 MB** |
| *Legacy: YOLOv8x (Deprecated)* | *68.23M* | *130.5 MB* | *811.3 ms* | *855.7 ms* | *1.2 FPS* | *567 MB* |

### Model Efficiency Gains
- **Inference Speedup**: YOLO11n is **24.2x faster** than YOLOv8x.
- **Binary Footprint**: **24.4x smaller** storage size (5.4 MB vs 130.5 MB).
- **RAM Efficiency**: Uses **27.7%** of the memory footprint of YOLOv8x.
- **Static Filter Savings**: Pre-YOLO motion filter skips neural inference on static scenes, saving **~33.3ms per frame** (95% idle compute savings).
- **Decoupled Capture Buffer**: Latest-frame-wins circular ring buffer prevents camera lag and video stalling.

### Suspicion-Adaptive Compute Policy

The system spends compute in proportion to suspicion: it skips or scans with
YOLO11n at 320 px while the forest is quiet, watches at 640 px when audio or
evidence rises, and escalates to YOLO11s only when there is a visual candidate
to verify. Audio events wake the camera, visual evidence lowers the audio
threshold, and evidence from tagged rangers on shift or permit holders is
discounted, so the output is a suspicion level for human review rather than a
guilt label. Details and equations: `docs/suspicion-adaptive-policy.md`.

Benchmark on public ENA24 camera-trap frames and ESC-50 audio (5 seeds,
31.7 h of episodes; method and limitations in `evaluation/README.md`):

| Policy | Event recall | False alerts / h | Vision GFLOPs / h |
| :--- | :--- | :--- | :--- |
| Always YOLO11n, vision only | 0.647 | 3.42 | 48,046 |
| Existing rule governor, vision only | 0.647 | 3.42 | 200,589 |
| Always YOLO11n, audio + vision | 0.902 | 5.64 | 48,046 |
| **Suspicion-adaptive (full)** | **0.902** | **4.68** | **26,467** |
| Suspicion-adaptive without authorization | 0.902 | 9.30 | 30,929 |

Reproduce with `python -m evaluation.benchmark`.

---

## 4. Threat Levels & Policy

| Level | Severity | Trigger | System Response |
|---|---|---|---|
| 🔴 `CRITICAL` | 4 | Weapon detected, or person + vehicle in restricted zone at night, or both Vision AND Audio are HIGH/CRITICAL | Immediate ranger dispatch queued + WebSocket push |
| 🟠 `HIGH` | 3 | Vehicle in reserve, person in CORE zone, or high-threat acoustic event (Gunshot, Chainsaw) | Ranger dispatch queued + WebSocket push |
| 🟡 `MEDIUM` | 2 | Suspicious human activity in buffer zone or acoustic anomaly | Logged & monitored |
| 🟢 `MONITORED` | 1 | Wildlife sightings (in `WILDLIFE_MONITORING` mode) | Logged & tracked |
| ⚪ `LOW` | 0 | Ambient environment / static scene | Filtered before storage |

### Anti-Poaching Taxonomy vs Wildlife Separation
- **`ANTI_POACHING` Mode (Default)**: Ignores ordinary wildlife (`elephant`, `zebra`, `giraffe`, `bird`, `dog`, etc.) to conserve compute and eliminate false alarms. Focuses exclusively on threat targets: `person`, `car`, `motorcycle`, `truck`, `boat`, `firearm`, `chainsaw`, `snare`, `hunting_equipment`.
- **`WILDLIFE_MONITORING` Mode**: Tracks both wildlife and human activity for conservation census studies.

### Safe Failure Protocol
Failures are **never silently downgraded to LOW**:
- Unreadable audio/video → `SENSOR_ERROR`
- Model crashes/missing files → `MODEL_ERROR`
- Unreachable microservices → `UNAVAILABLE`
- Invalid payloads or coordinates → `INPUT_ERROR`
- Unrecognized signals → `UNKNOWN`

---

## 4. Quickstart

### Prerequisites
- **Python**: 3.13 (64-bit)
- **Node.js**: 24 with `npm`

### One-Click Launch (Windows)
Double-click `start.bat` or run from PowerShell:
```powershell
.\start.bat
```
`start.bat` creates `.venv` when needed, installs the pinned backend requirements, preserves an existing `.env`, and synchronizes frontend dependencies with `package-lock.json` using `npm ci`. It also installs the official YAMNet audio model once (14 MB) with a pinned SHA256 checksum. It starts only this checkout's services and opens the browser after they respond. Existing services on required ports cause a clear error; they are never killed or silently reused.

```powershell
.\start.bat --setup                 # Install/refresh dependencies without starting services
.\start.bat --check                 # Check configuration, dependencies and ports without installing
.\start.bat --frontend-port 5175     # Use another frontend port through the guarded local proxy
.\start.bat --camera                # Also start the optional local webcam streamer
.\start.bat --no-browser            # Start services without opening a browser
```

Default service ports are backend 8000, audio 5001 and frontend 5174; `--camera` also uses 8080. Ctrl+C stops the services started by this launcher. Logs append under the configured `DATA_DIR/logs` directory. Missing model files may leave inference degraded; startup reports that status instead of claiming the models are ready. Role tokens stay in `.env` and are not printed by the launcher.

Audio setup can also be run independently with `.venv\Scripts\python.exe -m scripts.setup_audio_model`.
`YAMNET_MODEL_PATH` defaults to `models/yamnet`; relative paths are resolved from the repository,
regardless of the current terminal directory. Existing custom models are preserved. First setup
requires internet access; subsequent starts use the installed model offline. Inference never downloads
models. See the [official YAMNet tutorial](https://www.tensorflow.org/hub/tutorials/yamnet).
Audio uploads accept WAV, MP3, FLAC and OGG recordings of 0.1–30 seconds, up to 20 MB,
at 8–192 kHz with one or two channels. Camera Hub displays the acoustic label, score, risk and
persistence receipt after an upload. Restart services after installing a previously missing model.

---

### Manual Setup (Step-by-Step)

#### 1. Set Up Python Virtual Environment
```bash
# Windows: create virtual environment
py -3.13 -m venv .venv
# macOS/Linux: python3.13 -m venv .venv

# Activate environment
# On Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
```

#### 2. Generate Local Security Credentials
```bash
python -m scripts.init_env
```
This generates a local `.env` file populated with unique, secure tokens for `ADMIN_API_TOKEN`, `OPERATOR_API_TOKEN`, `VIEWER_API_TOKEN`, `SERVICE_API_TOKEN`, and `CAMERA_STREAM_TOKEN`.

#### 3. Install Frontend Dependencies
```bash
cd frontend
npm ci
cd ..
```

#### 4. Run All Services with Supervisor
```bash
python -m scripts.launch
```
To also launch the optional local webcam streamer:
```bash
python -m scripts.launch --camera
```

Open `http://127.0.0.1:5174` in your browser. On this computer the dashboard opens directly, without a token: the backend grants the `LOCAL_OPEN_ACCESS_ROLE` (default `admin`) only to requests from a loopback address with a loopback `Host`, no reverse-proxy forwarding headers, a loopback `Origin` if one is sent, and the dashboard's `X-Sentinel-Client` header (other websites cannot add it without a CORS preflight the backend refuses). Cameras, the audio service and other machines still need role tokens. Set `LOCAL_OPEN_ACCESS=false` in `.env` to bring back the token sign-in screen, for example before serving the dashboard to a network.

---

### Running Individual Services Separately

```bash
# Backend API (Port 8000)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Audio AI Service (Port 5001)
python -m uvicorn ai_service.audio.audio_api:app --host 127.0.0.1 --port 5001

# Frontend Vite Dev Server (Port 5174)
cd frontend && npm run dev

# Optional authenticated webcam streamer (Port 8080)
python mjpeg_server.py
```

---

## 5. Security Architecture

1. **Role-Based Access Control (RBAC)**:
   - `viewer`: Read-only access to stats, alerts, cameras.
   - `operator`: Sensor detection ingestion, alert resolution and log clearing.
   - `admin`: All operator actions and system configuration.
   - `service`: Internal inter-service communication token.
2. **WebSocket Single-Use Tickets**:
   - Clients exchange their token for a short-lived, single-use ticket via `POST /api/auth/ws-ticket`.
   - Credentials are never exposed in WebSocket URL query strings.
3. **SSRF Protection on Remote Streams**:
   - Camera endpoints must use registered IDs and explicitly allowlisted IP addresses.
   - Cloud metadata IP (`169.254.169.254`), loopback, and internal addresses are blocked.
4. **Decoupled Media Storage**:
   - Image evidence is stored on the filesystem under `data/images/` and served via `/api/alerts/{id}/image`.
   - Database files (`*.db`, `*.db-wal`, `*.db-shm`) are excluded from version control.
5. **Rate Limiting & Upload Bounding**:
   - Endpoints are protected by `slowapi` rate limits.
   - Strict size and decompression limits for images (10MB, 16MP), audio (20MB, 30s), and video (100MB, 120s).

---

## 6. Testing & Quality Assurance

### Run Backend Test Suite
```bash
pytest
```
*Executes 111 unit, integration, and security tests covering risk fusion, Haversine geofences, ETA estimation, incident deduplication, RBAC, SSRF rejection, and database migrations.*

### Run Frontend Test Suite
```bash
cd frontend
npm test
```
*Verifies in-memory credential storage, WebSocket ticket handling, failed-response propagation, and bounded alert merging.*

### Run Frontend Lint & Build
```bash
cd frontend
npm run lint
npm run build
```

### Run Vision Benchmark (Latency, FPS, Memory)
```bash
python scripts/benchmark_vision.py
```
*Benchmarks Motion Filter (0.24ms), Low-light CLAHE (2.9ms), YOLO11n vs YOLO11s vs YOLOv8x latency distributions, throughput (FPS), and process memory consumption.*

### Run Vision Pipeline Evaluation & False-Positive Rejection Test
```bash
python scripts/evaluate_vision.py
```
*Evaluates static-scene motion suppression (95% compute saved), low-light triggers, anti-poaching taxonomy filtering, and multi-frame temporal confirmation.*

### Run End-to-End System Smoke Test
```bash
python -m scripts.smoke_system
```
*Spawns an isolated test environment with real YOLO and YAMNet models, exercises all endpoints, tests paired multimodal fusion, and validates incident resolution.*


---

## 7. Demo & Simulation Tools

Run the included stream simulator with test fixtures:
```bash
python -m ai_service.stream_simulator
```
Run single-shot CLI multimodal pipeline:
```bash
python -m ai_service.pipeline
```
*(Demo executions are tagged with `mode: DEMO` and do not pollute production databases or dispatch alerts).*

---

## 8. Optional Hardware Integrations (not part of the software study)

Nothing in this section is needed to run, test or evaluate Wildlife Sentinel, and none of it is
claimed in the paper. It is kept for demos only. Code: [`optional/hardware/`](optional/hardware/README.md).

### ESP32 alarm bridge

With the website running, connect the ESP32 by USB, install `optional/hardware/requirements.txt`, then run
`optional\hardware\start_hardware.bat` in a second terminal. It uses COM7 by default; use
`optional\hardware\start_hardware.bat --port COM8` for another port,
or configure `HARDWARE_SERIAL_PORT` in `.env`. Close Arduino Serial Monitor before connecting.

| Unresolved HIGH/CRITICAL detection | Existing ESP32 command | Alarm |
| --- | --- | --- |
| Person, gunshot/gunfire, explosion | `PERSON` | Continuous buzzer, red LED |
| Car, vehicle, engine, chainsaw, sawing | `CAR` | Interval buzzer, red LED |
| No remaining matching alerts | `SAFE` | Buzzer off, green LED |

Continuous alarms take priority. Speech, wildlife, ambient sounds and uncertain classifications
do not activate the alarm. Resolve or clear all matching alerts to stop it. The listener scans
all unresolved alert pages and reconnects after USB interruptions. Backend failures retain the
last commanded state. Ctrl+C sends `SAFE` and closes the serial port. Firmware must already
support `SAFE`, `CAR` and `PERSON` at 115200 baud; no firmware change is required for that version.
