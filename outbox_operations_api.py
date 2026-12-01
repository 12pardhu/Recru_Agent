"""Admin-only outbox operations and monitoring.

Payloads are intentionally omitted from list/overview responses because events may
contain business-sensitive data. This API never invokes provider handlers.
"""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from persistence.database import session_scope
from persistence.models import OutboxEvent

router = APIRouter(prefix="/api/v1/operations/outbox", tags=["Outbox Operations"])

def _admin(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor:
        raise HTTPException(401, "Authentication required.")
    if actor.get("role") != "admin":
        raise HTTPException(403, "Administrator access is required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except RuntimeError as exc:
        raise HTTPException(503, "Outbox operations require the configured SQLAlchemy/PostgreSQL backend.") from exc

def _summary(item):
    return {"id": item.id, "aggregate_type": item.aggregate_type,
        "aggregate_id": item.aggregate_id, "event_type": item.event_type,
        "status": item.status, "attempts": item.attempts,
        "max_attempts": item.max_attempts, "available_at": item.available_at,
        "created_at": item.created_at, "processed_at": item.processed_at,
        "locked_at": item.locked_at, "worker_id": item.worker_id,
        "last_error": item.last_error[:500], "idempotency_key": item.idempotency_key}

class RetryRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    additional_attempts: int = Field(default=3, ge=1, le=10)

@router.get("/overview")
def overview(request: Request):
    _admin(request)
    def action(session):
        rows = session.execute(select(OutboxEvent.status, func.count(OutboxEvent.id))
            .group_by(OutboxEvent.status)).all()
        counts = {status: int(count) for status, count in rows}
        now = datetime.now(timezone.utc)
        oldest_pending = session.scalar(select(func.min(OutboxEvent.created_at))
            .where(OutboxEvent.status == "pending"))
        expired_leases = int(session.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.status == "processing",
            OutboxEvent.locked_at < now - timedelta(minutes=5))) or 0)
        return {"counts": {key: counts.get(key, 0) for key in ("pending", "processing", "completed", "failed")},
            "total": sum(counts.values()), "oldest_pending_created_at": oldest_pending,
            "expired_leases_over_5m": expired_leases,
            "provider_delivery_enabled": False,
            "note": "Monitoring only. This endpoint does not execute, replay or send events."}
    return _run(action)

@router.get("/events")
def list_events(request: Request, status: str | None = None,
                event_type: str | None = None, limit: int = 100):
    _admin(request)
    if status and status not in {"pending", "processing", "completed", "failed"}:
        raise HTTPException(400, "Invalid outbox status.")
    limit = max(1, min(limit, 500))
    def action(session):
        query = select(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(limit)
        if status: query = query.where(OutboxEvent.status == status)
        if event_type: query = query.where(OutboxEvent.event_type == event_type[:120])
        return [_summary(item) for item in session.scalars(query)]
    return _run(action)

@router.post("/events/{event_id}/retry")
def retry_failed_event(event_id: str, payload: RetryRequest, request: Request):
    actor = _admin(request)
    def action(session):
        item = session.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update())
        if not item:
            raise HTTPException(404, "Outbox event not found.")
        if item.status != "failed":
            raise HTTPException(409, "Only dead-lettered failed events can be manually retried.")
        if item.attempts >= 100:
            raise HTTPException(409, "This event has reached the absolute retry safety ceiling.")
        item.max_attempts = min(100, max(item.max_attempts, item.attempts) + payload.additional_attempts)
        item.status = "pending"
        item.available_at = datetime.now(timezone.utc)
        item.worker_id = ""
        item.locked_at = None
        item.processed_at = None
        item.last_error = (item.last_error + "\nManual retry authorized by " +
            actor["username"] + ": " + payload.reason.strip())[-2000:]
        return {"event_id": item.id, "status": item.status, "attempts": item.attempts,
            "max_attempts": item.max_attempts, "message": "Event returned to the internal queue. No provider was invoked."}
    return _run(action)
