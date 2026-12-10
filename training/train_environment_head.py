"""Train the optional academic environmental head; never fit on reserved folds."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import urllib.request
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "ai_service/audio/assets")
    args = parser.parse_args()
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from ai_service.audio.yamnet_classifier import AudioClassifier
    from backend.media import decode_audio
    from sentinel_config import YAMNET_MODEL_PATH

    base = "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/"

    def download(relative):
        target = args.cache / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(base + relative, timeout=60) as response:
                target.write_bytes(response.read())
        return target

    rows = list(csv.DictReader(io.StringIO(download("meta/esc50.csv").read_text())))
    classes = {"chainsaw": "Chainsaw", "engine": "Engine", "hand_saw": "Sawing",
               "chirping_birds": "Bird", "rain": "Rain", "wind": "Wind"}
    train = [r for r in rows if r["fold"] in {"1", "2"} and r["category"] in classes]
    calibration = [r for r in rows if r["fold"] == "4" and r["category"] in classes]
    model = AudioClassifier()
    model.initialize()
    if model.model is None:
        raise RuntimeError("Install/configure the original YAMNet backbone first")

    def features(row):
        path = download("audio/" + row["filename"])
        _, embedding, _ = model.model(decode_audio(path.read_bytes()))
        values = embedding.numpy()
        return np.concatenate([values.mean(axis=0), values.std(axis=0)]).astype(np.float32)

    x = np.asarray([features(r) for r in train])
    y = [classes[r["category"]] for r in train]
    pipeline = make_pipeline(StandardScaler(), LogisticRegression(
        C=.1, max_iter=2000, random_state=20261019))
    pipeline.fit(x, y)
    cx = np.asarray([features(r) for r in calibration])
    print("Calibration exact-class accuracy:", np.mean(
        pipeline.predict(cx) == [classes[r["category"]] for r in calibration]))
    scaler, linear = pipeline.steps[0][1], pipeline.steps[1][1]
    args.output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.output / "environment_head.npz", mean=scaler.mean_,
                        scale=scaler.scale_, coef=linear.coef_,
                        intercept=linear.intercept_, labels=linear.classes_)
    metadata = {
        "version": 1, "feature_size": 2048,
        "backbone_sha256": hashlib.sha256(
            (Path(YAMNET_MODEL_PATH) / "saved_model.pb").read_bytes()).hexdigest(),
        "training_source": "https://github.com/karolpiczak/ESC-50",
        "training_folds": [1, 2], "calibration_fold": 4,
        "reserved_test_folds": [3, 5], "regularization_C": .1,
        "minimum_probability": .85, "categories": classes,
        "training_files": [r["filename"] for r in train],
        "calibration_files": [r["filename"] for r in calibration],
        "license_note": "Academic research model; ESC-50 non-ESC10 material is CC BY-NC.",
    }
    (args.output / "environment_head.json").write_text(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
