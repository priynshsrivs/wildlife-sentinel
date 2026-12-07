"""Fetch the public benchmark subsets used by the suspicion-adaptive evaluation.

Vision, camera traps: ENA24-detection (Yousif et al., 2019), camera-trap
images from the eastern United States with bounding boxes for 23 classes.
Hosted by LILA BC. Licence: Community Data License Agreement (permissive
variant). https://lila.science/datasets/ena24detection
The public release removes every image that contains a person (LILA BC
privacy policy; the same holds for the other LILA camera-trap sets), so it
supplies the Vehicle class and wildlife hard negatives only.

Vision, people: COCO-128 (the first 128 COCO train2017 images, as packaged by
Ultralytics). These are out of domain and were part of the COCO training set
of the YOLO weights, so person results on them are an optimistic upper bound.
They are used to exercise the person and authorization paths, not to claim
person-detection accuracy. Replace them with the team's own consented trail
recordings via ``--people-dir`` (YOLO-format labels) for paper numbers.

Audio: ESC-50 (Piczak, 2015), 2,000 five-second environmental recordings in
50 classes and five predefined folds. Licence: CC BY-NC 3.0.
https://github.com/karolpiczak/ESC-50

Only a stratified subset is downloaded. Files go to ``bench_data/`` (ignored
by git); the selection is written to ``evaluation/manifest.json`` so the run
is reproducible. Usage::

    python -m evaluation.datasets --out bench_data
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENA24_META = (
    "https://storage.googleapis.com/public-datasets-lila/ena24/ena24_public.json"
)
COCO128 = "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip"
ENA24_IMAGE = "https://storage.googleapis.com/public-datasets-lila/ena24/images/{file}"
ESC50_META = (
    "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/meta/esc50.csv"
)
ESC50_AUDIO = "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio/{file}"

# ESC-50 classes used as forest soundscape. "Suspicious" sounds are human
# activity a ranger would want to look at. ESC-50 has no gunshot class, so the
# benchmark does not evaluate gunshot detection.
SUSPICIOUS_SOUNDS = ["chainsaw", "hand_saw", "engine", "footsteps", "car_horn"]
BENIGN_SOUNDS = [
    "rain",
    "wind",
    "crickets",
    "chirping_birds",
    "insects",
    "frog",
    "thunderstorm",
    "water_drops",
    "crow",
]

VEHICLE = 9
ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path(__file__).resolve().parent / "manifest.json"


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def select_images(meta: dict, n_vehicle: int, n_animal: int, seed: int) -> list[dict]:
    by_image: dict[str, list[dict]] = {}
    for ann in meta["annotations"]:
        by_image.setdefault(str(ann["image_id"]), []).append(ann)
    images = {str(img["id"]): img for img in meta["images"]}
    vehicle = sorted(
        i for i, a in by_image.items() if any(x["category_id"] == VEHICLE for x in a)
    )
    animal = sorted(
        i for i, a in by_image.items() if all(x["category_id"] != VEHICLE for x in a)
    )
    rng = random.Random(seed)
    chosen = [
        (i, "vehicle") for i in rng.sample(vehicle, min(n_vehicle, len(vehicle)))
    ] + [(i, "animal") for i in rng.sample(animal, min(n_animal, len(animal)))]
    names = {c["id"]: c["name"] for c in meta["categories"]}
    out = []
    for image_id, group in chosen:
        img = images[image_id]
        out.append(
            {
                "image_id": image_id,
                "source": "ena24",
                "file": "ena24/" + img["file_name"],
                "width": img["width"],
                "height": img["height"],
                "group": group,
                "objects": [
                    {
                        "category": names[a["category_id"]],
                        "bbox": [round(v, 1) for v in a["bbox"]],
                    }
                    for a in by_image[image_id]
                ],
            }
        )
    return out


def select_people(people_dir: Path) -> list[dict]:
    """Images with a YOLO label file holding class 0 (person)."""
    from PIL import Image

    out = []
    for label_file in sorted((people_dir / "labels").rglob("*.txt")):
        rows = [
            line.split() for line in label_file.read_text().splitlines() if line.strip()
        ]
        boxes = [r for r in rows if r[0] == "0"]
        if not boxes:
            continue
        rel = label_file.relative_to(people_dir / "labels").with_suffix(".jpg")
        image = people_dir / "images" / rel
        if not image.is_file():
            continue
        w, h = Image.open(image).size
        out.append(
            {
                "image_id": f"{people_dir.name}:{rel.stem}",
                "source": people_dir.name,
                "file": str(image.relative_to(people_dir.parent)),
                "width": w,
                "height": h,
                "group": "human",
                "objects": [
                    {
                        "category": "Human",
                        "bbox": [
                            round((float(x) - float(bw) / 2) * w, 1),
                            round((float(y) - float(bh) / 2) * h, 1),
                            round(float(bw) * w, 1),
                            round(float(bh) * h, 1),
                        ],
                    }
                    for _, x, y, bw, bh in (r[:5] for r in boxes)
                ],
            }
        )
    return out


def select_audio(rows: list[dict]) -> list[dict]:
    keep = set(SUSPICIOUS_SOUNDS) | set(BENIGN_SOUNDS)
    return [
        {
            "file": r["filename"],
            "fold": int(r["fold"]),
            "category": r["category"],
            "suspicious": r["category"] in SUSPICIOUS_SOUNDS,
        }
        for r in rows
        if r["category"] in keep
    ]


def download_all(items: list[tuple[str, Path]], workers: int = 16) -> None:
    def one(job):
        url, path = job
        if path.is_file() and path.stat().st_size > 0:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fetch(url))

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, items))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "bench_data"))
    parser.add_argument("--vehicles", type=int, default=150)
    parser.add_argument("--animals", type=int, default=360)
    parser.add_argument(
        "--people-dir",
        help="Folder with images/ and YOLO labels/ of people (default: COCO-128)",
    )
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    out = Path(args.out)

    meta_bytes = fetch(ENA24_META)
    meta = json.loads(meta_bytes)
    images = select_images(meta, args.vehicles, args.animals, args.seed)
    if args.people_dir:
        people_dir = Path(args.people_dir).resolve()
        people_source = str(people_dir)
    else:
        people_dir = out / "coco128"
        people_source = COCO128
        if not people_dir.is_dir():
            import zipfile

            zipfile.ZipFile(io.BytesIO(fetch(COCO128))).extractall(out)
    if people_dir.parent != out:
        raise SystemExit("--people-dir must sit inside --out so paths stay relative")
    people = select_people(people_dir)
    rows = list(csv.DictReader(io.StringIO(fetch(ESC50_META).decode("utf-8"))))
    audio = select_audio(rows)

    download_all(
        [
            (ENA24_IMAGE.format(file=i["file"].split("/", 1)[1]), out / i["file"])
            for i in images
        ]
    )
    images += people
    download_all(
        [(ESC50_AUDIO.format(file=a["file"]), out / "esc50" / a["file"]) for a in audio]
    )

    manifest = {
        "vision": {
            "dataset": "ENA24-detection (public, people removed) + people subset",
            "source": ENA24_META,
            "people_source": people_source,
            "licence": "ENA24: CDLA-Permissive-1.0; COCO images: per-image Flickr licences",
            "metadata_sha256": hashlib.sha256(meta_bytes).hexdigest(),
            "seed": args.seed,
            "images": images,
        },
        "audio": {
            "dataset": "ESC-50",
            "source": ESC50_META,
            "licence": "CC BY-NC 3.0",
            "suspicious_classes": SUSPICIOUS_SOUNDS,
            "benign_classes": BENIGN_SOUNDS,
            "clips": audio,
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{len(images)} images, {len(audio)} audio clips -> {out}")


if __name__ == "__main__":
    main()
