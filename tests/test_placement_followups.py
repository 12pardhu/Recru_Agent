from datetime import datetime, timedelta, timezone
from persistence.database import get_engine, session_scope
from persistence.models import Base, CanonicalOffer, PlacementFollowup, OutboxEvent
from placement_followups import enqueue_due_followups


def _db(tmp_path, monkeypatch):
    path = tmp_path / "placement-followups.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    return engine


def test_due_placement_followup_is_enqueued_once_without_sending(tmp_path, monkeypatch):
    engine = _db(tmp_path, monkeypatch)
    now = datetime.now(timezone.utc)
    with session_scope() as session:
        session.add(CanonicalOffer(submission_id=101, created_by="recruiter"))
        session.flush()
        session.add(PlacementFollowup(
            offer_id=1, title="Check candidate start date",
            due_at=now - timedelta(minutes=5), timezone_name="America/Chicago",
            idempotency_key="followup-due-once-0001", created_by="recruiter"))
    first = enqueue_due_followups(now=now)
    second = enqueue_due_followups(now=now)
    assert first == {"queued": 1, "provider_delivery_enabled": False}
    assert second == {"queued": 0, "provider_delivery_enabled": False}
    with session_scope() as session:
        followup = session.query(PlacementFollowup).one()
        event = session.query(OutboxEvent).one()
        assert followup.outbox_event_id == event.id
        assert event.event_type == "placement.followup.due"
        assert event.status == "pending"
        assert event.payload == {"followup_id": followup.id, "offer_id": followup.offer_id}
        assert event.idempotency_key == "placement-followup-due:followup-due-once-0001"
        assert event.attempts == 0
    engine.dispose()
    get_engine.cache_clear()


def test_future_and_closed_followups_are_not_enqueued(tmp_path, monkeypatch):
    engine = _db(tmp_path, monkeypatch)
    now = datetime.now(timezone.utc)
    with session_scope() as session:
        session.add(CanonicalOffer(submission_id=102, created_by="recruiter"))
        session.flush()
        session.add(PlacementFollowup(offer_id=1, title="Future check",
            due_at=now + timedelta(days=1), timezone_name="UTC",
            idempotency_key="followup-future-0001", created_by="recruiter"))
        session.add(PlacementFollowup(offer_id=1, title="Already completed",
            due_at=now - timedelta(days=1), timezone_name="UTC", status="Completed",
            idempotency_key="followup-closed-0001", created_by="recruiter"))
    result = enqueue_due_followups(now=now)
    assert result == {"queued": 0, "provider_delivery_enabled": False}
    with session_scope() as session:
        assert session.query(OutboxEvent).count() == 0
    engine.dispose()
    get_engine.cache_clear()


def test_scheduler_rejects_naive_time_and_invalid_limit():
    import pytest
    with pytest.raises(ValueError):
        enqueue_due_followups(now=datetime(2026, 1, 1))
    with pytest.raises(ValueError):
        enqueue_due_followups(limit=0)


def test_scheduler_cli_reports_enqueue_metrics_without_provider_delivery(monkeypatch, capsys):
    from workers import placement_followup_scheduler as scheduler
    monkeypatch.setattr(scheduler, "enqueue_due_followups",
        lambda: {"queued": 3, "provider_delivery_enabled": False})
    assert scheduler.main() == 0
    assert capsys.readouterr().out.strip() == (
        '{"provider_delivery_enabled": false, "queued": 3, "task": "placement_followup_enqueue"}'
    )
