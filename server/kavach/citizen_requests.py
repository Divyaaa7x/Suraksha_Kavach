"""Private, idempotent citizen help-request intake for the prototype hub."""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA = """
CREATE TABLE IF NOT EXISTS citizen_requests (
 request_id TEXT PRIMARY KEY,
 idempotency_key TEXT NOT NULL UNIQUE,
 request_hash TEXT NOT NULL,
 category TEXT NOT NULL,
 description TEXT NOT NULL,
 people_count INTEGER NOT NULL,
 lat REAL NOT NULL,
 lon REAL NOT NULL,
 location_source TEXT NOT NULL,
 accuracy_m REAL,
 fix_time TEXT,
 state TEXT NOT NULL,
 assigned_squad_id TEXT,
 priority INTEGER,
 assigned_by TEXT,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS citizen_request_events (
 event_id TEXT PRIMARY KEY,
 request_id TEXT NOT NULL REFERENCES citizen_requests(request_id),
 state TEXT NOT NULL,
 actor_id TEXT NOT NULL,
 idempotency_key TEXT NOT NULL UNIQUE,
 created_at TEXT NOT NULL,
 payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_citizen_requests_state_created
 ON citizen_requests(state, created_at DESC);
"""


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be ISO 8601 text with a timezone")
    try:
        result = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be ISO 8601 text with a timezone") from exc
    if result.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone")
    return result.astimezone(timezone.utc)


class CitizenRequestConflict(ValueError):
    """An idempotency key or request ID was reused for different content."""


class CitizenRequestStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        with self._db() as db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=10000")
        return db

    @contextmanager
    def _db(self):
        db = self._connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _projection(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "request_id": row["request_id"], "category": row["category"],
            "description": row["description"], "people_count": row["people_count"],
            "location": {"lat": row["lat"], "lon": row["lon"], "source": row["location_source"],
                         "accuracy_m": row["accuracy_m"], "captured_at": row["fix_time"]},
            "state": row["state"], "assigned_squad_id": row["assigned_squad_id"],
            "priority": row["priority"], "assigned_by": row["assigned_by"],
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        }

    @staticmethod
    def _validate(payload: dict[str, Any]) -> dict[str, Any]:
        request_id = payload["request_id"].strip()
        key = payload["idempotency_key"].strip()
        try:
            uuid.UUID(request_id)
            uuid.UUID(key)
        except (ValueError, AttributeError) as exc:
            raise ValueError("request_id and idempotency_key must be UUIDs") from exc
        category = payload["category"]
        if category not in {"RESCUE", "MEDICAL", "EVACUATION", "SUPPLIES", "OTHER"}:
            raise ValueError("unsupported assistance category")
        description = payload["description"].strip()
        if not description or len(description) > 500:
            raise ValueError("description must contain 1-500 non-whitespace characters")
        count = payload["people_count"]
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 100:
            raise ValueError("people_count must be between 1 and 100")
        location = payload["location"]
        lat, lon = location["lat"], location["lon"]
        if (isinstance(lat, bool) or isinstance(lon, bool) or
                not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)) or
                not math.isfinite(lat) or not math.isfinite(lon) or
                not 6 <= lat <= 38 or not 68 <= lon <= 98):
            raise ValueError("location must be a finite point within India")
        source = location["source"]
        if source not in {"gps", "map"}:
            raise ValueError("location source must be gps or map")
        accuracy = location.get("accuracy_m")
        fix_value = location.get("captured_at")
        created = _timestamp(payload["created_at"], "created_at")
        fix = None
        if source == "gps":
            if (isinstance(accuracy, bool) or not isinstance(accuracy, (int, float)) or
                    not math.isfinite(accuracy) or not 0 < accuracy <= 10_000):
                raise ValueError("fresh GPS location requires valid accuracy_m")
            fix = _timestamp(fix_value, "location.captured_at")
            age = (created - fix).total_seconds()
            if age < -30 or age > 300:
                raise ValueError("GPS fix must be no more than five minutes old when the request is created")
        elif accuracy is not None or fix_value is not None:
            raise ValueError("manual map pins must not claim GPS accuracy or capture time")
        now = datetime.now(timezone.utc)
        if (created - now).total_seconds() > 300:
            raise ValueError("created_at cannot be more than five minutes in the future")
        return {
            "request_id": request_id, "idempotency_key": key, "category": category,
            "description": description, "people_count": count, "lat": float(lat), "lon": float(lon),
            "location_source": source, "accuracy_m": float(accuracy) if accuracy is not None else None,
            "fix_time": fix.isoformat(timespec="seconds") if fix else None,
            "created_at": created.isoformat(timespec="seconds"),
        }

    def create(self, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        value = self._validate(payload)
        content = {k: v for k, v in value.items() if k != "idempotency_key"}
        digest = hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with self._lock, self._db() as db:
            prior = db.execute("SELECT * FROM citizen_requests WHERE idempotency_key=? OR request_id=?",
                                (value["idempotency_key"], value["request_id"])).fetchone()
            if prior:
                if prior["request_hash"] != digest or prior["request_id"] != value["request_id"]:
                    raise CitizenRequestConflict("request ID or idempotency key was reused with different content")
                return self._projection(prior), False
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            db.execute("""INSERT INTO citizen_requests
                (request_id,idempotency_key,request_hash,category,description,people_count,lat,lon,
                 location_source,accuracy_m,fix_time,state,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,'RECEIVED',?,?)""",
                (value["request_id"], value["idempotency_key"], digest, value["category"],
                 value["description"], value["people_count"], value["lat"], value["lon"],
                 value["location_source"], value["accuracy_m"], value["fix_time"],
                 value["created_at"], now))
            db.execute("INSERT INTO citizen_request_events VALUES(?,?,?,?,?,?,?)",
                       (str(uuid.uuid4()), value["request_id"], "RECEIVED", "citizen",
                        value["idempotency_key"], now, json.dumps({"category": value["category"]})))
            return self._projection(db.execute("SELECT * FROM citizen_requests WHERE request_id=?",
                                                (value["request_id"],)).fetchone()), True

    def get(self, request_id: str) -> dict[str, Any] | None:
        with self._db() as db:
            row = db.execute("SELECT * FROM citizen_requests WHERE request_id=?", (request_id,)).fetchone()
            return self._projection(row) if row else None

    def list(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._db() as db:
            return [self._projection(row) for row in db.execute(
                "SELECT * FROM citizen_requests ORDER BY created_at DESC, request_id LIMIT ?", (limit,))]

    def list_assigned_to_squad(self, squad_id: str, limit: int = 200) -> list[dict[str, Any]]:
        with self._db() as db:
            rows = db.execute(
                "SELECT * FROM citizen_requests WHERE assigned_squad_id=? AND state IN ('ASSIGNED','IN_PROGRESS') "
                "ORDER BY priority DESC,created_at,request_id LIMIT ?", (squad_id, limit))
            return [{"request_id": row["request_id"], "state": row["state"],
                     "destination": {"lat": row["lat"], "lon": row["lon"],
                                     "source": row["location_source"], "accuracy_m": row["accuracy_m"],
                                     "captured_at": row["fix_time"]},
                     "category": row["category"], "summary": row["description"],
                     "priority": row["priority"], "created_at": row["created_at"]}
                    for row in rows]

    def citizen_status(self, request_id: str) -> dict[str, Any] | None:
        request = self.get(request_id)
        if request is None:
            return None
        # The citizen sees progress, not internal squad identifiers or dispatcher attribution.
        request.pop("assigned_squad_id", None)
        request.pop("assigned_by", None)
        return request

    def assign(self, request_id: str, squad_id: str, priority: int, idempotency_key: str,
               actor_id: str = "demo-commander-01") -> dict[str, Any]:
        try:
            uuid.UUID(idempotency_key)
        except ValueError as exc:
            raise ValueError("idempotency_key must be a UUID") from exc
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        content = {"request_id": request_id, "squad_id": squad_id, "priority": priority}
        payload = json.dumps(content, sort_keys=True, separators=(",", ":"))
        with self._lock, self._db() as db:
            prior = db.execute("SELECT * FROM citizen_request_events WHERE idempotency_key=?",
                                (idempotency_key,)).fetchone()
            if prior:
                if prior["request_id"] != request_id or prior["payload_json"] != payload:
                    raise CitizenRequestConflict("assignment idempotency key reused with different content")
                row = db.execute("SELECT * FROM citizen_requests WHERE request_id=?", (request_id,)).fetchone()
                return self._projection(row)
            row = db.execute("SELECT * FROM citizen_requests WHERE request_id=?", (request_id,)).fetchone()
            if row is None:
                return None
            if row["state"] != "RECEIVED":
                raise CitizenRequestConflict("request is already assigned and cannot be reassigned")
            db.execute("UPDATE citizen_requests SET state='ASSIGNED',assigned_squad_id=?,priority=?,assigned_by=?,updated_at=? WHERE request_id=?",
                       (squad_id, priority, actor_id, now, request_id))
            db.execute("INSERT INTO citizen_request_events VALUES(?,?,?,?,?,?,?)",
                       (str(uuid.uuid4()), request_id, "ASSIGNED", actor_id, idempotency_key, now, payload))
            return self._projection(db.execute("SELECT * FROM citizen_requests WHERE request_id=?",
                                                (request_id,)).fetchone())

    def transition(self, request_id: str, state: str, idempotency_key: str,
                   actor_id: str = "demo-responder-01") -> dict[str, Any] | None:
        if state not in {"IN_PROGRESS", "RESOLVED"}:
            raise ValueError("supported request states are IN_PROGRESS and RESOLVED")
        try:
            uuid.UUID(idempotency_key)
        except ValueError as exc:
            raise ValueError("idempotency_key must be a UUID") from exc
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        content = {"request_id": request_id, "state": state}
        payload = json.dumps(content, sort_keys=True, separators=(",", ":"))
        with self._lock, self._db() as db:
            prior = db.execute("SELECT * FROM citizen_request_events WHERE idempotency_key=?",
                                (idempotency_key,)).fetchone()
            if prior:
                if prior["request_id"] != request_id or prior["payload_json"] != payload:
                    raise CitizenRequestConflict("status idempotency key reused with different content")
                row = db.execute("SELECT * FROM citizen_requests WHERE request_id=?", (request_id,)).fetchone()
                return self._projection(row)
            row = db.execute("SELECT * FROM citizen_requests WHERE request_id=?", (request_id,)).fetchone()
            if row is None:
                return None
            expected = "ASSIGNED" if state == "IN_PROGRESS" else "IN_PROGRESS"
            if row["state"] != expected:
                raise CitizenRequestConflict(f"request must be {expected} before it can become {state}")
            db.execute("UPDATE citizen_requests SET state=?,updated_at=? WHERE request_id=?",
                       (state, now, request_id))
            db.execute("INSERT INTO citizen_request_events VALUES(?,?,?,?,?,?,?)",
                       (str(uuid.uuid4()), request_id, state, actor_id, idempotency_key, now, payload))
            return self._projection(db.execute("SELECT * FROM citizen_requests WHERE request_id=?",
                                                (request_id,)).fetchone())
