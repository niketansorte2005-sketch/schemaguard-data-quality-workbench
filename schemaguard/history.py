"""SQLite-backed run ledger storing only aggregate quality metrics."""
from datetime import datetime, timezone
import sqlite3
from pathlib import Path

DDL = """CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, dataset TEXT NOT NULL,
    schema_fingerprint TEXT NOT NULL, kind TEXT NOT NULL,
    rows INTEGER NOT NULL, invalid_rows INTEGER NOT NULL,
    error_count INTEGER NOT NULL, drift_flags INTEGER,
    passed INTEGER NOT NULL CHECK (passed IN (0,1))
)"""

def record_run(path, report):
    scan = report.get("current", report)
    with sqlite3.connect(Path(path)) as db:
        db.execute(DDL)
        db.execute("""INSERT INTO runs(created_at,dataset,schema_fingerprint,kind,rows,
                   invalid_rows,error_count,drift_flags,passed) VALUES(?,?,?,?,?,?,?,?,?)""",
                   (datetime.now(timezone.utc).isoformat(), scan["dataset"],
                    scan["schema_fingerprint"], report["kind"], scan["rows"],
                    scan["invalid_rows"], scan["error_count"],
                    report.get("drift", {}).get("flagged_count"), int(report["gate"]["passed"])))

def recent_runs(path, limit=20):
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("history limit must be 1–1000")
    if not Path(path).is_file():
        raise ValueError("history database does not exist")
    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))]
        except sqlite3.OperationalError as exc:
            raise ValueError("not a SchemaGuard history database") from exc
