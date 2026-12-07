"""Semi-synthetic episodes built from real benchmark images and real audio clips.

Each episode is a two-minute stretch at one camera node, simulated in 1 s
control steps with a 5 s audio window. Pixels and sounds are real (ENA24
camera-trap frames, people images, ESC-50 clips); what is synthetic is the
*timeline*: when a subject enters and leaves the view, which clip plays in
which window, when a ranger's tag is heard, and spurious motion from wind.

Episode types and ground truth (positive = should raise an alert for review)

=====================  ========  ==============================================
type                   positive  content
=====================  ========  ==============================================
quiet                  no        forest background audio, wind motion only
wildlife               no        an animal visits; background audio
vehicle                yes       a vehicle visits; engine audio, often heard
                                 before it is seen
audio_intruder         yes       saw, chainsaw, engine or footsteps out of view
person                 yes       an untagged person visits; footsteps often
ranger                 no        a tagged ranger on shift visits; footsteps
ranger_and_intruder    yes       two or more people, only one ranger tag
=====================  ========  ==============================================
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

POSITIVE_TYPES = {"vehicle", "audio_intruder", "person", "ranger_and_intruder"}
DEFAULT_COUNTS = {
    "quiet": 40,
    "wildlife": 40,
    "vehicle": 30,
    "audio_intruder": 30,
    "person": 20,
    "ranger": 20,
    "ranger_and_intruder": 10,
}
DURATION_S = 120
AUDIO_WINDOW_S = 5
WIND_MOTION_P = 0.05
SUBJECT_MOTION_P = 0.9


@dataclass
class Episode:
    episode_id: str
    kind: str
    positive: bool
    frames: list[str | None]  # image id in view at each step, or None
    motion: list[bool]
    audio: list[str]  # clip file per audio window
    tag_steps: set[int] = field(default_factory=set)  # steps a ranger tag is heard
    onset: int | None = None  # first step with a suspicious signal
    night: bool = False


def _pools(images: dict, clips: dict, detections: dict) -> dict:
    by_group: dict[str, list[str]] = {
        "vehicle": [],
        "animal": [],
        "person1": [],
        "person2": [],
    }
    for image_id, item in images.items():
        group = item["group"]
        if group == "human":
            people = sum(o["category"] == "Human" for o in item["objects"])
            by_group["person1" if people == 1 else "person2"].append(image_id)
        elif group in by_group:
            by_group[group].append(image_id)
    benign = [f for f, c in clips.items() if not c["suspicious"]]
    sound = {
        cat: [f for f, c in clips.items() if c["category"] == cat]
        for cat in {c["category"] for c in clips.values()}
    }
    return {
        "img": by_group,
        "benign": benign,
        "sound": sound,
        "night": {k: v.get("night_ir", False) for k, v in detections.items()},
    }


def _visit(rng: random.Random, min_len: int = 10, max_len: int = 40) -> tuple[int, int]:
    length = rng.randint(min_len, max_len)
    start = rng.randint(15, DURATION_S - length - 5)
    return start, start + length


def make_episode(kind: str, idx: int, rng: random.Random, pools: dict) -> Episode:
    steps = DURATION_S
    windows = steps // AUDIO_WINDOW_S
    frames: list[str | None] = [None] * steps
    motion = [rng.random() < WIND_MOTION_P for _ in range(steps)]
    audio = [rng.choice(pools["benign"]) for _ in range(windows)]
    tags: set[int] = set()
    onset = None
    night = False

    def show(pool: list[str], start: int, end: int) -> None:
        nonlocal night
        chosen = rng.sample(pool, k=min(len(pool), max(1, (end - start) // 5 + 1)))
        night = any(pools["night"].get(c, False) for c in chosen)
        for t in range(start, end):
            frames[t] = chosen[((t - start) // 5) % len(chosen)]
            motion[t] = motion[t] or rng.random() < SUBJECT_MOTION_P

    def play(categories: list[str], start: int, end: int, p: float = 1.0) -> None:
        for w in range(
            start // AUDIO_WINDOW_S,
            min(windows, (end + AUDIO_WINDOW_S - 1) // AUDIO_WINDOW_S),
        ):
            if rng.random() < p:
                audio[w] = rng.choice(pools["sound"][rng.choice(categories)])

    if kind == "wildlife":
        show(pools["img"]["animal"], *_visit(rng))
    elif kind == "vehicle":
        start, end = _visit(rng)
        show(pools["img"]["vehicle"], start, end)
        lead = 15 if rng.random() < 0.5 else 0  # engine heard before it is seen
        if rng.random() < 0.7:
            play(["engine", "car_horn"], max(0, start - lead), end, p=0.8)
        onset = max(0, start - lead)
    elif kind == "audio_intruder":
        length = rng.randint(30, 60)
        start = rng.randint(10, steps - length - 5)
        play(
            [rng.choice(["chainsaw", "hand_saw", "engine", "footsteps"])],
            start,
            start + length,
            p=0.9,
        )
        onset = start
    elif kind in {"person", "ranger", "ranger_and_intruder"}:
        start, end = _visit(rng)
        pool = pools["img"]["person2" if kind == "ranger_and_intruder" else "person1"]
        show(pool, start, end)
        if rng.random() < 0.6:
            play(["footsteps"], start, end, p=0.7)
        onset = start
        if kind != "person":
            # Tag heard every 10 s from 30 s before the visit until it ends.
            tags = set(range(max(0, start - 30), end, 10))
    positive = kind in POSITIVE_TYPES
    return Episode(
        episode_id=f"{kind}-{idx:03d}",
        kind=kind,
        positive=positive,
        frames=frames,
        motion=motion,
        audio=audio,
        tag_steps=tags,
        onset=onset if positive else None,
        night=night,
    )


def generate(
    images: dict, clips: dict, detections: dict, seed: int, counts: dict | None = None
) -> list[Episode]:
    rng = random.Random(seed)
    pools = _pools(images, clips, detections)
    episodes = []
    for kind, n in (counts or DEFAULT_COUNTS).items():
        for i in range(n):
            episodes.append(make_episode(kind, i, rng, pools))
    return episodes
