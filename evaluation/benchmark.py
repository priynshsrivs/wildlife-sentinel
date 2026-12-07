"""Suspicion-adaptive compute benchmark: baselines, ablations and Pareto sweep.

Replays semi-synthetic episodes (``evaluation.scenarios``) through each
compute policy. Detections come from the cache written by
``evaluation.detector_cache`` and audio scores from ``evaluation.audio_scores``,
so every policy sees exactly the same pixels and sounds. Every policy shares the
same evidence, authorization and alert rule (``SuspicionEngine``); they differ
only in *which sensors and models run when*. That isolates the effect of the
compute policy.

Metrics
-------
event recall       share of positive episodes with an alert after onset
false alerts / h   alert onsets (rising edges) in negative episodes per hour
ranger false alerts share of authorized-ranger episodes that raised an alert
latency            seconds from onset to first alert (detected episodes)
vision GFLOPs / h  sum over steps of fps x GFLOPs(model, input size)
CPU s / h          same, with measured median latency instead of GFLOPs

Usage::

    python -m evaluation.benchmark            # writes evaluation/results/
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from ai_service.authorization import AuthorizationRegistry, Ranger
from ai_service.cross_modal import AudioWakeController
from ai_service.governor import AIComputeGovernor
from ai_service.suspicion_policy import PolicyConfig, SuspicionEngine
from evaluation.scenarios import AUDIO_WINDOW_S, DURATION_S, generate

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
DETECTION_THRESHOLD = 0.25
ALERT_RELEASE = 0.30
AUDIO_LABEL = "suspicious_sound"
ZONE = "CORE"
WALL_TIME = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


# --------------------------------------------------------------------- policies
class Policy:
    """A compute policy: which detector configuration runs at each step."""

    name = "policy"
    uses_audio = True
    uses_vision = True

    def __init__(
        self,
        cfg: PolicyConfig | None = None,
        wake_threshold: float = 0.70,
        battery: float = 1.0,
    ):
        self.cfg = cfg or PolicyConfig()
        self.wake_threshold = wake_threshold
        self.battery = battery

    def make_engine(self, registry: AuthorizationRegistry) -> SuspicionEngine:
        return SuspicionEngine(
            "BENCH_CAM",
            zone=ZONE,
            cfg=self.cfg,
            registry=registry,
            wake=AudioWakeController(base_threshold=self.wake_threshold),
        )

    def choose(
        self, engine: SuspicionEngine, t: int, motion: bool, last_dets: list
    ) -> tuple[str | None, float]:
        decision = engine.step(float(t), motion=motion, battery=self.battery)
        if decision.model is None:
            return None, 0.0
        return f"{decision.model}@{decision.input_size}", decision.fps


class FixedPolicy(Policy):
    def __init__(
        self,
        name: str,
        config: str | None,
        fps: float,
        uses_audio: bool,
        uses_vision: bool = True,
    ):
        super().__init__()
        self.name = name
        self.config = config
        self.fps = fps
        self.uses_audio = uses_audio
        self.uses_vision = uses_vision

    def choose(self, engine, t, motion, last_dets):
        return (self.config, self.fps) if self.uses_vision else (None, 0.0)


class GovernorPolicy(Policy):
    """The pre-existing rule-based governor (``ai_service.governor``)."""

    name = "rule_governor_vision"
    uses_audio = False

    def __init__(self):
        super().__init__()
        self.governor = AIComputeGovernor()

    def choose(self, engine, t, motion, last_dets):
        level = engine.snapshot(float(t))["suspicion_level"]
        threat = {
            "LOW": "LOW",
            "MEDIUM": "MEDIUM",
            "HIGH": "HIGH",
            "CRITICAL": "CRITICAL",
        }[level]
        decision = self.governor.decide(
            has_motion=motion,
            active_tracks_count=len(last_dets),
            current_threat_level=threat,
            uncertainty_score=engine.last_uncertainty,
        )
        if decision.model_tier == "SKIP":
            return None, 0.0
        if decision.model_tier == "ESCALATION":
            return "small@640", decision.target_fps
        return (
            "nano@320" if decision.input_resolution <= 320 else "nano@640"
        ), decision.target_fps


def policy_suite() -> list[Policy]:
    def sap(name: str, **changes) -> Policy:
        p = Policy(
            replace(
                PolicyConfig(), **{k: v for k, v in changes.items() if k != "battery"}
            ),
            battery=changes.get("battery", 1.0),
        )
        p.name = name
        return p

    no_audio = sap("SAP_no_audio")
    no_audio.uses_audio = False
    return [
        FixedPolicy("always_small_vision", "small@640", 5.0, uses_audio=False),
        FixedPolicy("always_nano_vision", "nano@640", 2.0, uses_audio=False),
        GovernorPolicy(),
        FixedPolicy("audio_only", None, 0.0, uses_audio=True, uses_vision=False),
        FixedPolicy("always_nano_fused", "nano@640", 2.0, uses_audio=True),
        sap("SAP_full"),
        sap("SAP_no_audio_wake", use_audio_wake=False),
        no_audio,
        sap("SAP_no_uncertainty", use_uncertainty=False),
        sap("SAP_no_authorization", use_authorization=False),
        sap("SAP_no_idle_scan", idle_scan_period_s=float("inf")),
        sap("SAP_no_motion", use_motion=False),
        sap("SAP_no_motion_no_audio_wake", use_motion=False, use_audio_wake=False),
        sap("SAP_battery_30pct", battery=0.30),
    ]


# ------------------------------------------------------------------- simulation
def registry() -> AuthorizationRegistry:
    return AuthorizationRegistry(
        rangers=[Ranger("R1", "Ranger on patrol", "TAG-R1", [ZONE], "00:00", "23:59")],
        tag_ttl_seconds=30.0,
    )


def run_episode(
    policy: Policy, ep, det_cache: dict, audio_cache: dict, cost: dict
) -> dict:
    reg = registry()
    engine = policy.make_engine(reg)
    gflops = cpu_ms = 0.0
    alerts: list[int] = []
    was_alert = False
    last_dets: list[dict] = []
    prev_label = None
    level_steps = {"SKIP": 0, "nano@320": 0, "nano@640": 0, "small@640": 0}
    for t in range(DURATION_S):
        now = float(t)
        if t in ep.tag_steps:
            reg.record_sighting("TAG-R1", ZONE, "BENCH_CAM", timestamp=now)
        if policy.uses_audio and t % AUDIO_WINDOW_S == 0:
            clip = audio_cache[ep.audio[t // AUDIO_WINDOW_S]]
            p = clip["p_suspicious"]
            engine.observe_audio(
                AUDIO_LABEL if p >= 0.5 else "background", p, now, wall_time=WALL_TIME
            )
        config, fps = policy.choose(engine, t, ep.motion[t], last_dets)
        level_steps[config or "SKIP"] += 1
        if config:
            gflops += fps * cost[config]["gflops"]
            cpu_ms += fps * cost[config]["latency_ms_median"]
            image = ep.frames[t]
            dets = []
            if image is not None:
                dets = [
                    d
                    for d in det_cache[image]["runs"][config]
                    if d["confidence"] >= DETECTION_THRESHOLD
                ]
            engine.observe_vision(
                dets, now, wall_time=WALL_TIME, previous_label=prev_label
            )
            last_dets = [
                d
                for d in dets
                if d["label"] in {"person", "car", "truck", "motorcycle", "bus", "boat"}
            ]
            prev_label = (
                max(last_dets, key=lambda d: d["confidence"])["label"]
                if last_dets
                else None
            )
        s_now = engine.suspicion(now)
        # Hysteresis: an alert stays one incident until S falls below release.
        is_alert = s_now >= engine.cfg.tau_alert or (
            was_alert and s_now >= ALERT_RELEASE
        )
        if is_alert and not was_alert:
            alerts.append(t)
        was_alert = is_alert
    detected_at = None
    if ep.positive:
        detected_at = next((a for a in alerts if a >= ep.onset), None)
        # An alert that is still active at onset also counts.
        if detected_at is None and was_alert and alerts and alerts[-1] < ep.onset:
            detected_at = ep.onset
    return {
        "kind": ep.kind,
        "positive": ep.positive,
        "night": ep.night,
        "alerts": len(alerts),
        "detected": detected_at is not None,
        "latency_s": (detected_at - ep.onset) if detected_at is not None else None,
        "gflops": gflops,
        "cpu_ms": cpu_ms,
        "level_steps": level_steps,
    }


def summarize(rows: list[dict]) -> dict:
    pos = [r for r in rows if r["positive"]]
    neg = [r for r in rows if not r["positive"]]
    hours = len(rows) * DURATION_S / 3600.0
    neg_hours = len(neg) * DURATION_S / 3600.0
    detected = [r for r in pos if r["detected"]]
    rangers = [r for r in rows if r["kind"] == "ranger"]
    by_kind = {}
    for kind in sorted({r["kind"] for r in rows}):
        rs = [r for r in rows if r["kind"] == kind]
        by_kind[kind] = round(
            sum(r["detected"] if r["positive"] else r["alerts"] > 0 for r in rs)
            / len(rs),
            4,
        )
    steps = {k: sum(r["level_steps"][k] for r in rows) for k in rows[0]["level_steps"]}
    total_steps = sum(steps.values())
    tp = len(detected)
    fp_eps = sum(r["alerts"] > 0 for r in neg)
    precision = tp / (tp + fp_eps) if tp + fp_eps else 0.0
    recall = tp / len(pos) if pos else 0.0
    return {
        "event_recall": round(recall, 4),
        "episode_precision": round(precision, 4),
        "episode_f1": round(2 * precision * recall / (precision + recall), 4)
        if precision + recall
        else 0.0,
        "false_alerts_per_hour": round(sum(r["alerts"] for r in neg) / neg_hours, 3),
        "ranger_false_alert_rate": round(
            sum(r["alerts"] > 0 for r in rangers) / len(rangers), 4
        )
        if rangers
        else None,
        "median_latency_s": statistics.median([r["latency_s"] for r in detected])
        if detected
        else None,
        "vision_gflops_per_hour": round(sum(r["gflops"] for r in rows) / hours, 1),
        "cpu_seconds_per_hour": round(
            sum(r["cpu_ms"] for r in rows) / 1000.0 / hours, 1
        ),
        "level_share": {k: round(v / total_steps, 4) for k, v in steps.items()},
        # Compute while nothing suspicious happens (quiet forest and wildlife),
        # which is most of a real deployment's hours.
        "background_gflops_per_hour": round(
            sum(r["gflops"] for r in rows if r["kind"] in {"quiet", "wildlife"})
            / (
                sum(r["kind"] in {"quiet", "wildlife"} for r in rows)
                * DURATION_S
                / 3600.0
            ),
            1,
        ),
        "by_kind": by_kind,
    }


def mean_std(values: list[float]) -> dict:
    values = [v for v in values if v is not None]
    if not values:
        return {"mean": None, "std": None}
    return {
        "mean": round(statistics.fmean(values), 4),
        "std": round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0,
    }


def evaluate(policy: Policy, seeds: list[int], data: dict) -> dict:
    per_seed = []
    for seed in seeds:
        episodes = generate(data["images"], data["clips"], data["detections"], seed)
        rows = [
            run_episode(policy, ep, data["detections"], data["clips"], data["cost"])
            for ep in episodes
        ]
        per_seed.append(summarize(rows))
    keys = [
        "event_recall",
        "episode_precision",
        "episode_f1",
        "false_alerts_per_hour",
        "ranger_false_alert_rate",
        "median_latency_s",
        "vision_gflops_per_hour",
        "cpu_seconds_per_hour",
        "background_gflops_per_hour",
    ]
    out = {k: mean_std([s[k] for s in per_seed]) for k in keys}
    out["level_share"] = per_seed[0]["level_share"]
    out["by_kind"] = {
        k: mean_std([s["by_kind"][k] for s in per_seed]) for k in per_seed[0]["by_kind"]
    }
    return out


def frame_level(data: dict) -> dict:
    """Per-image detection quality of each detector configuration (baseline table)."""
    groups = {"vehicle": {"car", "truck", "bus", "motorcycle"}, "human": {"person"}}
    suspicious = {"person", "car", "truck", "bus", "motorcycle", "boat"}
    out = {}
    for config in data["cost"]:
        row = {}
        for split in ("all", "day", "night_ir"):
            stats = {}
            for group, labels in groups.items():
                ids = [
                    i
                    for i, item in data["images"].items()
                    if item["group"] == group
                    and (
                        split == "all"
                        or (split == "night_ir") == data["detections"][i]["night_ir"]
                    )
                ]
                if ids:
                    hit = sum(
                        any(
                            d["label"] in labels
                            and d["confidence"] >= DETECTION_THRESHOLD
                            for d in data["detections"][i]["runs"][config]
                        )
                        for i in ids
                    )
                    stats[f"{group}_recall"] = round(hit / len(ids), 4)
                    stats[f"{group}_n"] = len(ids)
            animals = [
                i
                for i, item in data["images"].items()
                if item["group"] == "animal"
                and (
                    split == "all"
                    or (split == "night_ir") == data["detections"][i]["night_ir"]
                )
            ]
            if animals:
                fp = sum(
                    any(
                        d["label"] in suspicious
                        and d["confidence"] >= DETECTION_THRESHOLD
                        for d in data["detections"][i]["runs"][config]
                    )
                    for i in animals
                )
                stats["animal_false_positive_rate"] = round(fp / len(animals), 4)
                stats["animal_n"] = len(animals)
            row[split] = stats
        row["gflops"] = data["cost"][config]["gflops"]
        row["latency_ms_median"] = data["cost"][config]["latency_ms_median"]
        out[config] = row
    return out


def pareto_sweep(seeds: list[int], data: dict) -> list[dict]:
    points = []
    import itertools

    grid = itertools.product(
        (10.0, 30.0),  # idle scan period
        (0.25, 0.40),  # tau_watch
        (0.55, 0.80),  # tau_escalate
        (0.70, 0.85),  # audio wake threshold
        ((1.0, 320), (1.0, 640), (2.0, 640)),  # WATCH fps and input size
    )
    for scan, tau_watch, tau_esc, wake, (watch_fps, watch_size) in grid:
        p = Policy(
            replace(
                PolicyConfig(),
                idle_scan_period_s=scan,
                tau_watch=tau_watch,
                tau_escalate=tau_esc,
                watch_fps=watch_fps,
                watch_input_size=watch_size,
            ),
            wake_threshold=wake,
        )
        p.name = (
            f"scan{scan}_w{tau_watch}_e{tau_esc}_a{wake}_watch{watch_fps}@{watch_size}"
        )
        r = evaluate(p, seeds, data)
        points.append(
            {
                "name": p.name,
                "idle_scan_period_s": None if scan == float("inf") else scan,
                "tau_watch": tau_watch,
                "tau_escalate": tau_esc,
                "wake_threshold": wake,
                "watch_fps": watch_fps,
                "watch_input_size": watch_size,
                "event_recall": r["event_recall"]["mean"],
                "false_alerts_per_hour": r["false_alerts_per_hour"]["mean"],
                "vision_gflops_per_hour": r["vision_gflops_per_hour"]["mean"],
            }
        )
    return points


def load(manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    det = json.loads((HERE / "cache" / "detections.json").read_text(encoding="utf-8"))
    audio = json.loads(
        (HERE / "cache" / "audio_scores.json").read_text(encoding="utf-8")
    )
    return {
        "images": {i["image_id"]: i for i in manifest["vision"]["images"]},
        "clips": audio["clips"],
        "audio_summary": audio["summary"],
        "detections": det["images"],
        "cost": det["configs"],
        "hardware": det["hardware"],
    }


def plot(results: dict, sweep: list[dict], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=150)
    ax.scatter(
        [p["vision_gflops_per_hour"] / 1000 for p in sweep],
        [p["event_recall"] for p in sweep],
        s=14,
        color="#9aa5b1",
        label="SAP settings (sweep)",
    )
    frontier, best = [], -1.0
    for p in sorted(sweep, key=lambda p: p["vision_gflops_per_hour"]):
        if p["event_recall"] > best:
            frontier.append(p)
            best = p["event_recall"]
    ax.plot(
        [p["vision_gflops_per_hour"] / 1000 for p in frontier],
        [p["event_recall"] for p in frontier],
        color="#2f6f4e",
        lw=1.5,
        label="SAP Pareto frontier",
    )
    markers = {
        "always_small_vision": ("s", "#b23b3b"),
        "always_nano_vision": ("^", "#d98c2b"),
        "rule_governor_vision": ("D", "#6b4fa0"),
        "always_nano_fused": ("v", "#3a6ea5"),
        "audio_only": ("x", "#444444"),
        "SAP_no_audio": ("P", "#7fb069"),
        "SAP_full": ("*", "#2f6f4e"),
    }
    for name, (marker, color) in markers.items():
        r = results[name]
        ax.scatter(
            r["vision_gflops_per_hour"]["mean"] / 1000,
            r["event_recall"]["mean"],
            marker=marker,
            s=90 if marker == "*" else 50,
            color=color,
            label=name,
            zorder=3,
        )
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xlabel("Vision compute (TFLOPs per hour, symlog scale)")
    ax.set_ylabel("Event recall")
    ax.set_ylim(0, 1.02)
    ax.set_title("Recall vs compute, 5 seeds x 190 two-minute episodes")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="lower right")
    fig.tight_layout()
    fig.savefig(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", default=str(HERE / "manifest.json"))
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--sweep-seeds", type=int, default=2)
    parser.add_argument("--no-sweep", action="store_true")
    args = parser.parse_args()
    data = load(Path(args.manifest))
    seeds = list(range(args.seeds))

    results = {}
    for policy in policy_suite():
        results[policy.name] = evaluate(policy, seeds, data)
        r = results[policy.name]
        print(
            f"{policy.name:24s} recall={r['event_recall']['mean']:.3f} "
            f"FA/h={r['false_alerts_per_hour']['mean']:.2f} "
            f"ranger_FA={r['ranger_false_alert_rate']['mean']} "
            f"GFLOPs/h={r['vision_gflops_per_hour']['mean']:.0f} "
            f"bg={r['background_gflops_per_hour']['mean']:.0f} "
            f"lat={r['median_latency_s']['mean']}",
            flush=True,
        )
    sweep = [] if args.no_sweep else pareto_sweep(list(range(args.sweep_seeds)), data)

    RESULTS.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_by": "python -m evaluation.benchmark",
        "seeds": seeds,
        "episodes_per_seed": 190,
        "episode_seconds": DURATION_S,
        "detection_threshold": DETECTION_THRESHOLD,
        "hardware": data["hardware"],
        "audio_model": data["audio_summary"],
        "detector_configs": data["cost"],
        "frame_level": frame_level(data),
        "policies": results,
        "pareto_sweep": sweep,
    }
    (RESULTS / "suspicion_benchmark.json").write_text(
        json.dumps(report, indent=1), encoding="utf-8"
    )
    with (RESULTS / "suspicion_benchmark.csv").open(
        "w", newline="", encoding="utf-8"
    ) as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "policy",
                "event_recall",
                "recall_std",
                "precision",
                "f1",
                "false_alerts_per_hour",
                "ranger_false_alert_rate",
                "median_latency_s",
                "vision_gflops_per_hour",
                "cpu_seconds_per_hour",
                "background_gflops_per_hour",
            ]
        )
        for name, r in results.items():
            writer.writerow(
                [
                    name,
                    r["event_recall"]["mean"],
                    r["event_recall"]["std"],
                    r["episode_precision"]["mean"],
                    r["episode_f1"]["mean"],
                    r["false_alerts_per_hour"]["mean"],
                    r["ranger_false_alert_rate"]["mean"],
                    r["median_latency_s"]["mean"],
                    r["vision_gflops_per_hour"]["mean"],
                    r["cpu_seconds_per_hour"]["mean"],
                    r["background_gflops_per_hour"]["mean"],
                ]
            )
    if sweep:
        plot(results, sweep, RESULTS / "recall_vs_compute.png")
    print("wrote", RESULTS)


if __name__ == "__main__":
    main()
