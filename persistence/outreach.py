"""Transactional outreach workflow on the canonical SQLAlchemy database.

No provider is called here. Queueing writes an idempotent outbox event only.
"""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import (Candidate, CandidateContactPermission, OutreachSuppression,
                    OutreachMessage, OutreachEvent, OutboxEvent, Job)

CHANNELS = {"email", "linkedin"}
PURPOSES = {"job_opportunity", "recruiting_follow_up", "screening"}
STATUSES = {"granted", "withdrawn", "unknown"}

class OutreachError(ValueError):
    def __init__(self, message: str, status_code: int = 409):
        self.status_code = status_code
        super().__init__(message)

def record_permission(session: Session, *, candidate_id: int, channel: str, purpose: str,
                      status: str, basis: str, evidence_reference: str, captured_by: str,
                      expires_at: datetime | None = None):
    if channel not in CHANNELS: raise OutreachError("Channel must be email or linkedin.", 400)
    if purpose not in PURPOSES: raise OutreachError("Unsupported outreach purpose.", 400)
    if status not in STATUSES: raise OutreachError("Permission status must be granted, withdrawn, or unknown.", 400)
    if status == "granted" and (not basis.strip() or not evidence_reference.strip()):
        raise OutreachError("A permission basis and evidence reference are required for granted permission.", 400)
    if not session.get(Candidate, candidate_id): raise OutreachError("Candidate not found.", 404)
    item = CandidateContactPermission(candidate_id=candidate_id, channel=channel, purpose=purpose,
        permission_status=status, basis=basis.strip(), evidence_reference=evidence_reference.strip(),
        captured_by=captured_by, expires_at=expires_at)
    session.add(item); session.flush()
    return item

def suppress_candidate(session: Session, *, candidate_id: int, channel: str, reason: str, source: str):
    if channel not in CHANNELS | {"all"}: raise OutreachError("Channel must be email, linkedin, or all.", 400)
    if not reason.strip(): raise OutreachError("Suppression reason is required.", 400)
    if not session.get(Candidate, candidate_id): raise OutreachError("Candidate not found.", 404)
    item = OutreachSuppression(candidate_id=candidate_id, channel=channel, reason=reason.strip(),
        source=source.strip() or "recruiter")
    session.add(item)
    if channel == "all": session.get(Candidate, candidate_id).do_not_contact = True
    session.flush()
    return item

def _permission(session: Session, candidate_id: int, channel: str, purpose: str):
    item = session.scalar(select(CandidateContactPermission).where(
        CandidateContactPermission.candidate_id == candidate_id,
        CandidateContactPermission.channel == channel,
        CandidateContactPermission.purpose == purpose
    ).order_by(CandidateContactPermission.captured_at.desc(),
               CandidateContactPermission.id.desc()).limit(1))
    return item if item and item.permission_status == "granted" else None

def _candidate_channel_allowed(candidate: Candidate, channel: str):
    preference = (candidate.contact_preference or "unknown").strip().lower()
    return preference in {"", "unknown", "any", channel}

def _suppressed(session: Session, candidate_id: int, channel: str):
    return session.scalar(select(OutreachSuppression.id).where(
        OutreachSuppression.candidate_id == candidate_id,
        OutreachSuppression.active.is_(True),
        OutreachSuppression.channel.in_(["all", channel])).limit(1)) is not None

def create_draft(session: Session, *, candidate_id: int, job_id: int | None, channel: str,
                 purpose: str, subject: str, body: str, idempotency_key: str):
    if channel not in CHANNELS: raise OutreachError("Channel must be email or linkedin.", 400)
    if purpose not in PURPOSES: raise OutreachError("Unsupported outreach purpose.", 400)
    candidate = session.get(Candidate, candidate_id)
    if not candidate: raise OutreachError("Candidate not found.", 404)
    if job_id is not None and not session.get(Job, job_id): raise OutreachError("Job not found.", 404)
    if not body.strip(): raise OutreachError("Message body cannot be empty.", 400)
    if channel == "email" and not candidate.email: raise OutreachError("Candidate has no email address.", 400)
    if channel == "linkedin" and not candidate.linkedin_url: raise OutreachError("Candidate has no LinkedIn URL.", 400)
    if candidate.do_not_contact or _suppressed(session, candidate_id, channel):
        raise OutreachError("Candidate is suppressed; outreach draft creation is blocked.")
    if not _candidate_channel_allowed(candidate, channel):
        raise OutreachError("The proposed channel conflicts with the candidate’s recorded contact preference.")
    existing = session.scalar(select(OutreachMessage).where(OutreachMessage.idempotency_key == idempotency_key))
    if existing: return existing, False
    item = OutreachMessage(candidate_id=candidate_id, job_id=job_id, channel=channel, purpose=purpose,
        subject=subject.strip(), body=body.strip(), status="draft", idempotency_key=idempotency_key)
    session.add(item); session.flush()
    session.add(OutreachEvent(message_id=item.id, event_type="draft_created", details={"created_by": "recruiter"}))
    return item, True

