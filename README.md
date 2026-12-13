<div align="center">

<img src="docs/media/banner.jpg" alt="Wildlife Sentinel: every reserve needs a night shift" width="100%">

<h3>Suspicion-adaptive multimodal threat detection, fusion and ranger alerting for wildlife reserves</h3>

<p>
  <img alt="Python 3.13" src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-149ECA?style=flat-square&logo=react&logoColor=white">
  <img alt="Vite" src="https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white">
  <img alt="YOLO11" src="https://img.shields.io/badge/Vision-YOLO11-111F68?style=flat-square">
  <img alt="YAMNet" src="https://img.shields.io/badge/Audio-YAMNet-FF6F00?style=flat-square&logo=tensorflow&logoColor=white">
  <img alt="Tests" src="https://img.shields.io/badge/tests-285%20passing-2EA44F?style=flat-square">
</p>

<p>
  <a href="#-quickstart"><b>Quickstart</b></a> ·
  <a href="#-how-it-works"><b>How it works</b></a> ·
  <a href="#-results"><b>Results</b></a> ·
  <a href="#-tour-of-the-interface"><b>Tour</b></a> ·
  <a href="docs/api_contract.md"><b>API</b></a> ·
  <a href="docs/final-upgrade.md"><b>Demo script</b></a>
</p>

</div>

---

**Wildlife Sentinel** watches a reserve with cameras and microphones, fuses what it **sees** (YOLO11) with what it **hears** (YAMNet) into one ordinal risk score, and tells rangers where to go. It detects people, vehicles, gunshots and chainsaws, triangulates sounds across field nodes, and pushes alerts to a live command center in real time. Compute is spent in proportion to suspicion, so a quiet forest costs almost nothing to watch.

<div align="center">
  <a href="docs/media/demo.mp4">
    <img src="docs/media/demo-preview.gif" alt="Demo: the detection lens on the landing page, a live critical alert arriving on the dashboard, and acoustic triangulation on the reserve map" width="100%">
  </a>
  <p><a href="docs/media/demo.mp4"><b>▶ Watch the full 60-second demo</b></a></p>
  <sub><i>Recorded against a mocked API. Landing scenes are illustrative; the live alert is pushed over the real WebSocket path.</i></sub>
</div>

## ✨ Highlights

<table>
<tr>
<td width="33%" valign="top">

### 👁️ Vision cascade
Motion filter (0.24 ms) gates a **YOLO11n** detector that escalates to **YOLO11s** only for ambiguous targets, then tracks and confirms over time before alerting.

</td>
<td width="33%" valign="top">

### 🎧 Acoustic sensing
**YAMNet** classifies 3 s windows from uploads or the live browser microphone and flags gunshots, chainsaws, engines and explosions.

</td>
<td width="33%" valign="top">

### 🔗 Vision + audio fusion
Event-time association pairs sightings and sounds at the same site within a few seconds, so a person **and** a chainsaw becomes one critical incident.

</td>
</tr>
<tr>
<td valign="top">

### 📍 TDOA localization
A bounded trust-region solver triangulates a sound from arrival times at three or more field nodes and reports error, GDOP and a 95 % radius.

</td>
<td valign="top">

### 🧠 Suspicion-adaptive compute
Audio wakes the camera, visual evidence lowers the audio threshold, and tagged rangers or permits discount evidence. **45 % less vision compute** at equal recall.

</td>
<td valign="top">

### 🛡️ Built to fail safely
Role-based tokens, single-use WebSocket tickets, SSRF allowlists, upload bounds and rate limits. Failures surface as `SENSOR_ERROR` or `MODEL_ERROR`, never as a silent "all clear".

</td>
</tr>
</table>

> [!NOTE]
> **Scope: software only.** Wildlife Sentinel is developed and evaluated as software. Inputs are uploaded images, video and audio, public datasets (ENA24 camera traps, ESC-50 audio) and, optionally, a laptop webcam and microphone. No field hardware is part of the project or its paper. The one hardware integration, an ESP32 alarm bridge, lives in [`optional/hardware/`](optional/hardware/README.md). See [docs/software-scope.md](docs/software-scope.md).

## 🖥️ Tour of the interface

