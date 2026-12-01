# Recru Agent — Cloud Architecture Baseline

Status: Proposed implementation baseline  
Branch: `feature/ultimate-cloud-foundation`  
Existing application baseline: `feature/multi-platform-sourcing`

## Product decisions

- Product: Recru Agent.
- Scope: end-to-end US IT staffing / OPT recruiting workflow.
- Automation: autonomous workflow execution with policy-enforced human checkpoints.
- Candidate sources: LinkedIn, internal candidate database, authorized job portals, referrals, candidate-submitted resumes, and future authorized sources.
- Outreach: recruiter-approved and autonomous modes, configurable by channel/campaign.
- Deployment: cloud-first; existing Render service remains the pilot deployment until production gates pass.
- Data stores: PostgreSQL and MongoDB, with object storage for original binary files.

## System boundaries

### Frontend
- Next.js / React recruiter workspace.
- Dashboard, JDs, sourcing, candidate CRM, resume review, matching, outreach, screening, submissions, interviews, placement, analytics, agent monitor, settings.
- All state-changing operations call authenticated backend APIs.

### API and domain layer
- Python FastAPI.
- Authentication, authorization, validation, business rules, audit events.
- Versioned API contracts.
- No AI agent may bypass domain services or write directly to production tables.

### Orchestration
- LangGraph owns long-running recruiting workflow state, conditional transitions, approval checkpoints, retries and recovery.
- Celery workers execute asynchronous tasks such as document parsing, sourcing connector jobs, matching batches, notifications and scheduled follow-ups.
- Redis-compatible Key Value is the Celery broker/cache; it is not the source of truth.
- Durable orchestration checkpoints are stored in PostgreSQL.

### AI layer
- OpenAI API through a provider abstraction.
- Structured outputs validated against Pydantic schemas.
- Every extracted or inferred field records source evidence, confidence and review state.
- Unknown values remain Unknown.
- AI recommendations are advisory; no autonomous hiring/rejection decision.

## Data ownership

### PostgreSQL — canonical system of record
Owns:
- users, organizations and role assignments;
- jobs, requirement versions and approvals;
- canonical candidate identity and contact references;
- candidate-job relationships and match results;
- source provenance and sourcing tasks;
- candidate consent, communication preferences and opt-outs;
- screening sessions and candidate-confirmed answers;
- submissions, vendor/client relationships and RTR status;
- interviews, offers, onboarding and placements;
- workflow state references, approval events and audit logs;
- outbox/inbox events and integration idempotency keys.

Use relational constraints, foreign keys, migrations and transactions. Use pgvector only for approved embeddings that benefit from semantic retrieval.

### MongoDB — flexible document intelligence
Owns:
- structured extraction artifacts and versioned AI analysis documents;
- screening transcript artifacts where retention is approved;
- flexible source observations and connector payload subsets;
- model execution artifacts and explainability reports.

MongoDB documents reference canonical PostgreSQL IDs. Do not create competing candidate identities or competing workflow statuses in MongoDB.

### Object storage — binary originals
Store original resumes, JD uploads, consent/RTR evidence files and generated documents in private S3-compatible object storage. MongoDB stores metadata and object keys, not an uncontrolled duplicate copy of the binary. Use signed, short-lived download URLs and malware/file-type/size checks.

## Cross-store consistency

- PostgreSQL is the authority for canonical records and workflow status.
- Use a transactional outbox in PostgreSQL for events that must update MongoDB, object metadata or external integrations.
- Consumers must be idempotent and use stable event IDs.
- Retry transient failures with bounded exponential backoff; move exhausted messages to a dead-letter queue.
- Add a reconciliation job to detect missing/stale document projections.
- Never pretend a cross-store write succeeded until the downstream operation is confirmed.

## Agent responsibilities

1. JD Intelligence: extract structured job requirements with evidence and review states.
2. Candidate Sourcing: create and execute authorized source-specific discovery tasks.
3. Resume Intelligence: parse documents, retain source evidence and request human correction for uncertain fields.
4. Candidate Matching: explain requirement coverage and missing evidence; never make hiring decisions.
5. Outreach: prepare/send communications according to channel permission, consent, opt-out and rate-limit policies.
6. Screening: collect candidate-stated answers; never make legal immigration determinations.
7. Submission: prepare packages; require job/client-specific consent and configured recruiter approval before transmission.
8. Placement: track interview, offer, onboarding and joining milestones.

The central orchestrator owns state transitions. Agents call domain services and cannot independently mutate protected workflow state.

## Source connector contract

Each connector implements:
- capability and authorization declaration;
- supported search/filter fields;
- rate limits and retry policy;
- source URL and attribution;
- data fields collected and lawful-use notes;
- cursor/pagination handling;
- normalization into a common candidate observation schema;
- deletion/retention support where the provider permits it.

LinkedIn must use permitted APIs, approved partner access or recruiter-assisted search workflows. No credential sharing, session-cookie extraction, browser automation that bypasses controls, scraping or bulk profile harvesting. Open-to-Work is an observed signal, not proof of availability.

## Outreach modes

- `approval`: create a draft and wait for an authorized recruiter approval.
- `autonomous`: send only when the channel integration is authorized, candidate contact basis/consent is recorded, candidate has not opted out, the campaign policy and template are approved, and throttle/quiet-hour rules pass.
- Both modes write immutable audit events and an idempotency key.
- Opt-out suppresses future outbound contact across applicable channels.
- Submission, representation and client transmission retain explicit approval gates.

## Security and privacy

- Authentication is mandatory for all non-health API routes in production.
- Enforce role- and organization-scoped authorization on every route and file operation.
- Encrypt traffic and managed data stores; keep credentials in secret management only.
- Use least-privilege service accounts, key rotation and secure cookie/session settings.
- Audit privileged reads/writes and all outbound actions without logging passwords, tokens, resume contents or sensitive identifiers.
- Define retention, candidate access/deletion request handling, backup expiry and external-copy handling.
- Do not collect SSNs, passport numbers or unnecessary immigration identifiers.
- Use synthetic data in development and pilot environments.

## Deployment topology

Initial target on Render:
- frontend web service;
- FastAPI web service;
- Celery background worker;
- Render Key Value for broker/cache;
- managed PostgreSQL;
- MongoDB Atlas as separately managed external MongoDB;
- private S3-compatible object storage;
- monitoring, alerting and backup/restore jobs.

The existing single-service free deployment is a synthetic-data pilot only. Production topology, compute plans and paid resource creation require a reviewed cost/infrastructure plan before application.

## Non-goals

- No automated employment eligibility determination.
- No automated hiring/rejection decisions.
- No unauthorized scraping or platform account automation.
- No fabricated resume edits or candidate experience.
- No candidate/client submission without required consent and approval.
