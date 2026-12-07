"""Authorization-aware suspicion context.

The system never labels a person as a poacher. It estimates how much of the
observed human activity is *explained* by people who are allowed to be there:

* rangers on a scheduled patrol, carrying a GPS or BLE tag that was seen near
  the camera recently, and
* permit holders (researchers, tourist groups, contractors) inside the zone
  and time window their permit grants.

The output is an authorization factor A in [0, 1]. A = 1 means every person in
view is accounted for by an authorized, recently seen tag. The suspicion
policy discounts suspicion by A (see ``ai_service.suspicion_policy``). Hard
cues are never discounted: a gunshot, a chainsaw, a weapon detection, more
people than authorized tags, or any person in a zone outside their permit
keeps A at 0 for the unexplained part.

Configuration lives in ``configs/authorization.json``. Tag sightings come from
the field (ranger GPS collars, BLE beacons read by the camera node) through
``POST /api/authorization/tags``; the benchmark simulates them.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from datetime import time as dtime
from pathlib import Path
from typing import Literal

AuthorizationStatus = Literal["NO_HUMANS", "AUTHORIZED", "PARTIAL", "UNAUTHORIZED"]

# Cues that authorization must never explain away.
HARD_CUES = frozenset(
    {"gunshot", "gunfire", "explosion", "firearm", "rifle", "chainsaw", "snare", "trap"}
)
HUMAN_LABELS = frozenset({"person"})
VEHICLE_LABELS = frozenset({"car", "truck", "motorcycle", "bus", "boat"})


def _parse_hhmm(value: str) -> dtime:
    hours, minutes = value.split(":")
    return dtime(int(hours), int(minutes))


def _in_window(now: datetime, start: str, end: str) -> bool:
    """True when ``now`` falls in [start, end); windows may wrap midnight."""
    t = now.time()
    s, e = _parse_hhmm(start), _parse_hhmm(end)
    if s <= e:
        return s <= t < e
    return t >= s or t < e


@dataclass
class Ranger:
    ranger_id: str
    name: str
    tag_id: str
    zones: list[str]
    shift_start: str = "00:00"
    shift_end: str = "23:59"
    vehicle: bool = False


@dataclass
class Permit:
    permit_id: str
    holder: str
    zones: list[str]
    start: str  # ISO 8601 with timezone
    end: str
    max_people: int = 1
    tag_ids: list[str] = field(default_factory=list)
    vehicle: bool = False


@dataclass
class TagSighting:
    tag_id: str
    zone: str
    camera_id: str | None
    timestamp: float  # seconds, same clock as assess()


@dataclass
class AuthorizationAssessment:
    status: AuthorizationStatus
    factor: float
    people_observed: int
    people_authorized: int
    vehicles_observed: int
    vehicles_authorized: int
    explained_by: list[str]
    hard_cue: str | None
    rationale: str

    def to_dict(self) -> dict:
        return asdict(self)


class AuthorizationRegistry:
    """Roster, permits and recent tag sightings, with a pure assessment rule."""

    def __init__(
        self,
        rangers: list[Ranger] | None = None,
        permits: list[Permit] | None = None,
        tag_ttl_seconds: float = 120.0,
    ):
        self.rangers = {r.ranger_id: r for r in rangers or []}
        self.permits = {p.permit_id: p for p in permits or []}
        self.tag_ttl_seconds = tag_ttl_seconds
        self.sightings: dict[str, TagSighting] = {}
        self._lock = threading.Lock()

    # ----------------------------------------------------------- configuration
    @classmethod
    def from_file(cls, path: str | Path) -> AuthorizationRegistry:
        path = Path(path)
        if not path.is_file():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data: dict) -> AuthorizationRegistry:
        return cls(
            rangers=[Ranger(**r) for r in data.get("rangers", [])],
            permits=[Permit(**p) for p in data.get("permits", [])],
            tag_ttl_seconds=float(data.get("tag_ttl_seconds", 120.0)),
        )

    def to_dict(self) -> dict:
        return {
            "tag_ttl_seconds": self.tag_ttl_seconds,
            "rangers": [asdict(r) for r in self.rangers.values()],
            "permits": [asdict(p) for p in self.permits.values()],
        }

    # -------------------------------------------------------------- live state
    def record_sighting(
        self,
        tag_id: str,
        zone: str,
        camera_id: str | None = None,
        timestamp: float | None = None,
    ) -> TagSighting:
        sighting = TagSighting(
            tag_id=tag_id,
            zone=zone,
            camera_id=camera_id,
            timestamp=time.time() if timestamp is None else timestamp,
        )
        with self._lock:
            self.sightings[tag_id] = sighting
        return sighting

    def recent_tags(self, zone: str, now_ts: float) -> list[TagSighting]:
        with self._lock:
            return [
                s
                for s in self.sightings.values()
                if s.zone == zone and 0 <= now_ts - s.timestamp <= self.tag_ttl_seconds
            ]

    def clear_sightings(self) -> None:
        with self._lock:
            self.sightings.clear()

    # -------------------------------------------------------------- assessment
    def _ranger_for_tag(self, tag_id: str) -> Ranger | None:
        return next((r for r in self.rangers.values() if r.tag_id == tag_id), None)

    def assess(
        self,
        zone: str,
        labels: list[str],
        now: datetime | None = None,
        now_ts: float | None = None,
    ) -> AuthorizationAssessment:
        """Explain the people and vehicles in view with authorized presence.

        ``labels`` holds one entry per detected object (two people = two
        ``"person"`` entries) plus any audio labels. ``now`` is wall-clock time
        for shift and permit windows; ``now_ts`` is the clock of the sightings.
        """
        now = now or datetime.now(UTC)
        now_ts = time.time() if now_ts is None else now_ts
        lowered = [label.lower() for label in labels]
        people = sum(label in HUMAN_LABELS for label in lowered)
        vehicles = sum(label in VEHICLE_LABELS for label in lowered)
        hard = next((label for label in lowered if label in HARD_CUES), None)

        if people == 0 and vehicles == 0 and hard is None:
            return AuthorizationAssessment(
                "NO_HUMANS", 0.0, 0, 0, 0, 0, [], None, "No human activity in view"
            )

        authorized_people = 0
        authorized_vehicles = 0
        explained: list[str] = []
        for sighting in self.recent_tags(zone, now_ts):
            ranger = self._ranger_for_tag(sighting.tag_id)
            if (
                ranger
                and zone in ranger.zones
                and _in_window(now, ranger.shift_start, ranger.shift_end)
            ):
                authorized_people += 1
                authorized_vehicles += int(ranger.vehicle)
                explained.append(f"ranger:{ranger.ranger_id}")
        for permit in self.permits.values():
            start = datetime.fromisoformat(permit.start)
            end = datetime.fromisoformat(permit.end)
            if zone not in permit.zones or not (start <= now < end):
                continue
            if permit.tag_ids:
                seen = {s.tag_id for s in self.recent_tags(zone, now_ts)}
                present = len(seen & set(permit.tag_ids))
                if present == 0:
                    continue
                covered = min(permit.max_people, max(present, 1))
            else:
                covered = permit.max_people
            authorized_people += covered
            authorized_vehicles += int(permit.vehicle)
            explained.append(f"permit:{permit.permit_id}")

        covered_people = min(people, authorized_people)
        covered_vehicles = min(vehicles, authorized_vehicles)
        total = people + vehicles
        factor = (covered_people + covered_vehicles) / total if total else 0.0

        if hard is not None:
            # Authorized presence never explains a weapon, gunshot or chainsaw.
            factor = 0.0
            status: AuthorizationStatus = "UNAUTHORIZED" if not explained else "PARTIAL"
            rationale = f"Hard cue '{hard}' is never discounted by authorization"
        elif factor >= 1.0:
            status = "AUTHORIZED"
            rationale = (
                f"All {total} human/vehicle objects explained by {', '.join(explained)}"
            )
        elif factor > 0.0:
            status = "PARTIAL"
            rationale = (
                f"{people - covered_people} person(s) and {vehicles - covered_vehicles} "
                f"vehicle(s) not explained by authorized tags or permits"
            )
        else:
            status = "UNAUTHORIZED"
            rationale = "No authorized tag or permit explains the activity"

        return AuthorizationAssessment(
            status=status,
            factor=round(factor, 3),
            people_observed=people,
            people_authorized=covered_people,
            vehicles_observed=vehicles,
            vehicles_authorized=covered_vehicles,
            explained_by=explained,
            hard_cue=hard,
            rationale=rationale,
        )
