"""Lease-based transactional outbox worker primitives.

Handlers are injected explicitly. No provider handlers are registered by default,
so this module cannot send email, LinkedIn messages, SMS or client submissions.
Every external handler must use the event idempotency key at its provider boundary.
"""
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping, Any
from sqlalchemy import and_, or_, select
from persistence.database import session_scope
from persistence.models import OutboxEvent

Handler = Callable[[dict[str, Any]], None]

def claim_batch(*, worker_id: str, handlers: Mapping[str, Handler], limit: int = 10,
                lease_seconds: int = 300) -> list[dict]:
    if not worker_id.strip(): raise ValueError("worker_id is required")
    if not handlers: return []
    if limit < 1 or limit > 100: raise ValueError("limit must be between 1 and 100")
    if lease_seconds < 30 or lease_seconds > 3600: raise ValueError("lease_seconds must be between 30 and 3600")
    now = datetime.now(timezone.utc)
    lease_expired = now - timedelta(seconds=lease_seconds)
    claimed=[]
    with session_scope() as session:
        stale_exhausted = session.scalars(select(OutboxEvent).where(
            OutboxEvent.status == "processing", OutboxEvent.locked_at <= lease_expired,
            OutboxEvent.attempts >= OutboxEvent.max_attempts).with_for_update(skip_locked=True))
        for item in stale_exhausted:
            item.status="failed"; item.last_error="Worker lease expired after maximum attempts."
            item.worker_id=""; item.locked_at=None
        eligible = session.scalars(select(OutboxEvent).where(
            OutboxEvent.event_type.in_(list(handlers.keys())),
            OutboxEvent.attempts < OutboxEvent.max_attempts,
            or_(
                and_(OutboxEvent.status=="pending",OutboxEvent.available_at<=now),
                and_(OutboxEvent.status=="processing",OutboxEvent.locked_at<=lease_expired)
            )).order_by(OutboxEvent.available_at,OutboxEvent.created_at)
            .limit(limit).with_for_update(skip_locked=True))
        for item in eligible:
            item.status="processing"; item.attempts += 1
            item.locked_at=now; item.worker_id=worker_id
            claimed.append({"id":item.id,"event_type":item.event_type,
                "aggregate_type":item.aggregate_type,"aggregate_id":item.aggregate_id,
                "payload":item.payload,"idempotency_key":item.idempotency_key,
                "attempts":item.attempts,"max_attempts":item.max_attempts})
    return claimed

def complete_event(event_id: str, *, worker_id: str) -> None:
    with session_scope() as session:
        item=session.get(OutboxEvent,event_id)
        if not item or item.status!="processing" or item.worker_id!=worker_id:
            raise RuntimeError("Outbox lease is no longer owned by this worker.")
        item.status="completed"; item.processed_at=datetime.now(timezone.utc)
        item.locked_at=None; item.worker_id=""; item.last_error=""

def fail_event(event_id: str, *, worker_id: str, error: Exception,
               base_backoff_seconds: int = 30, max_backoff_seconds: int = 3600) -> str:
    with session_scope() as session:
        item=session.get(OutboxEvent,event_id)
        if not item or item.status!="processing" or item.worker_id!=worker_id:
            raise RuntimeError("Outbox lease is no longer owned by this worker.")
        item.last_error=(str(error) or error.__class__.__name__)[:2000]
        item.locked_at=None; item.worker_id=""
        if item.attempts >= item.max_attempts:
            item.status="failed"
        else:
            delay=min(max_backoff_seconds,base_backoff_seconds*(2**max(0,item.attempts-1)))
            item.available_at=datetime.now(timezone.utc)+timedelta(seconds=delay)
            item.status="pending"
        return item.status

def run_once(*, worker_id: str, handlers: Mapping[str, Handler], limit: int = 10) -> dict:
    events=claim_batch(worker_id=worker_id,handlers=handlers,limit=limit)
    completed=0; retried=0; dead_lettered=0
    for event in events:
        try:
            handlers[event["event_type"]](event)
            complete_event(event["id"],worker_id=worker_id)
            completed += 1
        except Exception as exc:
            status=fail_event(event["id"],worker_id=worker_id,error=exc)
            if status=="failed": dead_lettered += 1
            else: retried += 1
    return {"claimed":len(events),"completed":completed,"retried":retried,
        "dead_lettered":dead_lettered,"providers_configured":len(handlers)}

def renew_lease(event_id: str, *, worker_id: str, lease_seconds: int = 300) -> datetime:
    """Extend an owned processing lease for a long-running handler.

    Handlers that may exceed the original lease should call this between bounded
    work units. Renewal never changes attempt counts or event payloads.
    """
    if not worker_id.strip():
        raise ValueError("worker_id is required")
    if lease_seconds < 30 or lease_seconds > 3600:
        raise ValueError("lease_seconds must be between 30 and 3600")
    now = datetime.now(timezone.utc)
    with session_scope() as session:
        item = session.scalar(select(OutboxEvent).where(
            OutboxEvent.id == event_id,
            OutboxEvent.status == "processing",
            OutboxEvent.worker_id == worker_id,
        ).with_for_update())
        if item is None:
            raise RuntimeError("Outbox lease is no longer owned by this worker.")
        item.locked_at = now
    return now
