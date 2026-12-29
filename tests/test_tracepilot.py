import io
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.parser import parse_log_text


SAMPLE = (
    "2026-12-12 10:00:01 INFO Payment service started\n"
    "2026-12-12 10:00:03 ERROR Payment request failed for order 1042\n"
    "2026-12-12 10:00:04 INFO Retrying payment request\n"
    "2026-12-12 10:00:07 CRITICAL Database connection unavailable\n"
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_tracepilot.db"
    monkeypatch.setattr(database, "DEFAULT_DB_PATH", db_path)
    with TestClient(app) as test_client:
        yield test_client


def test_parser_extracts_error_and_critical():
    result = parse_log_text(SAMPLE)
    assert result["error_count"] == 2
    assert [item["severity"] for item in result["errors"]] == ["ERROR", "CRITICAL"]
    assert result["errors"][0]["line_number"] == 2


def test_parser_preserves_timestamp_and_message():
    result = parse_log_text("2026-12-12 10:00:03 ERROR Payment failed for order 1042")
    assert result["errors"][0]["timestamp"] == "2026-12-12 10:00:03"
    assert result["errors"][0]["message"] == "Payment failed for order 1042"


def test_parser_handles_no_errors():
    result = parse_log_text("2026-12-12 10:00:01 INFO Service started\n")
    assert result["error_count"] == 0
    assert result["errors"] == []


def test_parser_marks_malformed_lines_and_invalid_dates():
    result = parse_log_text(
        "not a valid log\n"
        "2026-99-99 10:00:03 ERROR impossible date\n"
        "2026-12-12 10:00:03 ERROR real error\n"
    )
    assert result["malformed_line_numbers"] == [1, 2]
    assert result["error_count"] == 1


def test_empty_file_rejected(client):
    response = client.post(
        "/incidents/upload",
        files={"file": ("empty.log", b"", "text/plain")},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Uploaded file is empty."


def test_invalid_file_type_rejected(client):
    response = client.post(
        "/incidents/upload",
        files={"file": ("notes.csv", b"hello", "text/csv")},
    )
    assert response.status_code == 400


def test_invalid_utf8_rejected(client):
    response = client.post(
        "/incidents/upload",
        files={"file": ("bad.log", b"\xff\xfe", "text/plain")},
    )
    assert response.status_code == 400


def test_file_over_size_limit_rejected(client):
    response = client.post(
        "/incidents/upload",
        files={"file": ("large.log", b"x" * (1024 * 1024 + 1), "text/plain")},
    )
    assert response.status_code == 413


def test_upload_and_retrieve_incident(client):
    upload = client.post(
        "/incidents/upload",
        files={"file": ("checkout.log", SAMPLE.encode(), "text/plain")},
    )
    assert upload.status_code == 201
    summary = upload.json()
    assert summary["error_count"] == 2
    assert summary["incident_id"] > 0

    retrieved = client.get(f"/incidents/{summary['incident_id']}")
    assert retrieved.status_code == 200
    body = retrieved.json()
    assert body["filename"] == "checkout.log"
    assert len(body["errors"]) == 2
    assert body["errors"][0]["message"] == "Payment request failed for order 1042"


def test_upload_without_errors_is_saved(client):
    response = client.post(
        "/incidents/upload",
        files={"file": ("quiet.txt", b"2026-12-12 10:00:01 INFO all good\n", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["error_count"] == 0
    assert "no ERROR or CRITICAL" in response.json()["message"]
    incident = client.get(f"/incidents/{response.json()['incident_id']}")
    assert incident.status_code == 200
    assert incident.json()["errors"] == []


def test_missing_incident_returns_404(client):
    response = client.get("/incidents/999999")
    assert response.status_code == 404


def test_non_positive_incident_id_rejected(client):
    response = client.get("/incidents/0")
    assert response.status_code == 422


def test_records_persist_across_database_reopen(tmp_path):
    db_path = tmp_path / "persistent.db"
    parsed = parse_log_text(SAMPLE)
    saved = database.save_incident(parsed, "checkout.log", db_path)
    # A fresh retrieval opens a new SQLite connection to the same file.
    retrieved = database.get_incident(saved["id"], db_path)
    assert retrieved is not None
    assert retrieved["error_count"] == 2
    assert len(retrieved["errors"]) == 2


def test_database_uses_parameterized_values_and_relationship(tmp_path):
    db_path = tmp_path / "constraints.db"
    saved = database.save_incident(parse_log_text(SAMPLE), "checkout.log", db_path)
    with database.get_connection(db_path) as connection:
        rows = connection.execute(
            "SELECT COUNT(*) AS count FROM error_records WHERE incident_id = ?",
            (saved["id"],),
        ).fetchone()
    assert rows["count"] == 2


def test_empty_error_message_is_malformed():
    result = parse_log_text(
        "2026-12-12 10:00:01 ERROR "
    )

    assert result["error_count"] == 0
    assert result["malformed_line_numbers"] == [1]


def test_extra_spaces_between_timestamp_and_level_are_accepted():
    result = parse_log_text(
        "2026-12-12 10:00:01  ERROR Double space"
    )

    assert result["error_count"] == 1
    assert result["malformed_line_numbers"] == []
    assert result["errors"][0]["severity"] == "ERROR"
    assert result["errors"][0]["message"] == "Double space"
