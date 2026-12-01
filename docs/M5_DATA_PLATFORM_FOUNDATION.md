# M5 — PostgreSQL, MongoDB and Private Document Storage Foundation

Branch: `feature/ultimate-cloud-foundation`  
Scope: additive foundation and migration rehearsal tooling. The existing pilot runtime is not switched over.

## Implemented

- SQLAlchemy 2.x shared engine/session factory with explicit backend selection.
- PostgreSQL URL normalization for Render's `postgres://` / `postgresql://` URLs.
- Fail-closed PostgreSQL mode: `RECRU_DATABASE_BACKEND=postgres` requires `DATABASE_URL`; it never silently falls back to SQLite.
- Alembic migration scaffold and initial canonical schema for users/sessions, jobs, candidates, source observations, document metadata, transactional outbox and lossless legacy-import staging.
- Small job/candidate/outbox repositories with idempotent outbox enqueue.
- SQLite snapshot importer. Dry-run is default; apply mode writes source rows as JSONB staging records and does not alter or delete the SQLite source.
- Private S3-compatible object-storage adapter with server-side encryption, no public ACL, bounded presigned downloads and explicit missing-configuration failure.
- MongoDB artifact store restricted to versioned AI-analysis collections that reference canonical PostgreSQL entity IDs.

## Critical cutover boundary

The existing FastAPI modules still contain module-local SQLite helpers and SQLite-specific SQL. They have **not** been switched to PostgreSQL. This is intentional: changing a shared connection string would break placeholder syntax, `lastrowid`, `PRAGMA`, and per-module initialization. M5 must continue domain-by-domain, with parity tests before each cutover. The live Render service remains on its previous branch and unchanged.

## Render resource findings

- The Recru Agent web service is a Free Python service in Oregon on `feature/multi-platform-sourcing`.
- The only existing Render Postgres resource found in the workspace is `talent-finder-db`, a separate Talent Finder database in Singapore on the Free plan. It must not be reused for Recru Agent.
- No Recru Agent Postgres instance or object-storage bucket is provisioned.
- No database or storage resource was created in this work. The free database's expiry and regional mismatch mean a separate Recru Agent database decision is needed; paid resources require a cost review and explicit approval.

## Migration rehearsal

1. Take a consistent SQLite backup while the source app is stopped or under a maintenance window.
2. Provision a separate isolated Recru Agent PostgreSQL database and set `DATABASE_URL` only in a non-production migration environment.
3. Run `alembic upgrade head`.
4. Run `python scripts/import_sqlite_snapshot.py --sqlite <backup-path>` for a read-only dry run.
5. Review table counts and sensitive-data handling, then add `--apply` to write a lossless JSONB snapshot into `legacy_import_rows`.
6. Verify row counts and SHA-256 checksums before writing domain-specific normalized importers.
7. Only after per-domain parity, backups, rollback and security tests pass should a domain be switched to PostgreSQL.

## Environment variables (not configured)

- `RECRU_DATABASE_BACKEND=postgres`
- `DATABASE_URL`
- `MONGODB_URI`, `MONGODB_DATABASE`
- `OBJECT_STORAGE_BUCKET`, `OBJECT_STORAGE_ENDPOINT`, `OBJECT_STORAGE_ACCESS_KEY`, `OBJECT_STORAGE_SECRET_KEY`, `OBJECT_STORAGE_REGION`, `OBJECT_STORAGE_SSE`

Do not store credentials in Git. Set them through Render's secret environment-variable controls after the resource plan is approved.


## Auth-domain schema parity — next migration slice

The canonical SQLAlchemy schema now also includes the legacy authentication support tables:
- `auth_login_attempts` (IP, success/failure, timestamp) for the existing login throttling window.
- `audit_events` (nullable user FK, username/role snapshot, method, path, status and timestamp) for security audit history.

The initial Alembic migration derives its tables from shared metadata, so these tables are included on a fresh database. CI now checks that the migration creates users, sessions, login-attempt and audit tables, and that those models can persist representative rows on a disposable SQLite database.

**Not yet cut over:** `auth.py` still uses its original SQLite connection helper. This change establishes schema parity only; it does not claim authentication is running on PostgreSQL. The next code change must introduce a tested repository-backed auth service and switch it only when a PostgreSQL integration test environment is available.
