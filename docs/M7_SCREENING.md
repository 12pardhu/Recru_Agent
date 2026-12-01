# M7 — Canonical recruiter screening foundation

## Implemented in this branch

- PostgreSQL-backed screening session, answer and event models.
- Alembic migration 0003 creates the screening tables on databases that already have the earlier CRM schema.
- Authenticated API routes under /api/v1/screening:
  - GET /questions
  - POST /sessions
  - GET /sessions and GET /sessions/{id}
  - PATCH /sessions/{id}/answers/{question_key}
  - PATCH /sessions/{id}
- A reviewer/admin must confirm a canonical job requirement before a screening session can be opened.
- Candidate answers are stored separately from recruiter interpretation. A candidate-confirmed answer requires evidence text.
- Completing a screening session requires evidence-backed candidate confirmation for current work authorization, total experience, current location, availability and client-submission consent.
- Submission consent is set only when the candidate-confirmed answer explicitly says Yes.
- No immigration or legal eligibility determination is made by the screening workflow.

## Deliberate limitations

- The legacy /api/screening routes remain SQLite-backed; the new canonical API is additive until the UI and submission workflow are migrated.
- Question sets are currently deterministic/static. AI-generated JD-specific questions and recruiter-editable templates are not implemented.
- No candidate-facing portal or chat flow is connected.
- Transcript consent, retention/erasure and PostgreSQL production integration tests remain release gates.
- The canonical submission service has not yet been migrated to consume these screening session IDs.

## Validation

GitHub Actions run #201 passed 32 tests, Python compile, application import and 121 route registration checks. Tests use synthetic candidates and a disposable SQLAlchemy SQLite database; this validates API behavior and ORM constraints, not a live PostgreSQL deployment.
