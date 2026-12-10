"""Small research-only ESC-50 environmental classifier on frozen YAMNet features."""
import hashlib
import json
from pathlib import Path
import numpy as np

ASSETS = Path(__file__).with_name("assets")
LABELS = {"Bird", "Chainsaw", "Engine", "Rain", "Sawing", "Wind"}


class EnvironmentHead:
    def __init__(self, backbone_hash):
        metadata = json.loads((ASSETS / "environment_head.json").read_text())
        if metadata["backbone_sha256"] != backbone_hash:
            raise ValueError("Environmental head does not match the YAMNet backbone")
        weights = ASSETS / "environment_head.npz"
        with np.load(weights, allow_pickle=False) as data:
            self.mean = data["mean"].copy()
            self.scale = data["scale"].copy()
            self.coef = data["coef"].copy()
            self.intercept = data["intercept"].copy()
            self.labels = data["labels"].tolist()
        if (self.mean.shape != (2048,) or self.scale.shape != (2048,)
                or self.coef.shape != (6, 2048) or self.intercept.shape != (6,)
                or set(self.labels) != LABELS or np.any(self.scale <= 0)
                or not all(np.isfinite(x).all() for x in
                           [self.mean, self.scale, self.coef, self.intercept])):
            raise ValueError("Invalid environmental classifier weights")
        self.version = hashlib.sha256(weights.read_bytes()).hexdigest()[:12]
        self.minimum_probability = float(metadata["minimum_probability"])

    def predict(self, embeddings):
        values = np.asarray(embeddings)
        if values.ndim != 2 or values.shape[1] != 1024 or not len(values):
            raise ValueError("Invalid YAMNet embeddings")
        if not np.isfinite(values).all():
            raise ValueError("Non-finite YAMNet embeddings")
        features = np.concatenate([values.mean(axis=0), values.std(axis=0)])
        logits = self.coef @ ((features - self.mean) / self.scale) + self.intercept
        probabilities = np.exp(logits - logits.max())
        probabilities /= probabilities.sum()
        index = int(np.argmax(probabilities))
        return self.labels[index], float(probabilities[index])
