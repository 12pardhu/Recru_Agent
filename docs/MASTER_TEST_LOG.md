# Recru Agent — Master Test and Defect Log

Purpose: cumulative record of all test execution across M0–M12. Preserve historical failures after fixes.

## Status definitions

- PASS — executed and met expected result.
- FAIL — executed and did not meet expected result.
- NEEDS FIX — partially works or has a known defect.
- BLOCKED — cannot execute due to missing dependency/access.
- NOT RUN — planned but no execution evidence exists.

Severity:
- Critical — security/data loss/unauthorized external action/major workflow compromise.
- High — core workflow unusable or data integrity compromised.
- Medium — important feature defect with workaround.
- Low — cosmetic or minor usability issue.

## Current baseline

Assessment date: 2026-12-01  
Code baseline: `feature/multi-platform-sourcing` commit `1dc4243bd61e2ee0de784c015bdb193617f9608f`  
Working branch: `feature/ultimate-cloud-foundation`

No functional test execution is claimed by this document. The existing GitHub Actions workflow performs compile/import/route smoke checks only. The manual pilot suite is a test specification, not an executed test report.

## Confirmed baseline findings

| Test ID | Milestone | Test | Status | Severity | Finding |
|---|---|---|---|---|---|
| BASE-001 | M0 | API authentication enforcement | PASS (development branch only) | Critical | Session enforcement restored and six API security tests pass on commit `5e14ae6107ed5c07e1b9ee7de7c4409e367cf227`; live Render still runs the old pilot branch. |
| BASE-002 | M5 | Durable relational storage | NEEDS FIX | Critical | Application modules use local SQLite file. |
| BASE-003 | M3 | Durable document storage | NEEDS FIX | Critical | Uploaded files are stored on local service filesystem. |
| BASE-004 | M2 | All six sourcing channels | NEEDS FIX | High | Existing platform adapter supports LinkedIn, Dice, Indeed and Monster search links; no unified six-source connector system. |
| BASE-005 | M1/M3 | LLM extraction | NEEDS FIX | High | Existing extraction is deterministic/rule-based; no OpenAI client dependency in inspected requirements. |
| BASE-006 | M6 | Autonomous outreach | NEEDS FIX | High | Existing communication workflow is draft/manual; no outbound provider integration in inspected requirements. |
| BASE-007 | M12 | Background workers/orchestrator | NEEDS FIX | High | No Celery, Redis or LangGraph dependencies in inspected requirements. |
| BASE-008 | CI | Functional test execution | NEEDS FIX | High | CI currently compiles/imports and checks routes; it does not run the full functional test suite. |
| BASE-009 | Cloud | Multi-service production topology | NEEDS FIX | High | Render currently has one Free web service for Recru Agent. |
| BASE-010 | Observability | Render logs/metrics | BLOCKED | Medium | Log query returned provider 503; queried metrics returned no data points. |

## Execution log

Append rows; do not delete prior results.

| Test ID | Milestone | Environment / commit | Actual result | Status | Severity | Root cause | Fix | Retest |
|---|---|---|---|---|---|---|---|---|
| M0-CI-001 | M0 | Authentication regression suite + compile/import smoke | PASS | — | GitHub Actions run #42: 6 tests passed; Python compile passed; 100 routes registered; commit `a073a94b4797bab37e0a9f772fc1959836eadbde`. | — |\n| PH14-CI-001 | M1–M4 | JD preview, resume validation, explainable matching, source catalog; full pytest/compile/import/route suite | PASS | — | GitHub Actions run #68: 12 tests passed; Python compile passed; application import and Phase 1–4 route checks passed; commit `ae76d57e425fc8bafeb58bbc0a23b8c41f82d36d`. | — |
| M6-CI-001 | M5/M6 | Auth schema parity, outreach consent/suppression schema, fail-closed outreach policy (permission, DNC, human approval, quiet hours, rate limits), persistence and API regression suite | PASS | — | GitHub Actions run #124: 22 tests passed; compile passed; app import and route checks passed; commit `1f6803592aa7392167be0c95ee471b1c8a27d5da`. Policy tests are unit-level; persistent API wiring and provider sandbox tests remain NOT RUN. | — |\n| M5-CI-001 | M5 | SQLAlchemy models/repositories, Alembic migration, fail-closed backend selection, SQLite snapshot dry-run/importer, private storage adapter and Mongo artifact store | PASS | — | GitHub Actions run #110: 20 tests passed; Python compile passed; application import and route checks passed; commit `f2f454b87500f699b5a1abfa2cc14b6a19af1250`. Includes SQLite migration rehearsal and binary serialization tests. | — |

## Defect register

| Defect ID | Related test | Description | Severity | Owner | Fix commit | Retest status |
|---|---|---|---|---|---|---|
| DEF-001 | BASE-001 | Production API authentication was bypassed by public pilot middleware | Critical | Engineering | `96330d2ae96c71ec98a4d0281f1c81babe2ddc2c` | PASS on isolated development branch; live pilot remains on vulnerable baseline until separately released |
| DEF-002 | BASE-002 | SQLite/local filesystem cannot support intended durable multi-worker cloud deployment | Critical | Engineering | Pending | Not retested |
| DEF-003 | BASE-003 | Uploaded originals require durable private object storage | Critical | Engineering | Pending | Not retested |

