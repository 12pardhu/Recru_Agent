# Recru Agent — Production Release Gates

Production candidate/client data must remain prohibited until all applicable gates pass.

## Gate A — Identity and access
- [ ] Session authentication enforced on every protected API and file route.
- [ ] Anonymous access tests return 401/403 as expected.
- [ ] Recruiter, reviewer and admin permissions tested.
- [ ] Organization-level isolation reviewed; use one deployment per staffing organization until multi-tenancy is independently verified.
- [ ] Secure cookies, expiry, logout, password rotation and rate limiting verified.

## Gate B — Data platform
- [ ] PostgreSQL managed database provisioned and migrations reviewed.
- [ ] No application workflow depends on local SQLite in production.
- [ ] MongoDB configured with least-privilege credentials and TLS.
- [ ] PostgreSQL canonical IDs/statuses are authoritative.
- [ ] Outbox, idempotency and reconciliation tested.
- [ ] Private object storage configured.
- [ ] Backup and restore exercise completed.

## Gate C — Privacy and security
- [ ] Data minimization and retention schedule approved.
- [ ] Candidate consent and opt-out controls tested.
- [ ] Deletion workflow covers relational records, MongoDB artifacts and object files.
- [ ] Sensitive identifiers are not unnecessarily collected or logged.
- [ ] File validation and malware scanning configured.
- [ ] Dependency, static analysis and security review completed.
- [ ] Incident response and secret rotation documented.

## Gate D — External integrations
- [ ] Every source connector has approved access method and documented limitations.
- [ ] LinkedIn use complies with applicable platform terms and approved access.
- [ ] Email/messaging credentials stored only in secret manager.
- [ ] Autonomous outreach policy includes consent, opt-out, throttling and idempotency.
- [ ] Vendor/client submission requires job-specific consent and authorized approval.
- [ ] Calendar integration handles time zones, daylight saving and duplicate events.

## Gate E — AI quality and fairness
- [ ] Extraction fields are evidence-grounded and unknowns remain unknown.
- [ ] Candidate matching is explainable and evaluated against recruiter-reviewed cases.
- [ ] Protected/sensitive traits are excluded from ranking and selection logic.
- [ ] No automatic hiring/rejection or employment eligibility determination.
- [ ] Prompt injection and malicious uploaded-document handling tested.
- [ ] AI outputs are schema-validated and logged without sensitive payload leakage.

## Gate F — Reliability and operations
- [ ] Background workers, queues, retries and dead-letter recovery tested.
- [ ] Multi-JD concurrency and idempotent processing tested.
- [ ] Structured logs, health checks, metrics and alerting configured.
- [ ] Load and failure-injection tests completed.
- [ ] Backup restore, incident response and rollback tested.
- [ ] Cloud resource plans and monthly costs reviewed.

## Gate G — Release authorization
- [ ] All Critical and High defects resolved and retested.
- [ ] Full functional and browser end-to-end suites pass.
- [ ] Recruiter pilot sign-off completed using synthetic data.
- [ ] Legal/privacy owner reviews intended jurisdictions and workflows.
- [ ] Production environment secrets and integrations configured.
- [ ] User explicitly approves production release.

A green smoke test is not production approval. No live Render service, branch, database, or paid resource should be changed as part of this checklist without an approved deployment plan.

## M12 implementation status (not release approval)

The feature branch now includes lease/retry/dead-letter primitives, admin-only outbox monitoring and controlled manual retry, plus a one-shot placement follow-up enqueue command. These are code-level foundations validated against disposable SQLite. The following remain unchecked and must be completed before production: deployed worker/scheduler, real PostgreSQL multi-worker concurrency and stale-lease recovery tests, heartbeat/lease renewal for long-running handlers, alerting, operator runbooks, and approved event handlers. A passing CI run does not satisfy these production gates.
