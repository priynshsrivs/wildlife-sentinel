# Suspicion-adaptive compute benchmark

Reproducible evaluation of the suspicion-adaptive policy (SAP) in
`ai_service/suspicion_policy.py` against fixed-compute and rule-based
baselines, with ablations and a recall vs compute sweep.

## Run it

```bash
pip install ultralytics scikit-learn matplotlib   # on top of backend/requirements.txt
python -m evaluation.datasets           # downloads the subsets to bench_data/ (about 300 MB)
python -m evaluation.detector_cache     # runs YOLO11n/s once per image -> evaluation/cache/detections.json
python -m evaluation.audio_scores       # ESC-50 out-of-fold scores  -> evaluation/cache/audio_scores.json
python -m evaluation.benchmark          # policies, ablations, sweep -> evaluation/results/
python -m evaluation.localization_check # TDOA solver on synthetic arrivals
```

`detector_cache` needs the YOLO11 weights in `bench_data/weights/`
(`yolo11n.pt`, `yolo11s.pt` from the Ultralytics assets release). The two
cache files are committed, so `python -m evaluation.benchmark` alone
reproduces every number below in about a minute on a laptop CPU.

## Data

| Part | Source | What is used | Licence |
|---|---|---|---|
| Camera-trap frames | ENA24-detection, public release (LILA BC) | 137 vehicle images, 360 wildlife images (206 of all images are night IR) | CDLA-Permissive-1.0 |
| People | COCO-128 (Ultralytics package of COCO train2017) | 61 images with people | Flickr licences per image |
| Audio | ESC-50 | 560 clips: chainsaw, hand saw, engine, footsteps, car horn (suspicious); rain, wind, crickets, birds, insects, frog, thunderstorm, water drops, crow (background) | CC BY-NC 3.0 |

**People are the weak link.** Every public LILA camera-trap set removes images
that contain people, so there is no public in-domain person set. The COCO
people images are urban, out of domain, and were in the training set of the
COCO-pretrained YOLO weights, so person detection on them is optimistic. They
exercise the person and authorization logic; they do not measure person
detection in a forest. For paper numbers, record consented clips of team
members walking trails (day and night), label them in YOLO format, and pass
`--people-dir` to `evaluation.datasets`.

ESC-50 has no gunshot class, so gunshot detection is not evaluated.

## Episodes

`evaluation/scenarios.py` builds 190 two-minute episodes per seed (5 seeds,
31.7 hours in total) from the real frames and clips. The timeline is
synthetic: when a subject is in view, which clip plays in which 5 s audio
window, when a ranger tag is heard, and 5% spurious wind motion. Types:
quiet (40), wildlife (40), vehicle (30, engine often heard 15 s before it is
seen), audio-only intruder (30: saw, chainsaw, engine or footsteps out of
view), untagged person (20), tagged ranger on shift (20, should not alert),
two or more people with one ranger tag (10).

All policies share one evidence, authorization and alert rule
(`SuspicionEngine`); they differ only in which sensors and models run at each
step. Vision cost is fps x GFLOPs of the chosen model and input size
(GFLOPs measured with Ultralytics: YOLO11n 1.66 at 320 px, 6.67 at 640 px;
YOLO11s 21.84 at 640 px). "Background" compute is the rate during quiet and
wildlife episodes, which is most of a real deployment's hours.

## Results (5 seeds, mean ± std)

