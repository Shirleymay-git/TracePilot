# TracePilot — Level 1

A small Python backend that accepts an application log file, extracts supported `ERROR` and `CRITICAL` entries, stores an incident and its extracted records in SQLite, and exposes the saved information through a REST API.

## Problem and intended user

A developer may receive a raw application log and need a quick way to turn important error lines into structured, searchable records. TracePilot demonstrates the workflow from file ingestion to parsing, persistent storage, and API retrieval. It is a learning/portfolio project, not a replacement for established observability platforms.

## What it does

- Accepts `.log` and `.txt` uploads through `POST /incidents/upload`.
- Validates extension, UTF-8 text, emptiness, and a 1 MiB maximum upload size.
- Extracts `ERROR` and `CRITICAL` lines in the supported format.
- Stores incident metadata and extracted records in SQLite.
- Retrieves saved incidents with `GET /incidents/{incident_id}`.
- Provides interactive API docs at `/docs`.

It does **not** infer root cause, fix code, monitor live systems, correlate multiple files, or use AI/paid services. Uploaded raw files are processed in memory and are not permanently saved.

## Technology

Python, FastAPI, Uvicorn, SQLite (`sqlite3`), pytest, FastAPI TestClient, HTTPX, and `python-multipart`.

## Project structure

```text
TracePilot/
├── app/
│   ├── __init__.py
│   ├── main.py             # HTTP endpoints and upload validation
│   ├── parser.py           # Pure log-text parsing and extraction
│   └── database.py         # SQLite schema and persistence functions
├── samples/
│   ├── checkout.log
│   ├── empty.log
│   ├── info_only.log
│   ├── invalid_encoding.log
│   └── not_a_log.csv
├── tests/
│   ├── __init__.py
│   └── test_tracepilot.py
├── .gitignore
├── README.md
├── requirements.txt
├── run_windows.bat
└── TEST_REPORT.txt

```

`main.py` calls `parser.py` to interpret the uploaded text and `database.py` to save/retrieve incidents. `database.py` uses Python's built-in `sqlite3`. Tests exercise parsing, database persistence, and API behavior.

## Windows setup (PowerShell)

Run these commands from the folder where you want the project:

```powershell
py --version
py -m pip --version
cd TracePilot
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use this for the current terminal session only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Alternatively, skip activation and call `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then use `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`.

## Start the server

From the project root with the virtual environment activated:

```powershell
python -m uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs>. The default local database file is `tracepilot.db` in the project root and is ignored by Git. To choose another path, set `TRACEPILOT_DB_PATH` before starting the server.

## Try an upload

In `/docs`, expand `POST /incidents/upload`, click **Try it out**, choose `samples/checkout.log`, and execute. A successful upload returns HTTP `201`, an incident ID, line count, error count, malformed-line count, and a message.

You can also use PowerShell with curl (the `curl.exe` command):

```powershell
curl.exe -X POST "http://127.0.0.1:8000/incidents/upload" -F "file=@samples/checkout.log"
```

Then retrieve the incident using the returned ID:

```powershell
curl.exe "http://127.0.0.1:8000/incidents/1"
```

Use the actual `incident_id` returned by your upload rather than assuming it is `1`.

## API

### `POST /incidents/upload`

- Accepts one multipart file field named `file`.
- Allowed filename extensions: `.log`, `.txt` (case-insensitive).
- Maximum size: 1 MiB. This limit keeps the beginner-focused local service bounded; production upload limits should also be enforced at the server/proxy layer.
- Empty or non-UTF-8 files return HTTP `400`; oversized files return `413`; unsupported extensions return `400`.
- A valid file with zero extracted errors is still stored as an incident with an empty `errors` list.

Example response:

```json
{
  "incident_id": 1,
  "filename": "checkout.log",
  "total_lines": 5,
  "error_count": 2,
  "malformed_line_count": 0,
  "message": "Incident saved with extracted error records."
}
```

### `GET /incidents/{incident_id}`

Returns incident metadata plus its extracted `errors`. A nonexistent ID returns HTTP `404`; a non-positive ID returns `422`.

## Supported log format and limitations

TracePilot currently supports lines shaped like:

```text
YYYY-MM-DD HH:MM:SS LEVEL message
```

For example:

```text
2026-12-12 10:00:03 ERROR Payment request failed for order 1042
```

The timestamp must be a valid date/time and the level must be uppercase. Only `ERROR` and `CRITICAL` entries are extracted; other valid levels are ignored. Nonblank lines that do not match the format or contain an invalid timestamp are counted as malformed and skipped. Blank lines are ignored. This is intentionally not a universal log parser.

## Design decisions and known limitations

- SQLite is appropriate for a small local project and requires no database server.
- Incident and error records are written transactionally through SQLite connection context managers.
- SQL values are parameterized, and a foreign key links errors to incidents.
- Raw uploads are not saved to disk; the service reads at most 1 MiB plus one byte to detect oversized files.
- There is no authentication, rate limiting, background processing, multi-user isolation, or production deployment configuration.
- Database initialization is lightweight and idempotent. For a larger service, migrations and more formal transaction management would be appropriate.

## Run tests

From the project root:

```powershell
python -m pytest -v
```

Tests use a temporary SQLite database so test records do not pollute the development database.

## GitHub repository and updates

TracePilot is published in the existing public GitHub repository:

https://github.com/Shirleymay-git/TracePilot

The project is maintained on the `main` branch.
To publish changes from the existing local repository, run these commands from the project root:

```powershell
git status
git add README.md run_windows.bat
git diff --cached
git commit -m "Update TracePilot documentation and launcher"
git push origin main
```

Review the staged changes before committing. If the launcher has not changed, stage only the files you actually intend to update.

The local API is not the same as a publicly hosted deployment. TracePilot currently runs on the local machine unless it is separately deployed to a hosting service.


## Possible future improvements (not part of Level 1)

- Support additional documented log formats.
- Add pagination/filtering for incident retrieval.
- Add optional request-ID correlation as a separate Level 2.
- Add authentication and operational controls if deployed for real users.
