import os
from fastapi.testclient import TestClient
from persistence.database import get_engine
from persistence.models import Base
import main


def test_canonical_crm_api_persists_jobs_and_candidates(tmp_path, monkeypatch):
    db_path = tmp_path / "canonical-crm-api.db"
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
        "title": "Senior Python Engineer", "location": "Texas",
        "min_experience": 5, "skills": "Python, FastAPI, PostgreSQL",
        "source_mode": "both"})
    assert job.status_code == 200, job.text
    assert job.json()["title"] == "Senior Python Engineer"

    invalid_candidate = client.post("/api/v1/crm/candidates", json={
        "name": "Candidate One", "work_auth": "STEM OPT"})
    assert invalid_candidate.status_code == 400

    candidate = client.post("/api/v1/crm/candidates", json={
        "name": "Candidate One", "email": "one@example.test",
        "location": "Dallas, TX", "experience": 6,
        "skills": "Python, FastAPI", "work_auth": "STEM OPT",
        "work_auth_confirmed": "Candidate confirmed",
        "open_to_work": "Yes", "source_type": "Manual",
        "resume_text": "Private resume body must not be returned"})
    assert candidate.status_code == 200, candidate.text
    assert candidate.json()["open_to_work"] == "Yes"
    assert "resume_text" not in candidate.json()

    listed = client.get("/api/v1/crm/candidates?location=Dallas&open_to_work=Yes")
    assert listed.status_code == 200 and len(listed.json()) == 1
    assert listed.json()[0]["email"] == "one@example.test"
    client.close()
    engine.dispose()
    get_engine.cache_clear()
