# Recru Agent — Existing SQLite Schema Inventory and PostgreSQL Migration Map

Assessment branch: `feature/ultimate-cloud-foundation`  
Source baseline: `feature/multi-platform-sourcing`  
Assessment date: 2026-12-01

## Summary

The inspected application currently creates and uses approximately 40 SQLite tables across the main FastAPI module and feature modules. Each module independently opens the same SQLite file using its own `sqlite3.connect` helper. This confirms that the PostgreSQL migration must begin with a shared persistence boundary rather than simply changing the connection string.

The table inventory below is based on `CREATE TABLE` declarations found in the inspected source files. It is an initial inventory, not yet a complete migration specification: columns, foreign-key relationships, indexes, constraints and runtime SQL patterns must be reviewed before writing Alembic migrations.

## Existing table inventory

| Current table | Source module | Proposed PostgreSQL ownership |
|---|---|---|
| jobs | main.py | jobs |
| candidates | main.py | candidates |
| approvals | main.py | recruiter_decisions / approvals |
| sourcing_tasks | main.py | sourcing_runs |
| sourcing_searches | main.py | sourcing_searches |
| sourcing_events | main.py | sourcing_events |
| app_users | auth.py | users |
| auth_sessions | auth.py | auth_sessions |
| auth_login_attempts | auth.py | auth_login_attempts |
| audit_events | auth.py | audit_events |
| jd_drafts | jd_intelligence.py | job_requirement_drafts |
| job_versions | jd_intelligence.py | job_requirement_versions |
| resume_drafts | resume_intelligence.py | resume_documents / resume_extractions |
| qualification_records | qualification.py | qualification_records |
| qualification_events | qualification.py | qualification_events |
| communication_templates | communications.py | communication_templates |
| communication_messages | communications.py | communication_messages |
| communication_events | communications.py | communication_events |
| candidate_contact_interactions | communications.py | candidate_contact_interactions |
| screening_sessions | screening.py | screening_sessions |
| screening_answers | screening.py | screening_answers |
| screening_events | screening.py | screening_events |
| candidate_rtr_records | screening.py | candidate_rtr_records |
| match_runs | advanced_matching.py | match_runs |
| match_results | advanced_matching.py | match_results |
| clients | submissions.py | client_organizations |
| client_submissions | submissions.py | client_submissions |
| submission_events | submissions.py | submission_events |
| interviews | interviews.py | interviews |
| interview_events | interviews.py | interview_events |
| recruitment_pipeline | pipeline.py | recruitment_pipeline |
| pipeline_events | pipeline.py | pipeline_events |
| candidate_offers | offers.py | candidate_offers |
| offer_events | offers.py | offer_events |
| recruiter_followups | followups.py | recruiter_followups |
| privacy_settings | privacy.py | privacy_settings |
| privacy_requests | privacy.py | privacy_requests |
| requirement_intakes | requirement_intake.py | requirement_intakes |
| platform_sourcing_searches | platform_sourcing.py | platform_sourcing_searches |

The productivity module currently derives reporting from existing workflow data and does not declare a separate table in the inspected source.

## Target PostgreSQL design

PostgreSQL is the sole authority for:
- canonical user, job, candidate, client and vendor IDs;
- candidate/job/client relationships;
- workflow status and state transitions;
- candidate consent, contact preferences and opt-outs;
- screening answers and RTR state;
- submissions, interviews, offers, joining and placements;
- agent task state, approvals and audit records;
- event outbox and integration idempotency keys.

### Recommended normalization and constraints

- Use UUID primary keys for new canonical records. During migration, preserve legacy integer IDs in explicit legacy ID columns or deterministic mapping tables.
- Add foreign keys for all candidate/job/client/vendor relationships.
- Add `created_at` and `updated_at` as `TIMESTAMPTZ`; retain source event timestamps.
- Convert structured JSON text columns to `JSONB) only where the payload is genuinely flexible and versioned.
- Use check constraints for finite workflow statuses and boolean flags.
- Add uniqueness constraints for normalized email/profile identity where business rules permit; do not assume email alone uniquely identifies a person.
- Add indexes for candidate lookup, job status, sourcing status, follow-up due dates, submissions, interviews and audit timelines.
- Keep raw source evidence and original document metadata separate from derived AI fields.
- Avoid storing unnecessary sensitive identifiers.

## MongoDB collections

MongoDB stores versioned, flexible analysis artifacts associated with canonical PostgreSQL IDs:

- `resume_extractions`
- `jd_extraction_runs`
- `candidate_skill_evidence`
- `screening_transcript_artifacts` (only when retention/consent policy permits)
- `source_observations`
- `match_explanations`
- `agent_execution_artifacts`

Every document includes:
- `_id`
- `schema_version`
- `postgres_entity_type`
- `postgres_entity_id`
- `created_at`
- `updated_at`
- `source_reference`
- `retention_class)

MongoDB must not become a second source of truth for candidate status, consent, submission status or placement status.

## Object storage

Store original PDF/DOCX/TXT files and generated attachments in private S3-compatible object storage. PostgreSQL stores the object key, owner, document type, size, checksum, retention state and access metadata. MongoDB may store extraction artifacts but not uncontrolled binary copies.

## Migration sequence

1. Inventory every table, column, index, query and SQLite-specific SQL expression.
2. Add SQLAlchemy 2.x models and Alembic migrations in a new persistence package.
3. Build isolated PostgreSQL integration tests using a disposable database.
4. Implement import/migration tooling from SQLite, with row counts and checksums.
5. Migrate one bounded domain at a time, beginning with users/auth and JD intake.
6. Add candidate/CRM and workflow domains.
7. Add MongoDB client and versioned document repositories.
8. Add transactional outbox, idempotent consumers and reconciliation.
9. Move uploaded files to private object storage and verify downloads/deletion.
10. Remove direct SQLite access only after all domain modules use repositories and regression tests pass.

## Critical compatibility checks

- SQLite uses `?` placeholders; PostgreSQL drivers use different parameter styles.
- SQLite `lastrowid` and `INSERT OR IGNORE` patterns need explicit replacements.
- SQLite `PRAGMA table_info` migrations must be replaced by Alembic.
- SQLite datetime strings must be normalized to timezone-aware values.
- SQLite foreign-key enforcement must not be assumed to have been enabled.
- JSON stored as TEXT must be validated before conversion to JSONB.
- Any generated IDs embedded in MongoDB documents or object keys must be mapped consistently.
- Authentication, privacy erasure and audit-log workflows require special migration tests.

## Completion criteria for M5

- All production domain modules use the shared PostgreSQL repository layer.
- Alembic migrations create the full schema from an empty database.
- SQLite-to-PostgreSQL migration preserves expected records and relationships.
- MongoDB documents reference canonical PostgreSQL IDs.
- Cross-store retries and reconciliation are tested.
- File uploads/downloads/deletion work through private object storage.
- Backup/restore and data-retention tests pass.
- No production code path silently falls back to local SQLite.
