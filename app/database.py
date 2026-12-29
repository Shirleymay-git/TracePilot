"""SQLite persistence for TracePilot incidents and extracted error records."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(os.getenv("TRACEPILOT_DB_PATH", "tracepilot.db"))


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection and enable foreign-key enforcement."""
    path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path: str | Path | None = None) -> None:
    """Create the incident and error tables if they do not already exist."""
    with get_connection(db_path) as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                created_at TEXT NOT NULL,
                total_lines INTEGER NOT NULL CHECK (total_lines >= 0),
                error_count INTEGER NOT NULL CHECK (error_count >= 0),
                malformed_line_count INTEGER NOT NULL CHECK (malformed_line_count >= 0)
            );

            CREATE TABLE IF NOT EXISTS error_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL,
                line_number INTEGER NOT NULL CHECK (line_number > 0),
                timestamp TEXT NOT NULL,
                severity TEXT NOT NULL CHECK (severity IN ('ERROR', 'CRITICAL')),
                message TEXT NOT NULL,
                FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE,
                UNIQUE (incident_id, line_number)
            );
        """)


def save_incident(
    parsed: dict[str, Any],
    filename: str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist an incident and all its extracted errors in one transaction."""
    initialize_database(db_path)
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO incidents
               (filename, created_at, total_lines, error_count, malformed_line_count)
               VALUES (?, ?, ?, ?, ?)""",
            (
                Path(filename).name,
                created_at,
                parsed["total_lines"],
                parsed["error_count"],
                len(parsed["malformed_line_numbers"]),
            ),
        )
        incident_id = cursor.lastrowid
        connection.executemany(
            """INSERT INTO error_records
               (incident_id, line_number, timestamp, severity, message)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (
                    incident_id,
                    record["line_number"],
                    record["timestamp"],
                    record["severity"],
                    record["message"],
                )
                for record in parsed["errors"]
            ],
        )
    return get_incident(incident_id, db_path)


def get_incident(incident_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Return an incident and its error records, or None if it does not exist."""
    initialize_database(db_path)
    with get_connection(db_path) as connection:
        incident = connection.execute(
            "SELECT * FROM incidents WHERE id = ?", (incident_id,)
        ).fetchone()
        if incident is None:
            return None
        errors = connection.execute(
            """SELECT id, line_number, timestamp, severity, message
               FROM error_records WHERE incident_id = ? ORDER BY line_number""",
            (incident_id,),
        ).fetchall()

    result = dict(incident)
    result["errors"] = [dict(row) for row in errors]
    return result
