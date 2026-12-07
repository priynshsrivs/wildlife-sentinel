"""Synthetic accuracy check for the TDOA multilateration solver.

Places four nodes on a 1 km square, draws random sources inside a 2 km square
around it, adds Gaussian clock error to each arrival time and reports the
localization error. This tests the solver only; it says nothing about field
performance (propagation, echoes, unsynchronized clocks).

Usage::

    python -m evaluation.localization_check
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ai_service.acoustic_localization import (
    SPEED_OF_SOUND_MPS,
    AcousticSensorNode,
    AcousticTriangulationSolver,
)

ORIGIN = (12.9698, 79.1559)
M_LAT = 111000.0
M_LON = 111000.0 * math.cos(math.radians(ORIGIN[0]))


def run(trials: int = 300, clock_sigma_s: float = 0.001, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    layout = {"N1": (-500, -500), "N2": (500, -500), "N3": (500, 500), "N4": (-500, 500)}
    nodes = [
        AcousticSensorNode(k, ORIGIN[0] + y / M_LAT, ORIGIN[1] + x / M_LON)
        for k, (x, y) in layout.items()
    ]
    solver = AcousticTriangulationSolver(nodes)
    errors = []
    for _ in range(trials):
        sx, sy = rng.uniform(-1000, 1000, size=2)
        arrivals = {
            k: 100.0 + math.hypot(sx - x, sy - y) / SPEED_OF_SOUND_MPS + rng.normal(0, clock_sigma_s)
            for k, (x, y) in layout.items()
        }
        r = solver.triangulate(arrivals, origin_ref=ORIGIN)
        ex = (r.estimated_longitude - ORIGIN[1]) * M_LON
        ey = (r.estimated_latitude - ORIGIN[0]) * M_LAT
        errors.append(math.hypot(ex - sx, ey - sy))
    errors = np.array(errors)
    return {
        "trials": trials,
        "clock_sigma_ms": clock_sigma_s * 1000,
        "mean_error_m": round(float(errors.mean()), 2),
        "median_error_m": round(float(np.median(errors)), 2),
        "p90_error_m": round(float(np.percentile(errors, 90)), 2),
    }


if __name__ == "__main__":
    results = [run(clock_sigma_s=s) for s in (0.0001, 0.001, 0.005)]
    out = Path(__file__).resolve().parent / "results" / "localization_check.json"
    out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(json.dumps(results, indent=1))
