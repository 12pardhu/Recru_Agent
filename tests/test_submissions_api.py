import os
from fastapi.testclient import TestClient
from persistence.database import get_engine
from persistence.models import Base
import main


def _prepare_completed_screening(client):
    job = client.post("/api/v1/crm/jobs", json={
        "title": "Data Engineer", "skills": "Python, SQL"})
    assert job.status_code == 200
    job_id = job.json()["id"]
    assert client.post(f"/api/v1/crm/jobs/{job_id}/confirm").status_code == 200
    candidate = client.post("/api/v1/crm/candidates", json={
        "name": "Submission Candidate", "email": "submission@example.test",
        "location": "Austin, TX", "skills": "Python, SQL"})
    assert candidate.status_code == 200
    candidate_id = candidate.json()["id"]
    screening = client.post("/api/v1/screening/sessions", json={
        "candidate_id": candidate_id, "job_id": job_id})
    assert screening.status_code == 200
    session_id = screening.json()["id"]
    answers = {
        "current_work_authorization": "I am currently on OPT.",
        "years_experience": "I have five years of experience.",
        "current_location": "I live in Austin, Texas.",
        "availability": "I am available for new opportunities.",
        "candidate_consent_to_submit": "Yes"
    }
    for key, answer in answers.items():
        response = client.patch(f"/api/v1/screening/sessions/{session_id}/answers/{key}", json={
            "answer": answer, "confirmation_status": "Candidate confirmed",
            "evidence": "Candidate confirmed during screening"})
        assert response.status_code == 200, response.text
    completed = client.patch(f"/api/v1/screening/sessions/{session_id}", json={
        "status": "Completed", "submission_consent": "Yes"})
    assert completed.status_code == 200, completed.text
    return candidate_id, job_id, session_id


