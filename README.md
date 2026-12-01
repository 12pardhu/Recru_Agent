# Recru Agent

Recru Agent is an AI-assisted US IT recruiting workflow platform. The current development work is isolated from the live synthetic-data pilot.

## Phase 1–4 implementation

- [Phase 1–4 Implementation Record](docs/PHASES_1_4_IMPLEMENTATION.md)
- JD intelligence, source catalog and compliant assisted sourcing, internal candidate search, resume validation, explainable matching and recruiter feedback APIs.

## M5 data platform foundation

- [M5 PostgreSQL, MongoDB and private storage implementation](docs/M5_DATA_PLATFORM_FOUNDATION.md)
- SQLAlchemy/Alembic schema, repository layer, lossless SQLite snapshot importer, MongoDB analysis-artifact store and private S3-compatible object adapter.
- Existing workflow modules remain on pilot SQLite until domain-by-domain migration and parity testing are complete.

## Cloud architecture and delivery controls

- [Cloud Architecture](docs/CLOUD_ARCHITECTURE.md)
- [Repository Gap Analysis](docs/REPOSITORY_GAP_ANALYSIS.md)
- [Database Schema Inventory](docs/DATABASE_SCHEMA_INVENTORY.md)
- [Implementation Roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Master Test Log](docs/MASTER_TEST_LOG.md)
- [Production Release Gates](docs/PRODUCTION_RELEASE_GATES.md)

## Deployment boundary

Development branch: `feature/ultimate-cloud-foundation`. The existing Render service remains on the previous pilot branch. Do not use the live pilot for real candidate or confidential client data until authentication, durable storage, private document handling, provider integrations, privacy and production release gates are independently validated and approved.