## Test evidence rules

For each executed test record:
- exact test ID;
- branch and commit SHA;
- environment;
- synthetic fixture identifier (never real candidate details);
- expected result;
- actual result;
- status and severity;
- log/screenshot reference;
- defect ID if failed;
- fix commit and retest evidence.

Do not mark PASS based solely on successful compilation, route registration, a UI screenshot, or a mocked provider response.
\n| M6-CI-002 | M6 | Persistent outreach service, consent withdrawal precedence, reviewer/admin approval, idempotent outbox, authenticated API end-to-end flow, compile/import/route checks | PASS | — | GitHub Actions run #157: 28 tests passed; Python compile passed; application import and 114 routes verified; commit `572d554bf6a05343599a8559fd762114d8544b92`. Tests use disposable SQLite for ORM/API integration; live PostgreSQL and real provider sandbox remain NOT RUN. | — |\n
| M5-CI-002 | M5 | Canonical CRM API and jobs/candidates migration utility integration suite | FAIL | Medium | GitHub Actions run #179: 30 passed, 1 failed. The candidate-list test queried location=Texas while its synthetic candidate was Dallas, TX; the API correctly returned no match. This was a test-fixture mismatch, not a runtime defect. | Corrected fixture to query Dallas. |
| M5-CI-003 | M5 | Canonical CRM API, schema parity migration, dry-run/apply/idempotency/conflict handling, authenticated API integration, compile/import/route checks | PASS | — | GitHub Actions run #181: 31 tests passed; Python compile passed; application import and 116 routes verified; commit 123101096b065e634a69ba346b7cff4caa8c028c. Uses disposable SQLite for integration; real PostgreSQL migration rehearsal remains NOT RUN. | — |

| M7-CI-001 | M7 | Canonical screening models/migration, confirmed-job gate, evidence-backed answers, consent-gated completion, authenticated API flow, compile/import/route checks | PASS | — | GitHub Actions run #201: 32 tests passed; Python compile passed; application import succeeded and 121 routes registered; commit df0362771b1de3abda7e4d9471ae5638a89453b8. Synthetic disposable SQLite integration only; production PostgreSQL integration and candidate-facing portal remain NOT RUN. | — |

| M8-CI-001 | M8 | Canonical client consent, qualification, RTR, submission draft, independent approval, withdrawal recheck and manual handoff recording | PASS | — | GitHub Actions run #237: 33 tests passed; Python compile passed; application import succeeded and 130 routes registered; commit 22818b59af6aa6089ae302f7355161d3d58aa65f. Synthetic disposable SQLite integration only; live PostgreSQL and external client transmission are NOT RUN. | — |



| M9–M12-CI-001 | M9–M12 | Canonical interview scheduling (timezone/DST/duplicate rounds), feedback, offer acceptance evidence, onboarding/joining gates, funnel analytics and outbox worker completion/dead-letter | PASS | — | GitHub Actions run #304: 35 tests passed; Python compile passed; application import succeeded and 136 routes registered; commit ad83f73924948a99387863ed5b59d7fac28734ed. Synthetic disposable SQLite only; live PostgreSQL, calendar/provider sandbox and running worker service are NOT RUN. | — |

| M9–M12-CI-002 | M9–M12 | Retest canonical interview and placement workflows including candidate consent withdrawal/regrant before interview scheduling, DST handling, duplicate rounds, feedback, offer acceptance evidence, joining gates, analytics and outbox worker | PASS | — | GitHub Actions run #311: 35 tests passed; Python compile passed; application import succeeded and 136 routes registered; commit b3655613643f3a93d210ff7fc20116f8d017e8c7. Synthetic disposable SQLite only; live PostgreSQL, calendar/provider sandbox and running worker service are NOT RUN. | — |

| M10/M12-CI-003 | M10/M12 | Durable placement follow-up API, IANA timezone/DST validation, idempotent due-event enqueue, closed/future exclusion, one-shot scheduler CLI, full pytest/compile/import/route checks | PASS | — | GitHub Actions run #352: 50 tests passed; Python compile passed; application import succeeded and 139 routes registered; commit `cf62d3dbd4932efaaa08a7c35763261922ceb36d`. Disposable SQLite only; live PostgreSQL concurrency and deployed scheduler/worker remain NOT RUN. | — |

| M12-CI-004 | M12 | Admin-only outbox overview/event listing, payload omission, controlled dead-letter retry, unsafe lease duration rejection, full pytest/compile/import/route checks | PASS | — | GitHub Actions run #367: 53 tests passed; Python compile passed; application import succeeded and 142 routes registered; commit `e1080682b13a4001d4439f883e2341b370a13eba`. Disposable SQLite only; PostgreSQL multi-worker/lease contention and live service deployment remain NOT RUN. | — |


| M12-CI-005 | M12 | Outbox worker lease renewal ownership checks, duration validation, complete pytest/compile/import/route smoke suite | PASS | — | GitHub Actions run #377: 55 tests passed; Python compile passed; application import succeeded and 142 routes registered; commit `0ac1baae3100ba9bd9f7f028a281f434191be366`. Disposable SQLite only; live PostgreSQL lease contention, automatic heartbeat wiring, and deployed worker remain NOT RUN. | — |
