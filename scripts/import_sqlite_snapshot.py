"""Import SQLite rows into a lossless PostgreSQL JSONB staging table.

This is a rehearsal/snapshot importer, not an automatic production cutover.
It never deletes or modifies the source SQLite database. Run only after taking
a verified backup and applying Alembic migrations to an isolated PostgreSQL DB.
"""
import argparse
import base64
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import text
from persistence.database import get_engine

EXCLUDED = {"sqlite_sequence", "alembic_version"}

def json_value(value):
    if isinstance(value, bytes): return {"__bytes_base64__": base64.b64encode(value).decode("ascii")}
    return value

def snapshot(sqlite_path: str, *, apply: bool = False):
    source = Path(sqlite_path)
    if not source.is_file(): raise FileNotFoundError(source)
    src = sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    try:
        tables = [r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                  if r[0] not in EXCLUDED and not r[0].startswith("sqlite_")]
        report = []
        engine = get_engine() if apply else None
        for table in tables:
            rows = src.execute(f'SELECT * FROM "{table}"').fetchall()
            table_report = {"table": table, "rows": len(rows), "inserted": 0, "already_present": 0, "changed_conflict": 0}
            for row in rows:
                data = {k: json_value(row[k]) for k in row.keys()}
                pk = next((data[k] for k in ("id", "uuid", "candidate_id") if k in data and data[k] is not None), None)
                legacy_pk = str(pk if pk is not None else hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest())
                encoded = json.dumps(data, sort_keys=True, default=str, separators=(",", ":"))
                digest = hashlib.sha256(encoded.encode()).hexdigest()
                if apply:
                    with engine.begin() as conn:
                        result = conn.execute(text("""INSERT INTO legacy_import_rows
                            (source_table, legacy_pk, row_data, row_sha256, imported_at)
                            VALUES (:table, :pk, CAST(:data AS JSONB), :digest, :imported_at)
                            ON CONFLICT (source_table, legacy_pk) DO NOTHING"""),
                            {"table": table, "pk": legacy_pk, "data": encoded, "digest": digest,
                             "imported_at": datetime.now(timezone.utc)})
                        if result.rowcount:
                            table_report["inserted"] += 1
                        else:
                            existing = conn.execute(text("""SELECT row_sha256 FROM legacy_import_rows
                                WHERE source_table=:table AND legacy_pk=:pk"""),
                                {"table": table, "pk": legacy_pk}).scalar_one_or_none()
                            if existing == digest:
                                table_report["already_present"] += 1
                            else:
                                table_report["changed_conflict"] += 1
            report.append(table_report)
        return {"source": str(source), "mode": "apply" if apply else "dry_run",
                "tables": report, "total_rows": sum(x["rows"] for x in report)}
    finally:
        src.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", required=True, help="Path to a backed-up SQLite database")
    parser.add_argument("--apply", action="store_true", help="Write snapshot rows to legacy_import_rows")
    args = parser.parse_args()
    print(json.dumps(snapshot(args.sqlite, apply=args.apply), indent=2))
