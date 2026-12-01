import csv
import io
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from persistence.database import get_engine
from persistence.models import Base
import main


def _client(tmp_path, monkeypatch):
    db_path = tmp_path / "analytics-export.db"
    monkeypatch.setenv("RECRU_DATABASE_BACKEND", "sqlalchemy_sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    get_engine.cache_clear()
    engine = get_engine()
    Base.metadata.create_all(engine)
    return TestClient(main.app), engine


def test_funnel_csv_requires_authentication(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    response = client.get("/api/v1/analytics/funnel.csv")
    assert response.status_code == 401
    client.close()
    engine.dispose()
    get_engine.cache_clear()


def test_admin_can_download_funnel_csv_with_date_filters(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    login = client.post("/api/auth/login", json={
        "username": os.environ["ADMIN_USERNAME"],
        "password": os.environ["ADMIN_PASSWORD"]})
    assert login.status_code == 200

    response = client.get("/api/v1/analytics/funnel.csv?from_date=2026-11-01&to_date=2026-11-30")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment;" in response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0] == ["section", "metric", "value"]
    assert ["period", "from", "2026-11-01"] in rows
    assert ["period", "to", "2026-11-30"] in rows
    assert any(row[:2] == ["counts", "candidates_added"] for row in rows)
    assert any(row[:2] == ["conversion_rates", "offer_acceptance_pct"] for row in rows)
    client.close()
    engine.dispose()
    get_engine.cache_clear()


def test_funnel_csv_rejects_invalid_date_range(tmp_path, monkeypatch):
    client, engine = _client(tmp_path, monkeypatch)
    login = client.post("/api/auth/login", json={
        "username": os.environ["ADMIN_USERNAME"],
        "password": os.environ["ADMIN_PASSWORD"]})
    assert login.status_code == 200
    response = client.get("/api/v1/analytics/funnel.csv?from_date=2026-12-02&to_date=2026-12-01")
    assert response.status_code == 400
    client.close()
    engine.dispose()
    get_engine.cache_clear()
