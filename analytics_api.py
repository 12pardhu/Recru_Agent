"""Read-only canonical recruiting analytics built from persisted workflow records."""
from datetime import date, datetime, time, timedelta, timezone
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select
from persistence.database import session_scope
from persistence.models import (Job, Candidate, SourceObservation, ScreeningSession,
    ClientSubmission, CanonicalInterview, CanonicalOffer)

router=APIRouter(prefix="/api/v1/analytics",tags=["Canonical Analytics"])

def _actor(request:Request):
    actor=getattr(request.state,"user",None)
    if not actor: raise HTTPException(401,"Authentication required.")
    if actor.get("role") not in {"reviewer","admin"}:
        raise HTTPException(403,"Reviewer or administrator access is required for recruiting analytics.")
    return actor

def _count(session,model,field,start,end,extra=None):
    stmt=select(func.count()).select_from(model).where(field>=start,field<end)
    if extra is not None: stmt=stmt.where(extra)
    return int(session.scalar(stmt) or 0)

@router.get("/funnel")
def recruiting_funnel(request:Request,from_date:date|None=None,to_date:date|None=None):
    _actor(request)
    today=datetime.now(timezone.utc).date()
    end_day=to_date or today
    start_day=from_date or (end_day-timedelta(days=29))
    if start_day>end_day: raise HTTPException(400,"from_date must be on or before to_date.")
    start=datetime.combine(start_day,time.min,tzinfo=timezone.utc)
    end=datetime.combine(end_day+timedelta(days=1),time.min,tzinfo=timezone.utc)
    def action(s):
        jobs=_count(s,Job,Job.created_at,start,end)
        candidates=_count(s,Candidate,Candidate.created_at,start,end)
        observations=_count(s,SourceObservation,SourceObservation.observed_at,start,end)
        screenings=_count(s,ScreeningSession,ScreeningSession.created_at,start,end)
        completed_screenings=_count(s,ScreeningSession,ScreeningSession.created_at,start,end,ScreeningSession.status=="Completed")
        submissions=_count(s,ClientSubmission,ClientSubmission.created_at,start,end)
        handed_off=_count(s,ClientSubmission,ClientSubmission.created_at,start,end,ClientSubmission.status=="Manually Submitted")
        interviews=_count(s,CanonicalInterview,CanonicalInterview.created_at,start,end)
        completed_interviews=_count(s,CanonicalInterview,CanonicalInterview.created_at,start,end,CanonicalInterview.status=="Completed")
        offers=_count(s,CanonicalOffer,CanonicalOffer.created_at,start,end)
        accepted=_count(s,CanonicalOffer,CanonicalOffer.created_at,start,end,CanonicalOffer.offer_status=="Accepted")
        placements=_count(s,CanonicalOffer,CanonicalOffer.updated_at,start,end,CanonicalOffer.joining_status=="Joined")
        source_rows=s.execute(select(Candidate.source_type,func.count(Candidate.id))
            .where(Candidate.created_at>=start,Candidate.created_at<end)
            .group_by(Candidate.source_type).order_by(func.count(Candidate.id).desc())).all()
        job_rows=s.execute(select(Job.status,func.count(Job.id))
            .where(Job.created_at>=start,Job.created_at<end).group_by(Job.status)).all()
        def rate(n,d): return round((n/d)*100,1) if d else None
        return {"period":{"from":start_day.isoformat(),"to":end_day.isoformat(),"timezone":"UTC"},
            "counts":{"jobs_created":jobs,"candidates_added":candidates,"source_observations":observations,
                "screenings_started":screenings,"screenings_completed":completed_screenings,
                "client_submission_drafts":submissions,"client_profiles_submitted":handed_off,
                "interviews_scheduled":interviews,"interviews_completed":completed_interviews,
                "offers_recorded":offers,"offers_accepted":accepted,"placements_joined":placements},
            "conversion_rates":{"screening_completion_pct":rate(completed_screenings,screenings),
                "client_submission_pct":rate(handed_off,submissions),
                "interview_completion_pct":rate(completed_interviews,interviews),
                "offer_acceptance_pct":rate(accepted,offers),
                "placement_pct":rate(placements,accepted)},
            "breakdowns":{"candidates_by_source":[{"source":k or "Unknown","count":int(v)} for k,v in source_rows],
                "jobs_by_status":[{"status":k or "Unknown","count":int(v)} for k,v in job_rows]},
            "data_note":"Counts are based on canonical records created or updated within the selected UTC period. They are operational counts, not unique-person conversion cohorts or performance guarantees."}
    try:
        with session_scope() as s: return action(s)
    except RuntimeError as exc:
        raise HTTPException(503,"Canonical analytics require the configured PostgreSQL/SQLAlchemy backend.") from exc
