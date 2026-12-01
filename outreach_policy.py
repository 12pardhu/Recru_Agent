"""Fail-closed policy checks for recruiter outreach.

This module decides whether a proposed send may enter an approved delivery queue.
It never sends messages and is not legal advice; configure channel-specific rules
with counsel and the actual provider's terms before enabling a live integration.
"""
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class OutreachDecision:
    allowed: bool
    reason: str


def evaluate_outreach(*, approved: bool, permission_status: str, permission_basis: str,
                      permission_expires_at: datetime | None, suppressed: bool,
                      do_not_contact: bool, local_now: datetime, timezone_name: str,
                      quiet_start: time = time(20, 0), quiet_end: time = time(8, 0),
                      sends_last_24h: int = 0, daily_limit: int = 3) -> OutreachDecision:
    """Fail closed unless all explicit approval, permission and contact gates pass."""
    if do_not_contact or suppressed:
        return OutreachDecision(False, "Candidate is suppressed or marked Do Not Contact.")
    if permission_status != "granted" or not permission_basis.strip():
        return OutreachDecision(False, "A recorded, applicable contact permission/basis is required.")
    if permission_expires_at is not None:
        expiry = permission_expires_at
        if local_now.tzinfo is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=local_now.tzinfo)
        if expiry <= local_now:
            return OutreachDecision(False, "Contact permission has expired.")
    if not approved:
        return OutreachDecision(False, "Human approval is required before delivery.")
    if sends_last_24h >= max(1, daily_limit):
        return OutreachDecision(False, "Configured rolling 24-hour contact limit reached.")
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        return OutreachDecision(False, "A valid candidate-local IANA time zone is required.")
    if local_now.tzinfo is None:
        return OutreachDecision(False, "Current time must include a timezone.")
    candidate_time = local_now.astimezone(zone).time().replace(tzinfo=None)
    quiet = (candidate_time >= quiet_start or candidate_time < quiet_end) if quiet_start > quiet_end else (quiet_start <= candidate_time < quiet_end)
    if quiet:
        return OutreachDecision(False, "Candidate-local quiet hours are active.")
    return OutreachDecision(True, "Policy gates passed; queueing still requires a configured authorized provider.")
