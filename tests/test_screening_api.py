import os
from fastapi.testclient import TestClient
from persistence.database import get_engine
from persistence.models import Base
import main


def test_canonical_screening_requires_confirmed_job_and_evidence(tmp_path, monkeypatch):
    db_path = tmp_path / "canonical-screening.db"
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

    job = client.post("/api/v1/crm/jobs", json={
        "title": "Python Engineer", "skills": "Python, FastAPI"})
    assert job.status_code == 200
    candidate = client.post("/api/v1/crm/candidates", json={
        "name": "Screening Candidate", "email": "screening@example.test",
        "location": "Dallas, TX", "skills": "Python"})
    assert candidate.status_code == 200

    blocked = client.post("/api/v1/screening/sessions", json={
        "candidate_id": candidate.json()["id"], "job_id": job.json()["id"]})
    assert blocked.status_code == 409

    confirmed = client.post(f"/api/v1/crm/jobs/{job.json()['id']}/confirm")
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "Confirmed"
    created = client.post("/api/v1/screening/sessions", json={
        "candidate_id": candidate.json()["id"], "job_id": job.json()["id"]})
    assert created.status_code == 200, created.text
    session_id = created.json()["id"]

    premature = client.patch(f"/api/v1/screening/sessions/{session_id}", json={
        "status": "Completed", "submission_consent": "Yes"})
    assert premature.status_code == 409

    answers = {
        "current_work_authorization": "I am currently on STEM OPT.",
        "years_experience": "I have six years of professional experience.",
        "current_location": "I am based in Dallas, Texas.",
        "availability": "I am actively considering new opportunities.",
        "candidate_consent_to_submit": "Yes"
    }
    for key, answer in answers.items():
        result = client.patch(f"/api/v1/screening/sessions/{session_id}/answers/{key}", json={
            "answer": answer, "confirmation_status": "Candidate confirmed",
            "evidence": "Candidate confirmed verbally during recruiter screening"})
        assert result.status_code == 200, result.text

    completed = client.patch(f"/api/v1/screening/sessions/{session_id}", json={
        "status": "Completed", "submission_consent": "Yes"})
    assert completed.status_code == 200, completed.text
    assert completed.json()["submission_consent"] == "Yes"
    detail = client.get(f"/api/v1/screening/sessions/{session_id}")
    assert detail.status_code == 200
    assert len(detail.json()["answers"]) >= 5
    client.close()
    engine.dispose()
    get_engine.cache_clear()
