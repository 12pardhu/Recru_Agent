"""Authenticated PostgreSQL-backed vendor/client submission workflow."""
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from persistence.database import session_scope
from persistence.models import (Client, Candidate, Job, ScreeningSession, QualificationRecord,
    CandidateSubmissionConsent, CandidateRTRRecord, ClientSubmission, SubmissionEvent)

router = APIRouter(prefix="/api/v1/submissions", tags=["Canonical Client Submissions"])

class ClientCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=200)
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    notes: str = ""

class ConsentCreate(BaseModel):
    candidate_id: int
    job_id: int
    client_id: int
    status: str
    evidence_reference: str = Field(min_length=1)
    expires_at: datetime | None = None

class QualificationCreate(BaseModel):
    candidate_id: int
    job_id: int
    screening_session_id: int
    recruiter_decision: str
    notes: str = ""
    evidence: str = ""

class RTRCreate(BaseModel):
    candidate_id: int
    job_id: int
    screening_session_id: int
    client_name: str = ""
    vendor_name: str = ""
    role_title: str = ""
    rate: str = ""
    consent_text: str = ""
    notes: str = ""

class RTRUpdate(BaseModel):
    status: str
    evidence_reference: str = ""
    expires_at: datetime | None = None
    notes: str = ""

class SubmissionDraft(BaseModel):
    client_id: int
    candidate_id: int
    job_id: int
    screening_session_id: int
    submitted_rate: str = ""
    recruiter_notes: str = ""
    idempotency_key: str = Field(min_length=8, max_length=200)

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor: raise HTTPException(401, "Authentication required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except RuntimeError as exc:
        raise HTTPException(503, "Canonical submissions are unavailable until PostgreSQL is configured.") from exc

def _submission(item):
    return {"id": item.id, "client_id": item.client_id, "candidate_id": item.candidate_id,
        "job_id": item.job_id, "screening_session_id": item.screening_session_id,
        "qualification_id": item.qualification_id, "status": item.status,
        "submitted_rate": item.submitted_rate, "consent_snapshot": item.consent_snapshot,
        "approved_by": item.approved_by, "approved_at": item.approved_at,
        "submitted_at": item.submitted_at, "created_at": item.created_at}

@router.get("/clients")
def list_clients(request: Request):
    _actor(request)
    return _run(lambda s: [{"id": x.id, "company_name": x.company_name,
        "contact_name": x.contact_name, "email": x.email, "status": x.status}
        for x in s.scalars(select(Client).order_by(Client.company_name))])

@router.post("/clients")
def create_client(payload: ClientCreate, request: Request):
    actor = _actor(request)
    if actor.get("role") not in {"reviewer", "admin"}:
        raise HTTPException(403, "A reviewer or administrator must create client records.")
    def action(session):
        item = Client(company_name=payload.company_name.strip(), contact_name=payload.contact_name.strip(),
            email=payload.email.strip(), phone=payload.phone.strip(), notes=payload.notes.strip())
        session.add(item); session.flush()
        return {"id": item.id, "company_name": item.company_name, "status": item.status}
    return _run(action)

@router.post("/consents")
def record_submission_consent(payload: ConsentCreate, request: Request):
    actor = _actor(request)
    if payload.status not in {"granted", "withdrawn"}:
        raise HTTPException(400, "Consent status must be granted or withdrawn.")
    if payload.status == "granted" and not payload.evidence_reference.strip():
        raise HTTPException(400, "Evidence reference is required for granted consent.")
    def action(session):
        for model, entity_id, label in ((Candidate, payload.candidate_id, "Candidate"),
            (Job, payload.job_id, "Job"), (Client, payload.client_id, "Client")):
            if not session.get(model, entity_id): raise HTTPException(404, f"{label} not found.")
        item = CandidateSubmissionConsent(candidate_id=payload.candidate_id, job_id=payload.job_id,
            client_id=payload.client_id, status=payload.status,
            evidence_reference=payload.evidence_reference.strip(), captured_by=actor["username"],
            expires_at=payload.expires_at)
        session.add(item); session.flush()
        return {"id": item.id, "status": item.status, "message": "Client- and role-specific consent evidence recorded."}
    return _run(action)

@router.post("/qualifications")
def record_qualification(payload: QualificationCreate, request: Request):
    actor = _actor(request)
    allowed = {"Proceed to Client Submission", "Hold", "Do Not Proceed"}
    if payload.recruiter_decision not in allowed:
        raise HTTPException(400, "Choose Proceed to Client Submission, Hold, or Do Not Proceed.")
    def action(session):
        screening = session.get(ScreeningSession, payload.screening_session_id)
        if not screening or screening.candidate_id != payload.candidate_id or screening.job_id != payload.job_id:
            raise HTTPException(404, "Matching candidate/job screening session not found.")
        if screening.status != "Completed":
            raise HTTPException(409, "Complete recruiter screening before recording qualification.")
        item = QualificationRecord(candidate_id=payload.candidate_id, job_id=payload.job_id,
            screening_session_id=payload.screening_session_id,
            recruiter_decision=payload.recruiter_decision, notes=payload.notes,
            evidence=payload.evidence, created_by=actor["username"])
        session.add(item); session.flush()
        return {"id": item.id, "recruiter_decision": item.recruiter_decision}
    return _run(action)

@router.post("/rtr")
def create_rtr(payload: RTRCreate, request: Request):
    actor = _actor(request)
    def action(session):
        screening = session.get(ScreeningSession, payload.screening_session_id)
        if not screening or screening.candidate_id != payload.candidate_id or screening.job_id != payload.job_id:
            raise HTTPException(404, "Matching candidate/job screening session not found.")
        item = CandidateRTRRecord(candidate_id=payload.candidate_id, job_id=payload.job_id,
            screening_session_id=payload.screening_session_id, client_name=payload.client_name,
            vendor_name=payload.vendor_name, role_title=payload.role_title, rate=payload.rate,
            consent_text=payload.consent_text, notes=payload.notes)
        session.add(item); session.flush()
        screening.rtr_required = True
        return {"id": item.id, "status": item.status, "message": "RTR requested; no external request was sent."}
    return _run(action)

@router.patch("/rtr/{rtr_id}")
def update_rtr(rtr_id: int, payload: RTRUpdate, request: Request):
    actor = _actor(request)
    if payload.status not in {"Signed", "Expired", "Withdrawn", "Requested"}:
        raise HTTPException(400, "Unsupported RTR status.")
    if payload.status == "Signed" and not payload.evidence_reference.strip():
        raise HTTPException(400, "Signed RTR requires an evidence reference.")
    def action(session):
        item = session.get(CandidateRTRRecord, rtr_id)
        if not item: raise HTTPException(404, "RTR record not found.")
        item.status = payload.status
        item.evidence_reference = payload.evidence_reference.strip()
        item.signed_at = datetime.now(timezone.utc) if payload.status == "Signed" else None
        item.expires_at = payload.expires_at
        item.notes = payload.notes
        return {"id": item.id, "status": item.status, "updated_by": actor["username"]}
    return _run(action)

@router.post("/drafts")
def create_submission_draft(payload: SubmissionDraft, request: Request):
    _actor(request)
    def action(session):
        client = session.get(Client, payload.client_id)
        candidate = session.get(Candidate, payload.candidate_id)
        job = session.get(Job, payload.job_id)
        screening = session.get(ScreeningSession, payload.screening_session_id)
        if not client or client.status != "Active": raise HTTPException(404, "Active client not found.")
        if not candidate: raise HTTPException(404, "Candidate not found.")
        if not job or job.status != "Confirmed": raise HTTPException(409, "Confirm the job requirement before client submission.")
        if not screening or screening.candidate_id != candidate.id or screening.job_id != job.id:
            raise HTTPException(404, "Matching candidate/job screening session not found.")
        if screening.status != "Completed" or screening.submission_consent != "Yes":
            raise HTTPException(409, "Completed screening and candidate-confirmed Yes consent are required.")
        consent = session.scalar(select(CandidateSubmissionConsent).where(
            CandidateSubmissionConsent.candidate_id == candidate.id,
            CandidateSubmissionConsent.job_id == job.id,
            CandidateSubmissionConsent.client_id == client.id
        ).order_by(CandidateSubmissionConsent.captured_at.desc(),
                   CandidateSubmissionConsent.id.desc()).limit(1))
        if not consent or consent.status != "granted":
            raise HTTPException(409, "Current candidate consent for this specific client and role is required.")
        if consent.expires_at:
            expiry = consent.expires_at
            if expiry.tzinfo is None: expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry <= datetime.now(timezone.utc): raise HTTPException(409, "Client-specific submission consent has expired.")
        qualification = session.scalar(select(QualificationRecord).where(
            QualificationRecord.candidate_id == candidate.id,
            QualificationRecord.job_id == job.id
        ).order_by(QualificationRecord.created_at.desc(), QualificationRecord.id.desc()).limit(1))
        if not qualification or qualification.screening_session_id != screening.id or qualification.recruiter_decision != "Proceed to Client Submission":
            raise HTTPException(409, "Latest recruiter qualification must approve this screening session for client submission.")
        if screening.rtr_required:
            rtr = session.scalar(select(CandidateRTRRecord).where(
                CandidateRTRRecord.candidate_id == candidate.id,
                CandidateRTRRecord.job_id == job.id,
                CandidateRTRRecord.screening_session_id == screening.id
            ).order_by(CandidateRTRRecord.requested_at.desc(), CandidateRTRRecord.id.desc()).limit(1))
            if not rtr or rtr.status != "Signed" or not rtr.evidence_reference.strip():
                raise HTTPException(409, "A signed, job-specific RTR with evidence is required.")
            if rtr.expires_at:
                expiry = rtr.expires_at
                if expiry.tzinfo is None: expiry = expiry.replace(tzinfo=timezone.utc)
                if expiry <= datetime.now(timezone.utc): raise HTTPException(409, "The job-specific RTR has expired.")
        existing = session.scalar(select(ClientSubmission).where(
            ClientSubmission.idempotency_key == payload.idempotency_key))
        if existing: return _submission(existing)
        duplicate = session.scalar(select(ClientSubmission.id).where(
            ClientSubmission.client_id == client.id,
            ClientSubmission.candidate_id == candidate.id,
            ClientSubmission.job_id == job.id,
            ClientSubmission.status.not_in(["Withdrawn", "Rejected"])).limit(1))
        if duplicate: raise HTTPException(409, "An active submission already exists for this candidate, client and job.")
        item = ClientSubmission(client_id=client.id, candidate_id=candidate.id, job_id=job.id,
            screening_session_id=screening.id, qualification_id=qualification.id,
            status="Draft", submitted_rate=payload.submitted_rate,
            recruiter_notes=payload.recruiter_notes, consent_snapshot="Yes",
            idempotency_key=payload.idempotency_key)
        session.add(item); session.flush()
        session.add(SubmissionEvent(submission_id=item.id, event_type="submission_draft_created",
            details={"created_by": "recruiter", "consent_reference": consent.evidence_reference}))
        return {**_submission(item), "message": "Submission draft created. Nothing has been sent to the client."}
    return _run(action)

@router.post("/{submission_id}/submit-for-approval")
def submit_for_approval(submission_id: int, request: Request):
    _actor(request)
    def action(session):
        item = session.get(ClientSubmission, submission_id)
        if not item: raise HTTPException(404, "Submission not found.")
        if item.status != "Draft": raise HTTPException(409, "Only a draft can be submitted for approval.")
        item.status = "Pending Approval"
        session.add(SubmissionEvent(submission_id=item.id, event_type="submitted_for_approval", details={}))
        return _submission(item)
    return _run(action)

@router.post("/{submission_id}/approve")
def approve_submission(submission_id: int, request: Request):
    actor = _actor(request)
    if actor.get("role") not in {"reviewer", "admin"}:
        raise HTTPException(403, "A reviewer or administrator must approve client submissions.")
    def action(session):
        item = session.get(ClientSubmission, submission_id)
        if not item: raise HTTPException(404, "Submission not found.")
        if item.status != "Pending Approval": raise HTTPException(409, "Only pending submissions can be approved.")
        consent = session.scalar(select(CandidateSubmissionConsent).where(
            CandidateSubmissionConsent.candidate_id == item.candidate_id,
            CandidateSubmissionConsent.job_id == item.job_id,
            CandidateSubmissionConsent.client_id == item.client_id
        ).order_by(CandidateSubmissionConsent.captured_at.desc(),
                   CandidateSubmissionConsent.id.desc()).limit(1))
        if not consent or consent.status != "granted":
            raise HTTPException(409, "Candidate has withdrawn or lacks current client-specific submission consent.")
        if consent.expires_at:
            expiry = consent.expires_at
            if expiry.tzinfo is None: expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry <= datetime.now(timezone.utc):
                raise HTTPException(409, "Client-specific submission consent has expired.")
        screening = session.get(ScreeningSession, item.screening_session_id)
        job = session.get(Job, item.job_id)
        client = session.get(Client, item.client_id)
        if not screening or screening.status != "Completed" or screening.submission_consent != "Yes":
            raise HTTPException(409, "Completed screening and candidate-confirmed Yes consent are required.")
        if not job or job.status != "Confirmed" or not client or client.status != "Active":
            raise HTTPException(409, "The job must remain confirmed and the client active.")
        qualification = session.scalar(select(QualificationRecord).where(
            QualificationRecord.candidate_id == item.candidate_id,
            QualificationRecord.job_id == item.job_id
        ).order_by(QualificationRecord.created_at.desc(), QualificationRecord.id.desc()).limit(1))
        if not qualification or qualification.screening_session_id != screening.id or qualification.recruiter_decision != "Proceed to Client Submission":
            raise HTTPException(409, "Latest recruiter qualification no longer permits client submission.")
        if screening.rtr_required:
            rtr = session.scalar(select(CandidateRTRRecord).where(
                CandidateRTRRecord.candidate_id == item.candidate_id,
                CandidateRTRRecord.job_id == item.job_id,
                CandidateRTRRecord.screening_session_id == screening.id
            ).order_by(CandidateRTRRecord.requested_at.desc(), CandidateRTRRecord.id.desc()).limit(1))
            if not rtr or rtr.status != "Signed" or not rtr.evidence_reference.strip():
                raise HTTPException(409, "A signed, job-specific RTR with evidence is required.")
            if rtr.expires_at:
                rtr_expiry = rtr.expires_at
                if rtr_expiry.tzinfo is None: rtr_expiry = rtr_expiry.replace(tzinfo=timezone.utc)
                if rtr_expiry <= datetime.now(timezone.utc):
                    raise HTTPException(409, "The job-specific RTR has expired.")
        item.status = "Approved"; item.approved_by = None; item.approved_at = datetime.now(timezone.utc)
        session.add(SubmissionEvent(submission_id=item.id, event_type="submission_approved",
            details={"approver_username": actor["username"], "approver_role": actor["role"]}))
        return _submission(item)
    return _run(action)

@router.post("/{submission_id}/mark-manually-submitted")
def mark_manually_submitted(submission_id: int, payload: dict, request: Request):
    actor = _actor(request)
    if not payload.get("confirmed_manual_submission"):
        raise HTTPException(400, "Confirm that you submitted the candidate to the client manually.")
    def action(session):
        item = session.get(ClientSubmission, submission_id)
        if not item: raise HTTPException(404, "Submission not found.")
        if item.status != "Approved": raise HTTPException(409, "Only an approved submission can be marked manually submitted.")
        consent = session.scalar(select(CandidateSubmissionConsent).where(
            CandidateSubmissionConsent.candidate_id == item.candidate_id,
            CandidateSubmissionConsent.job_id == item.job_id,
            CandidateSubmissionConsent.client_id == item.client_id
        ).order_by(CandidateSubmissionConsent.captured_at.desc(),
                   CandidateSubmissionConsent.id.desc()).limit(1))
        if not consent or consent.status != "granted":
            raise HTTPException(409, "Candidate has withdrawn or lacks current client-specific submission consent.")
        if consent.expires_at:
            expiry = consent.expires_at
            if expiry.tzinfo is None: expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry <= datetime.now(timezone.utc):
                raise HTTPException(409, "Client-specific submission consent has expired.")
        screening = session.get(ScreeningSession, item.screening_session_id)
        job = session.get(Job, item.job_id)
        client = session.get(Client, item.client_id)
        if not screening or screening.status != "Completed" or screening.submission_consent != "Yes":
            raise HTTPException(409, "Completed screening and candidate-confirmed Yes consent are required.")
        if not job or job.status != "Confirmed" or not client or client.status != "Active":
            raise HTTPException(409, "The job must remain confirmed and the client active.")
        qualification = session.scalar(select(QualificationRecord).where(
            QualificationRecord.candidate_id == item.candidate_id,
            QualificationRecord.job_id == item.job_id
        ).order_by(QualificationRecord.created_at.desc(), QualificationRecord.id.desc()).limit(1))
        if not qualification or qualification.screening_session_id != screening.id or qualification.recruiter_decision != "Proceed to Client Submission":
            raise HTTPException(409, "Latest recruiter qualification no longer permits client submission.")
        if screening.rtr_required:
            rtr = session.scalar(select(CandidateRTRRecord).where(
                CandidateRTRRecord.candidate_id == item.candidate_id,
                CandidateRTRRecord.job_id == item.job_id,
                CandidateRTRRecord.screening_session_id == screening.id
            ).order_by(CandidateRTRRecord.requested_at.desc(), CandidateRTRRecord.id.desc()).limit(1))
            if not rtr or rtr.status != "Signed" or not rtr.evidence_reference.strip():
                raise HTTPException(409, "A signed, job-specific RTR with evidence is required.")
            if rtr.expires_at:
                rtr_expiry = rtr.expires_at
                if rtr_expiry.tzinfo is None: rtr_expiry = rtr_expiry.replace(tzinfo=timezone.utc)
                if rtr_expiry <= datetime.now(timezone.utc):
                    raise HTTPException(409, "The job-specific RTR has expired.")
        item.status = "Manually Submitted"; item.submitted_at = datetime.now(timezone.utc)
        session.add(SubmissionEvent(submission_id=item.id, event_type="manually_submitted",
            details={"recorded_by": actor["username"], "external_send": False}))
        return {**_submission(item), "message": "Manual submission recorded. Recru Agent did not transmit candidate data."}
    return _run(action)
