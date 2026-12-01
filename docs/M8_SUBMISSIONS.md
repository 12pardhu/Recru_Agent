# M8 — Canonical client submission foundation

## Implemented in this branch

- PostgreSQL models and Alembic migration for client records, client/job-specific candidate consent, recruiter qualification decisions, job-specific Right to Represent (RTR) evidence, client submissions and event history.
- Authenticated API routes under /api/v1/submissions for clients, consent records, qualifications, RTR requests/updates, submission drafts, approval and manual-submission recording.
- Submission drafts require:
  - an active client and confirmed job;
  - a completed screening session with candidate-confirmed Yes consent;
  - the latest explicit candidate consent for this specific client and job;
  - a latest recruiter qualification decision of Proceed to Client Submission;
  - a signed, evidenced, unexpired RTR whenever the screening session requires one.
- Consent, screening, qualification and RTR gates are rechecked at approval and again when a recruiter records manual client submission.
- Reviewer/admin approval is required; external transmission is not performed. The manual-submission endpoint only records the recruiter's confirmation that an external action occurred.

## Deliberate limitations

- Legacy /api/submissions and /api/qualification routes still use SQLite. The canonical API is additive; the UI and all dependent workflows have not been cut over.
- Client/vendor email integrations and automatic submission packages are not connected.
- No candidate document is automatically transmitted to a client.
- Real PostgreSQL migration rehearsal, production audit identity mapping, consent-retention review and provider sandbox tests remain release gates.

## Validation

GitHub Actions run #237 passed 33 tests, Python compile, application import and 130 route-registration checks. The canonical submission API was exercised against synthetic fixtures and a disposable SQLAlchemy SQLite database. This is not evidence of a production PostgreSQL cutover.
