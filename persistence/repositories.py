"""Small explicit repositories; callers own transaction boundaries."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Candidate, Job, OutboxEvent

class JobRepository:
    def __init__(self, session: Session): self.session = session
    def get(self, job_id: int): return self.session.get(Job, job_id)
    def list_recent(self, limit: int = 100):
        return list(self.session.scalars(select(Job).order_by(Job.id.desc()).limit(max(1, min(limit, 500)))))
    def add(self, **fields):
        obj = Job(**fields); self.session.add(obj); self.session.flush(); return obj

class CandidateRepository:
    def __init__(self, session: Session): self.session = session
    def get(self, candidate_id: int): return self.session.get(Candidate, candidate_id)
    def find_by_email(self, email: str):
        return self.session.scalar(select(Candidate).where(Candidate.email.ilike(email.strip())).limit(1))
    def add(self, **fields):
        obj = Candidate(**fields); self.session.add(obj); self.session.flush(); return obj

class OutboxRepository:
    def __init__(self, session: Session): self.session = session
    def enqueue(self, *, aggregate_type: str, aggregate_id: str, event_type: str,
                payload: dict, idempotency_key: str):
        existing = self.session.scalar(select(OutboxEvent).where(OutboxEvent.idempotency_key == idempotency_key))
        if existing: return existing, False
        event = OutboxEvent(aggregate_type=aggregate_type, aggregate_id=aggregate_id,
            event_type=event_type, payload=payload, idempotency_key=idempotency_key)
        self.session.add(event); self.session.flush()
        return event, True
