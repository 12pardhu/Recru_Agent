# M5 — Canonical CRM migration and cutover notes

## What is now in the branch

- SQLAlchemy Job and Candidate models now include the fields required to preserve the current legacy SQLite CRM records.
- Alembic revision 0002_crm_legacy_parity adds missing columns to databases that already applied the first foundation revision. It is safe on fresh databases where the first metadata-based migration already created those columns.
- crm_api.py exposes authenticated PostgreSQL-backed endpoints:
  - GET/POST /api/v1/crm/jobs
  - GET/POST /api/v1/crm/candidates
- Candidate responses intentionally omit resume_text.
- Candidate creation enforces candidate-confirmed work authorization, C2C and engagement preference, LinkedIn evidence, duplicate email/profile checks, and URL validation.
- The legacy /api/jobs and /api/candidates routes remain on SQLite until the UI and dependent workflows have been migrated and parity-tested.

## Migration procedure (operator-run only)

1. Stop writes to the legacy app and take a verified backup of the SQLite file.
2. Provision and configure a separate Recru Agent database; do not point this script at another product's database.
3. Set RECRU_DATABASE_BACKEND=postgres and the Recru Agent DATABASE_URL.
4. Apply migrations: python -m alembic upgrade head.
5. Run a read-only dry run:
   python scripts/migrate_legacy_crm.py --sqlite /path/to/recru_agent.db
6. Review row counts and verify a backup/restore rehearsal before applying:
   python scripts/migrate_legacy_crm.py --sqlite /path/to/recru_agent.db --apply
7. Verify job/candidate counts, selected records, IDs, and application sequence behavior before enabling any production traffic.

## Safety properties and limitations

- Dry-run is the default; the source SQLite database is opened read-only.
- Apply preserves primary IDs and runs in one transaction.
- Identical existing rows are treated as already imported.
- A changed row with the same ID is a conflict; the whole transaction is rolled back instead of overwriting canonical data.
- PostgreSQL sequences are advanced after successful inserts.
- This script imports jobs and candidates only. Other legacy tables remain in snapshot staging or their existing SQLite modules.
- No real user database has been migrated. Only synthetic SQLite fixtures are used in tests.
- Resume text is preserved in the transitional candidate table for legacy parity; production document lifecycle still requires private object storage, malware scanning, retention and erasure controls.
