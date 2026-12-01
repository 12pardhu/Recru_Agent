# Recru Agent — Implementation Roadmap

Status: Approved engineering plan; implementation not yet complete.  
Working branch: `feature/ultimate-cloud-foundation`

## Engineering principles

- Extend the existing application; do not rewrite working workflows without evidence.
- Keep current live pilot isolated from production migration work.
- PostgreSQL is canonical for transactional/business data.
- MongoDB stores flexible analysis artifacts, not competing canonical records.
- Binary documents live in private object storage.
- Every milestone has code, tests, documentation, observability and acceptance evidence.
- Synthetic data only until production release gates pass.

## Milestones

### M0 — Architecture and security foundation
- [ ] Isolate cloud work on this branch.
- [ ] Restore session authentication enforcement in API middleware.
- [ ] Add authorization tests for anonymous/recruiter/reviewer/admin roles.
- [ ] Add automated API test harness and test fixtures.
- [ ] Establish environment configuration validation and secret handling.
- [ ] Add dependency/security scanning to CI.
Acceptance: unauthenticated API requests fail closed; all current workflow routes are covered by automated access tests.

### M1 — JD Intelligence
Existing: upload/paste, deterministic extraction, evidence/review, quality checks and requirement versioning.
- [ ] Add Pydantic structured extraction schema and schema-versioning.
- [ ] Add optional OpenAI structured extraction behind a feature flag.
- [ ] Preserve deterministic fallback and original JD.
- [ ] Add evidence spans, confidence and unknown-field semantics.
- [ ] Add extraction evaluation fixtures and golden tests.
- [ ] Add recruiter-confirmation and revision API tests.
Acceptance: supported JDs produce validated structured records; uncertain fields remain unknown and all confirmed changes are versioned.

### M2 — Candidate Sourcing
Existing: assisted platform search plans and manual profile capture.
- [ ] Define source connector protocol and normalized source observation schema.
- [ ] Unify LinkedIn, internal DB, portals, referrals, resume submissions and other authorized sources.
- [ ] Keep LinkedIn recruiter-assisted unless approved API/partner capability is configured.
- [ ] Add source attribution, freshness, pagination, rate limits and connector health.
- [ ] Add duplicate resolution and cross-source candidate identity matching.
- [ ] Add sourcing-run scheduler and per-source failure isolation.
Acceptance: each enabled connector has an access policy, tests, provenance and failure handling; no prohibited scraping.

### M3 — Resume Intelligence
Existing: PDF/DOCX/TXT/MD upload and deterministic parsing.
- [ ] Add object-storage interface and private file handling.
- [ ] Add file signature/type/size validation and malware scanning hook.
- [ ] Add OCR adapter for scanned documents where approved.
- [ ] Add structured LLM extraction with source evidence and confidence.
- [ ] Add resume versioning and extraction regression corpus.
- [ ] Add candidate review/edit and data erasure tests.
Acceptance: every extracted value is traceable to source text/page or marked unknown; originals remain private and deletable.

### M4 — Candidate Matching
Existing: deterministic qualification and explainable weighted matching.
- [ ] Separate mandatory eligibility checks from relevance ranking.
- [ ] Make weights configurable per job and versioned.
- [ ] Add skill alias/semantic matching with evidence.
- [ ] Add missing-evidence and contradictory-evidence handling.
- [ ] Add recruiter feedback/evaluation dataset and precision/recall reports.
- [ ] Prohibit protected/sensitive traits from ranking features.
Acceptance: all match results explain evidence and limitations; no automatic rejection or hiring decision.

### M5 — Candidate CRM and Data Platform
- [x] Add initial SQLAlchemy 2.x canonical schema and Alembic migration for users/sessions, jobs, candidates, source observations, document metadata, outbox and legacy-import staging.
- [x] Add explicit shared engine/session factory and repository examples; PostgreSQL mode fails closed and does not silently fall back to SQLite.
- [x] Add lossless SQLite-to-PostgreSQL JSONB snapshot importer with dry-run default and idempotent apply mode.
- [x] Add MongoDB analysis-artifact repository restricted to versioned artifacts referencing canonical PostgreSQL entity IDs.
- [x] Add private S3-compatible object storage adapter with server-side encryption, checksum metadata and short-lived signed reads.
- [x] Expand canonical jobs/candidates schema to preserve legacy CRM fields and add an idempotent, conflict-safe migration utility with dry-run default.
- [x] Add authenticated PostgreSQL-backed canonical CRM read/create APIs; keep legacy SQLite endpoints isolated until full UI/workflow cutover.
- [ ] Migrate all workflow tables and module-local SQLite access domain-by-domain; existing pilot modules remain SQLite until parity tests pass.
- [ ] Provision a separate Recru Agent PostgreSQL instance and private object bucket after region, plan, expiry and cost review.
- [ ] Configure MongoDB service/credentials and cross-store outbox consumers/reconciliation.
- [ ] Complete backup/restore, retention/deletion and production integration tests.
Acceptance: every production domain uses the shared PostgreSQL repository layer; no production path silently falls back to local SQLite; cross-store failures recover without duplicate or lost records.

