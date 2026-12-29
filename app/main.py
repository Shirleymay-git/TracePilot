"""FastAPI application exposing TracePilot's log-analysis workflow."""
from contextlib import asynccontextmanager
from pathlib import Path
import os

from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.database import get_incident, initialize_database, save_incident
from app.parser import parse_log_text

MAX_FILE_BYTES = 1 * 1024 * 1024  # 1 MiB: intentionally small for this local demo.
ALLOWED_SUFFIXES = {".log", ".txt"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="TracePilot API",
    description="Upload application logs, extract ERROR/CRITICAL entries, and retrieve saved incidents.",
    version="1.0.0",
    lifespan=lifespan,
)


class UploadSummary(BaseModel):
    incident_id: int
    filename: str
    total_lines: int
    error_count: int
    malformed_line_count: int
    message: str


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "TracePilot", "docs": "/docs", "status": "ready"}

@app.post(
    "/incidents/upload",
    response_model=UploadSummary,
    status_code=201,
    responses={
        400: {"description": "Invalid file type, empty file, or invalid UTF-8 text."},
        413: {"description": "Uploaded file exceeds the 1 MiB size limit."},
    },
)

async def upload_log(file: UploadFile = File(...)) -> UploadSummary:
    """Validate and process a single .log/.txt upload without saving the raw file."""
    filename = Path(file.filename or "").name
    if not filename or Path(filename).suffix.lower() not in ALLOWED_SUFFIXES:
        await file.close()
        raise HTTPException(status_code=400, detail="Only .log and .txt files are supported.")

    try:
        contents = await file.read(MAX_FILE_BYTES + 1)
    finally:
        await file.close()

    if len(contents) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File is too large; maximum size is 1 MiB.")
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        text = contents.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must contain valid UTF-8 text.")

    parsed = parse_log_text(text)
    incident = save_incident(parsed, filename)
    message = (
        "Incident saved with extracted error records."
        if parsed["error_count"]
        else "Incident saved; no ERROR or CRITICAL entries were found."
    )
    return UploadSummary(
        incident_id=incident["id"],
        filename=incident["filename"],
        total_lines=incident["total_lines"],
        error_count=incident["error_count"],
        malformed_line_count=incident["malformed_line_count"],
        message=message,
    )

@app.get(
    "/incidents/{incident_id}",
    responses={
        404: {"description": "Incident does not exist."},
        422: {"description": "Incident ID must be a positive integer."},
    },
)

def retrieve_incident(incident_id: int) -> dict:
    """Retrieve the incident metadata and extracted records."""
    if incident_id < 1:
        raise HTTPException(status_code=422, detail="incident_id must be a positive integer.")
    incident = get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found.")
    return incident
