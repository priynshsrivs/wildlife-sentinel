# Final presentation upgrade

This release closes the gaps the manuscript listed as future work, fixes the
live microphone and the reserve map, and redesigns the interface.

## Algorithms from the manuscript, now in the application

| Manuscript item | Where it lives | How to see it |
| --- | --- | --- |
| Bounded least-squares TDOA localizer (Sec. V-B), started at the receiver centroid with box constraints | `ai_service/acoustic_localization.py` (`bounds_m` → `bounded_trf`) | Reserve Map → **Acoustic triangulation**, click the map |
| Position uncertainty from timing noise: covariance `σ_r²(JᵀJ)⁻¹`, GDOP, 95% radius | same file | Error, 95% radius and GDOP shown after each click |
| Queue bridge states PENDING / IN_FLIGHT / ACKNOWLEDGED / QUARANTINED, bounded jittered backoff, lease recovery (Sec. IV-D) | `ai_service/offline_queue.py` (`DelayTolerantQueue.claim/retry_later/quarantine`, `QueueBridge`) | `python scripts/simulate_digital_twin.py`, scenario 4 |
| Retries keep the original event identity; conflicting duplicates are reported | `submit()` conflict count; `POST /api/edge/telemetry` with `Idempotency-Key` (409 on a reused key with a different payload) | `tests/test_paper_algorithms.py::test_edge_telemetry_idempotency` |
| Event-time association with bounded lateness and a recorded outcome when one modality is absent (Sec. IV-A) | `ai_service/association.py` (`EventAssociator`) | Camera Hub → Live Sensors → **Multimodal Fusion** |
| Acknowledge after rendering, measure receipt-to-render time, reconcile from storage on reconnect (Sec. IV-F, VI) | `frontend/src/App.jsx` WebSocket handler | **RENDER n ms** chip in the header |
| Failure matrix: one fault at a time (Sec. VI) | `tests/test_paper_algorithms.py` (failure-matrix tests) | `pytest tests/test_paper_algorithms.py` |

Measured with `python -m evaluation.localization_check`: mean error 0.12 m at
0.1 ms clock jitter (was 0.46 m) after the estimate stopped being rounded to
five decimal places (about 1.1 m). The paper's 150 m disk / 200 m square case
at 1 ms jitter stays under 0.6 m mean (test `test_bounded_solver_meets_objective_o2`).

## Fixes

- **Microphone.** The browser never sent audio anywhere: the camera feed only
  drew a level meter, and only when an environment flag was set. Camera Hub →
  Live Sensors now has a live acoustic sensor. It captures raw audio (echo
  cancellation, noise suppression and auto-gain are off, since they suppress
  gunshots and engines), cuts 3 s windows, resamples to 16 kHz WAV and sends
  each window to YAMNet. Quiet windows skip the model. Only MEDIUM, HIGH and
  CRITICAL windows are stored (`persist_mode=threats`). Errors explain the fix:
  blocked permission, no device, device in use, or an insecure page.
- **Map.** CARTO tiles now need an API key and rendered "API KEY REQUIRED".
  The map now offers four keyless base layers: dark (restyled OpenStreetMap),
  street (OpenStreetMap), satellite (Esri World Imagery) and terrain
  (OpenTopoMap). If tiles cannot load, a notice appears and the grid still
  plots incidents. Patrol cells with no incidents are drawn faintly.
- **SQLite handle leaks.** `with sqlite3.connect()` commits but never closes;
  the edge queue leaked one handle per call (and locked the file on Windows).
- **Bundle size.** Pages and Leaflet load on demand. The main bundle went from
  604 kB to 387 kB.
- Live microphone audio and webcam frames at the same place pair. The pair
  creates a **Fused** incident only when it raises the risk above both inputs,
  so fusion never duplicates an alert.

## No sign-in screen on this computer

The dashboard opens without a token when it runs on the same computer as the
backend. Token-less requests get `LOCAL_OPEN_ACCESS_ROLE` (default `admin`)
only if they come from a loopback address with a loopback `Host`, carry no
reverse-proxy forwarding headers, send a loopback `Origin` (if any) and include
the `X-Sentinel-Client: dashboard` header. Other websites cannot add that
header without a CORS preflight the backend refuses. A wrong token never falls
back to open access. Set `LOCAL_OPEN_ACCESS=false` to restore the token screen.

## Interface

- Glass panels, a slowly moving aurora background and a scroll progress bar.
- A collapsible sidebar grouped into Monitor / Respond / Insights / System.
  Collapse it to an icon rail with tooltips (button or **Ctrl+B**). The browser
  remembers the choice. On phones it becomes a drawer: tap outside it or press
  Esc to close it.
- Panels fade in as they scroll into view on every page. Reduced-motion
  settings turn the animation off.
- A sticky glass header that shows the live render latency.

## Demo script (about 5 minutes)

1. `start.bat`, then **Enter Sentinel** (no token needed on this computer). Collapse and expand the sidebar
   (Ctrl+B).
2. **Camera Hub → Live Sensors**: start the camera and the microphone. Clap
   or play a gunshot clip near the laptop. Watch the spectrum, the YAMNet
   label, and the fused risk.
3. **Reserve Map**: switch between the satellite and terrain base layers. Turn
   on **Acoustic triangulation**, set the jitter to 0.1 ms and click inside
   the node triangle (sub-metre error). Then set it to 10 ms and click again:
   the error and the 95% circle grow.
4. **Threat Alerts**: open the fused incident and explain it.
5. Terminal: `python scripts/simulate_digital_twin.py` shows the offline queue
   retrying and then delivering each event exactly once.
