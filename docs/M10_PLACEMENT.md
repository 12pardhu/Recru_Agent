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
