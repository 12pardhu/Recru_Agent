"""Authenticated PostgreSQL-backed recruiter screening workflow."""
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from persistence.database import session_scope
from persistence.models import Candidate, Job, ScreeningSession, ScreeningAnswer, ScreeningEvent
from screening import QUESTIONS

router = APIRouter(prefix="/api/v1/screening", tags=["Canonical Screening"])
QUESTION_MAP = {key: (category, question) for key, category, question in QUESTIONS}

class SessionCreate(BaseModel):
    candidate_id: int
    job_id: int
    scheduled_at: datetime | None = None
    rtr_required: bool = False

class AnswerUpdate(BaseModel):
    answer: str = ""
    confirmation_status: str = "Unknown"
    evidence: str = ""

class SessionUpdate(BaseModel):
    status: str | None = None
    scheduled_at: datetime | None = None
    recruiter_notes: str | None = None
    submission_consent: str | None = None

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor: raise HTTPException(401, "Authentication required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except RuntimeError as exc:
        raise HTTPException(503, "Canonical screening is unavailable until PostgreSQL is configured.") from exc

def _answer(item):
    return {"id": item.id, "question_key": item.question_key, "category": item.category,
        "question": item.question, "answer": item.answer,
        "confirmation_status": item.confirmation_status, "evidence": item.evidence,
        "updated_at": item.updated_at}

def _session(item, candidate_name="", job_title=""):
    return {"id": item.id, "candidate_id": item.candidate_id, "job_id": item.job_id,
        "candidate_name": candidate_name, "job_title": job_title, "status": item.status,
        "scheduled_at": item.scheduled_at, "recruiter_notes": item.recruiter_notes,
        "submission_consent": item.submission_consent, "rtr_required": item.rtr_required,
        "created_at": item.created_at, "updated_at": item.updated_at,
        "completed_at": item.completed_at}

@router.get("/questions")
def get_questions(request: Request):
    _actor(request)
    return [{"question_key": key, "category": category, "question": question}
        for key, category, question in QUESTIONS]

@router.post("/sessions")
def create_session(payload: SessionCreate, request: Request):
    _actor(request)
    def action(session):
        candidate = session.get(Candidate, payload.candidate_id)
        if not candidate: raise HTTPException(404, "Candidate not found.")
        job = session.get(Job, payload.job_id)
        if not job: raise HTTPException(404, "Job requirement not found.")
        if job.status != "Confirmed":
            raise HTTPException(409, "Confirm the job requirement before starting recruiter screening.")
        item = ScreeningSession(candidate_id=candidate.id, job_id=job.id,
            status="Scheduled" if payload.scheduled_at else "Draft",
            scheduled_at=payload.scheduled_at, rtr_required=payload.rtr_required)
        session.add(item); session.flush()
        for key, category, question in QUESTIONS:
            session.add(ScreeningAnswer(session_id=item.id, question_key=key,
                category=category, question=question, answer="",
                confirmation_status="Unknown", evidence=""))
        session.add(ScreeningEvent(session_id=item.id, event_type="screening_created",
            details={"created_by": "recruiter"}))
        return _session(item, candidate.name, job.title)
    return _run(action)

@router.get("/sessions")
def list_sessions(request: Request, limit: int = 100):
    _actor(request)
    limit = max(1, min(limit, 500))
    def action(session):
        items = session.scalars(select(ScreeningSession).order_by(ScreeningSession.id.desc()).limit(limit))
        result = []
        for item in items:
            candidate = session.get(Candidate, item.candidate_id)
            job = session.get(Job, item.job_id)
            result.append(_session(item, candidate.name if candidate else "", job.title if job else ""))
        return result
    return _run(action)

@router.get("/sessions/{session_id}")
def get_session(session_id: int, request: Request):
    _actor(request)
    def action(session):
        item = session.get(ScreeningSession, session_id)
        if not item: raise HTTPException(404, "Screening session not found.")
        candidate = session.get(Candidate, item.candidate_id)
        job = session.get(Job, item.job_id)
        answers = session.scalars(select(ScreeningAnswer).where(
            ScreeningAnswer.session_id == item.id).order_by(ScreeningAnswer.id))
        events = session.scalars(select(ScreeningEvent).where(
            ScreeningEvent.session_id == item.id).order_by(ScreeningEvent.id.desc()))
        return {**_session(item, candidate.name if candidate else "", job.title if job else ""),
            "answers": [_answer(x) for x in answers],
            "events": [{"id": x.id, "event_type": x.event_type, "details": x.details,
                "created_at": x.created_at} for x in events]}
    return _run(action)

@router.patch("/sessions/{session_id}/answers/{question_key}")
def update_answer(session_id: int, question_key: str, payload: AnswerUpdate, request: Request):
    actor = _actor(request)
    if question_key not in QUESTION_MAP: raise HTTPException(404, "Screening question not found.")
    if payload.confirmation_status not in {"Unknown", "Candidate confirmed", "Not confirmed"}:
        raise HTTPException(400, "Confirmation status must be Unknown, Candidate confirmed, or Not confirmed.")
    if payload.confirmation_status == "Candidate confirmed" and not payload.evidence.strip():
        raise HTTPException(400, "Record the evidence/source for a candidate-confirmed answer.")
    if question_key == "candidate_consent_to_submit" and payload.confirmation_status == "Candidate confirmed":
        if payload.answer.strip().lower() not in {"yes", "no"}:
            raise HTTPException(400, "Candidate submission consent must be recorded as Yes or No.")
    def action(session):
        item = session.scalar(select(ScreeningAnswer).where(
            ScreeningAnswer.session_id == session_id,
            ScreeningAnswer.question_key == question_key))
        if not item: raise HTTPException(404, "Screening answer not found.")
        item.answer = payload.answer.strip()
        item.confirmation_status = payload.confirmation_status
        item.evidence = payload.evidence.strip()
        item.updated_at = datetime.now(timezone.utc)
        session.add(ScreeningEvent(session_id=session_id, event_type="answer_updated",
            details={"question_key": question_key, "updated_by": actor["username"],
                "confirmation_status": payload.confirmation_status}))
        return {"session_id": session_id, "question_key": question_key,
            "confirmation_status": item.confirmation_status, "message": "Screening answer saved."}
    return _run(action)

@router.patch("/sessions/{session_id}")
def update_session(session_id: int, payload: SessionUpdate, request: Request):
    actor = _actor(request)
    allowed_statuses = {"Draft", "Scheduled", "In Progress", "Completed", "Cancelled"}
    def action(session):
        item = session.get(ScreeningSession, session_id)
        if not item: raise HTTPException(404, "Screening session not found.")
        status = payload.status or item.status
        if status not in allowed_statuses: raise HTTPException(400, "Invalid screening status.")
        consent = payload.submission_consent or item.submission_consent
        if consent not in {"Unknown", "Yes", "No"}: raise HTTPException(400, "Submission consent must be Unknown, Yes, or No.")
        if consent != item.submission_consent:
            answer = session.scalar(select(ScreeningAnswer).where(
                ScreeningAnswer.session_id == session_id,
                ScreeningAnswer.question_key == "candidate_consent_to_submit"))
            if not answer or answer.confirmation_status != "Candidate confirmed" or answer.answer.strip().lower() != consent.lower():
                raise HTTPException(409, "Submission consent must match the candidate-confirmed screening answer.")
        if status == "Completed":
            required = {"current_work_authorization", "years_experience", "current_location",
                        "availability", "candidate_consent_to_submit"}
            answers = list(session.scalars(select(ScreeningAnswer).where(
                ScreeningAnswer.session_id == session_id, ScreeningAnswer.question_key.in_(required))))
            confirmed = {x.question_key for x in answers if x.confirmation_status == "Candidate confirmed" and x.answer.strip() and x.evidence.strip()}
            if required - confirmed:
                raise HTTPException(409, "Complete the required candidate-confirmed screening answers before closing the session: " + ", ".join(sorted(required - confirmed)))
            consent_answer = next(x for x in answers if x.question_key == "candidate_consent_to_submit")
            if consent_answer.answer.strip().lower() != "yes":
                raise HTTPException(409, "Candidate consent to submit this profile is not confirmed as Yes.")
            item.submission_consent = "Yes"
            item.completed_at = datetime.now(timezone.utc)
        elif status != "Completed":
            item.completed_at = None
        item.status = status
        if payload.scheduled_at is not None: item.scheduled_at = payload.scheduled_at
        if payload.recruiter_notes is not None: item.recruiter_notes = payload.recruiter_notes
        if status != "Completed": item.submission_consent = consent
        item.updated_at = datetime.now(timezone.utc)
        session.add(ScreeningEvent(session_id=session_id, event_type="session_updated",
            details={"status": status, "updated_by": actor["username"]}))
        return _session(item)
    return _run(action)