def test_canonical_submission_requires_specific_consent_and_human_approval(tmp_path, monkeypatch):
    db_path = tmp_path / "canonical-submission.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    client = TestClient(main.app)
    login = client.post("/api/auth/login", json={
        "username": os.environ["ADMIN_USERNAME"],
        "password": os.environ["ADMIN_PASSWORD"]})
    assert login.status_code == 200
    candidate_id, job_id, screening_id = _prepare_completed_screening(client)

    client_record = client.post("/api/v1/submissions/clients", json={
        "company_name": "Example Client"})
    assert client_record.status_code == 200
    client_id = client_record.json()["id"]
    rtr = client.post("/api/v1/submissions/rtr", json={
        "candidate_id": candidate_id, "job_id": job_id,
        "screening_session_id": screening_id, "client_name": "Example Client",
        "role_title": "Data Engineer"})
    assert rtr.status_code == 200

    payload = {"client_id": client_id, "candidate_id": candidate_id,
        "job_id": job_id, "screening_session_id": screening_id,
        "idempotency_key": "submission-draft-0001"}
    qualification = client.post("/api/v1/submissions/qualifications", json={
        "candidate_id": candidate_id, "job_id": job_id,
        "screening_session_id": screening_id,
        "recruiter_decision": "Proceed to Client Submission",
        "evidence": "Recruiter reviewed the completed screening"})
    assert qualification.status_code == 200

    blocked = client.post("/api/v1/submissions/drafts", json=payload)
    assert blocked.status_code == 409

    consent = client.post("/api/v1/submissions/consents", json={
        "candidate_id": candidate_id, "job_id": job_id, "client_id": client_id,
        "status": "granted", "evidence_reference": "candidate-authorized-client-submission"})
    assert consent.status_code == 200
    blocked_rtr = client.post("/api/v1/submissions/drafts", json=payload)
    assert blocked_rtr.status_code == 409
    signed_rtr = client.patch(f"/api/v1/submissions/rtr/{rtr.json()['id']}", json={
        "status": "Signed", "evidence_reference": "signed-rtr-document-001"})
    assert signed_rtr.status_code == 200
    draft = client.post("/api/v1/submissions/drafts", json=payload)
    assert draft.status_code == 200, draft.text
    submission_id = draft.json()["id"]

    pending = client.post(f"/api/v1/submissions/{submission_id}/submit-for-approval")
    assert pending.status_code == 200 and pending.json()["status"] == "Pending Approval"
    approved = client.post(f"/api/v1/submissions/{submission_id}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "Approved"
    withdrawn = client.post("/api/v1/submissions/consents", json={
        "candidate_id": candidate_id, "job_id": job_id, "client_id": client_id,
        "status": "withdrawn", "evidence_reference": "candidate-withdrew-consent"})
    assert withdrawn.status_code == 200
    blocked_manual = client.post(f"/api/v1/submissions/{submission_id}/mark-manually-submitted",
        json={"confirmed_manual_submission": True})
    assert blocked_manual.status_code == 409
    renewed = client.post("/api/v1/submissions/consents", json={
        "candidate_id": candidate_id, "job_id": job_id, "client_id": client_id,
        "status": "granted", "evidence_reference": "candidate-renewed-consent"})
    assert renewed.status_code == 200
    manual = client.post(f"/api/v1/submissions/{submission_id}/mark-manually-submitted",
        json={"confirmed_manual_submission": True})
    assert manual.status_code == 200
    assert manual.json()["status"] == "Manually Submitted"
    assert "did not transmit" in manual.json()["message"].lower()

    from datetime import datetime, timedelta
    scheduled = (datetime.now() + timedelta(days=3)).replace(second=0, microsecond=0).isoformat()
    withdrawn_again = client.post("/api/v1/submissions/consents", json={
        "candidate_id": candidate_id, "job_id": job_id, "client_id": client_id,
        "status": "withdrawn", "evidence_reference": "candidate-withdrew-before-interview"})
    assert withdrawn_again.status_code == 200
    blocked_interview = client.post("/api/v1/interviews", json={
        "submission_id": submission_id, "round_number": 1, "scheduled_local": scheduled,
        "timezone": "America/Chicago", "format": "Video",
        "meeting_link": "https://meet.example.test/interview/blocked"})
    assert blocked_interview.status_code == 409
    renewed_again = client.post("/api/v1/submissions/consents", json={
        "candidate_id": candidate_id, "job_id": job_id, "client_id": client_id,
        "status": "granted", "evidence_reference": "candidate-renewed-before-interview"})
    assert renewed_again.status_code == 200
    interview = client.post("/api/v1/interviews", json={
        "submission_id": submission_id, "round_number": 1, "round_name": "Technical",
        "scheduled_local": scheduled, "timezone": "America/Chicago",
        "duration_minutes": 60, "format": "Video",
        "meeting_link": "https://meet.example.test/interview/123",
        "interviewer_names": "Engineering Panel"})
    assert interview.status_code == 200, interview.text
    interview_id = interview.json()["id"]
    duplicate_round = client.post("/api/v1/interviews", json={
        "submission_id": submission_id, "round_number": 1, "round_name": "Duplicate",
        "scheduled_local": scheduled, "timezone": "America/Chicago",
        "format": "Video", "meeting_link": "https://meet.example.test/duplicate"})
    assert duplicate_round.status_code == 409
    nonexistent_dst = client.post("/api/v1/interviews", json={
        "submission_id": submission_id, "round_number": 2, "scheduled_local": "2027-03-14T02:30:00",
        "timezone": "America/Chicago", "format": "Video", "meeting_link": "https://meet.example.test/dst"})
    assert nonexistent_dst.status_code == 400
    ambiguous_dst = client.post("/api/v1/interviews", json={
        "submission_id": submission_id, "round_number": 2, "scheduled_local": "2026-11-01T01:30:00",
        "timezone": "America/Chicago", "format": "Video", "meeting_link": "https://meet.example.test/dst"})
    assert ambiguous_dst.status_code == 400
    feedback_blocked = client.post(f"/api/v1/interviews/{interview_id}/feedback", json={
        "outcome": "Hire", "feedback": "Strong technical performance."})
    assert feedback_blocked.status_code == 409
    confirmed = client.patch(f"/api/v1/interviews/{interview_id}", json={
        "candidate_confirmation": "Confirmed"})
    assert confirmed.status_code == 200
    feedback = client.post(f"/api/v1/interviews/{interview_id}/feedback", json={
        "outcome": "Hire", "feedback": "Strong technical performance and clear communication."})
    assert feedback.status_code == 200 and feedback.json()["status"] == "Completed"

    offer = client.post("/api/v1/offers", json={
        "submission_id": submission_id, "offer_type": "W2",
        "offered_rate": "$125000", "currency": "USD",
        "pay_frequency": "Annual", "work_arrangement": "Hybrid"})
    assert offer.status_code == 200, offer.text
    offer_id = offer.json()["id"]
    no_acceptance_evidence = client.patch(f"/api/v1/offers/{offer_id}", json={"offer_status": "Accepted"})
    assert no_acceptance_evidence.status_code == 409
    accepted = client.patch(f"/api/v1/offers/{offer_id}", json={
        "offer_status": "Accepted", "acceptance_evidence": "Candidate confirmed acceptance by email on 2026-12-01"})
    assert accepted.status_code == 200 and accepted.json()["offer_status"] == "Accepted"
    incomplete = client.patch(f"/api/v1/offers/{offer_id}", json={
        "joining_status": "Joined", "joined_at": datetime.now().isoformat(),
        "onboarding_checklist": {"I-9": False, "Client onboarding": True}})
    assert incomplete.status_code == 409
    joined = client.patch(f"/api/v1/offers/{offer_id}", json={
        "joining_status": "Joined", "joined_at": datetime.now().isoformat(),
        "onboarding_checklist": {"I-9": True, "Client onboarding": True}})
    assert joined.status_code == 200 and joined.json()["joining_status"] == "Joined"

    analytics = client.get("/api/v1/analytics/funnel")
    assert analytics.status_code == 200, analytics.text
    assert analytics.json()["counts"]["placements_joined"] >= 1
    invalid_period = client.get("/api/v1/analytics/funnel?from_date=2026-12-31&to_date=2026-12-01")
    assert invalid_period.status_code == 400
    client.close()
    engine.dispose()
    get_engine.cache_clear()
