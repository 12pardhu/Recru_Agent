"""PostgreSQL-backed canonical jobs and candidates API.

The legacy /api/jobs and /api/candidates endpoints remain on SQLite until the
frontend and every dependent workflow complete a verified cutover.
"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from persistence.database import session_scope
from persistence.models import Job, Candidate

router = APIRouter(prefix="/api/v1/crm", tags=["Canonical CRM"])

class JobCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    location: str = ""
    min_experience: int = Field(default=0, ge=0, le=60)
    skills: str = ""
    preferred_skills: str = ""
    domain: str = ""
    work_auth: str = "Unknown"
    employment_type: str = "Unknown"
    source_mode: str = "both"
    jd_text: str = ""

class CandidateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = ""
    location: str = ""
    experience: float = Field(default=0, ge=0, le=80)
    skills: str = ""
    work_auth: str = "Unknown"
    work_auth_confirmed: str = "Unknown"
    c2c_status: str = "Unknown"
    c2c_confirmed: str = "Unknown"
    employment_preference: str = "Unknown"
    employment_preference_confirmed: str = "Unknown"
    linkedin_url: str = ""
    source_type: str = "Manual"
    source_url: str = ""
    source_evidence: str = ""
    availability_signal: str = "Unknown"
    open_to_work: str = "Unknown"
    profile_updated: str = ""
    contact_preference: str = "Unknown"
    do_not_contact: bool = False
    phone: str = ""
    education: str = ""
    certifications: str = ""
    work_history: str = ""
    resume_text: str = ""
    resume_draft_id: str = ""
    sourcing_task_id: int | None = None

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor: raise HTTPException(401, "Authentication required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except RuntimeError as exc:
        raise HTTPException(503, "Canonical CRM is unavailable until PostgreSQL is configured.") from exc

def _job(item):
    return {"id": item.id, "title": item.title, "location": item.location,
        "min_experience": item.min_experience, "skills": item.skills,
        "preferred_skills": item.preferred_skills, "domain": item.domain,
        "work_auth": item.work_auth, "employment_type": item.employment_type,
        "source_mode": item.source_mode, "status": item.status,
        "created_at": item.created_at}

def _candidate(item):
    # Resume text is deliberately omitted from list/detail payloads.
    return {"id": item.id, "name": item.name, "email": item.email,
        "location": item.location, "experience": item.experience, "skills": item.skills,
        "work_auth": item.work_auth, "work_auth_confirmed": item.work_auth_confirmed,
        "c2c_status": item.c2c_status, "c2c_confirmed": item.c2c_confirmed,
        "employment_preference": item.employment_preference,
        "employment_preference_confirmed": item.employment_preference_confirmed,
        "linkedin_url": item.linkedin_url, "source_type": item.source_type,
        "source_url": item.source_url, "source_evidence": item.source_evidence,
        "availability_signal": item.availability_signal, "open_to_work": item.open_to_work,
        "profile_updated": item.profile_updated, "contact_preference": item.contact_preference,
        "do_not_contact": item.do_not_contact, "created_at": item.created_at}

@router.get("/jobs")
def list_jobs(request: Request, limit: int = 100):
    _actor(request)
    limit = max(1, min(limit, 500))
    return _run(lambda s: [_job(x) for x in s.scalars(
        select(Job).order_by(Job.id.desc()).limit(limit))])

@router.post("/jobs")
def create_job(payload: JobCreate, request: Request):
    _actor(request)
    title = payload.title.strip()
    if not title: raise HTTPException(400, "Job title is required.")
    def action(session):
        item = Job(**{**payload.model_dump(), "title": title})
        session.add(item); session.flush()
        return _job(item)
    return _run(action)

@router.get("/candidates")
def list_candidates(request: Request, location: str = "", open_to_work: str = "", limit: int = 100):
    _actor(request)
    limit = max(1, min(limit, 500))
    def action(session):
        query = select(Candidate)
        if location.strip(): query = query.where(Candidate.location.ilike(f"%{location.strip()}%"))
        if open_to_work.strip(): query = query.where(func.lower(Candidate.open_to_work) == open_to_work.strip().lower())
        return [_candidate(x) for x in session.scalars(query.order_by(Candidate.id.desc()).limit(limit))]
    return _run(action)

@router.post("/candidates")
def create_candidate(payload: CandidateCreate, request: Request):
    _actor(request)
    data = payload.model_dump()
    data["name"] = data["name"].strip()
    data["email"] = data["email"].strip()
    data["linkedin_url"] = data["linkedin_url"].strip()
    if data["work_auth"] != "Unknown" and data["work_auth_confirmed"] != "Candidate confirmed":
        raise HTTPException(400, "Work authorization must be candidate-confirmed; otherwise use Unknown.")
    if data["c2c_status"] in {"Confirmed", "Not available"} and data["c2c_confirmed"] != "Candidate confirmed":
        raise HTTPException(400, "C2C status must be candidate-confirmed; otherwise use Unknown.")
    if data["employment_preference"] != "Unknown" and data["employment_preference_confirmed"] != "Candidate confirmed":
        raise HTTPException(400, "Engagement preference must be candidate-confirmed; otherwise use Unknown.")
    if data["linkedin_url"] and not data["linkedin_url"].lower().startswith(("https://linkedin.com/", "https://www.linkedin.com/")):
        raise HTTPException(400, "Enter a valid LinkedIn profile URL.")
    if data["source_url"] and not data["source_url"].lower().startswith(("https://", "http://")):
        raise HTTPException(400, "Source URL must begin with http:// or https://.")
    if "linkedin" in data["source_type"].lower() and not data["source_evidence"].strip():
        raise HTTPException(400, "Evidence reviewed for the LinkedIn profile is required.")
    def action(session):
        if data["email"] and session.scalar(select(Candidate.id).where(
            func.lower(Candidate.email) == data["email"].lower()).limit(1)):
            raise HTTPException(409, "A candidate with this email already exists.")
        if data["linkedin_url"] and session.scalar(select(Candidate.id).where(
            func.lower(Candidate.linkedin_url) == data["linkedin_url"].lower()).limit(1)):
            raise HTTPException(409, "This LinkedIn profile is already saved.")
        item = Candidate(**data)
        session.add(item); session.flush()
        return _candidate(item)
    return _run(action)

@router.post("/jobs/{job_id}/confirm")
def confirm_job(job_id: int, request: Request):
    actor = _actor(request)
    if actor.get("role") not in {"reviewer", "admin"}:
        raise HTTPException(403, "A reviewer or administrator must confirm a job requirement.")
    def action(session):
        item = session.get(Job, job_id)
        if not item: raise HTTPException(404, "Job requirement not found.")
        if not item.title.strip(): raise HTTPException(409, "A job title is required before confirmation.")
        if not item.skills.strip() and not item.jd_text.strip():
            raise HTTPException(409, "Add required skills or the original job description before confirmation.")
        item.status = "Confirmed"
        return {"id": item.id, "status": item.status,
            "message": "Job requirement confirmed. Candidate screening can now begin."}
    return _run(action)