<table>
<tr>
<td width="50%"><img src="docs/media/dashboard.webp" alt="Command center dashboard"></td>
<td width="50%"><img src="docs/media/threat-alerts.webp" alt="Threat alert log with ranger feedback"></td>
</tr>
<tr>
<td align="center"><b>Command center</b><br><sub>Live incidents, sensor health and the current compute mode</sub></td>
<td align="center"><b>Threat alerts</b><br><sub>Severity filters, explanations and ranger feedback for retraining</sub></td>
</tr>
<tr>
<td><img src="docs/media/map-triangulation.webp" alt="Reserve map with acoustic triangulation"></td>
<td><img src="docs/media/camera-hub-fusion.webp" alt="Camera hub with live acoustic sensor and fusion panel"></td>
</tr>
<tr>
<td align="center"><b>Reserve map</b><br><sub>Keyless OpenStreetMap, geofence and TDOA sound localization</sub></td>
<td align="center"><b>Camera hub</b><br><sub>Live microphone sensor and vision + audio fusion outcomes</sub></td>
</tr>
<tr>
<td><img src="docs/media/analytics.webp" alt="Analytics page"></td>
<td><img src="docs/media/landing-hero.webp" alt="Landing page hero"></td>
</tr>
<tr>
<td align="center"><b>Analytics</b><br><sub>Activity by hour, severity and sensing modality</sub></td>
<td align="center"><b>Landing page</b><br><sub>Seven scroll-driven scenes that explain the system</sub></td>
</tr>
</table>

<details>
<summary><b>📱 Mobile</b></summary>
<br>
<p align="center">
  <img src="docs/media/mobile-landing.webp" alt="Landing page on a phone" width="280">
  &nbsp;&nbsp;
  <img src="docs/media/mobile-dashboard.webp" alt="Dashboard on a phone" width="280">
</p>
</details>

<sub>Screenshots and the demo video are generated with mocked data by <code>README=1 node frontend/tests/ui-screenshots.cjs docs/media</code> and <code>node frontend/tests/demo-video.cjs</code>. The fusion and triangulation panels show real outputs of the project's own association and TDOA code.</sub>

## ⚙️ How it works

```mermaid
flowchart LR
    subgraph Inputs
        CAM["📷 Camera trap<br/>image · video · webcam"]
        MIC["🎙️ Microphone<br/>upload · live browser mic"]
    end

    subgraph Edge AI
        MF["Motion filter<br/>0.24 ms"] --> Y1["YOLO11n<br/>33.5 ms"]
        Y1 -- ambiguous --> Y2["YOLO11s<br/>77.4 ms"]
        Y1 & Y2 --> TR["Tracker +<br/>temporal confirm"]
        YA["YAMNet<br/>3 s windows"]
    end

    CAM --> MF
    MIC --> YA
    TR --> FU{{"Event-time fusion<br/>+ suspicion engine"}}
    YA --> FU
    YA -. wakes camera .-> MF
    FU --> RISK["Ordinal risk<br/>LOW → CRITICAL"]
    RISK --> WS["⚡ WebSocket push"]
    RISK --> DIS["📨 Dispatch outbox"]
    RISK --> TDOA["📍 TDOA localization"]
    WS --> UI["🖥️ React command center"]
```

| Service | Address | Role |
| :--- | :--- | :--- |
| Backend API | `http://127.0.0.1:8000` | FastAPI, YOLO vision, incidents, fusion, WebSocket alerts |
| Audio service | `http://127.0.0.1:5001` | FastAPI, YAMNet acoustic classifier |
| Dashboard | `http://127.0.0.1:5174` | React 19, Vite, Leaflet, framer-motion |
| Webcam streamer | `http://127.0.0.1:8080` | Optional authenticated MJPEG stream |

<details>
<summary><b>Vision cascade in detail</b></summary>

```
Camera frame
  └─ Stage 0  Motion filter (0.24 ms) ── static scene ──> skip (95 % idle compute saved)
       └─ Stage 1  YOLO11n (33.5 ms CPU)
            ├─ confident known target ──> accept
            ├─ no threat classes ───────> discard
            └─ ambiguous ──> Stage 2  YOLO11s (77.4 ms CPU)
                 └─ Stage 3  Multi-target tracker (IoU + centroid)
                      └─ Stage 4  Temporal confirmation (≥ 3 frames in 5 s)
                           └─ Stage 5  Context: time of day, geofence, region of interest
                                └─ Alert dispatch (confirmed, contextual threats only)
```

</details>

<details>
<summary><b>Threat levels and safe failure</b></summary>

| Level | Severity | Trigger | Response |
| :--- | :---: | :--- | :--- |
| 🔴 `CRITICAL` | 4 | Weapon; person + vehicle in a restricted zone at night; or vision **and** audio both HIGH/CRITICAL | Ranger dispatch + WebSocket push |
| 🟠 `HIGH` | 3 | Vehicle in the reserve, person in the core zone, gunshot or chainsaw | Ranger dispatch + WebSocket push |
| 🟡 `MEDIUM` | 2 | Suspicious human activity in the buffer zone, acoustic anomaly | Logged and monitored |
| 🟢 `MONITORED` | 1 | Wildlife sighting (`WILDLIFE_MONITORING` mode) | Logged and tracked |
| ⚪ `LOW` | 0 | Ambient scene | Filtered before storage |

