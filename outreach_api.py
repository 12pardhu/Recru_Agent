"""Authenticated API for persistent, fail-closed outreach workflows."""
from datetime import datetime
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from persistence.database import session_scope
from persistence.models import OutreachMessage
from persistence.outreach import (OutreachError, record_permission, suppress_candidate,
    create_draft, submit_for_approval, approve_message, queue_message)

router = APIRouter(prefix="/api/outreach", tags=["Persistent Outreach"])

class PermissionIn(BaseModel):
    candidate_id: int
    channel: str
    purpose: str
    status: str = "granted"
    basis: str = ""
    evidence_reference: str = ""
    expires_at: datetime | None = None

class SuppressionIn(BaseModel):
    candidate_id: int
    channel: str = "all"
    reason: str
    source: str = "recruiter"

class DraftIn(BaseModel):
    candidate_id: int
    job_id: int | None = None
    channel: str
    purpose: str = "job_opportunity"
    subject: str = ""
    body: str
    idempotency_key: str = Field(min_length=8, max_length=200)

class QueueIn(BaseModel):
    timezone_name: str
    daily_limit: int = Field(default=3, ge=1, le=20)

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor: raise HTTPException(401, "Authentication required.")
    return actor

def _run(fn):
    try:
        with session_scope() as session:
            return fn(session)
    except OutreachError as exc:
        raise HTTPException(exc.status_code, str(exc))
    except RuntimeError as exc:
        raise HTTPException(503, "Persistent outreach is unavailable until the PostgreSQL backend is configured.") from exc

def _message_dict(item):
    return {"id": item.id, "candidate_id": item.candidate_id, "job_id": item.job_id,
        "channel": item.channel, "purpose": item.purpose, "subject": item.subject,
        "body": item.body, "status": item.status, "approval_user_id": item.approval_user_id,
        "created_at": item.created_at, "approved_at": item.approved_at}

@router.post("/permissions")
def add_permission(payload: PermissionIn, request: Request):
    actor = _actor(request)
    return _run(lambda s: (lambda x: {"id": x.id, "candidate_id": x.candidate_id,
        "channel": x.channel, "purpose": x.purpose, "status": x.permission_status})(
        record_permission(s, candidate_id=payload.candidate_id, channel=payload.channel,
            purpose=payload.purpose, status=payload.status, basis=payload.basis,
            evidence_reference=payload.evidence_reference, captured_by=actor["username"],
            expires_at=payload.expires_at)))

@router.post("/suppressions")
def add_suppression(payload: SuppressionIn, request: Request):
    actor = _actor(request)
    return _run(lambda s: (lambda x: {"id": x.id, "candidate_id": x.candidate_id,
        "channel": x.channel, "active": x.active})(
        suppress_candidate(s, candidate_id=payload.candidate_id, channel=payload.channel,
            reason=payload.reason, source=actor["username"])))

@router.post("/drafts")
def add_draft(payload: DraftIn, request: Request):
    _actor(request)
    def action(session):
        item, created = create_draft(session, candidate_id=payload.candidate_id,
            job_id=payload.job_id, channel=payload.channel, purpose=payload.purpose,
            subject=payload.subject, body=payload.body, idempotency_key=payload.idempotency_key)
        return {**_message_dict(item), "created": created, "message": "Draft saved. Nothing has been sent."}
    return _run(action)

@router.post("/messages/{message_id}/submit")
def submit(message_id: int, request: Request):
    _actor(request)
    def action(session):
        item = session.get(OutreachMessage, message_id)
        if not item: raise HTTPException(404, "Outreach message not found.")
        return _message_dict(submit_for_approval(session, item))
    return _run(action)

@router.post("/messages/{message_id}/approve")
def approve(message_id: int, request: Request):
    actor = _actor(request)
    def action(session):
        item = session.get(OutreachMessage, message_id)
        if not item: raise HTTPException(404, "Outreach message not found.")
        return _message_dict(approve_message(session, item, approver_id=None, role=actor["role"], approver_username=actor["username"]))
    return _run(action)

@router.post("/messages/{message_id}/queue")
def queue(message_id: int, payload: QueueIn, request: Request):
    _actor(request)
    def action(session):
        item = session.get(OutreachMessage, message_id)
        if not item: raise HTTPException(404, "Outreach message not found.")
        item, created = queue_message(session, item, timezone_name=payload.timezone_name,
            daily_limit=payload.daily_limit)
        return {**_message_dict(item), "outbox_created": created,
            "message": "Added to the durable outbox. No provider has been called and nothing has been sent."}
    return _run(action)
