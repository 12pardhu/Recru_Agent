# Calendar provider integration contract

## Implemented
- Provider-neutral contract for create/update, cancel and read.
- Stable SHA-256 idempotency keys scoped to interview, revision and action.
- Minimal calendar event payload builder with UTC normalization, duration validation and bounded text fields.
- Constant-time HMAC-SHA256 webhook signature verification helper.
- Provider timestamp validation; naive timestamps are rejected.
- No provider adapter, OAuth credential, webhook endpoint, event delivery or reminder worker is enabled by default.

## Required before enabling a provider
1. Approve the provider and exact OAuth scopes for the Recru Agent organization.
2. Store client secrets and refresh tokens in managed secrets, never in source control or event payloads.
3. Implement provider-specific token refresh, create/update/cancel and webhook subscription handlers.
4. Verify provider-specific signature format, timestamp/replay window and subscription ownership.
5. Persist provider event IDs and revision/idempotency keys in PostgreSQL.
6. Add sandbox contract tests for retries, duplicate delivery, cancellation, token expiry and webhook replay.
7. Obtain explicit approval before enabling any calendar write or candidate/interviewer invitation.

This module is an integration contract, not a connected calendar service.
