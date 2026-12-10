# Detection fixes: implementation and validation

## Changed behaviour

- Audio now compares confidence within the same time window instead of promoting a weak hazardous candidate solely because it has a higher severity. Silence in another window does not erase an event.
- A small environmental correction classifier uses frozen YAMNet embeddings to distinguish six recurring classes. It was fitted to 96 ESC-50 fold-1/2 clips, calibrated using fold 4, and evaluated on reserved fold 3. Runtime uses NumPy; no extra service or network download is needed. The fitted head and exact backbone hash are versioned together. Its six-class probabilities are not guaranteed calibrated real-world risks.
- Threshold-qualified gunfire and strong explosions are protected from the limited-domain head. Unrelated speech/music are not simply relabelled as harmless weather. This conservatism leaves some false alarms.
- Image/video uploads run the stronger available detector once. They no longer depend on a weaker first detector noticing a target before escalation, and avoid double inference. Missing stronger weights fall back to nano.
- Live streams retain motion filtering and adaptive escalation. Escalation merges independent detections instead of deleting valid nano detections. Empty nano results receive a periodic stronger check. Active cameras reuse a stronger pass during cooldown instead of repeatedly running two models.
- CPU thread budget is bounded and configurable with INFERENCE_CPU_THREADS=4; direct accurate uploads are configurable with VISION_ACCURATE_UPLOADS=true. Existing API, alert labels, risk fields, serial commands and user confidence threshold are preserved.

## Fair comparison

Final test: 80 previously unused COCO val2017 images (20 per presence stratum) and 48 previously unused ESC-50 fold-3 recordings (8/class). Images do not overlap the original 160-image evaluation or 40-image calibration set. Audio folds 1/2 were fitted, fold 4 calibrated; fold 3 remained unopened until code was locked. No inference change was made after opening the final holdout. Same inputs, model weights, input size640 and visual threshold0.45 before/after. Audio base threshold0.30 is unchanged. Versioned code hashes and manifests are included. Cold model loading is excluded from timings; execution order alternated per sample. Background load was not controlled.

| Metric | Before | After |
| --- | ---: | ---: |
| Person-presence accuracy | 92.5% | 95.0% |
| Person misses /40 positives | 4 | 2 |
| Vehicle-presence accuracy | 85.0% | 86.2% |
| Vehicle misses /40 positives | 12 | 11 |
| Object-box recall at IoU0.50 | 53.6% | 54.9% |
| Audio hazard accuracy | 79.2% | 89.6% |
| Benign audio false alarms /24 | 9 | 4 |
| Missed audio hazards /24 | 1 | 1 |
| Mean image latency | 78.3ms | 83.6ms |
| P95 image latency | 135.6ms | 108.8ms |

## Remaining problems

These changes reduce errors; they do not solve every missed detection. Two person-positive images and eleven vehicle-positive images remain missed. There are still two image-level person false positives. Of319 target boxes,144 remain missed and18 predictions are false boxes. Three wind clips and one rain clip still cause false alarms, and one hand-saw clip remains missed. The rain false alarm is strong Explosion evidence, deliberately protected by the conservative policy. The hand-saw miss is dominated by Music and lacks sufficient supporting evidence. Mean image latency rose about6.7% while P95 improved about19.7%; do not claim every image became faster.

Performance on unlabelled forest CCTV, gunshot recordings, unseen sound classes and the physical ESP32 was not measured. The limited environmental classifier has only six classes and needs broader field validation. The source ESC-50 non-ESC10 material is CC BY-NC; the supplied head is for the academic prototype, not commercially cleared. More representative labelled forest images/audio and potentially fine-tuned detection weights are needed to reduce remaining errors. No benchmark percentage is proof of deployment safety.

## Checks and applying the change

220 tests passed, including the optional actual YAMNet test through both isolated APIs. The suite covers protocol mapping using mocked serial hardware. Ruff checks passed on changed Python files. No live alerts were inserted and no physical serial commands were sent.

Changes are in the workspace and copied into D:/AI/wildlife-sentinel. Existing running Python processes must be restarted to load them. The backend and audio service were not started/stopped automatically. The firmware and hardware listener commands SAFE, CAR and PERSON were not changed.

Run software checks with the installed virtual environment and RUN_MODEL_TESTS=1, YAMNET_MODEL_PATH pointing to the installed SavedModel. Training reproduction: training/train_environment_head.py --cache <folder>; scikit-learn is needed only for retraining, not normal runtime. Exact training filenames are in ai_service/audio/assets/environment_head.json. If the head is absent or the backbone differs, the base classifier remains available and /health reports environment_classifier_ready=false.

Sources: https://cocodataset.org/ ; https://github.com/karolpiczak/ESC-50 . All reports contain sample-level results and known limitations; neither the test data nor source recordings were used to tune the final implementation after the holdout was opened.
