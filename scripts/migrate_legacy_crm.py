"""Explicit, conflict-safe migration of legacy SQLite jobs/candidates.

Default is a read-only dry run. --apply writes canonical ORM rows only after the
operator has backed up both databases and applied Alembic migrations.
"""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import text
from persistence.database import get_session_factory, database_url
from persistence.models import Job, Candidate

JOB_FIELDS = ("title", "location", "min_experience", "skills", "preferred_skills",
              "domain", "work_auth", "employment_type", "jd_text", "source_mode", "created_at")
CANDIDATE_FIELDS = ("name", "email", "location", "experience", "skills", "work_auth",
    "work_auth_confirmed", "c2c_status", "c2c_confirmed", "employment_preference",
    "employment_preference_confirmed", "linkedin_url", "source_type", "source_url",
    "source_evidence", "availability_signal", "open_to_work", "profile_updated",
    "contact_preference", "do_not_contact", "phone", "education", "certifications",
    "work_history", "resume_text", "resume_draft_id", "sourcing_task_id", "created_at")

def parse_datetime(value):
    if not value: return datetime.now(timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid legacy timestamp: {value!r}")

def normalize_value(field, value):
    if field in {"created_at"}: return parse_datetime(value)
    if field == "do_not_contact": return bool(value)
    if field == "experience": return float(value or 0)
    if field == "min_experience": return int(value or 0)
    if field == "sourcing_task_id": return int(value) if value not in (None, "") else None
    if value is None:
        if field in {"location", "skills", "preferred_skills", "domain", "work_auth",
                     "employment_type", "jd_text", "source_mode", "name", "email",
                     "work_auth_confirmed", "c2c_status", "c2c_confirmed",
                     "employment_preference", "employment_preference_confirmed",
                     "linkedin_url", "source_type", "source_url", "source_evidence",
                     "availability_signal", "open_to_work", "profile_updated",
                     "contact_preference", "phone", "education", "certifications",
                     "work_history", "resume_text", "resume_draft_id"}:
            return ""
    return value

def row_fields(row, allowed):
    available = set(row.keys())
    values = {}
    for field in allowed:
        if field in available:
            values[field] = normalize_value(field, row[field])
    return values

def comparable(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return value

def migrate(sqlite_path: str, *, apply: bool = False):
    source = Path(sqlite_path)
    if not source.is_file(): raise FileNotFoundError(source)
    src = sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    report = {"mode": "apply" if apply else "dry_run", "jobs": {"source": 0, "inserted": 0, "already_present": 0, "conflicts": 0},
              "candidates": {"source": 0, "inserted": 0, "already_present": 0, "conflicts": 0}}
    try:
        tables = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        mapped = []
        for table, model, fields in (("jobs", Job, JOB_FIELDS), ("candidates", Candidate, CANDIDATE_FIELDS)):
            if table not in tables: continue
            for row in src.execute(f'SELECT * FROM "{table}" ORDER BY id'):
                values = row_fields(row, fields)
                record_id = int(values.pop("id", row["id"]))
                values["id"] = record_id
                report[table]["source"] += 1
                mapped.append((table, model, record_id, values))
        if apply:
            Session = get_session_factory()
            with Session.begin() as session:
                for table, model, record_id, values in mapped:
                    existing = session.get(model, record_id)
                    if existing is None:
                        session.add(model(**values))
                        report[table]["inserted"] += 1
                        continue
                    same = all(comparable(getattr(existing, key)) == comparable(value)
                               for key, value in values.items())
                    if same:
                        report[table]["already_present"] += 1
                    else:
                        report[table]["conflicts"] += 1
                if any(report[t]["conflicts"] for t in ("jobs", "candidates")):
                    raise RuntimeError("Legacy CRM migration found changed-row conflicts; transaction rolled back.")
            url = database_url()
            if url.startswith("postgresql"):
                with Session.begin() as session:
                    for table in ("jobs", "candidates"):
                        session.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}','id'), COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table}"))
        return report
    finally:
        src.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", required=True, help="Path to a backed-up legacy Recru Agent SQLite DB")
    parser.add_argument("--apply", action="store_true", help="Write into configured canonical database")
    args = parser.parse_args()
    print(json.dumps(migrate(args.sqlite, apply=args.apply), indent=2, default=str))
