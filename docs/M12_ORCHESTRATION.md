# M12 — Orchestration and production-readiness foundation

## Implemented in this branch

- Transactional outbox schema extended with worker lease, owner, retry count, max attempts and error diagnostics.
- Alembic migration `0006_outbox_worker_leases`.
- Lease-based worker primitives in `workers/outbox.py`:
  - Claims only explicitly registered event types.
  - Uses row locking with `SKIP LOCKED` on databases that support it.
  - Recovers expired leases.
  - Enforces worker ownership before completion/failure.\n  - Exposes `renew_lease()` so long-running handlers can extend their own lease between bounded work units; a different worker cannot renew it.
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
- Wire periodic heartbeat calls into each long-running handler and add operational pause/resume controls. The current `renew_lease()` primitive is opt-in and does not run a background heartbeat automatically.
- Add scheduler, bounded concurrency, cancellation and operator-visible dead-letter replay.
- Add durable LangGraph checkpointing and workflow-level human approval interrupts.
- Run multi-worker PostgreSQL concurrency, recovery and production load tests.
- Complete backup/restore, retention/deletion, threat-model and release approval.

## Placement follow-up scheduling foundation

- Added durable placement follow-up records and an IANA-timezone-aware API.
- `enqueue_due_followups()` is the scheduler callable: it selects due open records under row locks and atomically creates one internal outbox event per follow-up.
- Unique idempotency keys and the follow-up's outbox reference prevent duplicate enqueue on repeated runs.
- The outbox event has no candidate contact data and has no default handler, so enqueueing cannot send a message.
- A real scheduled service, worker deployment, operator controls and provider integration are still not configured.

- Added one-shot command `python -m workers.placement_followup_scheduler` for a future Render Cron or approved scheduler. It emits JSON counters and exits non-zero on database/scheduler errors. Configure `RECRU_DATABASE_BACKEND=postgres` and `DATABASE_URL` through managed secrets; never put credentials in command arguments or repository files.
- Deployment schedule, Render Cron resource and live PostgreSQL execution remain intentionally unconfigured pending infrastructure approval.

## Admin outbox operations (added)

- Admin-only monitoring endpoints:
  - `GET /api/v1/operations/outbox/overview` — status counts, oldest pending timestamp and expired leases over five minutes.
  - `GET /api/v1/operations/outbox/events` — bounded status/event-type filtered event list.
  - `POST /api/v1/operations/outbox/events/{event_id}/retry` — manually requeue only terminal failed events, with an operator reason and bounded additional attempts.
- Event payloads are deliberately omitted from the operations API to reduce accidental exposure of candidate/business data.
- Retry retains the prior attempt count and error history, increases the maximum attempts by an operator-selected bounded amount, and makes the event available for internal processing. It never invokes a provider.
- Monitoring and retry are admin-only; anonymous access is rejected. Provider handlers remain explicitly injected and empty by default.
- A live worker service, alert delivery, heartbeat/lease renewal for long handlers, PostgreSQL multi-worker contention testing, and production scheduling are still release gates.
