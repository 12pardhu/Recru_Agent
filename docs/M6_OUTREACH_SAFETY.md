# M6 — Outreach Safety Foundation

Status: **foundation implemented; end-to-end delivery not complete**.

## Implemented on `feature/ultimate-cloud-foundation`

- Canonical relational models for candidate contact permissions, outreach suppressions, outreach messages and immutable-style event history.
- A pure, fail-closed policy evaluator in `outreach_policy.py`.
- A separate authenticated PostgreSQL-backed API (`/api/outreach`) for recording permission, suppression, creating drafts, requesting approval, reviewer/admin approval and queueing.
- A persistent service layer that re-checks permission, expiry, DNC and suppression at submission, approval and queue time.
- Independent reviewer/admin approval; recruiter role cannot approve.
- Queueing writes one idempotent `outbox_events` record and does not call an external provider.
- CI run #157 passed 28 tests, including an authenticated API flow on a disposable SQLAlchemy SQLite database; real PostgreSQL integration remains untested.
- Checks for explicit permission status and basis, permission expiry, candidate Do Not Contact state, channel suppression, human approval, candidate-local IANA time zone, quiet hours and rolling 24-hour rate limit.
- Unit tests cover missing permission, suppression, DNC, absent approval, quiet hours, invalid time zones, rate caps and an allowed policy case.
- Alembic's metadata-based initial migration includes the new tables on a fresh database.

## Explicitly not implemented

- The existing `communications.py` legacy routes still use SQLite. The new `/api/outreach` routes use PostgreSQL and are unavailable until `RECRU_DATABASE_BACKEND=postgres` and `DATABASE_URL` are configured.
- No email, LinkedIn, SMS or WhatsApp provider is connected.
- No autonomous message is sent. No provider credentials or external accounts were configured.
- Provider-specific legal, platform-policy, consent and deliverability requirements have not been reviewed.
- There is no durable worker or delivery/reply reconciliation yet.

## Required next work

1. Move contact permissions, suppressions and message state into PostgreSQL repositories and wire API transitions to those repositories.
2. Enforce the policy again at the moment a message is queued, not only when a draft is created or approved.
3. Add idempotent outbox dispatch, retry/dead-letter handling and delivery/reply event reconciliation.
4. Add provider sandbox contract tests and explicit per-channel enablement.
5. Add independent approver/role controls and auditable consent withdrawal/erasure workflows.

Until these items pass, M6 remains a recruiter-assisted draft and approval workflow. Do not enable autonomous outreach or use real candidate contact data in the live pilot.
