"""Provider-neutral calendar integration contract; no provider is enabled by default."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import hmac
from typing import Any, Mapping, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

class CalendarProviderError(RuntimeError):
    """Calendar provider failure."""

@dataclass(frozen=True)
class CalendarEvent:
    external_id: str
    provider: str
    status: str
    updated_at: datetime
    idempotency_key: str

class CalendarProvider(Protocol):
    provider_name: str
    def create_or_update_event(self, *, event: Mapping[str, Any], idempotency_key: str,
                               external_id: str | None = None) -> CalendarEvent: ...
    def cancel_event(self, *, external_id: str, idempotency_key: str) -> CalendarEvent: ...
    def get_event(self, *, external_id: str) -> CalendarEvent | None: ...

def calendar_idempotency_key(*, interview_id: int, revision: int, action: str) -> str:
    if interview_id < 1 or revision < 1:
        raise ValueError("interview_id and revision must be positive integers")
    if action not in {"create", "update", "cancel"}:
        raise ValueError("action must be create, update, or cancel")
    raw = f"recru-agent:calendar:{interview_id}:{revision}:{action}"
    return sha256(raw.encode("utf-8")).hexdigest()

def verify_hmac_webhook(*, secret: str, body: bytes, signature: str,
                        prefix: str = "sha256=") -> bool:
    """Verify HMAC-SHA256 in constant time; provider adapters must validate replay windows too."""
    if not secret or not body or not signature:
        return False
    supplied = signature.removeprefix(prefix).strip().lower()
    if len(supplied) != 64:
        return False
    expected = hmac.new(secret.encode("utf-8"), body, sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)

def normalize_provider_datetime(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Provider timestamps must include a timezone or UTC offset")
    return value.astimezone(timezone.utc)

def build_calendar_event(*, interview_id: int, summary: str, starts_at: datetime,
                         duration_minutes: int, timezone_name: str,
                         description: str = "", location: str = "") -> dict[str, Any]:
    """Build a minimal event payload; callers must not include sensitive candidate details."""
    if interview_id < 1:
        raise ValueError("interview_id must be positive")
    if not summary.strip():
        raise ValueError("summary is required")
    if not 15 <= duration_minutes <= 480:
        raise ValueError("duration_minutes must be between 15 and 480")
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("timezone_name must be a valid IANA timezone") from None
    start = normalize_provider_datetime(starts_at)
    from datetime import timedelta
    end = start + timedelta(minutes=duration_minutes)
    return {
        "external_reference": f"recru-agent-interview-{interview_id}",
        "summary": summary.strip()[:200],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
        "timezone": timezone_name,
        "description": description[:2000],
        "location": location[:500],
    }
