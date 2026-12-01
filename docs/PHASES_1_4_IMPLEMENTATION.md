# Recru Agent — Phase 1–4 Implementation Record

Branch: `feature/ultimate-cloud-foundation`  
Status: Core backend service slices implemented; external-provider and production infrastructure gates remain.

## M1 — JD intelligence

Implemented:
- Existing JD upload/paste, deterministic extraction, evidence, quality review, recruiter edits, confirmation and version history.
- New `POST /api/v1/jd/preview` response with schema version `jd-v1`, deterministic fields, per-field evidence snippets, confidence and explicit review-required status.
- Optional LLM advisory extraction is guarded by both `OPENAI_API_KEY` and `RECRU_ENABLE_LLM_EXTRACTION=true`. Install the optional SDK set with `pip install -r requirements-llm.txt`. It cannot replace deterministic evidence or recruiter confirmation.
- Deterministic fallback remains available when the provider is not configured or fails.

Not yet production-complete:
- The OpenAI SDK/key/model have not been provisioned or tested against a live provider.
- Golden-set evaluation on a representative, permission-cleared JD corpus remains required.

## M2 — Candidate sourcing

Implemented:
- Source catalog for LinkedIn, Dice, Indeed, Monster, internal database, recruiter referrals, resume submissions and other job portals.
- `POST /api/v1/sourcing/assisted-plan` builds role/skill/location search plans for external platforms.
- `POST /api/v1/sourcing/internal/search` searches the existing candidate database after a job has been recruiter-confirmed.
- `POST /api/v1/sourcing/observations` captures source URL, observed evidence, source attribution, freshness and duplicate fingerprints.
- External platforms remain recruiter-assisted. No scraping, session-cookie extraction or access-control bypass is implemented.

Not yet production-complete:
- No approved provider/partner API credentials are connected; external profiles are not auto-imported.
- Provider-specific quotas, pagination, connector health probes and scheduled synchronization remain gated on provider agreements and credentials.
- Identity collisions are flagged; records are not automatically merged.

## M3 — Resume intelligence

Implemented:
- Existing PDF, DOCX, TXT and MD parsing and recruiter-review draft workflow.
- Upload now checks allowed extension, maximum 15 MB size and basic file signature consistency before parsing.
- New `POST /api/v1/resumes/validate` exposes validation metadata and SHA-256 fingerprint.
- Existing parsed fields and recruiter edits retain evidence/status metadata.

Not yet production-complete:
- Malware scanner is not configured; validation explicitly reports `validated_pending_malware_scan`.
- OCR adapter/provider is not configured for scanned PDFs.
- Uploaded originals still use the pilot local filesystem; private object storage and signed URLs are part of M5.
- Resume deletion/retention needs end-to-end tests against the final storage backend.

## M4 — Candidate matching

Implemented:
- Existing recruiter-reviewed matching workflow retained.
- New `POST /api/v1/matching/explain` uses configurable non-negative weights, skill aliases, experience/location evidence and candidate-confirmed work authorization/employment preference.
- Protected/sensitive traits are rejected as input features.
- Missing evidence is exposed; every result requires recruiter review and explicitly disallows automatic rejection.
- `POST /api/v1/matching/feedback` stores recruiter feedback for evaluation only; it does not train or silently alter ranking.

Not yet production-complete:
- Recruiter feedback needs a consented, representative evaluation dataset and precision/recall reporting.
- Weight configuration is request-level in this service slice; a job-scoped, persisted, versioned configuration UI remains future work.
- Independent fairness and job-relatedness review is required before production use.

## API summary

| Capability | Endpoint |
|---|---|
| JD preview | `POST /api/v1/jd/preview` |
| Source catalog | `GET /api/v1/sourcing/connectors` |
| External assisted search plan | `POST /api/v1/sourcing/assisted-plan` |
| Internal candidate search | `POST /api/v1/sourcing/internal/search` |
| Source observation capture | `POST /api/v1/sourcing/observations` |
| Resume file validation | `POST /api/v1/resumes/validate` |
| Explainable match | `POST /api/v1/matching/explain` |
| Recruiter feedback | `POST /api/v1/matching/feedback` |

All new endpoints are protected by the existing API session middleware. Continue using synthetic data until M5 persistence, private file storage, malware scanning, access controls and production release gates are complete.
