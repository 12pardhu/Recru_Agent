# M9 — Canonical interview workflow

## Implemented in this branch

- PostgreSQL-backed interview and interview-event tables with unique submission/round identity.
- Authenticated API for creating, listing, viewing, rescheduling, confirming/declining and recording interviewer feedback.
- Scheduling is anchored to an IANA timezone and stored as UTC.
- DST gaps (non-existent local times) and DST overlaps (ambiguous local times) are rejected unless the caller supplies an explicit UTC offset.
- Duplicate active interview rounds are blocked by a database uniqueness constraint.
- Candidate confirmation is recorded separately from interviewer outcome.
- Current client/job-specific candidate consent is revalidated before interview creation; withdrawn or expired consent blocks scheduling.
- Feedback requires candidate attendance confirmation and meaningful written evidence.
- Interview creation/update only records the schedule; it does not send invitations or create external calendar events.

## API routes

- `POST /api/v1/interviews`
- `GET /api/v1/interviews`
- `GET /api/v1/interviews/{id}`
- `PATCH /api/v1/interviews/{id}`
- `POST /api/v1/interviews/{id}/feedback`

## Remaining gates

- Google/Microsoft calendar OAuth and provider event creation/update/delete.
- Candidate and interviewer availability negotiation.
- Reminder delivery and inbound reply reconciliation.
- Provider idempotency and webhook signature verification.
- Real PostgreSQL migration and calendar sandbox tests.

Calendar providers are not connected and no invitations or reminders are sent.