**`ANTI_POACHING` mode** (default) ignores ordinary wildlife and focuses on `person`, `car`, `motorcycle`, `truck`, `boat`, `firearm`, `chainsaw`, `snare` and `hunting_equipment`. **`WILDLIFE_MONITORING` mode** tracks wildlife and people for census studies.

Failures are never silently downgraded to `LOW`: unreadable media → `SENSOR_ERROR`, model problems → `MODEL_ERROR`, unreachable services → `UNAVAILABLE`, bad payloads → `INPUT_ERROR`, unrecognized signals → `UNKNOWN`.

</details>

## 📊 Results

**Suspicion-adaptive policy** on public ENA24 camera-trap frames and ESC-50 audio (5 seeds, 31.7 h of episodes; method and limitations in [`evaluation/README.md`](evaluation/README.md)):

| Policy | Event recall | False alerts / h | Vision GFLOPs / h |
| :--- | :---: | :---: | :---: |
| Always YOLO11n, vision only | 0.647 | 3.42 | 48,046 |
| Existing rule governor, vision only | 0.647 | 3.42 | 200,589 |
| Always YOLO11n, audio + vision | 0.902 | 5.64 | 48,046 |
| **Suspicion-adaptive (full)** | **0.902** | **4.68** | **26,467** |
| Suspicion-adaptive without authorization | 0.902 | 9.30 | 30,929 |

Reproduce with `python -m evaluation.benchmark`. Equations and design: [docs/suspicion-adaptive-policy.md](docs/suspicion-adaptive-policy.md).

**Vision models on a laptop CPU** (PyTorch 2.14, Ultralytics 8.4):

| Stage / model | Params | Size | Mean latency | P95 | Throughput | RAM |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Motion filter | | | **0.24 ms** | 0.28 ms | 4,230 FPS | < 1 MB |
| Low-light CLAHE | | | **2.90 ms** | 3.17 ms | 345 FPS | < 2 MB |
| **YOLO11n** (default) | 2.62 M | 5.4 MB | **33.5 ms** | 37.4 ms | 29.9 FPS | 157 MB |
| **YOLO11s** (escalation) | 9.46 M | 18.4 MB | **77.4 ms** | 86.2 ms | 12.9 FPS | 128 MB |
| *YOLOv8x (retired)* | *68.23 M* | *130.5 MB* | *811.3 ms* | *855.7 ms* | *1.2 FPS* | *567 MB* |

YOLO11n is **24.2× faster** and **24.4× smaller** than the retired YOLOv8x, using 27.7 % of its memory.

## 🚀 Quickstart

**Requirements:** Python 3.13 (64-bit) and Node.js 24.

### Windows, one click

```powershell
.\start.bat
```

`start.bat` creates `.venv`, installs pinned dependencies, keeps an existing `.env`, runs `npm ci`, installs the YAMNet model once (14 MB, SHA-256 pinned), starts the services and opens the browser. Busy ports cause a clear error; nothing is killed or silently reused.

| Option | Effect |
| :--- | :--- |
| `--setup` | Install or refresh dependencies without starting |
| `--check` | Check configuration, dependencies and ports only |
| `--frontend-port 5175` | Serve the dashboard on another port |
| `--camera` | Also start the optional webcam streamer |
| `--no-browser` | Do not open a browser |

Open **http://127.0.0.1:5174**. On your own computer the dashboard opens directly, without a token. Set `LOCAL_OPEN_ACCESS=false` in `.env` to require sign-in, for example before serving it on a network.

<details>
<summary><b>Manual setup (Windows, macOS, Linux)</b></summary>

```bash
# 1. Python environment
py -3.13 -m venv .venv            # macOS/Linux: python3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1      # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt

# 2. Local credentials (writes .env with unique role tokens)
python -m scripts.init_env

# 3. Audio model (once; inference never downloads models)
python -m scripts.setup_audio_model

# 4. Frontend dependencies
cd frontend && npm ci && cd ..

# 5. Start everything under the supervisor (add --camera for the webcam streamer)
python -m scripts.launch
```

