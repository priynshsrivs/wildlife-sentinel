"""Acoustic direction of arrival (DOA) and multi-sensor TDOA localization.

1. Single-node microphone pair: TDOA -> azimuth angle.
2. Distributed nodes: time-difference-of-arrival multilateration of the source
   position, solved as nonlinear least squares on hyperbolic range differences.

Two solvers share one residual model
``r_i(p) = (|p - n_i| - |p - n_ref|) - c (t_i - t_ref)``:

* ``bounded`` (manuscript Sec. V-B reference): SciPy trust-region-reflective
  least squares started at the receiver centroid, with every coordinate
  constrained to a box of +/- ``bounds_m`` around it, plus extra starts inside
  the box. Use it when the monitored region is known; the box removes the
  far-field mirror solutions that make unbounded TDOA ambiguous.
* ``multistart`` (unbounded): Levenberg-Marquardt from the centroid, every node
  and two rings around the array; the lowest-cost fit wins.

Uncertainty comes from first-order error propagation: with timing noise
``sigma_t`` per arrival, a range difference has standard deviation
``sigma_r = c * sigma_t * sqrt(2)`` and the position covariance is
``sigma_r^2 (J^T J)^-1``. ``gdop = sqrt(trace((J^T J)^-1))`` describes how the
node geometry amplifies timing error. The reported radius is the 95% circular
error estimate ``2.45 * sqrt(trace(cov) / 2)``.

Status: simulation only. Field use needs >= 3 nodes with sub-millisecond clock
sync (GPS-disciplined) and waveform delay extraction, neither of which is
modelled here; ``evaluation/localization_check.py`` measures the solver on
synthetic arrivals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np

SPEED_OF_SOUND_MPS = 343.0  # ambient air at ~20 degC
METERS_PER_DEG_LAT = 111_000.0


@dataclass
class AcousticSensorNode:
    node_id: str
    latitude: float
    longitude: float
    elevation_m: float = 0.0


@dataclass
class LocalizationResult:
    estimated_latitude: float
    estimated_longitude: float
    confidence: float
    uncertainty_radius_m: float
    participating_nodes: list[str]
    method: str
    summary: str
    solver: str = "multistart"
    gdop: float | None = None
    residual_rms_m: float = 0.0
    covariance_m2: list[list[float]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "estimated_latitude": self.estimated_latitude,
            "estimated_longitude": self.estimated_longitude,
            "confidence": self.confidence,
            "uncertainty_radius_m": self.uncertainty_radius_m,
            "participating_nodes": self.participating_nodes,
            "method": self.method,
            "solver": self.solver,
            "gdop": self.gdop,
            "residual_rms_m": self.residual_rms_m,
            "summary": self.summary,
        }


def estimate_single_array_doa_deg(tdoa_seconds: float, baseline_distance_m: float = 0.15) -> float:
    """Azimuth for a 2-microphone linear array: sin(theta) = c * dt / d."""
    if baseline_distance_m <= 0:
        return 0.0
    val = max(-1.0, min(1.0, (tdoa_seconds * SPEED_OF_SOUND_MPS) / baseline_distance_m))
    return round(math.degrees(math.asin(val)), 1)


class _Projection:
    """Local equirectangular projection around a reference point (metres)."""

    def __init__(self, ref_lat: float, ref_lon: float):
        self.ref_lat, self.ref_lon = ref_lat, ref_lon
        self.m_lon = METERS_PER_DEG_LAT * math.cos(math.radians(ref_lat))

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        return (lon - self.ref_lon) * self.m_lon, (lat - self.ref_lat) * METERS_PER_DEG_LAT

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return self.ref_lat + y / METERS_PER_DEG_LAT, self.ref_lon + x / self.m_lon


class AcousticTriangulationSolver:
    def __init__(self, nodes: list[AcousticSensorNode]):
        self.nodes = {n.node_id: n for n in nodes}

    def triangulate(
        self,
        arrival_times: dict[str, float],
        origin_ref: tuple[float, float] = (12.9698, 79.1559),
        bounds_m: float | None = None,
        timing_sigma_s: float = 0.001,
    ) -> LocalizationResult | None:
        """Estimate the 2D source position from per-node arrival timestamps.

        Returns ``None`` with fewer than three registered nodes (2D TDOA needs
        at least two independent range differences).
        """
        from scipy.optimize import least_squares

        valid = [nid for nid in arrival_times if nid in self.nodes]
        if len(valid) < 3:
            return None
        times = np.array([float(arrival_times[n]) for n in valid], dtype=np.float64)
        if not np.all(np.isfinite(times)):
            return None

        proj = _Projection(*origin_ref)
        coords = np.array(
            [proj.to_xy(self.nodes[n].latitude, self.nodes[n].longitude) for n in valid],
            dtype=np.float64,
        )
        ref_idx = int(np.argmin(times))
        others = [i for i in range(len(coords)) if i != ref_idx]
        ref_pt = coords[ref_idx]
        measured = SPEED_OF_SOUND_MPS * (times[others] - times[ref_idx])
        other_pts = coords[others]

        def residuals(p):
            r0 = np.hypot(p[0] - ref_pt[0], p[1] - ref_pt[1])
            ri = np.hypot(p[0] - other_pts[:, 0], p[1] - other_pts[:, 1])
            return (ri - r0) - measured

        def jacobian(p):
            d0 = p - ref_pt
            r0 = max(np.hypot(*d0), 1e-9)
            di = p - other_pts
            ri = np.maximum(np.hypot(di[:, 0], di[:, 1]), 1e-9)
            return di / ri[:, None] - d0 / r0

        centroid = coords.mean(axis=0)
        best = None
        if bounds_m is not None and bounds_m > 0:
            solver_name = "bounded_trf"
            lo, hi = centroid - bounds_m, centroid + bounds_m
            starts = [centroid]
            for frac in (0.5, 0.9):
                for angle in np.linspace(0, 2 * np.pi, 8, endpoint=False):
                    starts.append(
                        centroid + frac * bounds_m * np.array([np.cos(angle), np.sin(angle)])
                    )
            for start in starts:
                fit = least_squares(
                    residuals, np.clip(start, lo, hi), jac=jacobian, bounds=(lo, hi),
                    method="trf", xtol=1e-12, ftol=1e-12, gtol=1e-12,
                )
                if best is None or fit.cost < best.cost:
                    best = fit
        else:
            solver_name = "multistart_lm"
            span = max(100.0, float(np.max(np.linalg.norm(coords - centroid, axis=1))))
            starts = [centroid, *coords]
            for radius in (span, 3 * span):
                for angle in np.linspace(0, 2 * np.pi, 8, endpoint=False):
                    starts.append(centroid + radius * np.array([np.cos(angle), np.sin(angle)]))
            for start in starts:
                fit = least_squares(residuals, start, jac=jacobian, method="lm")
                if best is None or fit.cost < best.cost:
                    best = fit

        point = best.x
        resid = residuals(point)
        rms = float(np.sqrt(np.mean(resid**2)))

        # First-order covariance from the Jacobian at the solution.
        J = jacobian(point)
        sigma_r = SPEED_OF_SOUND_MPS * max(timing_sigma_s, 1e-6) * math.sqrt(2)
        try:
            jtj_inv = np.linalg.inv(J.T @ J)
            gdop = float(math.sqrt(max(np.trace(jtj_inv), 0.0)))
            cov = (sigma_r**2) * jtj_inv
            # Inflate by observed misfit when residuals exceed the noise model.
            if len(others) > 2:
                cov *= max(1.0, (rms / sigma_r) ** 2)
            radius = 2.45 * math.sqrt(max(np.trace(cov), 0.0) / 2)
        except np.linalg.LinAlgError:
            gdop, cov, radius = None, np.full((2, 2), np.nan), float("inf")

        radius = max(radius, rms, 0.5)
        if not math.isfinite(radius):
            radius = 9999.0
        confidence = max(0.05, min(0.99, math.exp(-radius / 150.0)))

        est_lat, est_lon = proj.to_latlon(*point)
        return LocalizationResult(
            estimated_latitude=round(est_lat, 7),
            estimated_longitude=round(est_lon, 7),
            confidence=round(confidence, 3),
            uncertainty_radius_m=round(radius, 2),
            participating_nodes=valid,
            method="TDOA_HYPERBOLIC_MULTILATERATION",
            solver=solver_name,
            gdop=round(gdop, 3) if gdop is not None else None,
            residual_rms_m=round(rms, 4),
            covariance_m2=np.round(np.nan_to_num(cov, nan=-1.0), 4).tolist(),
            summary=(
                f"Acoustic TDOA ({solver_name}): source at ({est_lat:.6f}, {est_lon:.6f}) "
                f"from {len(valid)} nodes, 95% radius {radius:.1f} m, GDOP "
                f"{gdop if gdop is None else round(gdop, 2)}"
            ),
        )


def simulate_arrivals(
    nodes: list[AcousticSensorNode],
    source_lat: float,
    source_lon: float,
    jitter_s: float = 0.001,
    rng: np.random.Generator | None = None,
    t0: float = 100.0,
) -> dict[str, float]:
    """Ideal arrival times from a point source plus Gaussian clock jitter."""
    rng = rng or np.random.default_rng()
    proj = _Projection(source_lat, source_lon)
    out = {}
    for n in nodes:
        x, y = proj.to_xy(n.latitude, n.longitude)
        out[n.node_id] = t0 + math.hypot(x, y) / SPEED_OF_SOUND_MPS + float(rng.normal(0, jitter_s))
    return out