def _permission_expired(permission):
    if not permission.expires_at: return False
    expiry = permission.expires_at
    if expiry.tzinfo is None: expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry <= datetime.now(timezone.utc)

def submit_for_approval(session: Session, message: OutreachMessage):
    if message.status != "draft": raise OutreachError("Only draft messages can be submitted.")
    permission = _permission(session, message.candidate_id, message.channel, message.purpose)
    if not permission: raise OutreachError("Explicit, applicable contact permission is required before approval.")
    if _permission_expired(permission):
        raise OutreachError("Contact permission has expired.")
    candidate = session.get(Candidate, message.candidate_id)
    if candidate.do_not_contact or _suppressed(session, message.candidate_id, message.channel):
        raise OutreachError("Candidate is suppressed; approval is blocked.")
    if not _candidate_channel_allowed(candidate, message.channel):
        raise OutreachError("The candidate’s recorded contact preference no longer allows this channel.")
    message.status = "pending_approval"
    session.add(OutreachEvent(message_id=message.id, event_type="submitted_for_approval", details={}))
    return message

def approve_message(session: Session, message: OutreachMessage, *, approver_id: int | None, role: str, approver_username: str = ""):
    if role not in {"reviewer", "admin"}: raise OutreachError("A reviewer or administrator must approve outreach.", 403)
    if message.status != "pending_approval": raise OutreachError("Only pending messages can be approved.")
    permission = _permission(session, message.candidate_id, message.channel, message.purpose)
    if not permission: raise OutreachError("Explicit contact permission is missing.")
    if _permission_expired(permission):
        raise OutreachError("Contact permission has expired.")
    candidate = session.get(Candidate, message.candidate_id)
    if candidate.do_not_contact or _suppressed(session, message.candidate_id, message.channel):
        raise OutreachError("Candidate is suppressed; approval is blocked.")
    if not _candidate_channel_allowed(candidate, message.channel):
        raise OutreachError("The candidate’s recorded contact preference no longer allows this channel.")
    message.status = "approved"; message.approval_user_id = approver_id
    message.approved_at = datetime.now(timezone.utc)
    session.add(OutreachEvent(message_id=message.id, event_type="approved", details={"approver_id": approver_id, "approver_username": approver_username}))
    return message

def queue_message(session: Session, message: OutreachMessage, *, timezone_name: str,
                  daily_limit: int = 3):
    from outreach_policy import evaluate_outreach
    if message.status != "approved": raise OutreachError("Only approved messages can be queued.")
    candidate = session.get(Candidate, message.candidate_id)
    permission = _permission(session, message.candidate_id, message.channel, message.purpose)
    if not permission: raise OutreachError("Explicit contact permission is missing.")
    now = datetime.now(timezone.utc)
    sent_count = session.scalar(select(func.count(OutreachMessage.id)).where(
        OutreachMessage.candidate_id == message.candidate_id,
        OutreachMessage.sent_at >= now - timedelta(hours=24))) or 0
    decision = evaluate_outreach(approved=True, permission_status=permission.permission_status,
        permission_basis=permission.basis, permission_expires_at=permission.expires_at,
        suppressed=_suppressed(session, message.candidate_id, message.channel),
        do_not_contact=candidate.do_not_contact or not _candidate_channel_allowed(candidate, message.channel), local_now=now, timezone_name=timezone_name,
        sends_last_24h=sent_count, daily_limit=daily_limit)
    if not decision.allowed: raise OutreachError(decision.reason)
    event, created = _enqueue(session, message)
    message.status = "queued"
    session.add(OutreachEvent(message_id=message.id, event_type="queued",
        details={"outbox_event_id": event.id, "idempotent": not created}))
    return message, created

def _enqueue(session: Session, message: OutreachMessage):
    key = "outreach-message-" + str(message.id)
    existing = session.scalar(select(OutboxEvent).where(OutboxEvent.idempotency_key == key))
    if existing: return existing, False
    event = OutboxEvent(aggregate_type="outreach_message", aggregate_id=str(message.id),
        event_type="outreach.delivery_requested",
        payload={"message_id": message.id, "channel": message.channel},
        idempotency_key=key)
    session.add(event); session.flush()
    return event, True