Or run each service on its own:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
python -m uvicorn ai_service.audio.audio_api:app --host 127.0.0.1 --port 5001 --no-proxy-headers
cd frontend && npm run dev
python mjpeg_server.py            # optional webcam streamer
```

Keep `--no-proxy-headers`: without it uvicorn trusts `X-Forwarded-For` from local callers, who could then pick the address that rate limits count against.

`YAMNET_MODEL_PATH` defaults to `models/yamnet`. Audio uploads accept WAV, MP3, FLAC and OGG, 0.1–30 s, up to 20 MB, 8–192 kHz, mono or stereo.

</details>

<details>
<summary><b>Local open access, in detail</b></summary>

The backend grants `LOCAL_OPEN_ACCESS_ROLE` (default `admin`) only to requests that come from a loopback address with a loopback `Host`, carry no reverse-proxy forwarding headers, send a loopback `Origin` if any, and include the dashboard's `X-Sentinel-Client` header. Other websites cannot add that header without a CORS preflight the backend refuses. Cameras, the audio service and other machines still need role tokens.

</details>

## 🔐 Security

- **Role-based access:** `viewer` (read), `operator` (ingest, resolve), `admin` (configure), `service` (inter-service).
- **Single-use WebSocket tickets** from `POST /api/auth/ws-ticket`; tokens never appear in URLs.
- **SSRF protection:** remote streams need registered IDs and allowlisted addresses; metadata, loopback and internal ranges are blocked.
- **Bounded inputs:** images 10 MB / 16 MP, audio 20 MB / 30 s, video 100 MB / 120 s, plus `slowapi` rate limits.
- **Evidence on disk** under `data/images/`, served through `/api/alerts/{id}/image`; databases stay out of version control.

Full audit and regression tests: [docs/audit-fixes.md](docs/audit-fixes.md).

## 🧪 Testing

```bash
pytest                                  # 285 backend, security and algorithm tests
cd frontend && npm test                 # frontend unit tests
cd frontend && npm run lint && npm run build
python scripts/benchmark_vision.py      # latency, FPS and memory per model
python scripts/evaluate_vision.py       # motion suppression, taxonomy, temporal confirmation
python -m scripts.smoke_system          # end-to-end run with real YOLO and YAMNet models
```

Demo tools: `python -m ai_service.stream_simulator` loops test fixtures through the fusion pipeline, and `python -m ai_service.pipeline` runs a single paired pass. Demo runs are tagged `mode: DEMO` and never dispatch alerts.

## 📁 Project structure

```
wildlife-sentinel/
├── backend/            FastAPI service: API, incidents, dispatch, security, WebSocket
├── ai_service/         Vision, YAMNet audio, risk fusion, association, TDOA localization
├── frontend/           React 19 + Vite command center and landing page
├── evaluation/         Suspicion-adaptive benchmark on ENA24 and ESC-50
├── scripts/            Launcher, environment setup, benchmarks, smoke tests
├── tests/              Pytest suite
├── docs/               API contract, design notes, audits, manuscript
├── optional/hardware/  ESP32 alarm bridge (not part of the software study)
├── sentinel_config.py  Central configuration
└── start.bat           Windows one-click launcher
```

## 📚 Documentation

| Document | What it covers |
| :--- | :--- |
| [Final upgrade notes](docs/final-upgrade.md) | Live microphone, keyless map, fusion, TDOA, offline queue, 5-minute demo script |
| [API contract](docs/api_contract.md) | Endpoints, schemas and error contracts |
| [Suspicion-adaptive policy](docs/suspicion-adaptive-policy.md) | Equations behind the compute policy |
| [Landing page design](docs/landing-design.md) | The seven scroll scenes and their motion |
| [Interface refresh](docs/ui-refresh.md) | Glass UI, changed files and verification |
| [Reliability and security audit](docs/audit-fixes.md) | Verified fixes and regression tests |
| [Object-recall improvement](docs/recall-improvement.md) | Still-image scan, measured gains and trade-offs |
| [Software scope](docs/software-scope.md) | What is and is not part of the study |

<details>
<summary><b>🔌 Optional hardware: ESP32 alarm bridge</b></summary>

Nothing here is needed to run, test or evaluate Wildlife Sentinel, and none of it is claimed in the paper. Code: [`optional/hardware/`](optional/hardware/README.md).

With the website running, connect the ESP32 by USB, install `optional/hardware/requirements.txt`, then run `optional\hardware\start_hardware.bat` in a second terminal. It uses COM7 by default; pass `--port COM8` or set `HARDWARE_SERIAL_PORT` in `.env`. Close Arduino Serial Monitor first.

| Unresolved HIGH/CRITICAL detection | ESP32 command | Alarm |
| :--- | :--- | :--- |
| Person, gunshot, explosion | `PERSON` | Continuous buzzer, red LED |
| Car, vehicle, engine, chainsaw | `CAR` | Interval buzzer, red LED |
| No matching alerts left | `SAFE` | Buzzer off, green LED |

Continuous alarms take priority. Wildlife, speech and uncertain classifications never trigger it. The listener reconnects after USB interruptions, keeps the last state on backend failures, and sends `SAFE` on Ctrl+C. Firmware must support `SAFE`, `CAR` and `PERSON` at 115200 baud.

</details>

---

<div align="center">
<sub>Built to help rangers protect wildlife. Contributions and issues are welcome.</sub>
</div>
