from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from persistence.models import (Base, Candidate, Job, User, CandidateContactPermission,
    OutreachMessage, OutreachSuppression, OutboxEvent)
from persistence.outreach import (OutreachError, record_permission, suppress_candidate,
    create_draft, submit_for_approval, approve_message, _enqueue)


def setup_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'outreach.db'}")
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, expire_on_commit=False)


def seed(session):
    user = User(username="reviewer", password_salt="s", password_hash="h", role="reviewer")
    candidate = Candidate(name="Test Candidate", email="candidate@example.test",
        linkedin_url="https://www.linkedin.com/in/test-candidate")
    job = Job(title="Python Engineer")
    session.add_all([user, candidate, job])
    session.flush()
    return user, candidate, job


def test_persistent_outreach_requires_permission_before_approval(tmp_path):
    engine, Session = setup_db(tmp_path)
    with Session.begin() as session:
        user, candidate, job = seed(session)
        message, created = create_draft(session, candidate_id=candidate.id, job_id=job.id,
            channel="email", purpose="job_opportunity", subject="Python role",
            body="Would you like to discuss this role?", idempotency_key="draft-test-0001")
        assert created is True and message.status == "draft"
        try:
            submit_for_approval(session, message)
            assert False, "Submission without permission must fail closed."
        except OutreachError as exc:
            assert "permission" in str(exc).lower()
        record_permission(session, candidate_id=candidate.id, channel="email",
            purpose="job_opportunity", status="granted", basis="Candidate explicitly opted in",
            evidence_reference="consent-note-001", captured_by="recruiter")
        submit_for_approval(session, message)
        assert message.status == "pending_approval"
        approve_message(session, message, approver_id=user.id, role=user.role)
        assert message.status == "approved" and message.approval_user_id == user.id
    engine.dispose()


def test_persistent_outreach_requires_reviewer_and_honors_suppression(tmp_path):
    engine, Session = setup_db(tmp_path)
    with Session.begin() as session:
        recruiter = User(username="recruiter", password_salt="s", password_hash="h", role="recruiter")
        candidate = Candidate(name="Suppressed Candidate", email="candidate@example.test")
        session.add_all([recruiter, candidate]); session.flush()
        record_permission(session, candidate_id=candidate.id, channel="email",
            purpose="job_opportunity", status="granted", basis="Candidate opt-in",
            evidence_reference="evidence-2", captured_by="recruiter")
        message, _ = create_draft(session, candidate_id=candidate.id, job_id=None,
            channel="email", purpose="job_opportunity", subject="", body="Hello",
            idempotency_key="draft-test-0002")
        submit_for_approval(session, message)
        try:
            approve_message(session, message, approver_id=recruiter.id, role=recruiter.role)
            assert False, "Recruiters must not approve their own outreach."
        except OutreachError as exc:
            assert exc.status_code == 403
        suppress_candidate(session, candidate_id=candidate.id, channel="all",
            reason="Candidate requested no contact", source="candidate_request")
        try:
            approve_message(session, message, approver_id=recruiter.id, role="admin")
            assert False, "Suppressed candidate must not be approved for outreach."
        except OutreachError as exc:
            assert "suppressed" in str(exc).lower()
    engine.dispose()


def test_outreach_outbox_is_idempotent(tmp_path):
    engine, Session = setup_db(tmp_path)
    with Session.begin() as session:
        _, candidate, _ = seed(session)
        message, _ = create_draft(session, candidate_id=candidate.id, job_id=None,
            channel="email", purpose="job_opportunity", subject="", body="Hello",
            idempotency_key="draft-test-0003")
        first, created = _enqueue(session, message)
        second, created_again = _enqueue(session, message)
        assert first.id == second.id
        assert created is True and created_again is False
        assert session.scalar(select(OutboxEvent)) is not None
    engine.dispose()

def test_latest_permission_withdrawal_overrides_older_grant(tmp_path):
    engine, Session = setup_db(tmp_path)
    with Session.begin() as session:
        _, candidate, _ = seed(session)
        record_permission(session, candidate_id=candidate.id, channel="email",
            purpose="job_opportunity", status="granted", basis="Candidate opted in",
            evidence_reference="consent-previous", captured_by="recruiter")
        record_permission(session, candidate_id=candidate.id, channel="email",
            purpose="job_opportunity", status="withdrawn", basis="",
            evidence_reference="candidate-withdrawal", captured_by="recruiter")
        message, _ = create_draft(session, candidate_id=candidate.id, job_id=None,
            channel="email", purpose="job_opportunity", subject="", body="Hello",
            idempotency_key="draft-test-0004")
        try:
            submit_for_approval(session, message)
            assert False, "A later withdrawal must override an older grant."
        except OutreachError as exc:
            assert "permission" in str(exc).lower()
    engine.dispose()
