"""Out-of-fold suspicious-sound probabilities for the ESC-50 benchmark clips.

A deliberately small edge audio model: 64-band log-mel statistics (mean and
standard deviation of the bands and their deltas, 256 features) and a
class-balanced logistic regression that separates suspicious human-activity
sounds (chainsaw, hand saw, engine, footsteps, car horn) from forest
background (rain, wind, insects, birds, frogs, thunder, water, crows).

Scores are produced with ESC-50's own five folds: each clip is scored by a
model trained on the other four folds, so no clip is scored by a model that
saw it. The deployed system uses YAMNet; this classifier keeps the benchmark
runnable without TensorFlow, and the harness accepts any score file with the
same layout.

Usage::

    python -m evaluation.audio_scores --data bench_data
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache" / "audio_scores.json"
SR = 44100
N_FFT = 2048
HOP = 1024
N_MELS = 64


def mel_filterbank(
    sr: int = SR, n_fft: int = N_FFT, n_mels: int = N_MELS
) -> np.ndarray:
    def hz_to_mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def mel_to_hz(m):
        return 700.0 * (10 ** (m / 2595.0) - 1.0)

    mels = np.linspace(hz_to_mel(50.0), hz_to_mel(sr / 2), n_mels + 2)
    bins = np.floor((n_fft + 1) * mel_to_hz(mels) / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        left, centre, right = bins[m - 1], bins[m], bins[m + 1]
        for k in range(left, centre):
            fb[m - 1, k] = (k - left) / max(1, centre - left)
        for k in range(centre, right):
            fb[m - 1, k] = (right - k) / max(1, right - centre)
    return fb


FB = mel_filterbank()


def features(wave: np.ndarray) -> np.ndarray:
    if wave.ndim > 1:
        wave = wave.mean(axis=1)
    wave = wave.astype(np.float32)
    if len(wave) < N_FFT:
        wave = np.pad(wave, (0, N_FFT - len(wave)))
    frames = np.lib.stride_tricks.sliding_window_view(wave, N_FFT)[::HOP] * np.hanning(
        N_FFT
    )
    power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    logmel = np.log(power @ FB.T + 1e-10)
    # Ignore digital-silence padding that ESC-50 uses for short recordings.
    energy = power.sum(axis=1)
    active = logmel[energy > energy.max() * 1e-4] if energy.max() > 0 else logmel
    if len(active) < 3:
        active = logmel
    delta = np.diff(active, axis=0)
    return np.concatenate([active.mean(0), active.std(0), delta.mean(0), delta.std(0)])


def main() -> None:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", default="bench_data")
    parser.add_argument("--manifest", default=str(HERE / "manifest.json"))
    args = parser.parse_args()
    clips = json.loads(Path(args.manifest).read_text(encoding="utf-8"))["audio"][
        "clips"
    ]

    t0 = time.perf_counter()
    X = np.stack(
        [features(sf.read(Path(args.data) / "esc50" / c["file"])[0]) for c in clips]
    )
    feature_ms = (time.perf_counter() - t0) * 1000.0 / len(clips)
    y = np.array([c["suspicious"] for c in clips], dtype=int)
    folds = np.array([c["fold"] for c in clips])

    scores = np.zeros(len(clips))
    for fold in sorted(set(folds)):
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000),
        )
        model.fit(X[folds != fold], y[folds != fold])
        scores[folds == fold] = model.predict_proba(X[folds == fold])[:, 1]

    pred = scores >= 0.5
    summary = {
        "model": "log-mel statistics + logistic regression, ESC-50 5-fold out-of-fold",
        "clips": len(clips),
        "auc": round(float(roc_auc_score(y, scores)), 4),
        "accuracy_at_0.5": round(float((pred == y).mean()), 4),
        "recall_at_0.5": round(float(pred[y == 1].mean()), 4),
        "false_positive_rate_at_0.5": round(float(pred[y == 0].mean()), 4),
        "feature_ms_per_5s_clip": round(feature_ms, 2),
    }
    per_class = {}
    for c, s in zip(clips, scores):
        per_class.setdefault(c["category"], []).append(float(s >= 0.5))
    summary["positive_rate_by_class"] = {
        k: round(float(np.mean(v)), 3) for k, v in sorted(per_class.items())
    }
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(
        json.dumps(
            {
                "summary": summary,
                "clips": {
                    c["file"]: {
                        "category": c["category"],
                        "fold": c["fold"],
                        "suspicious": c["suspicious"],
                        "p_suspicious": round(float(s), 4),
                    }
                    for c, s in zip(clips, scores)
                },
            },
            indent=0,
        ),
        encoding="utf-8",
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
