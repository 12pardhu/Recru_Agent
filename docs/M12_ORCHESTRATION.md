# M12 — Orchestration and production-readiness foundation

## Implemented in this branch

- Transactional outbox schema extended with worker lease, owner, retry count, max attempts and error diagnostics.
- Alembic migration `0006_outbox_worker_leases`.
- Lease-based worker primitives in `workers/outbox.py`:
  - Claims only explicitly registered event types.
  - Uses row locking with `SKIP LOCKED` on databases that support it.
  - Recovers expired leases.
  - Enforces worker ownership before completion/failure.
  - Applies bounded exponential retry delay.
  - Moves exhausted events to a terminal failed/dead-letter state.
  - Exposes run counters for monitoring.
- Handlers are dependency-injected; no external provider handlers are registered by default.
- Tests cover successful processing, ignoring unsupported events and terminal failure after the configured attempt limit.

## Explicitly not enabled

- No email, LinkedIn, SMS, WhatsApp, calendar or client-submission provider is registered.
- No worker service, Redis/Valkey broker, scheduler or LangGraph checkpoint store is provisioned.
- The outbox worker is a code foundation, not a running background service.
- No autonomous recruiter decision, message or external action is enabled.

## Remaining gates

- Add provider adapters only after approved credentials, consent policy, provider sandbox tests and idempotency support.
- Add worker heartbeat/lease renewal for long-running handlers and operational pause/resume controls.
- Add scheduler, bounded concurrency, cancellation and operator-visible dead-letter replay.
- Add durable LangGraph checkpointing and workflow-level human approval interrupts.
- Run multi-worker PostgreSQL concurrency, recovery and production load tests.
- Complete backup/restore, retention/deletion, threat-model and release approval.