### M6 — Outreach
Existing: draft and manual communication workflow.
- [x] Add canonical consent/permission, suppression, outreach-message and event-ledger schema.
- [x] Add a fail-closed policy evaluator for permission basis/expiry, Do Not Contact, suppression, human approval, candidate-local quiet hours and rolling rate limits.
- [x] Wire permission, suppression, draft, submit, independent reviewer/admin approval and pre-queue policy checks into authenticated PostgreSQL API workflows; queue through an idempotent outbox.
- [ ] Add authorized email/messaging provider abstractions.
- [ ] Add channel/campaign approval modes, idempotent delivery jobs and reply tracking.
- [ ] Add template approval/versioning, audit events and provider sandbox tests.
Acceptance: every delivery passes explicit policy gates; opt-outs suppress future sends; retries cannot duplicate messages; provider failures remain visible.

### M7 — Screening
Existing: structured recruiter screening and candidate-confirmed answers.
- [x] Add canonical PostgreSQL screening sessions, evidence-backed answer records, audit events and authenticated API routes; require a confirmed job before screening.
- [x] Require candidate-confirmed evidence for critical screening facts and explicit Yes consent before completing a session.
- [ ] Add AI-generated JD-specific question sets with recruiter-editable templates.
- [ ] Add candidate-facing structured questionnaire/chat flow.
- [ ] Preserve candidate-stated answers separately from recruiter conclusions.
- [ ] Add transcript retention controls and consent.
- [ ] Flag inconsistencies without making legal determinations.
- [ ] Add screening completeness and sensitive-data minimization tests.
Acceptance: complete evidence-backed screening report; no automated immigration eligibility decision.

### M8 — Vendor/client submissions
Existing: submission workflow and consent/RTR checks.
- [x] Add canonical client records, client/job-specific candidate consent, qualification decisions, job-specific RTR evidence, submission records and event history.
- [x] Add authenticated submission draft/approval/manual-recording API; revalidate consent, screening, qualification and RTR at approval and handoff.
- [ ] Add vendor/client directory and relationship mapping.
- [ ] Add candidate/job/client-specific consent checks.
- [ ] Add RTR requirements and expiry validation.
- [ ] Add duplicate submission checks across end-client/vendor paths.
- [ ] Generate submission packages from approved facts only.
- [ ] Require authorized recruiter approval before external transmission.
- [ ] Add submission idempotency and audit.
Acceptance: no submission without required consent, RTR and approval; no duplicate active submission.

### M9 — Interviews
Existing: interview workflow and timezone support.
- [x] Add canonical PostgreSQL interview/event tables and authenticated schedule/list/detail/update/feedback APIs.
- [x] Add IANA timezone conversion, UTC storage, DST gap/overlap rejection and duplicate submission/round protection.
- [x] Add candidate confirmation, cancellation/reschedule states and evidence-backed interviewer feedback.
- [ ] Add Google/Microsoft calendar provider integration and webhook reconciliation.
- [ ] Add candidate/interviewer availability negotiation and reminders.
Acceptance: calendar events and recruiting records stay synchronized; duplicate invitations are prevented. [Current implementation](M9_INTERVIEWS.md).

### M10 — Placement
Existing: pipeline, offers and follow-up modules.
- [x] Add canonical PostgreSQL offer/placement records and event history.
- [x] Require completed Hire/Strong Hire interview outcome before offer creation.
- [x] Require explicit candidate acceptance evidence before Accepted; require accepted offer, actual joining timestamp and complete checklist before Joined.
- [x] Add validated offer/joining states, follow-up dates and recruiter notes.
- [ ] Add candidate e-signature, onboarding document and notification integrations.
- [ ] Add durable scheduled follow-up worker, escalation and vendor/client reconciliation.
Acceptance: placement is only recorded after required offer and joining conditions are confirmed. [Current implementation](M10_PLACEMENT.md).

### M11 — Analytics
- [x] Add reviewer/admin-only canonical recruiting funnel API using persisted jobs, candidates, source observations, screening, submissions, interviews and offers.
- [x] Add UTC date-range filtering, candidate-source and job-status breakdowns, and clearly qualified operational conversion ratios.
- [ ] Add job/vendor/source filter dimensions and downloadable reports.
- [ ] Add agent reliability, latency, cost and failure metrics.
- [ ] Add dashboard integration and PostgreSQL reconciliation/export tests.
Acceptance: dashboard totals reconcile with database facts and never use placeholder success metrics. [Current implementation](M11_ANALYTICS.md).

### M12 — Orchestration and production readiness
- [x] Add transactional outbox worker foundation with lease ownership, retry/backoff, stale-lease recovery, max-attempt dead-lettering and injected handler allowlist.
- [ ] Add LangGraph workflows with durable PostgreSQL checkpoints.
- [ ] Add Celery workers and Redis-compatible broker.
- [ ] Add scheduled and concurrent multi-JD execution.
- [ ] Add retry, timeout, cancellation, dead-letter and recovery behavior.
- [ ] Add approval queues and exception notifications.
- [ ] Add multi-tenant isolation only after schema and authorization review; until then, deploy per organization.
- [ ] Add load, security, backup/restore and end-to-end tests.
- [ ] Review Render Blueprint, service plans and monthly cost before provisioning.
- [ ] Obtain explicit production release approval.
Acceptance: all critical workflow scenarios pass on the production-like deployment; security, privacy, observability and recovery gates are signed off. [Current implementation](M12_ORCHESTRATION.md).

## Release sequence

- Foundation: M0–M1.
- Data and intelligence: M2–M5.
- Recruiting operations: M6–M9.
- Placement and autonomy: M10–M12.

Milestones can be developed in parallel only where their dependencies are satisfied. M0 and M5 are prerequisites for handling real candidate data or enabling multiple workers.
