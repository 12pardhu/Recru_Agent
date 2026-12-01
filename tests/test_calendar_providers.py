from datetime import datetime, timezone
import hashlib
import hmac
import pytest
from calendar_providers import (
    build_calendar_event, calendar_idempotency_key,
    normalize_provider_datetime, verify_hmac_webhook,
)

def test_calendar_idempotency_is_stable_and_action_scoped():
    first = calendar_idempotency_key(interview_id=17, revision=2, action="update")
    assert first == calendar_idempotency_key(interview_id=17, revision=2, action="update")
    assert first != calendar_idempotency_key(interview_id=17, revision=3, action="update")
    assert first != calendar_idempotency_key(interview_id=17, revision=2, action="cancel")

@pytest.mark.parametrize("kwargs", [
    {"interview_id": 0, "revision": 1, "action": "create"},
    {"interview_id": 1, "revision": 0, "action": "create"},
    {"interview_id": 1, "revision": 1, "action": "send"},
])
def test_calendar_idempotency_rejects_invalid_values(kwargs):
    with pytest.raises(ValueError):
        calendar_idempotency_key(**kwargs)

def test_build_calendar_event_normalizes_utc_and_calculates_end():
    event = build_calendar_event(
        interview_id=9, summary="Technical interview",
        starts_at=datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc),
        duration_minutes=60, timezone_name="America/Chicago",
    )
    assert event["starts_at"] == "2026-12-02T15:00:00+00:00"
    assert event["ends_at"] == "2026-12-02T16:00:00+00:00"
    assert event["external_reference"] == "recru-agent-interview-9"

def test_naive_provider_timestamp_is_rejected():
    with pytest.raises(ValueError):
        normalize_provider_datetime(datetime(2026, 12, 2, 15, 0))

def test_webhook_hmac_verification_and_tamper_detection():
    secret = "synthetic-ci-secret"
    body = b'{"event":"updated","id":"evt-1"}'
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_hmac_webhook(secret=secret, body=body, signature="sha256=" + signature)
    assert not verify_hmac_webhook(secret=secret, body=body + b" ", signature="sha256=" + signature)
    assert not verify_hmac_webhook(secret=secret, body=body, signature="invalid")
    assert not verify_hmac_webhook(secret="", body=body, signature="sha256=" + signature)

def test_calendar_event_rejects_unknown_iana_timezone():
    with pytest.raises(ValueError, match="IANA timezone"):
        build_calendar_event(
            interview_id=9, summary="Technical interview",
            starts_at=datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc),
            duration_minutes=60, timezone_name="Mars/Olympus",
        )
