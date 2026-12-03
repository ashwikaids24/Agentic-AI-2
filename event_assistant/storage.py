import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone


class EventStore:
    def __init__(self, path=None):
        self.path = path or os.getenv("EVENT_DB_PATH", "event_assistant.sqlite3")
        with self._connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS event_requests (
                    event_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    proposal_json TEXT NOT NULL,
                    status TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS faculty_decisions (
                    decision_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL REFERENCES event_requests(event_id),
                    decided_at TEXT NOT NULL,
                    faculty_name TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    comment TEXT NOT NULL
                )
            """)

    def _connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def register(self, request, proposal):
        event_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO event_requests VALUES (?, ?, ?, ?, ?)",
                (event_id, created_at, json.dumps(request), json.dumps(proposal),
                 "awaiting_faculty_approval"),
            )
        return event_id

    def get(self, event_id):
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM event_requests WHERE event_id = ?", (event_id,)
            ).fetchone()
        if not row:
            return None
        return {
            "event_id": row["event_id"],
            "created_at": row["created_at"],
            "request": json.loads(row["request_json"]),
            "proposal": json.loads(row["proposal_json"]),
            "status": row["status"],
        }

    def list_requests(self):
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT event_id, created_at, request_json, status "
                "FROM event_requests ORDER BY created_at DESC"
            ).fetchall()
        return [{
            "event_id": row["event_id"],
            "created_at": row["created_at"],
            "request": json.loads(row["request_json"]),
            "status": row["status"],
        } for row in rows]

    def decide(self, event_id, faculty_name, decision, comment=""):
        if decision not in ("approved", "rejected"):
            raise ValueError("Decision must be approved or rejected.")
        event = self.get(event_id)
        if not event:
            raise ValueError("Event request was not found.")
        if decision == "approved" and not event["proposal"]["approval_eligible"]:
            raise ValueError(
                "Approval is blocked until budget and policy findings are resolved."
            )
        decided_at = datetime.now(timezone.utc).isoformat()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO faculty_decisions VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), event_id, decided_at, faculty_name.strip(),
                 decision, comment.strip()),
            )
            connection.execute(
                "UPDATE event_requests SET status = ? WHERE event_id = ?",
                (decision, event_id),
            )
        return {
            "event_id": event_id,
            "decided_at": decided_at,
            "faculty_name": faculty_name.strip(),
            "decision": decision,
            "comment": comment.strip(),
        }
