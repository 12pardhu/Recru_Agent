import os
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from persistence.database import normalize_database_url, database_url
from persistence.models import Base, Job, Candidate, OutboxEvent
from persistence.repositories import JobRepository, CandidateRepository, OutboxRepository
from persistence.storage import PrivateObjectStorage

def test_postgres_url_normalization():
    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"

def test_postgres_backend_fails_closed_without_database_url(monkeypatch):
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "postgres")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="requires DATABASE_URL"):
        database_url()

def test_repositories_and_outbox_idempotency(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session.begin() as session:
        job = JobRepository(session).add(title="Python Engineer", skills="Python, FastAPI")
        candidate = CandidateRepository(session).add(name="Test Candidate", skills="Python", email="test@example.test")
        first, created = OutboxRepository(session).enqueue(aggregate_type="candidate", aggregate_id=str(candidate.id),
            event_type="candidate.created", payload={"candidate_id": candidate.id}, idempotency_key="candidate-created-1")
        second, created_again = OutboxRepository(session).enqueue(aggregate_type="candidate", aggregate_id=str(candidate.id),
            event_type="candidate.created", payload={"candidate_id": candidate.id}, idempotency_key="candidate-created-1")
        assert job.id and candidate.id and first.id == second.id
        assert created is True and created_again is False
    with Session() as session:
        assert session.scalar(select(Job).where(Job.title=="Python Engineer")) is not None
        assert session.scalar(select(Candidate).where(Candidate.email=="test@example.test")) is not None
        assert session.scalar(select(OutboxEvent)) is not None
    engine.dispose()

def test_private_storage_requires_configuration(monkeypatch):
    for key in ("OBJECT_STORAGE_BUCKET","OBJECT_STORAGE_ENDPOINT","OBJECT_STORAGE_ACCESS_KEY","OBJECT_STORAGE_SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        PrivateObjectStorage()

def test_private_storage_upload_uses_private_object_and_checksum():
    class FakeS3:
        def __init__(self): self.put_args=None
        def put_object(self, **kwargs): self.put_args=kwargs
        def generate_presigned_url(self, operation, Params, ExpiresIn): return "https://private.example/signed"
        def delete_object(self, **kwargs): self.deleted=kwargs
    client=FakeS3()
    store=PrivateObjectStorage(client, bucket="private-bucket")
    result=store.put(b"resume bytes", owner_type="candidate", owner_id="42",
        document_type="resume", filename="../../candidate.pdf", content_type="application/pdf")
    assert result.size_bytes == 12
    assert client.put_args["Bucket"] == "private-bucket"
    assert "ACL" not in client.put_args
    assert client.put_args["ServerSideEncryption"] == "AES256"
    assert result.sha256 in client.put_args["Metadata"]["sha256"]
    assert store.presigned_get(result.key, 300) == "https://private.example/signed"
    store.delete(result.key)
    assert client.deleted["Key"] == result.key


def test_sqlite_snapshot_dry_run_never_needs_postgres(tmp_path, monkeypatch):
    import sqlite3
    from scripts.import_sqlite_snapshot import snapshot
    source = tmp_path / "pilot.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE candidates (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO candidates(id,name) VALUES(1,'Synthetic Candidate')")
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "postgres")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    report = snapshot(str(source), apply=False)
    assert report["mode"] == "dry_run"
    assert report["total_rows"] == 1
    assert report["tables"][0]["table"] == "candidates"
    assert report["tables"][0]["rows"] == 1

def test_alembic_initial_migration_runs_on_disposable_sqlite(tmp_path, monkeypatch):
    import subprocess, sys
    db_path = tmp_path / "migration-test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=os.path.dirname(os.path.dirname(__file__)), env=env,
        capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    import sqlite3
    with sqlite3.connect(db_path) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"app_users", "jobs", "candidates", "outbox_events", "legacy_import_rows"} <= tables


def test_legacy_binary_snapshot_uses_base64_not_hex():
    from scripts.import_sqlite_snapshot import json_value
    import base64
    encoded = json_value(b"resume")
    assert encoded["__bytes_base64__"] == base64.b64encode(b"resume").decode("ascii")