| Policy | Event recall | False alerts / h | Ranger false-alert rate | Median latency (s) | Vision GFLOPs / h | Background GFLOPs / h |
|---|---|---|---|---|---|---|
| Always YOLO11s, 5 fps, vision only | 0.660 ± 0.005 | 5.64 ± 1.31 | 0.47 ± 0.15 | 1.0 | 393,048 | 393,048 |
| Always YOLO11n, 2 fps, vision only | 0.647 ± 0.015 | 3.42 ± 0.72 | 0.22 ± 0.07 | 1.6 | 48,046 | 48,046 |
| Existing rule governor, vision only | 0.647 ± 0.015 | 3.42 ± 0.72 | 0.22 ± 0.07 | 1.9 | 200,589 | 31,023 |
| Audio only | 0.358 ± 0.035 | 1.26 ± 0.52 | 0.01 ± 0.02 | 19.0 | 0 | 0 |
| Always YOLO11n, 2 fps, audio + vision | 0.902 ± 0.028 | 5.64 ± 0.29 | 0.24 ± 0.07 | 5.4 | 48,046 | 48,046 |
| **SAP (full)** | **0.902 ± 0.028** | **4.68 ± 0.15** | **0.24 ± 0.07** | 5.8 | **26,467** | **12,690** |
| SAP without audio wake | 0.902 ± 0.028 | 4.44 ± 0.12 | 0.23 ± 0.06 | 5.8 | 23,510 | 9,721 |
| SAP without audio | 0.640 ± 0.011 | 2.04 ± 0.44 | 0.21 ± 0.06 | 2.6 | 16,100 | 1,749 |
| SAP without uncertainty escalation | 0.902 ± 0.028 | 4.74 ± 0.22 | 0.24 ± 0.07 | 6.2 | 26,250 | 12,554 |
| SAP without authorization | 0.902 ± 0.028 | 9.30 ± 0.42 | 1.00 ± 0.00 | 5.2 | 30,929 | 12,690 |
| SAP without idle scan | 0.902 ± 0.028 | 4.68 ± 0.15 | 0.24 ± 0.07 | 5.8 | 26,366 | 12,556 |
| SAP without motion trigger | 0.869 ± 0.039 | 3.84 ± 0.22 | 0.16 ± 0.05 | 8.1 | 24,697 | 12,190 |
| SAP without motion or audio wake | 0.865 ± 0.041 | 3.36 ± 0.40 | 0.11 ± 0.04 | 9.0 | 20,781 | 9,058 |
| SAP at 30% battery | 0.902 ± 0.028 | 5.04 ± 0.29 | 0.31 ± 0.07 | 6.5 | 24,959 | 11,354 |

Full numbers, per-episode-type recall, frame-level detector quality (day vs
night IR) and the 48-point sweep are in `results/suspicion_benchmark.json`;
the figure is `results/recall_vs_compute.png`.

What the numbers support:

* SAP keeps the recall of always-on fused sensing (0.902) with 45% less vision
  compute overall and 74% less while nothing is happening, and 17% fewer
  false alerts.
* Fusing audio is what lifts recall from about 0.65 to 0.90: out-of-view saws
  and engines are invisible to every vision-only policy.
* Authorization halves false alerts (9.30 to 4.68 per hour) and cuts alerts on
  tagged rangers from 100% to 24%, with no loss of recall on mixed
  ranger-plus-stranger episodes (1.00).
* The existing rule governor spends 4x the compute of always-nano for the
  same recall, because its THREAT mode runs the escalation model at 15 fps.

What they do not support (state these as limitations):

* **Audio wake shows no recall gain here** and costs about 13% more compute.
  The simulated motion trigger already fires on 90% of in-view steps, so the
  camera is rarely asleep when a subject appears. Even without motion the gain
  is within noise (0.869 vs 0.865, latency 8.1 vs 9.0 s). A real PIR sensor
  misses more at range and in heat, which is where wake should matter; this
  needs field clips to show.
* **Uncertainty escalation has no measurable effect** on recall (0.902 with
  or without).
* Frames are camera-trap stills, repeated for each second a subject is in
  view, so higher fps cannot improve recall in this benchmark. That is why
  the sweep's recall is flat (0.889 at every setting from 15.5k to 39.7k
  GFLOPs per hour). Video clips would be needed to measure what fps buys.
* The audio model is a small log-mel classifier (AUC 0.83, 22% false-positive
  rate at 0.5), not YAMNet; audio false positives are most of SAP's background
  compute and false alerts.
* Latency figures are CPU numbers from the benchmark machine (a laptop).
  The project is a software study; edge boards are out of scope.

## Other checks

`results/localization_check.json`: the TDOA multilateration solver now uses
multi-start nonlinear least squares. With four nodes 1 km apart and 1 ms
clock jitter, mean error is 1.3 m (median 0.9 m, p90 2.8 m) on synthetic
arrivals; the earlier grid-search solver averaged about 2.4 km. This is a
solver check only: it assumes GPS-synchronized clocks and free-field
propagation and has never seen field recordings.
