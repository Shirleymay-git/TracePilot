
"""Parse supported application log lines into structured error records."""
from datetime import datetime
import re
from typing import Any

# Supported format:
# YYYY-MM-DD HH:MM:SS LEVEL message
# Example: 2026-12-12 10:00:03 ERROR Payment request failed
LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>[A-Z]+)(?:\s+(?P<message>.*))?$"
)

SUPPORTED_LEVELS = {"ERROR", "CRITICAL"}


def parse_log_text(text: str) -> dict[str, Any]:
    """Extract ERROR/CRITICAL entries; report malformed lines without failing."""
    errors: list[dict[str, str | int]] = []
    malformed_lines: list[int] = []
    total_lines = 0

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        total_lines += 1
        line = raw_line.strip()

        if not line:
            # Blank lines are ignored, not considered malformed.
            continue

        match = LOG_PATTERN.match(line)

        if not match:
            malformed_lines.append(line_number)
            continue

        fields = match.groupdict()

        # Error records must contain a non-empty message.
        if not fields["message"] or not fields["message"].strip():
            malformed_lines.append(line_number)
            continue

        try:
            # Validate actual calendar and time values.
            timestamp = datetime.strptime(
                fields["timestamp"], "%Y-%m-%d %H:%M:%S"
            )
        except ValueError:
            malformed_lines.append(line_number)
            continue

        level = fields["level"]

        if level not in SUPPORTED_LEVELS:
            # Valid log entry, but not an error we need to extract.
            continue

        errors.append({
            "line_number": line_number,
            "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "severity": level,
            "message": fields["message"],
        })

    return {
        "total_lines": total_lines,
        "error_count": len(errors),
        "malformed_line_numbers": malformed_lines,
        "errors": errors,
    }
