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
    assert {"app_users", "auth_sessions", "auth_login_attempts", "audit_events", "jobs", "candidates", "outbox_events", "legacy_import_rows", "candidate_contact_permissions", "outreach_suppressions", "outreach_messages", "outreach_events"} <= tables


def test_legacy_binary_snapshot_uses_base64_not_hex():
    from scripts.import_sqlite_snapshot import json_value
    import base64
    encoded = json_value(b"resume")
    assert encoded["__bytes_base64__"] == base64.b64encode(b"resume").decode("ascii")



def test_auth_persistence_models_preserve_security_audit_fields(tmp_path):
    from datetime import datetime, timezone
    from persistence.models import User, AuthSession, AuthLoginAttempt, AuditEvent
    engine = create_engine(f"sqlite:///{tmp_path/'auth-models.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session.begin() as session:
        user = User(username="recruiter-test", password_salt="salt", password_hash="hash", role="recruiter")
        session.add(user)
        session.flush()
        session.add(AuthSession(user_id=user.id, token_hash="a" * 64,
            expires_at=datetime.now(timezone.utc), created_at=datetime.now(timezone.utc)))
        session.add(AuthLoginAttempt(ip_address="127.0.0.1", success=False,
            attempted_at=datetime.now(timezone.utc)))
        session.add(AuditEvent(user_id=user.id, username=user.username, role=user.role,
            method="POST", path="/api/auth/login", status_code=401,
            created_at=datetime.now(timezone.utc)))
    with Session() as session:
        assert session.scalar(select(User).where(User.username == "recruiter-test")) is not None
        assert session.scalar(select(AuthSession)) is not None
        assert session.scalar(select(AuthLoginAttempt)).success is False
        event = session.scalar(select(AuditEvent))
        assert event.path == "/api/auth/login" and event.status_code == 401
    engine.dispose()



def test_outreach_policy_fails_closed_for_missing_permission_or_suppression():
    from datetime import datetime, timezone
    from outreach_policy import evaluate_outreach
    now = datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc)
    common = dict(approved=True, permission_status="granted", permission_basis="candidate opt-in",
        permission_expires_at=None, suppressed=False, do_not_contact=False, local_now=now,
        timezone_name="America/Chicago", sends_last_24h=0, daily_limit=3)
    assert evaluate_outreach(**{**common, "permission_status":"unknown"}).allowed is False
    assert evaluate_outreach(**{**common, "suppressed":True}).allowed is False
    assert evaluate_outreach(**{**common, "do_not_contact":True}).allowed is False
    assert evaluate_outreach(**{**common, "approved":False}).allowed is False


def test_outreach_policy_enforces_quiet_hours_timezone_and_rate_limit():
    from datetime import datetime, timezone
    from outreach_policy import evaluate_outreach
    common = dict(approved=True, permission_status="granted", permission_basis="candidate opt-in",
        permission_expires_at=None, suppressed=False, do_not_contact=False,
        timezone_name="America/Chicago", sends_last_24h=0, daily_limit=3)
    quiet = evaluate_outreach(**common, local_now=datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc))
    assert quiet.allowed is False
    capped = evaluate_outreach(**{**common, "sends_last_24h":3},
        local_now=datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc))
    assert capped.allowed is False
    invalid_zone = evaluate_outreach(**{**common, "timezone_name":"Not/AZone"},
        local_now=datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc))
    assert invalid_zone.allowed is False
    allowed = evaluate_outreach(**common, local_now=datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc))
    assert allowed.allowed is True

def test_legacy_crm_migration_dry_run_and_idempotent_apply(tmp_path, monkeypatch):
    import sqlite3
    from sqlalchemy import select
    from persistence.database import get_engine
    from persistence.models import Base, Job, Candidate
    from scripts.migrate_legacy_crm import migrate
    source = tmp_path / "legacy-crm.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT, location TEXT, skills TEXT, source_mode TEXT, created_at TEXT)")
        conn.execute("INSERT INTO jobs VALUES (7, 'Python Engineer', 'Texas', 'Python, FastAPI', 'both', '2026-11-30T10:00:00+00:00')")
        conn.execute("CREATE TABLE candidates (id INTEGER PRIMARY KEY, name TEXT, email TEXT, experience REAL, do_not_contact INTEGER, created_at TEXT)")
        conn.execute("INSERT INTO candidates VALUES (12, 'Legacy Candidate', 'legacy@example.test', 5.5, 0, '2026-11-30T11:00:00+00:00')")
    dry = migrate(str(source), apply=False)
    assert dry["mode"] == "dry_run" and dry["jobs"]["source"] == 1 and dry["candidates"]["source"] == 1
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    target = tmp_path / "canonical.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{target}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    applied = migrate(str(source), apply=True)
    assert applied["jobs"]["inserted"] == 1 and applied["candidates"]["inserted"] == 1
    again = migrate(str(source), apply=True)
    assert again["jobs"]["already_present"] == 1 and again["candidates"]["already_present"] == 1
    from sqlalchemy.orm import Session
    with Session(engine) as session:
        job = session.scalar(select(Job).where(Job.id == 7))
        candidate = session.scalar(select(Candidate).where(Candidate.id == 12))
        assert job.title == "Python Engineer" and job.source_mode == "both"
        assert candidate.name == "Legacy Candidate" and candidate.experience == 5.5
    engine.dispose()
    get_engine.cache_clear()


def test_legacy_crm_migration_changed_rows_conflict_without_overwrite(tmp_path, monkeypatch):
    import sqlite3
    from persistence.database import get_engine
    from persistence.models import Base
    from scripts.migrate_legacy_crm import migrate
    source = tmp_path / "legacy-conflict.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT, created_at TEXT)")
        conn.execute("INSERT INTO jobs VALUES (3, 'Original Title', '2026-11-30T10:00:00+00:00')")
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    target = tmp_path / "conflict-target.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{target}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    migrate(str(source), apply=True)
    with sqlite3.connect(source) as conn:
        conn.execute("UPDATE jobs SET title='Changed Title' WHERE id=3")
    import pytest
    with pytest.raises(RuntimeError, match="changed-row conflicts"):
        migrate(str(source), apply=True)
    engine.dispose()
    get_engine.cache_clear()
