import os
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from persistence.database import get_engine, session_scope
from persistence.models import Base, OutboxEvent
import main


def _client(tmp_path, monkeypatch):
    db_path = tmp_path / "outbox-operations.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    return TestClient(main.app), engine


def _login_admin(client):
    response = client.post("/api/auth/login", json={
        "username": os.environ["ADMIN_USERNAME"],
        "password": os.environ["ADMIN_PASSWORD"]})
    assert response.status_code == 200, response.text


def test_outbox_operations_require_admin_authentication(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    response = client.get("/api/v1/operations/outbox/overview")
    assert response.status_code == 401
    client.close()
    engine.dispose()
    get_engine.cache_clear()


def test_admin_can_monitor_outbox_without_exposing_payload(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    with session_scope() as session:
        session.add(OutboxEvent(aggregate_type="test", aggregate_id="42",
            event_type="test.internal", payload={"private_candidate_data": "do-not-return"},
            idempotency_key="outbox-monitor-test-001"))
    _login_admin(client)
    overview = client.get("/api/v1/operations/outbox/overview")
    assert overview.status_code == 200, overview.text
    assert overview.json()["counts"]["pending"] == 1
    assert overview.json()["provider_delivery_enabled"] is False
    events = client.get("/api/v1/operations/outbox/events?status=pending")
    assert events.status_code == 200
    assert len(events.json()) == 1
    assert "payload" not in events.json()[0]
    assert "private_candidate_data" not in events.text
    client.close()
    engine.dispose()
    get_engine.cache_clear()


def test_admin_can_manually_retry_only_failed_dead_letter(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    with session_scope() as session:
        failed = OutboxEvent(aggregate_type="test", aggregate_id="9",
            event_type="test.failed", payload={"sensitive": "not-exposed"},
            idempotency_key="outbox-dead-letter-test-001",
            status="failed", attempts=5, max_attempts=5,
            last_error="previous handler failed")
        session.add(failed)
        session.flush()
        failed_id = failed.id
        pending = OutboxEvent(aggregate_type="test", aggregate_id="10",
            event_type="test.pending", payload={},
            idempotency_key="outbox-pending-test-001", status="pending")
        session.add(pending)
        session.flush()
        pending_id = pending.id
    _login_admin(client)
    forbidden = client.post(f"/api/v1/operations/outbox/events/{pending_id}/retry",
        json={"reason": "Should not retry pending"})
    assert forbidden.status_code == 409
    response = client.post(f"/api/v1/operations/outbox/events/{failed_id}/retry",
        json={"reason": "Verified the handler configuration and corrected the cause", "additional_attempts": 2})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "pending"
    assert response.json()["attempts"] == 5
    assert response.json()["max_attempts"] == 7
    with session_scope() as session:
        event = session.get(OutboxEvent, failed_id)
        assert event.status == "pending"
        assert event.attempts == 5
        assert event.max_attempts == 7
        assert "Manual retry authorized by" in event.last_error
    client.close()
    engine.dispose()
    get_engine.cache_clear()
