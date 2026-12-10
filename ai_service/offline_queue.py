"""Delay-tolerant offline alert queue and its delivery bridge.

Edge nodes keep detecting while the uplink is down:

    Sensor -> Edge AI -> Local queue (SQLite) -> uplink restored -> bridge drains

The manuscript (Sec. IV-D) specifies four states for a queue bridge, which this
module implements:

* ``PENDING``      waiting for a delivery attempt (``next_attempt_at`` gates retries)
* ``IN_FLIGHT``    leased by a bridge worker; a lease that expires (worker crash,
                   power loss) returns the item to ``PENDING`` on the next claim
* ``ACKNOWLEDGED`` the receiver durably accepted it; kept for reconciliation
                   until retention expires
* ``QUARANTINED``  the payload is invalid or retries are exhausted; kept with a
                   reason, never retried automatically

Retryable failures use bounded exponential backoff with full jitter.
The idempotency key (``item_id``) keeps the original event identity across
retries. Submitting the same key with a *different* payload does not overwrite
the stored record; the conflict is counted and reported instead.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import hashlib
import json
import random
import sqlite3
import time
from pathlib import Path
from typing import Callable
from uuid import uuid4

from sentinel_config import DATA_DIR

PENDING = "PENDING"
IN_FLIGHT = "IN_FLIGHT"
ACKNOWLEDGED = "ACKNOWLEDGED"
QUARANTINED = "QUARANTINED"
STATES = (PENDING, IN_FLIGHT, ACKNOWLEDGED, QUARANTINED)


class RetryableDeliveryError(Exception):
    """Transport failure: the item goes back to PENDING with backoff."""


class InvalidPayloadError(Exception):
    """The receiver rejected the payload itself: the item is quarantined."""


@dataclass
class QueueItem:
    item_id: str
    payload: dict
    threat_level: str
    created_at: float
    attempts: int
    status: str
    next_attempt_at: float = 0.0
    last_error: str | None = None


@dataclass
class EnqueueResult:
    item_id: str
    created: bool
    conflict: bool = False


@dataclass
class DrainReport:
    claimed: int = 0
    acknowledged: int = 0
    retried: int = 0
    quarantined: int = 0
    errors: list[str] = field(default_factory=list)


def payload_digest(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def backoff_delay(
    attempts: int,
    base_seconds: float = 2.0,
    cap_seconds: float = 300.0,
    rng: random.Random | None = None,
) -> float:
    """Full-jitter exponential backoff: U(0, min(cap, base * 2**(attempts-1)))."""
    ceiling = min(cap_seconds, base_seconds * (2 ** max(0, attempts - 1)))
    return (rng or random).uniform(0, ceiling)


class DelayTolerantQueue:
    def __init__(
        self,
        db_path: Path | str | None = None,
        max_attempts: int = 8,
        lease_seconds: float = 30.0,
        base_backoff_seconds: float = 2.0,
        max_backoff_seconds: float = 300.0,
        clock: Callable[[], float] = time.time,
        rng: random.Random | None = None,
    ):
        self.db_path = (
            DATA_DIR / "edge_offline_queue.db" if db_path is None else Path(db_path)
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_attempts = max_attempts
        self.lease_seconds = lease_seconds
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        self.clock = clock
        self.rng = rng or random.Random()
        self._init_db()

    @contextmanager
    def _connect(self):
        """Commit on success, roll back on error, and always close.

        ``with sqlite3.connect(...)`` alone commits but leaves the connection
        open, leaking a file handle per call (and locking the file on Windows).
        """
        db = sqlite3.connect(self.db_path, timeout=30)
        try:
            db.execute("PRAGMA busy_timeout=30000")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _init_db(self):
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS edge_queue (
                    item_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    threat_level TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'PENDING'
                )
                """
            )
            columns = {row[1] for row in db.execute("PRAGMA table_info(edge_queue)")}
            for name, ddl in (
                ("payload_sha256", "TEXT"),
                ("next_attempt_at", "REAL DEFAULT 0"),
                ("lease_until", "REAL DEFAULT 0"),
                ("last_error", "TEXT"),
                ("acknowledged_at", "REAL"),
                ("conflicts", "INTEGER DEFAULT 0"),
            ):
                if name not in columns:
                    db.execute(f"ALTER TABLE edge_queue ADD COLUMN {name} {ddl}")
            # Legacy rows marked SYNCED by the first queue version.
            db.execute("UPDATE edge_queue SET status='ACKNOWLEDGED' WHERE status='SYNCED'")
            db.execute("UPDATE edge_queue SET status='QUARANTINED' WHERE status='FAILED'")
            db.execute("CREATE INDEX IF NOT EXISTS idx_eq_status ON edge_queue(status)")
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_eq_due ON edge_queue(status, next_attempt_at)"
            )

    # ------------------------------------------------------------------ write
    def submit(
        self, payload: dict, threat_level: str, item_id: str | None = None
    ) -> EnqueueResult:
        """Insert-or-ignore by idempotency key; report a conflicting duplicate."""
        uid = item_id or f"DTQ_{uuid4().hex}"
        digest = payload_digest(payload)
        with self._connect() as db:
            cursor = db.execute(
                """
                INSERT OR IGNORE INTO edge_queue
                    (item_id, payload, threat_level, created_at, attempts, status,
                     payload_sha256, next_attempt_at)
                VALUES (?, ?, ?, ?, 0, 'PENDING', ?, 0)
                """,
                (uid, json.dumps(payload), threat_level, self.clock(), digest),
            )
            if cursor.rowcount:
                return EnqueueResult(uid, created=True)
            stored = db.execute(
                "SELECT payload_sha256, payload FROM edge_queue WHERE item_id=?", (uid,)
            ).fetchone()
            stored_digest = stored[0] or payload_digest(json.loads(stored[1]))
            conflict = stored_digest != digest
            if conflict:
                db.execute(
                    "UPDATE edge_queue SET conflicts = conflicts + 1 WHERE item_id=?",
                    (uid,),
                )
            return EnqueueResult(uid, created=False, conflict=conflict)

    def enqueue(self, payload: dict, threat_level: str, item_id: str | None = None) -> str:
        """Backward-compatible wrapper around :meth:`submit`."""
        return self.submit(payload, threat_level, item_id).item_id

    # ------------------------------------------------------------------- read
    @staticmethod
    def _item(row) -> QueueItem:
        return QueueItem(
            item_id=row["item_id"],
            payload=json.loads(row["payload"]),
            threat_level=row["threat_level"],
            created_at=row["created_at"],
            attempts=row["attempts"],
            status=row["status"],
            next_attempt_at=row["next_attempt_at"] or 0.0,
            last_error=row["last_error"],
        )

    def get_pending(self, limit: int = 50) -> list[QueueItem]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM edge_queue WHERE status = 'PENDING' "
                "ORDER BY created_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._item(r) for r in rows]

    def get(self, item_id: str) -> QueueItem | None:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM edge_queue WHERE item_id=?", (item_id,)
            ).fetchone()
        return self._item(row) if row else None

    def pending_count(self) -> int:
        with self._connect() as db:
            return db.execute(
                "SELECT count(*) FROM edge_queue WHERE status = 'PENDING'"
            ).fetchone()[0]

    def counts(self) -> dict[str, int]:
        with self._connect() as db:
            rows = dict(
                db.execute("SELECT status, count(*) FROM edge_queue GROUP BY status")
            )
            conflicts = db.execute(
                "SELECT coalesce(sum(conflicts), 0) FROM edge_queue"
            ).fetchone()[0]
        return {**{s: rows.get(s, 0) for s in STATES}, "CONFLICTS": conflicts}

    # ------------------------------------------------------------ transitions
    def claim(self, limit: int = 20) -> list[QueueItem]:
        """Lease due PENDING items (and items whose lease expired) for delivery."""
        now = self.clock()
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE edge_queue SET status='PENDING' "
                "WHERE status='IN_FLIGHT' AND lease_until <= ?",
                (now,),
            )
            rows = db.execute(
                "SELECT * FROM edge_queue WHERE status='PENDING' AND next_attempt_at <= ? "
                "ORDER BY created_at ASC LIMIT ?",
                (now, limit),
            ).fetchall()
            db.executemany(
                "UPDATE edge_queue SET status='IN_FLIGHT', lease_until=?, "
                "attempts = attempts + 1 WHERE item_id=?",
                [(now + self.lease_seconds, r["item_id"]) for r in rows],
            )
            db.commit()
        claimed = [self._item(r) for r in rows]
        for item in claimed:
            item.status, item.attempts = IN_FLIGHT, item.attempts + 1
        return claimed

    def acknowledge(self, item_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE edge_queue SET status='ACKNOWLEDGED', acknowledged_at=?, "
                "last_error=NULL WHERE item_id=?",
                (self.clock(), item_id),
            )

    def retry_later(self, item_id: str, error: str = "retryable failure") -> str:
        """Return to PENDING with jittered backoff, or quarantine when exhausted."""
        with self._connect() as db:
            row = db.execute(
                "SELECT attempts FROM edge_queue WHERE item_id=?", (item_id,)
            ).fetchone()
            if row is None:
                return "MISSING"
            attempts = row[0]
            if attempts >= self.max_attempts:
                db.execute(
                    "UPDATE edge_queue SET status='QUARANTINED', last_error=? WHERE item_id=?",
                    (f"retries exhausted after {attempts} attempts: {error}"[:500], item_id),
                )
                return QUARANTINED
            delay = backoff_delay(
                attempts, self.base_backoff_seconds, self.max_backoff_seconds, self.rng
            )
            db.execute(
                "UPDATE edge_queue SET status='PENDING', next_attempt_at=?, last_error=? "
                "WHERE item_id=?",
                (self.clock() + delay, error[:500], item_id),
            )
            return PENDING

    def quarantine(self, item_id: str, reason: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE edge_queue SET status='QUARANTINED', last_error=? WHERE item_id=?",
                (reason[:500], item_id),
            )

    def requeue_quarantined(self, item_id: str) -> bool:
        """Operator action: give a quarantined item a fresh retry budget."""
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE edge_queue SET status='PENDING', attempts=0, next_attempt_at=0 "
                "WHERE item_id=? AND status='QUARANTINED'",
                (item_id,),
            )
            return bool(cursor.rowcount)

    # Backward-compatible names from the first queue version.
    def mark_synced(self, item_id: str):
        self.acknowledge(item_id)

    def mark_failed_attempt(self, item_id: str):
        with self._connect() as db:
            db.execute(
                "UPDATE edge_queue SET attempts = attempts + 1 WHERE item_id = ?",
                (item_id,),
            )

    def purge_synced(self, older_than_seconds: float = 86400.0):
        """Drop acknowledged records once reconciliation retention has expired."""
        cutoff = self.clock() - older_than_seconds
        with self._connect() as db:
            db.execute(
                "DELETE FROM edge_queue WHERE status = 'ACKNOWLEDGED' "
                "AND coalesce(acknowledged_at, created_at) < ?",
                (cutoff,),
            )


