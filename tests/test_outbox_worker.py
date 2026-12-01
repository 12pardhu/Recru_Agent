from datetime import datetime, timezone
from persistence.database import get_engine, session_scope
from persistence.models import Base, OutboxEvent
from workers.outbox import claim_batch, renew_lease, run_once


def _configure_db(tmp_path, monkeypatch):
    path=tmp_path / "outbox.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    get_engine.cache_clear()
    engine=get_engine()
    Base.metadata.create_all(engine)
    return engine


def test_outbox_worker_completes_registered_event_and_ignores_unhandled(tmp_path, monkeypatch):
    engine=_configure_db(tmp_path,monkeypatch)
    with session_scope() as session:
        session.add(OutboxEvent(aggregate_type="test",aggregate_id="1",
            event_type="test.noop",payload={"safe":True},idempotency_key="outbox-test-complete"))
        session.add(OutboxEvent(aggregate_type="test",aggregate_id="2",
            event_type="provider.not_configured",payload={},idempotency_key="outbox-test-unhandled"))
    seen=[]
    result=run_once(worker_id="ci-worker-1",handlers={"test.noop":lambda event:seen.append(event["payload"])})
    assert result=={"claimed":1,"completed":1,"retried":0,"dead_lettered":0,"providers_configured":1}
    assert seen==[{"safe":True}]
    with session_scope() as session:
        completed=session.query(OutboxEvent).filter_by(idempotency_key="outbox-test-complete").one()
        unhandled=session.query(OutboxEvent).filter_by(idempotency_key="outbox-test-unhandled").one()
        assert completed.status=="completed" and completed.worker_id==""
        assert unhandled.status=="pending" and unhandled.attempts==0
    engine.dispose(); get_engine.cache_clear()


def test_outbox_worker_retries_then_dead_letters_at_attempt_limit(tmp_path, monkeypatch):
    engine=_configure_db(tmp_path,monkeypatch)
    with session_scope() as session:
        session.add(OutboxEvent(aggregate_type="test",aggregate_id="1",
            event_type="test.fail",payload={},idempotency_key="outbox-test-retry",max_attempts=1))
    result=run_once(worker_id="ci-worker-2",handlers={"test.fail":lambda event:(_ for _ in ()).throw(RuntimeError("simulated provider error"))})
    assert result=={"claimed":1,"completed":0,"retried":0,"dead_lettered":1,"providers_configured":1}
    with session_scope() as session:
        failed=session.query(OutboxEvent).filter_by(idempotency_key="outbox-test-retry").one()
        assert failed.status=="failed"
        assert failed.last_error=="simulated provider error"
        assert failed.attempts==1
    engine.dispose(); get_engine.cache_clear()


def test_outbox_worker_rejects_unsafe_lease_durations():
    import pytest
    from workers.outbox import claim_batch
    with pytest.raises(ValueError):
        claim_batch(worker_id="worker", handlers={"test.noop": lambda event: None}, lease_seconds=0)
    with pytest.raises(ValueError):
        claim_batch(worker_id="worker", handlers={"test.noop": lambda event: None}, lease_seconds=3601)


def test_outbox_worker_renews_only_the_current_owners_lease(tmp_path, monkeypatch):
    import pytest
    engine=_configure_db(tmp_path,monkeypatch)
    with session_scope() as session:
        session.add(OutboxEvent(aggregate_type="test",aggregate_id="lease-1",
            event_type="test.long",payload={},idempotency_key="outbox-test-lease-renew"))
    claimed=claim_batch(worker_id="lease-owner",handlers={"test.long":lambda event:None})
    assert len(claimed)==1
    event_id=claimed[0]["id"]
    renewed=renew_lease(event_id,worker_id="lease-owner",lease_seconds=300)
    assert renewed.tzinfo is not None
    with session_scope() as session:
        event=session.get(OutboxEvent,event_id)
        assert event.locked_at is not None
        assert event.worker_id=="lease-owner"
        assert event.attempts==1
    with pytest.raises(RuntimeError,match="no longer owned"):
        renew_lease(event_id,worker_id="different-worker")
    with pytest.raises(ValueError,match="lease_seconds"):
        renew_lease(event_id,worker_id="lease-owner",lease_seconds=5)
    engine.dispose(); get_engine.cache_clear()
