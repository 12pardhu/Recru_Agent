"""Durable, recruiter-managed placement follow-ups.

Due reminders are queued as internal outbox events only. No handler sends messages
or contacts candidates; provider delivery remains a separately approved integration.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from persistence.database import session_scope
from persistence.models import CanonicalOffer, OutboxEvent, PlacementFollowup

router = APIRouter(prefix="/api/v1/placement-followups", tags=["Placement Follow-ups"])

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor:
        raise HTTPException(401, "Authentication required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except IntegrityError as exc:
        raise HTTPException(409, "A conflicting follow-up already exists; refresh and retry.") from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Canonical workflow is unavailable until PostgreSQL is configured.") from exc

def _to_utc(value: datetime, timezone_name: str) -> datetime:
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, "Use a valid IANA timezone, such as America/Chicago.")
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc)
    candidates = []
    for fold in (0, 1):
        candidate = value.replace(tzinfo=zone, fold=fold)
        if candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == value:
            candidates.append(candidate)
    if not candidates:
        raise HTTPException(400, "This local due time does not exist because of a daylight-saving transition.")
    if len({candidate.utcoffset() for candidate in candidates}) > 1:
        raise HTTPException(400, "This local due time is ambiguous. Supply an ISO datetime with an explicit UTC offset.")
    return candidates[0].astimezone(timezone.utc)

def _item(x):
    return {"id": x.id, "offer_id": x.offer_id, "title": x.title, "due_at": x.due_at,
        "timezone": x.timezone_name, "assigned_to": x.assigned_to, "notes": x.notes,
        "status": x.status, "idempotency_key": x.idempotency_key,
        "queued": bool(x.outbox_event_id), "outbox_event_id": x.outbox_event_id,
        "created_by": x.created_by, "completed_at": x.completed_at,
        "created_at": x.created_at, "updated_at": x.updated_at}

class FollowupCreate(BaseModel):
    offer_id: int
    title: str = Field(min_length=2, max_length=240)
    due_local: datetime
    timezone: str = Field(min_length=1, max_length=80)
    assigned_to: str = Field(default="", max_length=100)
    notes: str = Field(default="", max_length=4000)
    idempotency_key: str = Field(min_length=8, max_length=200)

class FollowupUpdate(BaseModel):
    status: str | None = None
    notes: str | None = Field(default=None, max_length=4000)
    assigned_to: str | None = Field(default=None, max_length=100)

@router.post("")
def create_followup(payload: FollowupCreate, request: Request):
    actor = _actor(request)
    due_at = _to_utc(payload.due_local, payload.timezone)
    if due_at <= datetime.now(timezone.utc):
        raise HTTPException(400, "Follow-up due time must be in the future.")
    def action(session):
        offer = session.get(CanonicalOffer, payload.offer_id)
        if not offer:
            raise HTTPException(404, "Placement offer not found.")
        existing = session.scalar(select(PlacementFollowup).where(
            PlacementFollowup.idempotency_key == payload.idempotency_key))
        if existing:
            if existing.offer_id != payload.offer_id:
                raise HTTPException(409, "Idempotency key is already used by another placement.")
            return {**_item(existing), "message": "Existing follow-up returned; no duplicate created."}
        item = PlacementFollowup(offer_id=offer.id, title=payload.title.strip(),
            due_at=due_at, timezone_name=payload.timezone,
            assigned_to=payload.assigned_to.strip(), notes=payload.notes.strip(),
            idempotency_key=payload.idempotency_key, created_by=actor["username"])
        session.add(item); session.flush()
        return {**_item(item), "message": "Placement follow-up scheduled. No notification was sent."}
    return _run(action)

@router.get("")
def list_followups(request: Request, status: str | None = None, offer_id: int | None = None, limit: int = 100):
    _actor(request)
    if status and status not in {"Open", "Completed", "Cancelled"}:
        raise HTTPException(400, "Invalid follow-up status.")
    limit = max(1, min(limit, 500))
    def action(session):
        query = select(PlacementFollowup).order_by(PlacementFollowup.due_at.asc()).limit(limit)
        if status: query = query.where(PlacementFollowup.status == status)
        if offer_id is not None: query = query.where(PlacementFollowup.offer_id == offer_id)
        return [_item(x) for x in session.scalars(query)]
    return _run(action)

@router.patch("/{followup_id}")
def update_followup(followup_id: int, payload: FollowupUpdate, request: Request):
    actor = _actor(request)
    if payload.status is not None and payload.status not in {"Open", "Completed", "Cancelled"}:
        raise HTTPException(400, "Status must be Open, Completed or Cancelled.")
    def action(session):
        item = session.get(PlacementFollowup, followup_id)
        if not item:
            raise HTTPException(404, "Placement follow-up not found.")
        if item.status in {"Completed", "Cancelled"} and payload.status not in (None, item.status):
            raise HTTPException(409, "Closed follow-ups cannot be reopened.")
        if payload.status == "Open" and item.outbox_event_id:
            raise HTTPException(409, "A queued follow-up cannot be reopened or rescheduled; create a new follow-up.")
        if payload.status is not None:
            item.status = payload.status
            item.completed_at = datetime.now(timezone.utc) if payload.status == "Completed" else None
        if payload.notes is not None: item.notes = payload.notes
        if payload.assigned_to is not None: item.assigned_to = payload.assigned_to
        item.updated_at = datetime.now(timezone.utc)
        return {**_item(item), "message": "Placement follow-up updated by " + actor["username"] + "."}
    return _run(action)

def enqueue_due_followups(*, now: datetime | None = None, limit: int = 100) -> dict:
    """Scheduler entry point: atomically enqueue due follow-ups for internal handling."""
    if limit < 1 or limit > 500:
        raise ValueError("limit must be between 1 and 500")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    current = current.astimezone(timezone.utc)
    def action(session):
        due = session.scalars(select(PlacementFollowup).where(
            PlacementFollowup.status == "Open",
            PlacementFollowup.due_at <= current,
            PlacementFollowup.outbox_event_id.is_(None)
        ).order_by(PlacementFollowup.due_at.asc()).limit(limit).with_for_update(skip_locked=True))
        queued = 0
        for item in due:
            event = OutboxEvent(aggregate_type="placement_followup", aggregate_id=str(item.id),
                event_type="placement.followup.due",
                payload={"followup_id": item.id, "offer_id": item.offer_id},
                idempotency_key="placement-followup-due:" + item.idempotency_key)
            session.add(event); session.flush()
            item.outbox_event_id = event.id
            item.updated_at = current
            queued += 1
        return {"queued": queued, "provider_delivery_enabled": False}
    return _run(action)
