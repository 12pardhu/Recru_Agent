# M11 — Canonical recruiting analytics foundation

## Implemented in this branch

- Reviewer/admin-only endpoint: `GET /api/v1/analytics/funnel`.
- Reviewer/admin-only CSV download: `GET /api/v1/analytics/funnel.csv` with the same optional `from_date` and `to_date` UTC date filters.
- CSV includes report period, operational counts, conversion ratios (blank when denominator is zero), source/job breakdowns and the data interpretation note.
- Export uses the canonical funnel query; it does not expose candidate names, contact details or resume content.
- Date range filters use UTC calendar dates; defaults to the most recent 30 days.
- Counts are derived from canonical persisted jobs, candidates, source observations, screening sessions, client submissions, interviews and offers.
- Reports include operational counts for screenings completed, profiles submitted, interviews completed, offers accepted and placements joined.
- Includes candidate-source and job-status breakdowns.
- Includes basic ratios with null (not zero) denominators when no source cohort exists.
- Response explicitly distinguishes operational period counts from unique-person conversion cohorts and guarantees.

## Remaining gates

- Add client/vendor/job/source multi-dimensional filters and richer downloadable reports.
- Reconcile event-time cohort definitions with business stakeholders.
- Add frontend dashboard, scheduled reports, reliability/latency/cost metrics and audit/export controls.
- Run reconciliation against a real PostgreSQL database after migration rehearsal.
