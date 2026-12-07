"""Run every detector configuration once per benchmark image and cache the output.

The policy simulation replays these cached detections, so sweeping policy
thresholds costs nothing and the results are reproducible without a GPU. Each
configuration is a (model, input size) pair that a compute level can choose.

Usage::

    python -m evaluation.detector_cache --data bench_data --weights bench_data/weights
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache" / "detections.json"
CONFIGS = [
    ("nano", "yolo11n.pt", 320),
    ("nano", "yolo11n.pt", 640),
    ("small", "yolo11s.pt", 640),
]
KEEP_CONFIDENCE = 0.10


def is_night_ir(image: Image.Image) -> bool:
    """Infrared night frames are grey: the colour channels are nearly equal."""
    arr = np.asarray(image.convert("RGB").resize((96, 54)), dtype=np.int16)
    return (
        float(
            np.mean(
                np.abs(arr[..., 0] - arr[..., 1]) + np.abs(arr[..., 1] - arr[..., 2])
            )
        )
        < 4.0
    )


def model_gflops(model, imgsz: int) -> float:
    """GFLOPs of one forward pass at a square ``imgsz`` input."""
    from ultralytics.utils.torch_utils import get_flops

    return float(get_flops(model.model, imgsz))


def main() -> None:
    from ultralytics import YOLO

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="bench_data")
    parser.add_argument("--weights", default="bench_data/weights")
    parser.add_argument("--manifest", default=str(HERE / "manifest.json"))
    args = parser.parse_args()
    data = Path(args.data)
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    images = manifest["vision"]["images"]

    models = {}
    meta = {}
    for tier, weights, size in CONFIGS:
        key = f"{tier}@{size}"
        if weights not in models:
            models[weights] = YOLO(str(Path(args.weights) / weights))
            models[weights](np.zeros((640, 640, 3), dtype=np.uint8), verbose=False)
        meta[key] = {
            "weights": weights,
            "imgsz": size,
            "gflops": round(model_gflops(models[weights], size), 3),
        }

    out: dict[str, dict] = {}
    latencies: dict[str, list[float]] = {f"{t}@{s}": [] for t, _, s in CONFIGS}
    for n, item in enumerate(images):
        image = Image.open(data / item["file"]).convert("RGB")
        entry = {"night_ir": is_night_ir(image), "runs": {}}
        for tier, weights, size in CONFIGS:
            key = f"{tier}@{size}"
            t0 = time.perf_counter()
            result = models[weights](
                image, imgsz=size, conf=KEEP_CONFIDENCE, verbose=False
            )[0]
            latencies[key].append((time.perf_counter() - t0) * 1000.0)
            names = result.names
            entry["runs"][key] = [
                {
                    "label": names[int(c)],
                    "confidence": round(float(p), 4),
                    "bbox": [round(float(v), 1) for v in box],
                }
                for c, p, box in zip(
                    result.boxes.cls.tolist(),
                    result.boxes.conf.tolist(),
                    result.boxes.xyxy.tolist(),
                )
            ]
        out[item["image_id"]] = entry
        if n % 50 == 0:
            print(f"{n}/{len(images)}", flush=True)

    for key, values in latencies.items():
        meta[key]["latency_ms_median"] = round(statistics.median(values), 2)
        meta[key]["latency_ms_p95"] = round(float(np.percentile(values, 95)), 2)
    import platform

    import torch

    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(
        json.dumps(
            {
                "configs": meta,
                "hardware": {
                    "machine": platform.machine(),
                    "processor": platform.processor() or "unknown",
                    "torch_threads": torch.get_num_threads(),
                    "note": "CPU latency on the benchmark machine, not an edge board",
                },
                "images": out,
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
