"""Authenticated PostgreSQL-backed interview and offer/placement lifecycle."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from persistence.database import session_scope
from persistence.models import (ClientSubmission, CandidateSubmissionConsent,
    CanonicalInterview, CanonicalInterviewEvent, CanonicalOffer, CanonicalOfferEvent)

router = APIRouter(prefix="/api/v1", tags=["Canonical Interviews and Placement"])

def _actor(request: Request):
    actor = getattr(request.state, "user", None)
    if not actor: raise HTTPException(401, "Authentication required.")
    return actor

def _run(action):
    try:
        with session_scope() as session:
            return action(session)
    except IntegrityError as exc:
        raise HTTPException(409, "A conflicting workflow record already exists; refresh and retry.") from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Canonical workflow is unavailable until PostgreSQL is configured.") from exc

def _utc_schedule(value: datetime, zone_name: str) -> datetime:
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, "Use a valid IANA timezone, such as America/Chicago.")
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc)
    # Reject non-existent or ambiguous local wall times rather than silently shifting them.
    candidates = []
    for fold in (0, 1):
        candidate = value.replace(tzinfo=zone, fold=fold)
        roundtrip = candidate.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)
        if roundtrip == value:
            candidates.append(candidate)
    unique_offsets = {x.utcoffset() for x in candidates}
    if not candidates:
        raise HTTPException(400, "This local time does not exist because of a daylight-saving transition. Choose another time.")
    if len(unique_offsets) > 1:
        raise HTTPException(400, "This local time is ambiguous because clocks change. Send an ISO datetime with an explicit UTC offset.")
    return candidates[0].astimezone(timezone.utc)

def _future(value: datetime):
    if value <= datetime.now(timezone.utc):
        raise HTTPException(400, "Interview and offer dates cannot be in the past.")

class InterviewCreate(BaseModel):
    submission_id: int
    round_number: int = Field(default=1, ge=1, le=20)
    round_name: str = Field(default="Technical", max_length=100)
    scheduled_local: datetime
    timezone: str = Field(min_length=1, max_length=80)
    duration_minutes: int = Field(default=60, ge=15, le=480)
    format: str = "Video"
    meeting_link: str = ""
    meeting_location: str = ""
    interviewer_names: str = ""

class InterviewUpdate(BaseModel):
    scheduled_local: datetime | None = None
    timezone: str | None = None
    duration_minutes: int | None = Field(default=None, ge=15, le=480)
    format: str | None = None
    meeting_link: str | None = None
    meeting_location: str | None = None
    interviewer_names: str | None = None
    candidate_confirmation: str | None = None
    status: str | None = None
    outcome: str | None = None
    feedback: str | None = None

def _assert_current_consent(session, submission):
    consent=session.scalar(select(CandidateSubmissionConsent).where(
        CandidateSubmissionConsent.candidate_id==submission.candidate_id,
        CandidateSubmissionConsent.job_id==submission.job_id,
        CandidateSubmissionConsent.client_id==submission.client_id
    ).order_by(CandidateSubmissionConsent.captured_at.desc(),
               CandidateSubmissionConsent.id.desc()).limit(1))
    if not consent or consent.status!="granted":
        raise HTTPException(409,"Current candidate consent for this client and role is required.")
    if consent.expires_at:
        expiry=consent.expires_at
        if expiry.tzinfo is None: expiry=expiry.replace(tzinfo=timezone.utc)
        if expiry<=datetime.now(timezone.utc):
            raise HTTPException(409,"Candidate consent for this client and role has expired.")

def _interview(x):
    return {"id":x.id,"submission_id":x.submission_id,"round_number":x.round_number,
        "round_name":x.round_name,"scheduled_at":x.scheduled_at,"timezone":x.timezone_name,
        "duration_minutes":x.duration_minutes,"format":x.format,"meeting_link":x.meeting_link,
        "meeting_location":x.meeting_location,"interviewer_names":x.interviewer_names,
        "candidate_confirmation":x.candidate_confirmation,"status":x.status,
        "outcome":x.outcome,"feedback":x.feedback,"created_at":x.created_at,"updated_at":x.updated_at}

@router.post("/interviews")
def create_interview(payload: InterviewCreate, request: Request):
    actor = _actor(request)
    if payload.format not in {"Video","Phone","Onsite"}: raise HTTPException(400,"Choose Video, Phone, or Onsite.")
    if payload.format == "Video" and not payload.meeting_link.strip(): raise HTTPException(400,"A video meeting link is required.")
    if payload.meeting_link and (urlparse(payload.meeting_link).scheme not in {"http","https"} or not urlparse(payload.meeting_link).netloc):
        raise HTTPException(400,"Meeting link must be a valid HTTP or HTTPS URL.")
    if payload.format == "Onsite" and not payload.meeting_location.strip(): raise HTTPException(400,"Onsite location is required.")
    scheduled = _utc_schedule(payload.scheduled_local, payload.timezone)
    _future(scheduled)
    def action(session):
        sub = session.get(ClientSubmission, payload.submission_id)
        if not sub or sub.status != "Manually Submitted":
            raise HTTPException(409,"Only a manually submitted client profile can be scheduled for an interview.")
        if sub.consent_snapshot != "Yes":
            raise HTTPException(409,"Candidate submission consent is missing.")
        _assert_current_consent(session,sub)
        existing = session.scalar(select(CanonicalInterview.id).where(
            CanonicalInterview.submission_id == sub.id,
            CanonicalInterview.round_number == payload.round_number))
        if existing:
            raise HTTPException(409,"An interview already exists for this submission and round.")
        item = CanonicalInterview(submission_id=sub.id,round_number=payload.round_number,
            round_name=payload.round_name.strip(),scheduled_at=scheduled,timezone_name=payload.timezone,
            duration_minutes=payload.duration_minutes,format=payload.format,meeting_link=payload.meeting_link.strip(),
            meeting_location=payload.meeting_location.strip(),interviewer_names=payload.interviewer_names.strip(),
            created_by=actor["username"])
        session.add(item); session.flush()
        session.add(CanonicalInterviewEvent(interview_id=item.id,event_type="scheduled",
            details={"created_by":actor["username"],"notification_sent":False}))
        return {**_interview(item),"message":"Interview recorded. No calendar invitation or notification was sent."}
    return _run(action)

@router.get("/interviews")
def list_interviews(request: Request, limit: int = 100):
    _actor(request); limit=max(1,min(limit,500))
    return _run(lambda s:[_interview(x) for x in s.scalars(
        select(CanonicalInterview).order_by(CanonicalInterview.scheduled_at.desc()).limit(limit))])

@router.get("/interviews/{interview_id}")
def get_interview(interview_id:int, request:Request):
    _actor(request)
    def action(s):
        x=s.get(CanonicalInterview,interview_id)
        if not x: raise HTTPException(404,"Interview not found.")
        events=s.scalars(select(CanonicalInterviewEvent).where(
            CanonicalInterviewEvent.interview_id==x.id).order_by(CanonicalInterviewEvent.id.desc()))
        return {**_interview(x),"events":[{"id":e.id,"event_type":e.event_type,"details":e.details,"created_at":e.created_at} for e in events]}
    return _run(action)

@router.patch("/interviews/{interview_id}")
def update_interview(interview_id:int,payload:InterviewUpdate,request:Request):
    actor=_actor(request)
    def action(s):
        x=s.get(CanonicalInterview,interview_id)
        if not x: raise HTTPException(404,"Interview not found.")
        if x.status in {"Completed","Cancelled","No Show"}: raise HTTPException(409,"Closed interviews cannot be edited.")
        old_status=x.status
        changed=False
        if payload.scheduled_local is not None:
            zone_name=payload.timezone or x.timezone_name
            scheduled=_utc_schedule(payload.scheduled_local,zone_name); _future(scheduled)
            changed=changed or scheduled!=x.scheduled_at or zone_name!=x.timezone_name
            x.scheduled_at=scheduled; x.timezone_name=zone_name
        elif payload.timezone is not None:
            raise HTTPException(400,"Provide scheduled_local when changing the interview timezone.")
        for field in ("duration_minutes","format","meeting_link","meeting_location","interviewer_names"):
            value=getattr(payload,field)
            if value is not None:
                if field=="format" and value not in {"Video","Phone","Onsite"}: raise HTTPException(400,"Choose Video, Phone, or Onsite.")
                if field=="meeting_link" and value and (urlparse(value).scheme not in {"http","https"} or not urlparse(value).netloc): raise HTTPException(400,"Meeting link must be a valid HTTP or HTTPS URL.")
                changed=changed or value!=getattr(x,field); setattr(x,field,value)
        if x.format=="Video" and not x.meeting_link.strip(): raise HTTPException(400,"A video meeting link is required.")
        if x.format=="Onsite" and not x.meeting_location.strip(): raise HTTPException(400,"Onsite location is required.")
        if payload.candidate_confirmation is not None:
            if payload.candidate_confirmation not in {"Unknown","Confirmed","Declined"}: raise HTTPException(400,"Invalid candidate confirmation.")
            x.candidate_confirmation=payload.candidate_confirmation
            if payload.candidate_confirmation=="Declined": x.status="Cancelled"
        if payload.status is not None:
            if payload.status not in {"Scheduled","Rescheduled","Cancelled","No Show"}: raise HTTPException(400,"Use feedback to complete an interview.")
            if payload.status in {"Scheduled","Rescheduled"} and x.candidate_confirmation=="Declined": raise HTTPException(409,"Candidate declined this interview.")
            x.status=payload.status
        elif changed and x.status=="Scheduled": x.status="Rescheduled"
        if payload.outcome is not None or payload.feedback is not None:
            raise HTTPException(400,"Final feedback can only be recorded through the feedback endpoint.")
        x.updated_at=datetime.now(timezone.utc)
        s.add(CanonicalInterviewEvent(interview_id=x.id,event_type="updated",
            details={"updated_by":actor["username"],"previous_status":old_status,"status":x.status,"notification_sent":False}))
        return {**_interview(x),"message":"Interview updated. Notify candidate and interviewers manually; no calendar sync is configured."}
    return _run(action)

@router.post("/interviews/{interview_id}/feedback")
def interview_feedback(interview_id:int,payload:dict,request:Request):
    actor=_actor(request)
    outcome=payload.get("outcome")
    allowed={"Strong Hire","Hire","No Hire","Maybe","Additional Round"}
    if outcome not in allowed: raise HTTPException(400,"Select a valid interviewer outcome.")
    feedback=str(payload.get("feedback","")).strip()
    if len(feedback)<10: raise HTTPException(400,"Add meaningful interviewer feedback (at least 10 characters).")
    def action(s):
        x=s.get(CanonicalInterview,interview_id)
        if not x: raise HTTPException(404,"Interview not found.")
        if x.status in {"Cancelled","No Show"}: raise HTTPException(409,"Cancelled or no-show interviews cannot receive final feedback.")
        if x.candidate_confirmation!="Confirmed": raise HTTPException(409,"Candidate attendance must be confirmed before recording final feedback.")
        x.status="Completed"; x.outcome=outcome; x.feedback=feedback; x.updated_at=datetime.now(timezone.utc)
        s.add(CanonicalInterviewEvent(interview_id=x.id,event_type="feedback_recorded",
            details={"outcome":outcome,"recorded_by":actor["username"]}))
        return {**_interview(x),"message":"Interview feedback recorded; recruiter retains the hiring decision."}
    return _run(action)

class OfferCreate(BaseModel):
    submission_id:int
    offer_type:str="Contract"
    offered_rate:str=""
    currency:str="USD"
    pay_frequency:str="Hourly"
    work_arrangement:str=""
    planned_start_date:datetime|None=None
    recruiter_notes:str=""

class OfferUpdate(BaseModel):
    offer_status:str|None=None
    acceptance_evidence:str|None=None
    response_due:datetime|None=None
    planned_start_date:datetime|None=None
    joining_status:str|None=None
    joined_at:datetime|None=None
    onboarding_checklist:dict[str,bool]|None=None
    follow_up_at:datetime|None=None
    follow_up_notes:str|None=None
    recruiter_notes:str|None=None
    event_details:str=""

def _offer(x):
    return {"id":x.id,"submission_id":x.submission_id,"offer_type":x.offer_type,
        "offered_rate":x.offered_rate,"currency":x.currency,"pay_frequency":x.pay_frequency,
        "work_arrangement":x.work_arrangement,"offer_date":x.offer_date,"response_due":x.response_due,
        "planned_start_date":x.planned_start_date,"offer_status":x.offer_status,
        "accepted_at":x.accepted_at,"acceptance_evidence":x.acceptance_evidence,"declined_at":x.declined_at,"joining_status":x.joining_status,
        "joined_at":x.joined_at,"onboarding_checklist":x.onboarding_checklist,
        "follow_up_at":x.follow_up_at,"follow_up_notes":x.follow_up_notes,
        "recruiter_notes":x.recruiter_notes,"created_at":x.created_at,"updated_at":x.updated_at}

@router.post("/offers")
def create_offer(payload:OfferCreate,request:Request):
    actor=_actor(request)
    if payload.offer_type not in {"Contract","Full-time","Part-time","C2C","W2","1099","Other"}: raise HTTPException(400,"Choose a supported offer type.")
    def action(s):
        sub=s.get(ClientSubmission,payload.submission_id)
        if not sub or sub.status!="Manually Submitted": raise HTTPException(409,"An offer requires a manually submitted client profile.")
        _assert_current_consent(s,sub)
        if s.scalar(select(CanonicalOffer.id).where(CanonicalOffer.submission_id==sub.id)): raise HTTPException(409,"An offer already exists for this submission.")
        latest=s.scalar(select(CanonicalInterview).where(CanonicalInterview.submission_id==sub.id).order_by(CanonicalInterview.round_number.desc()).limit(1))
        if not latest or latest.status!="Completed" or latest.outcome not in {"Hire","Strong Hire"}:
            raise HTTPException(409,"A completed interview with Hire or Strong Hire outcome is required before recording an offer.")
        item=CanonicalOffer(submission_id=sub.id,offer_type=payload.offer_type,offered_rate=payload.offered_rate,
            currency=payload.currency,pay_frequency=payload.pay_frequency,work_arrangement=payload.work_arrangement,
            planned_start_date=payload.planned_start_date,recruiter_notes=payload.recruiter_notes,
            created_by=actor["username"])
        s.add(item); s.flush()
        s.add(CanonicalOfferEvent(offer_id=item.id,event_type="offer_recorded",
            details={"created_by":actor["username"],"candidate_notified":False}))
        return {**_offer(item),"message":"Offer recorded. Candidate acceptance must be explicitly confirmed; no notification was sent."}
    return _run(action)

@router.get("/offers")
def list_offers(request:Request,limit:int=100):
    _actor(request); limit=max(1,min(limit,500))
    return _run(lambda s:[_offer(x) for x in s.scalars(select(CanonicalOffer).order_by(CanonicalOffer.updated_at.desc()).limit(limit))])

@router.patch("/offers/{offer_id}")
def update_offer(offer_id:int,payload:OfferUpdate,request:Request):
    actor=_actor(request)
    def action(s):
        x=s.get(CanonicalOffer,offer_id)
        if not x: raise HTTPException(404,"Offer not found.")
        if x.joining_status in {"Joined","Did Not Join"}: raise HTTPException(409,"Closed placement records cannot be changed.")
        status=payload.offer_status or x.offer_status
        joining=payload.joining_status or x.joining_status
        allowed_status={"Received","Presented to Candidate","Accepted","Declined","Withdrawn","Expired"}
        allowed_join={"Not Started","Preparing","Ready","Joined","Did Not Join"}
        if status not in allowed_status or joining not in allowed_join: raise HTTPException(400,"Invalid offer or joining status.")
        if x.offer_status in {"Declined","Withdrawn","Expired"} and status!=x.offer_status: raise HTTPException(409,"Closed offers cannot be reopened.")
        if status=="Accepted" and x.offer_status not in {"Received","Presented to Candidate","Accepted"}: raise HTTPException(409,"Only an open offer can be accepted.")
        acceptance_evidence=payload.acceptance_evidence if payload.acceptance_evidence is not None else x.acceptance_evidence
        if status=="Accepted" and not acceptance_evidence.strip():
            raise HTTPException(409,"Record evidence of the candidate's explicit offer acceptance before marking Accepted.")
        if joining in {"Preparing","Ready","Joined","Did Not Join"} and status!="Accepted": raise HTTPException(409,"Candidate acceptance is required before onboarding or recording a no-show at joining.")
        checklist=payload.onboarding_checklist if payload.onboarding_checklist is not None else x.onboarding_checklist
        if not isinstance(checklist,dict) or any(not isinstance(k,str) or not isinstance(v,bool) for k,v in checklist.items()):
            raise HTTPException(400,"Onboarding checklist must contain task names and true/false values.")
        if joining=="Joined":
            if status!="Accepted": raise HTTPException(409,"Accepted offer is required before marking joined.")
            if not payload.joined_at and not x.joined_at: raise HTTPException(409,"Actual joining date/time is required.")
            incomplete=[k for k,v in checklist.items() if not v]
            if incomplete: raise HTTPException(409,"Complete onboarding checklist items first: "+", ".join(incomplete))
        previous={"offer_status":x.offer_status,"joining_status":x.joining_status}
        x.offer_status=status; x.joining_status=joining; x.onboarding_checklist=checklist
        x.acceptance_evidence=acceptance_evidence
        if status=="Accepted" and not x.accepted_at: x.accepted_at=datetime.now(timezone.utc)
        if status=="Declined": x.declined_at=datetime.now(timezone.utc)
        if payload.response_due is not None: x.response_due=payload.response_due
        if payload.planned_start_date is not None: x.planned_start_date=payload.planned_start_date
        if payload.joined_at is not None: x.joined_at=payload.joined_at
        if payload.follow_up_at is not None: x.follow_up_at=payload.follow_up_at
        if payload.follow_up_notes is not None: x.follow_up_notes=payload.follow_up_notes
        if payload.recruiter_notes is not None: x.recruiter_notes=payload.recruiter_notes
        x.updated_at=datetime.now(timezone.utc)
        s.add(CanonicalOfferEvent(offer_id=x.id,event_type="placement_updated",
            details={"previous":previous,"offer_status":status,"joining_status":joining,
                "updated_by":actor["username"],"event_details":payload.event_details}))
        return {**_offer(x),"message":"Offer and placement lifecycle updated; no external notification was sent."}
    return _run(action)
