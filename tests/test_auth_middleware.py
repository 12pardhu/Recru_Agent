import os
import tempfile
import sys
from pathlib import Path

# Ensure the repository root is importable when pytest prepends tests/ to sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Isolate every test run from developer or pilot data.
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="recru-agent-test-"))
os.environ.setdefault("ADMIN_USERNAME", "ci-admin")
os.environ.setdefault("ADMIN_PASSWORD", "CI-only-password-12345")
os.environ.setdefault("SESSION_SECRET", "ci-only-session-secret-which-is-long-enough-123456")
os.environ.setdefault("AUTH_COOKIE_SECURE", "false")

from fastapi.testclient import TestClient
import main


client = TestClient(main.app)


def test_health_endpoint_is_public():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["app"] == "Recru Agent"


def test_protected_api_rejects_anonymous_request():
    client.cookies.clear()
    response = client.get("/api/dashboard")
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required."


def test_login_grants_access_to_protected_api():
    client.cookies.clear()
    response = client.post(
        "/api/auth/login",
        json={"username": "ci-admin", "password": "CI-only-password-12345"},
    )
    assert response.status_code == 200
    assert "recru_agent_session" in client.cookies
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    assert "jobs" in dashboard.json()


def test_logout_revokes_session_and_protected_api_access():
    client.cookies.clear()
    login = client.post(
        "/api/auth/login",
        json={"username": "ci-admin", "password": "CI-only-password-12345"},
    )
    assert login.status_code == 200
    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 401


def test_invalid_password_does_not_create_session():
    client.cookies.clear()
    response = client.post(
        "/api/auth/login",
        json={"username": "ci-admin", "password": "incorrect-password"},
    )
    assert response.status_code == 401
    assert "recru_agent_session" not in client.cookies


def test_admin_only_user_management_is_protected_by_role():
    client.cookies.clear()
    login = client.post(
        "/api/auth/login",
        json={"username": "ci-admin", "password": "CI-only-password-12345"},
    )
    assert login.status_code == 200
    response = client.get("/api/auth/users")
    assert response.status_code == 200
    assert any(user["username"] == "ci-admin" for user in response.json())
