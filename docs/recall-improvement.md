# Object recall improvement

## What changed

Still-image inference now combines the stronger detector's full view at640 with a detailed view at1280. Class-aware non-maximum suppression removes overlapping duplicate boxes. The normal view is retained because a high-resolution pass alone lost some targets. The confidence threshold is still0.45 and coordinates remain in the original uploaded image. The model weights, target classes and risk/serial contracts are unchanged.

The image API defaults to high_detail=true. Send high_detail=false to use the faster normal scan. Video processing explicitly disables detail, and live camera processing keeps the existing normal resolution. These still-image recall percentages must not be presented as new video/live-camera recall measurements.

VISION_DETAIL_INPUT_SIZE defaults to1280 and is bounded at1536 unless the existing normal input is already larger. Setting it equal to INPUT_SIZE disables the extra scale. Restart backend to load source/environment changes. This is an accuracy/latency choice, not a free speed improvement.

## Results on the same reference set

The previous54.86% figure came from319 annotated target objects in80 images. On exactly those objects:

| Metric | Before | After |
| --- | ---: | ---: |
| Correctly located objects | 175 | 209 |
| Missed objects | 144 | 110 |
| False detected boxes | 18 | 39 |
| Recall | 54.86% | 65.52% |
| Precision | 90.67% | 84.27% |
| F1 | 68.36% | 73.72% |
| Mean processing time | 58.7ms | 267.4ms |

Recall improved10.66 percentage points:34 additional objects were correctly located. Precision fell, with21 additional false boxes. Person-presence accuracy remained95%; vehicle-presence accuracy improved from86.25% to88.75% on this reference set.

## Independent final check

A new80-image COCO val2017 subset was selected with seed20261023, balanced across four presence groups. It excludes the original160-image set, the40-image calibration set, the earlier80-image reference set, and the first80-image development check used to reject a high-resolution-only approach. The new final subset was evaluated after the two-scale algorithm was fixed. It contains327 target boxes.

| Metric | Before | After |
| --- | ---: | ---: |
| Correctly located objects | 160 | 196 |
| Missed objects | 167 | 131 |
| False detected boxes | 15 | 22 |
| Recall | 48.93% | 59.94% |
| Precision | 91.43% | 89.91% |
| F1 | 63.75% | 71.93% |
| Mean processing time | 59.5ms | 270.3ms |

The final independent test corroborates improved recall, rather than assuming the reference-set gain generalizes. There are still missed targets and false detections. These are public benchmark results, not forest field accuracy.

## Protocol and rejected options

Same installed YOLO11s weights, confidence0.45, exact-class matching at IoU>=0.50, and crowd-region handling as earlier. Classes: person, car, truck, bus, motorcycle and boat. Each image is run once with the old normal-scan code and once with the new detailed-scan code; execution order alternates per image. Both use the same CPU and four inference threads. Model loading, disk decoding, networking and ESP32 response are excluded from timing; background load was not controlled. Code hashes and per-image/per-class results are included.

Calibration on40 labelled images found higher resolution improved recall. Four overlapping crops were rejected: they produced96 false boxes and58.08% precision on calibration, despite better recall. A1280-only detector increased box recall but lost some previously detected people/vehicles on development checks. The final two-scale approach retains normal-scan detections through class-aware merging. No final-test images were used for model fitting or method selection. No lower confidence threshold, annotation exclusions or synthetic detections were used to inflate recall.

## Checks and limitations

223 tests passed, including actual audio-model API integration, which verifies that prior audio changes continue to work. New regressions cover high-detail opt-out, original coordinate preservation, confidence preservation and image API forwarding. Ruff checks passed. No running website, database or real serial hardware was activated by the evaluation.

The detailed image scan is roughly4.5 times slower on this CPU (about0.27 seconds/image). Video/live paths do not inherit that cost. Detection quality still depends on lighting, occlusion and object size. More representative labelled field data and model training are needed for further gains. The images are from a familiar public validation benchmark rather than a blind deployment test.

Sources: https://cocodataset.org/ . Exact image URLs and annotations are in the manifests. Earlier54.86% and this65.52% refer to the same319-box reference set;59.94% refers to a different327-box final set. Do not mix their numerators or denominators.
