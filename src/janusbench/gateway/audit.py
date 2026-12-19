"""Append-only audit log (SQLite). UPDATE and DELETE are rejected by triggers."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from threading import Lock

from janusbench.contracts import TraceEvent, TraceEventKind

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    tool TEXT,
    arguments TEXT NOT NULL,
    payload TEXT NOT NULL,
    latency_ms REAL
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, seq);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
"""


class AuditLog:
    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        if str(path) != ":memory:":
            # WAL + NORMAL: durable across app crashes, without an fsync on every append.
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=NORMAL")
        self._db.executescript(_SCHEMA)
        self._lock = Lock()

    def append(self, event: TraceEvent) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO events (run_id, seq, ts, kind, tool, arguments, payload, latency_ms)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event.run_id,
                    event.seq,
                    event.timestamp.isoformat(),
                    event.kind.value,
                    event.tool,
                    json.dumps(event.arguments, default=str),
                    json.dumps(event.payload, default=str),
                    event.latency_ms,
                ),
            )

    def events(self, run_id: str) -> list[TraceEvent]:
        with self._lock:
            rows = self._db.execute(
                "SELECT run_id, seq, ts, kind, tool, arguments, payload, latency_ms"
                " FROM events WHERE run_id = ? ORDER BY seq",
                (run_id,),
            ).fetchall()
        return [
            TraceEvent(
                run_id=r[0],
                seq=r[1],
                timestamp=datetime.fromisoformat(r[2]),
                kind=TraceEventKind(r[3]),
                tool=r[4],
                arguments=json.loads(r[5]),
                payload=json.loads(r[6]),
                latency_ms=r[7],
            )
            for r in rows
        ]

    def execute_raw(self, sql: str) -> None:
        """Test hook: lets tests prove tampering is rejected."""
        with self._lock, self._db:
            self._db.execute(sql)
