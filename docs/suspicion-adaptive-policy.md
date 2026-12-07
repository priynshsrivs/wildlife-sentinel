# Suspicion-adaptive compute policy

Compute is spent in proportion to suspicion. A simulated camera node stays cheap while
the forest is quiet and escalates sensing and model size only as multimodal
evidence and context accumulate. The output is a suspicion level for human
review, never a guilt label.

Code: `ai_service/suspicion_policy.py` (policy and engine),
`ai_service/cross_modal.py` (audio wake), `ai_service/authorization.py`
(roster and permits), `backend/suspicion.py` (API state). Evaluation:
`evaluation/README.md`.

## Definitions

One decision per control step t (1 s by default).

* Evidence from cue i observed at time t_i with confidence c_i and category
  weight w_i decays with half-life h (20 s): `e_i(t) = w_i c_i exp(-λ (t - t_i))`,
  `λ = ln 2 / h`.
* **Hard cues** (gunshot, explosion, chainsaw, firearm, snare) form
  `E_h(t) = Σ e_i(t)`. Authorization never discounts them.
* **Soft cues** (person, vehicle, footsteps, engine, speech, generic suspicious
  sound) are discounted by the authorization factor at the moment they were
  observed: `E_s(t) = Σ (1 - α A_i) e_i(t)`.
* **Authorization factor** `A_i ∈ [0, 1]`: the share of the people and
  vehicles in view explained by rangers whose tag was seen in the zone within
  the tag TTL and whose shift covers the current time, plus permit holders
  inside their permitted zone and dates. Only detections with confidence ≥ 0.5
  count as separate people. Audio cannot count people, so an audio cue uses
  the latest visual assessment if it is recent, otherwise 1 if any authorized
  tag is in range and 0 if not.
* **Suspicion** `S(t) = 1 - exp(-(E_h(t) + E_s(t)) / E_0)`, with E_0 = 1.
* **Uncertainty** `U(t)` of the newest visual candidate (confidence margin,
  temporal jitter, class flips, camera health; `ai_service/uncertainty.py`).
* **Battery** `B ∈ [0, 1]` shifts every threshold: `τ_k(B) = τ_k + β (1 - B)`,
  β = 0.25.
* **Audio wake** `W(t)`: an audio window of a suspicious category with
  probability `p_a ≥ θ_a(t)` keeps the camera at least at WATCH for 15 s.
  Visual suspicion lowers the audio thresholds:
  `θ_a(t) = max(θ_min, θ_0 - γ S(t))`, θ_0 = 0.70, θ_min = 0.30, γ = 0.30.
  Audio becomes evidence above a separate threshold (0.75, lowered the same
  way), so a single uncertain sound can wake the camera but not raise an
  alert by itself.
* **Visual candidate** `V(t)`: the last vision pass found a person or
  vehicle.

## Decision rule

Evaluated top-down at every step:

| Level | Condition | Model, input, rate | Cost (GFLOPs/s) |
|---|---|---|---|
| ESCALATE | V and (S ≥ τ_esc(B), or level would be WATCH and U ≥ τ_U) | YOLO11s, 640 px, 3 fps | 65.5 |
| WATCH | S ≥ τ_watch(B), or W | YOLO11n, 640 px, 1 fps | 6.7 |
| SCAN | motion, or idle scan period (10 s) elapsed | YOLO11n, 320 px, 1 fps | 1.7 |
| SKIP | otherwise | none | 0 |

Defaults: τ_watch = 0.25, τ_esc = 0.55, τ_U = 0.25, τ_alert = 0.60. Below 15%
battery, ESCALATE is allowed only when S ≥ τ_alert. An alert for human review
is raised when S ≥ τ_alert; it maps to suspicion levels LOW (< 0.25),
MEDIUM (< 0.60), HIGH (< 0.80) and CRITICAL.

The heavy model runs only when there is something to verify (V). Audio alone
can raise S and wake the camera, but cannot trigger ESCALATE.

## API

| Route | Access | Returns |
|---|---|---|
| `GET /api/suspicion` | viewer | Per camera: `suspicion`, `suspicion_level`, `authorization` (`status`: NO_HUMANS, AUTHORIZED, PARTIAL or UNAUTHORIZED, with `rationale`), `audio_wake`, and `policy` (`level`, `model`, `input_size`, `fps`, `rationale`) |
| `GET /api/authorization` | viewer | Roster and permits from `configs/authorization.json` |
| `POST /api/authorization/tags` | operator | Records a ranger tag sighting `{tag_id, zone, camera_id?}` from a GPS or BLE gateway |
| `GET /health` | open | Adds `compute_mode` (highest level across cameras) and `compute_mode_reason` |

Every ingested vision or audio result updates the camera's engine. Detect
receipts and live WebSocket alerts gain `suspicion_level`,
`suspicion_score`, `suspicion_reasons` and `authorization_status`. These are
not stored, so `GET /api/alerts` rows do not carry them, and the stored
threat level is unchanged.

`configs/authorization.json` holds an example roster. Replace it with the
reserve's real roster; zones are the backend's geofence names (CORE, BUFFER)
and times are UTC.

## Weak parts, marked

* Custom visual classes (firearm, rifle, snare, trap, hunting equipment,
  suspicious container): no trained model exists. `ai_service/taxonomy.py`
  and `dataset/README.md` now say so. Chainsaw and gunshot evidence comes
  from audio only.
* Acoustic TDOA localization: solver replaced (multi-start least squares,
  about 1 m error on synthetic arrivals with 1 ms clock jitter, down from
  about 2.4 km). Still simulation only; needs GPS-synchronized nodes.
* `scripts/run_ablation.py`: synthetic noise frames; its numbers are not
  results. Use `python -m evaluation.benchmark`.