class QueueBridge:
    """Drain the queue into a receiver.

    ``send(item)`` must return only after the receiver has *durably* accepted
    the item (paper: acknowledgement follows durable acceptance). It raises
    :class:`RetryableDeliveryError` for transport failures and
    :class:`InvalidPayloadError` for payloads the receiver will never accept.
    Any other exception is treated as retryable.
    """

    def __init__(self, queue: DelayTolerantQueue, send: Callable[[QueueItem], object]):
        self.queue = queue
        self.send = send

    def drain_once(self, limit: int = 20) -> DrainReport:
        report = DrainReport()
        for item in self.queue.claim(limit):
            report.claimed += 1
            try:
                self.send(item)
            except InvalidPayloadError as exc:
                self.queue.quarantine(item.item_id, f"invalid payload: {exc}")
                report.quarantined += 1
                report.errors.append(f"{item.item_id}: {exc}")
            except Exception as exc:  # noqa: BLE001 - transport failures are retryable
                outcome = self.queue.retry_later(item.item_id, str(exc) or type(exc).__name__)
                if outcome == QUARANTINED:
                    report.quarantined += 1
                else:
                    report.retried += 1
                report.errors.append(f"{item.item_id}: {exc}")
            else:
                self.queue.acknowledge(item.item_id)
                report.acknowledged += 1
        return report
