# M10 — Canonical offer and placement lifecycle

## Implemented in this branch

- PostgreSQL-backed offer/placement records and immutable event history.
- Offer creation requires a manually submitted client profile and a completed interview with a recorded Hire or Strong Hire outcome.
- Explicit candidate acceptance evidence is required before an offer can be marked Accepted.
- Offer states: Received, Presented to Candidate, Accepted, Declined, Withdrawn and Expired.
- Joining states: Not Started, Preparing, Ready, Joined and Did Not Join.
- Onboarding checklist values are validated as booleans.
- A Joined outcome requires an accepted offer, actual joining date/time and every checklist item marked complete.
- Follow-up date, follow-up notes and recruiter notes are recorded with every lifecycle update.
- Closed joining outcomes cannot be edited; closed declined/withdrawn/expired offers cannot be reopened.
- Every transition records the actor and previous/new states in the event ledger.

## API routes

- `POST /api/v1/offers`
- `GET /api/v1/offers`
- `PATCH /api/v1/offers/{id}`

## Remaining gates

- Candidate-facing offer delivery and e-signature integrations.
- Onboarding document collection and secure storage workflow.
- Scheduled follow-up worker, reminders and escalation.
- Explicit policy for Did Not Join / offer withdrawal handling and recruiter reopen process.
- Reconciliation with payroll/vendor/client systems.
- Real PostgreSQL and provider sandbox tests.

No offer is emailed, signed or accepted automatically. Candidate acceptance and actual joining must be evidenced by a recruiter.

## Durable scheduled follow-ups (added)

- PostgreSQL-backed `placement_followups` records with IANA timezone, UTC due time, assignee, notes, status and unique idempotency key.
- Authenticated API: `POST /api/v1/placement-followups`, `GET /api/v1/placement-followups`, and `PATCH /api/v1/placement-followups/{id}`.
- Scheduler entry point: `placement_followups.enqueue_due_followups()` atomically claims due open follow-ups and writes an internal `placement.followup.due` event to the transactional outbox.
- Repeated scheduler runs do not enqueue the same follow-up twice. Closed and future follow-ups are not queued.
- Outbox payload contains only follow-up and offer IDs; it does not contain candidate contact details or message content.
- No provider handler is registered. The event remains pending until an explicitly approved internal handler is configured; no email, SMS, LinkedIn message or calendar invite is sent.
- Scheduler execution itself is not yet deployed or scheduled. Production PostgreSQL concurrency testing remains outstanding.
