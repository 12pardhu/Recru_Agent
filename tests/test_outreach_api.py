import os
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from persistence.database import get_engine
from persistence.models import Base, Candidate, OutboxEvent


def test_authenticated_persistent_outreach_api_end_to_end(tmp_path, monkeypatch):
    import main
    db_path = tmp_path / "api-outreach.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(Candidate.__table__.insert().values(
            name="API Test Candidate", email="api-candidate@example.test",
            linkedin_url="https://www.linkedin.com/in/api-test-candidate",
            contact_preference="Unknown", do_not_contact=False))
    client = TestClient(main.app)
    login = client.post("/api/auth/login", json={
        "username": os.environ["ADMIN_USERNAME"],
        "password": os.environ["ADMIN_PASSWORD"]})
    assert login.status_code == 200
    candidate_id = 1
    permission = client.post("/api/outreach/permissions", json={
        "candidate_id": candidate_id, "channel": "email",
        "purpose": "job_opportunity", "status": "granted",
        "basis": "Candidate explicitly opted in",
        "evidence_reference": "candidate-consent-record-1"})
    assert permission.status_code == 200, permission.text
    draft = client.post("/api/outreach/drafts", json={
        "candidate_id": candidate_id, "channel": "email",
        "purpose": "job_opportunity", "subject": "Python opportunity",
        "body": "Would you be open to discussing a Python role?",
        "idempotency_key": "api-outreach-draft-0001"})
    assert draft.status_code == 200, draft.text
    message_id = draft.json()["id"]
    submitted = client.post(f"/api/outreach/messages/{message_id}/submit")
    assert submitted.status_code == 200 and submitted.json()["status"] == "pending_approval"
    approved = client.post(f"/api/outreach/messages/{message_id}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    blocked = client.post(f"/api/outreach/messages/{message_id}/queue", json={
        "timezone_name": "Not/ARealTimezone", "daily_limit": 3})
    assert blocked.status_code == 409
    with engine.connect() as conn:
        assert conn.execute(select(OutboxEvent)).first() is None
    client.close()
    engine.dispose()
    get_engine.cache_clear()
