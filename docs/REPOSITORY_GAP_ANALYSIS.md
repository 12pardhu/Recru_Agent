# Recru Agent — Repository and Deployment Gap Analysis

Assessment date: 2026-12-01  
Inspected repository: `12pardhu/Recru_Agent`  
Inspected code branch: `feature/multi-platform-sourcing`  
Existing Render service: `recru-agent`  
Render region/plan: Oregon / Free  
Render branch: `feature/multi-platform-sourcing`

## Executive summary

The repository is an existing Python/FastAPI recruiter-assist application with a substantial workflow prototype. It is not a blank project. Preserve the current implementation and migrate it incrementally.

The deployed service is a pilot, not production-ready. The code uses SQLite and local filesystem storage; the current branch also contains an authentication bypass in the FastAPI middleware. The existing README and safety documents explicitly restrict the deployment to synthetic test data.

## Verified existing capabilities

- FastAPI application and static recruiter dashboard.
- JD intake, deterministic requirement extraction, field evidence, review, confirmation and version snapshots.
- Resume upload and rule-based parsing for PDF/DOCX/TXT/MD.
- Candidate records and duplicate checks for email/profile URL.
- Recruiter-controlled sourcing plans and platform search links.
- Qualification and explainable matching modules.
- Communication drafts, contact history and do-not-contact handling.
- Screening, job/client-specific consent and RTR workflow records.
- Submission, interview, offer, placement and follow-up modules.
- Privacy workflows and application-level auth components.
- Pilot test suite, safe-use guidance and release checklist.
- GitHub Actions smoke workflow for compilation, import and route registration.

## Critical findings

### GAP-001 — Authentication bypass in deployed code
The middleware assigns every non-health API visitor a synthetic Pilot Recruiter identity and does not validate the session cookie. This bypasses the authentication functions imported from `auth.py`. Do not store real candidate/client data or expose operational workflows until this is corrected and tested.

Severity: Critical  
Required action: restore session validation and fail closed when auth is not configured; add API tests for unauthenticated, recruiter, reviewer and admin access.

### GAP-002 — SQLite used across modules
The main application and feature modules open the same local SQLite file independently. The Render deployment is on a Free service and uses local filesystem storage. This is not a durable multi-worker/cloud database architecture.

Severity: Critical  
Required action: introduce a central repository/data-access layer and migrations; migrate canonical relational data to managed PostgreSQL before enabling multiple workers.

### GAP-003 — Local filesystem used for uploaded documents
JD and resume originals are saved below the service data directory. Local service storage is not a durable shared object store across deploys/instances.

Severity: Critical  
Required action: private object storage, file validation, malware scanning, short-lived signed downloads, retention/deletion and backup policy.

### GAP-004 — No MongoDB or PostgreSQL integration
The current requirements list contains FastAPI, Uvicorn, multipart upload, PDF/DOCX parsers and timezone data. No PostgreSQL driver/ORM, MongoDB client, LangGraph, Celery, Redis client or OpenAI SDK is present in the inspected branch.

Severity: High  
Required action: add dependencies and integrations only alongside tests and configuration; PostgreSQL is the canonical store, MongoDB is the flexible document intelligence store.

### GAP-005 — Sourcing is recruiter-assisted, not automated ingestion
The platform sourcing module generates search URLs for LinkedIn, Dice, Indeed and Monster. It does not connect to source APIs or automatically import profiles. The existing README describes recruiter-reviewed manual capture. Referrals, internal records and uploaded resumes exist as intake paths, but all six requested sources are not yet unified behind a connector contract.

Severity: High  
Required action: implement connector interface and authorized adapters; retain assisted workflows where API access is unavailable or prohibited.

### GAP-006 — JD and resume intelligence are deterministic
JD and resume extraction use rule/keyword parsing. They are not connected to an LLM and scanned-document OCR is not included.

Severity: High  
Required action: preserve deterministic fallback, add optional structured LLM extraction with evidence/confidence and human review; add OCR only with secure document processing and tests.

### GAP-007 — Outreach is draft/manual
Existing communication documentation states that email/LinkedIn messages are not sent automatically. The user's target is configurable approved and autonomous outreach.

Severity: High  
Required action: add authorized channel integrations, campaign policy, consent/opt-out enforcement, idempotency, throttling and audit logs. Do not enable autonomous mode until controls pass.

### GAP-008 — Existing CI is smoke-only
GitHub Actions installs requirements, compiles modules, imports the app and checks route registration. It does not run the full pilot suite or meaningful automated API/DB tests. No workflow run was returned for the inspected deployed commit.

Severity: High  
Required action: add automated unit/integration/API tests, isolated test DBs, security checks and release gates. Treat manual test suite as a checklist, not proof of execution.

### GAP-009 — Single Render web service
The current Render service is a single free Python web service. No separate worker, managed PostgreSQL, Key Value or production object storage was found in the Render service inventory.

Severity: High  
Required action: propose a multi-service Blueprint and review compute/database/storage costs before provisioning.

### GAP-010 — Runtime observability not confirmed
The Render events query returned no events and the queried CPU/memory/request metrics were empty. Log retrieval was unavailable from the provider during this inspection (503). This is not evidence that the service is healthy or unhealthy.

Severity: Medium  
Required action: verify health endpoint and deploy state in the dashboard; configure structured application logs, error monitoring, alerts and health checks.

## Status after initial cloud-foundation work

- A separate branch, `feature/ultimate-cloud-foundation`, now contains fail-closed API session enforcement.
- Six automated authentication tests pass on commit `5e14ae6107ed5c07e1b9ee7de7c4409e367cf227`; Python compile and 100-route import checks also pass in GitHub Actions run #36.
- This fixes GAP-001 on the isolated development branch only. The existing Render service still deploys `feature/multi-platform-sourcing`, where the pilot authentication bypass remains. Do not enter real data or assume the live service is protected.

## Branch and deployment safety

- Existing Render service remains connected to `feature/multi-platform-sourcing`.
- New work is isolated on `feature/ultimate-cloud-foundation`.
- Do not change the live Render branch or deploy the new branch until security, storage, cost and release gates are reviewed.
- Do not merge to `main) until tests and review pass.

## Recommended implementation order

1. Establish secure production branch and restore authentication enforcement.
2. Add automated API/security tests and run existing pilot test cases with synthetic data.
3. Design PostgreSQL schema/migrations and repository abstraction.
4. Move canonical relational data from SQLite to PostgreSQL.
5. Add MongoDB document intelligence store and transactional outbox/reconciliation.
6. Move binary uploads to private object storage.
7. Implement unified source connector contracts and authorized adapters.
8. Add structured LLM extraction and evidence-grounded matching.
9. Add policy-controlled outreach integrations.
10. Complete screening, consent, RTR, submission and interview gates.
11. Add LangGraph orchestration, Celery workers and Redis-compatible queue.
12. Build multi-service cloud deployment, monitoring, backup/restore and production release review.

## Evidence limitations

This inspection used repository contents, branch metadata, Render service metadata, deploy history and available metrics/events. Render log retrieval returned a provider 503 and the metrics query returned no data points. No code was deployed or changed in the existing live Render service during this inspection.
