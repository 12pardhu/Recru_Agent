"""Phase 1–4 service layer: evidence-first JD, sourcing, resume and matching APIs.

This layer is additive to the pilot modules. It deliberately does not scrape sites,
make employment decisions, or send candidate communications.
"""
import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

ROOT = Path(__file__).parent
DATA = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / "recru_agent.db"
router = APIRouter(prefix="/api/v1", tags=["Phase 1–4 Intelligence"])

SOURCES = {
    "linkedin": {"label": "LinkedIn", "mode": "assisted_search", "policy": "Use recruiter-authorized UI or approved partner/API access only; no scraping."},
    "dice": {"label": "Dice", "mode": "assisted_search", "policy": "Use the provider's permitted search interface or approved API."},
    "indeed": {"label": "Indeed", "mode": "assisted_search", "policy": "Use the provider's permitted search interface or approved API."},
    "monster": {"label": "Monster", "mode": "assisted_search", "policy": "Use the provider's permitted search interface or approved API."},
    "internal": {"label": "Internal database", "mode": "internal_query", "policy": "Query only records the organization is authorized to use."},
    "referral": {"label": "Recruiter referrals", "mode": "manual_intake", "policy": "Record referrer and candidate permission/provenance."},
    "resume_submission": {"label": "Resume submissions", "mode": "manual_intake", "policy": "Use only candidate-submitted or authorized resumes."},
    "job_portal": {"label": "Other job portals", "mode": "assisted_search", "policy": "Enable only after provider terms and access method are reviewed."},
}

SKILL_ALIASES = {
    "springboot": "spring boot", "spring framework": "spring boot",
    "restful": "rest api", "restapi": "rest api", "postgres": "postgresql",
    "k8s": "kubernetes", "amazon web services": "aws", "ml": "machine learning",
    "gen ai": "genai", "node": "node.js",
}
PROTECTED_FEATURES = {
    "race", "ethnicity", "religion", "sex", "gender", "sexual_orientation",
    "age", "disability", "nationality", "citizenship", "marital_status",
    "pregnancy", "political_affiliation",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sourcing_observations (
          id TEXT PRIMARY KEY, source_key TEXT NOT NULL, external_id TEXT DEFAULT '',
          candidate_name TEXT DEFAULT '', profile_url TEXT DEFAULT '', observed_at TEXT NOT NULL,
          source_updated_at TEXT DEFAULT '', evidence TEXT NOT NULL, consent_basis TEXT DEFAULT '',
          fingerprint TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(source_key,fingerprint)
        );
        CREATE INDEX IF NOT EXISTS idx_sourcing_observations_source ON sourcing_observations(source_key,observed_at);
        CREATE TABLE IF NOT EXISTS phase_match_feedback (
          id TEXT PRIMARY KEY, job_id INTEGER NOT NULL, candidate_id INTEGER NOT NULL,
          algorithm_version TEXT NOT NULL, score REAL NOT NULL, recruiter_decision TEXT NOT NULL,
          notes TEXT DEFAULT '', created_at TEXT NOT NULL
        );
        """)
init()


class JDPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jd_text: str = Field(min_length=30, max_length=100000)
    use_llm: bool = False


class SourceObservationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_key: str
    candidate_name: str = ""
    profile_url: str = ""
    external_id: str = ""
    source_updated_at: str = ""
    evidence: str = Field(min_length=8, max_length=4000)
    consent_basis: str = ""


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job: dict[str, Any]
    candidate: dict[str, Any]
    weights: dict[str, float] = Field(default_factory=lambda: {
        "mandatory_skills": 40, "experience": 15, "location": 10,
        "work_authorization": 15, "employment_type": 10,
        "preferred_skills": 5, "candidate_availability": 5,
    })


def _skill_key(value: str) -> str:
    key = re.sub(r"\s+", " ", str(value).lower().replace("_", " ").strip())
    return SKILL_ALIASES.get(key.replace(" ", ""), SKILL_ALIASES.get(key, key))


def _tokens(value) -> list[str]:
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [x.strip() for x in re.split(r"[,;\n|]", str(value or "")) if x.strip()]


def _evidence_for(text: str, term: str) -> list[dict]:
    found = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if re.search(re.escape(term), line, re.I):
            found.append({"line": line_no, "text": line.strip()[:500]})
            if len(found) == 3:
                break
    return found


def jd_preview(jd_text: str, use_llm: bool = False) -> dict:
    # Deterministic parser is always available and retained as a safe fallback.
    from jd_intelligence import analyze
    parsed = analyze(jd_text)
    fields = parsed.get("fields", parsed)
    evidence = {}
    for key, value in fields.items():
        terms = value if isinstance(value, list) else ([value] if value not in (None, "", 0) else [])
        snippets = []
        for term in terms:
            if isinstance(term, (str, int, float)):
                snippets.extend(_evidence_for(jd_text, str(term)))
        evidence[key] = {
            "value": value,
            "status": "evidence_found" if snippets else ("unknown" if value in (None, "", [], 0) else "needs_review"),
            "evidence": snippets[:5],
            "confidence": 0.85 if snippets else 0.0,
        }
    provider = "deterministic"
    warning = None
    if use_llm and os.getenv("OPENAI_API_KEY") and os.getenv("RECRU_ENABLE_LLM_EXTRACTION", "false").lower() == "true":
        try:
            from openai import OpenAI
            # LLM output is advisory only. It cannot overwrite the deterministic
            # evidence-backed fields until a human confirms them.
            client = OpenAI()
            response = client.chat.completions.create(
                model=os.getenv("RECRU_EXTRACTION_MODEL", "gpt-4.1-mini"),
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "Extract only facts explicitly stated in the job description. Use null for unknown. Return JSON with title, domain, locations, min_experience, relevant_experience, mandatory_skills, preferred_skills, work_authorization, employment_type, work_arrangement, responsibilities. Do not infer protected traits or legal eligibility."},
                    {"role": "user", "content": jd_text},
                ],
                temperature=0,
            )
            advisory = json.loads(response.choices[0].message.content or "{}")
            provider = "deterministic_plus_llm_advisory"
            return {"schema_version": "jd-v1", "provider": provider, "deterministic": fields,
                    "advisory": advisory, "evidence": evidence,
                    "review_required": True, "warning": "LLM suggestions are unconfirmed and must not replace source evidence."}
        except Exception as exc:
            warning = "LLM extraction unavailable; deterministic extraction returned. " + type(exc).__name__
    return {"schema_version": "jd-v1", "provider": provider, "fields": fields,
            "evidence": evidence, "review_required": True, "warning": warning}


def validate_resume_payload(filename: str, raw: bytes, max_bytes: int = 15 * 1024 * 1024) -> dict:
    ext = Path(filename or "").suffix.lower()
    if len(raw) > max_bytes:
        raise ValueError("File exceeds the 15 MB upload limit.")
    signatures = {
        ".pdf": raw.startswith(b"%PDF-"),
        ".docx": raw.startswith(b"PK\x03\x04"),
        ".txt": True,
        ".md": True,
    }
    if ext not in signatures:
        raise ValueError("Supported formats: PDF, DOCX, TXT and MD.")
    if not signatures[ext]:
        raise ValueError("File extension does not match the file signature.")
    if ext in (".txt", ".md"):
        try:
            raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Text files must be valid UTF-8.") from exc
    return {"filename": Path(filename).name, "extension": ext, "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(), "status": "validated_pending_malware_scan",
            "malware_scan": "not_configured", "ocr": "not_configured"}


def match_explain(job: dict, candidate: dict, weights: dict[str, float]) -> dict:
    unknown = set(weights) - {
        "mandatory_skills", "experience", "location", "work_authorization",
        "employment_type", "preferred_skills", "candidate_availability",
    }
    if unknown:
        raise ValueError("Unsupported matching criteria: " + ", ".join(sorted(unknown)))
    if any(float(v) < 0 for v in weights.values()) or sum(float(v) for v in weights.values()) <= 0:
        raise ValueError("Weights must be non-negative and have a positive total.")
    job = {str(k).lower(): v for k, v in job.items()}
    candidate = {str(k).lower(): v for k, v in candidate.items()}
    forbidden = PROTECTED_FEATURES.intersection(job) | PROTECTED_FEATURES.intersection(candidate)
    if forbidden:
        raise ValueError("Protected or sensitive traits cannot be matching inputs.")
    criteria = []
    def add(key, points, detail, mandatory=False):
        weight = float(weights.get(key, 0))
        criteria.append({"criterion": key, "weight": weight, "points": round(points, 3),
                         "evidence": detail, "mandatory_gap": bool(mandatory and points < weight)})

    required = _tokens(job.get("skills") or job.get("mandatory_skills"))
    cskills = {_skill_key(x) for x in _tokens(candidate.get("skills"))}
    matched = [x for x in required if _skill_key(x) in cskills]
    missing = [x for x in required if _skill_key(x) not in cskills]
    w = float(weights.get("mandatory_skills", 0))
    add("mandatory_skills", w * len(matched) / len(required) if required else 0,
        {"matched": matched, "missing_from_record": missing, "note": "Record presence is not proof of proficiency."}, bool(required))

    exp_required = job.get("min_experience")
    exp_actual = candidate.get("experience")
    w = float(weights.get("experience", 0))
    exp_points = w * min(1, float(exp_actual) / float(exp_required)) if exp_required and exp_actual is not None else 0
    add("experience", exp_points, {"required_years": exp_required, "recorded_years": exp_actual,
        "note": "Verify employment dates and relevant experience."}, bool(exp_required and exp_actual is not None and float(exp_actual) < float(exp_required)))

    w = float(weights.get("location", 0))
    job_locs = _tokens(job.get("location") or job.get("locations"))
    cand_loc = str(candidate.get("location") or "")
    location_match = any(re.sub(r"[^a-z0-9]", "", x.lower()) in re.sub(r"[^a-z0-9]", "", cand_loc.lower()) for x in job_locs) if cand_loc else False
    add("location", w if location_match else 0, {"job_locations": job_locs, "candidate_location": cand_loc or "Unknown", "requires_confirmation": True})

    w = float(weights.get("work_authorization", 0))
    auth = str(candidate.get("work_auth") or "Unknown")
    auth_confirmed = candidate.get("work_auth_confirmed") == "Candidate confirmed"
    required_auth = _tokens(job.get("work_auth"))
    auth_match = auth_confirmed and (not required_auth or auth.lower() in [x.lower() for x in required_auth] or (auth.lower() == "stem opt" and "opt" in [x.lower() for x in required_auth]))
    add("work_authorization", w if auth_match else 0, {"required": required_auth, "candidate": auth if auth_confirmed else "Unknown/unconfirmed", "note": "Requires candidate confirmation."})

    w = float(weights.get("employment_type", 0))
    pref = str(candidate.get("employment_preference") or "Unknown")
    pref_ok = candidate.get("employment_preference_confirmed") == "Candidate confirmed"
    job_types = [x.lower() for x in _tokens(job.get("employment_type"))]
    add("employment_type", w if pref_ok and (not job_types or pref.lower() in job_types or pref.lower() == "both") else 0,
        {"required": job_types, "candidate": pref if pref_ok else "Unknown/unconfirmed"})

    preferred = _tokens(job.get("preferred_skills"))
    pref_match = [x for x in preferred if _skill_key(x) in cskills]
    w = float(weights.get("preferred_skills", 0))
    add("preferred_skills", w * len(pref_match) / len(preferred) if preferred else 0,
        {"matched": pref_match, "total": len(preferred), "not_mandatory": True})

    availability = str(candidate.get("availability_signal") or "Unknown")
    availability_points = {"Actively looking": 1, "Interested": .7, "Not looking": 0}.get(availability, 0)
    w = float(weights.get("candidate_availability", 0))
    add("candidate_availability", w * availability_points, {"candidate_reported_signal": availability,
        "note": "Open-to-work profile badges are not treated as candidate confirmation."})

    total = sum(float(x) for x in weights.values())
    score = round(sum(x["points"] for x in criteria) / total * 100, 1)
    return {"algorithm_version": "evidence-match-v2", "score": score,
            "criteria": criteria, "matched_mandatory_skills": matched,
            "missing_mandatory_skills": missing,
            "mandatory_gaps": [x["criterion"] for x in criteria if x["mandatory_gap"]],
            "review_required": True, "automatic_rejection": False,
            "notice": "A ranking aid only. Missing information is not proof of lack of qualification; recruiter review is required."}


@router.post("/jd/preview")
def preview_jd(payload: JDPreviewRequest):
    return jd_preview(payload.jd_text, payload.use_llm)


class AssistedPlanIn(BaseModel):
    job_id: int
    source_keys: list[str] = Field(default_factory=lambda: ["linkedin", "dice", "indeed", "monster"])
    limit_per_source: int = Field(default=10, ge=1, le=50)


@router.post("/sourcing/internal/search")
def search_internal_candidates(payload: dict):
    job_id = int(payload.get("job_id", 0))
    limit = max(1, min(int(payload.get("limit", 50)), 100))
    with connect() as c:
        job = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "Job requirement not found.")
        confirmed = c.execute("SELECT id FROM job_versions WHERE job_id=? LIMIT 1", (job_id,)).fetchone()
        if not confirmed:
            raise HTTPException(409, "Confirm the job requirement before internal sourcing.")
        candidates = [dict(row) for row in c.execute("SELECT * FROM candidates ORDER BY id DESC LIMIT 1000").fetchall()]
    required = {_skill_key(x) for x in _tokens(job["skills"])}
    locations = _tokens(job["location"])
    results = []
    for candidate in candidates:
        skills = {_skill_key(x) for x in _tokens(candidate.get("skills"))}
        overlap = sorted(required & skills)
        location = str(candidate.get("location") or "")
        location_match = not locations or any(re.sub(r"[^a-z0-9]", "", x.lower()) in re.sub(r"[^a-z0-9]", "", location.lower()) for x in locations)
        if required and not overlap:
            continue
        if not location_match:
            continue
        results.append({"candidate_id": candidate["id"], "name": candidate["name"],
                        "location": location, "matched_skills": overlap,
                        "missing_skills": sorted(required - skills),
                        "source_type": candidate.get("source_type", "Internal"),
                        "source_url": candidate.get("source_url", ""),
                        "review_required": True})
        if len(results) >= limit:
            break
    return {"job_id": job_id, "source": "internal_database",
            "result_count": len(results), "results": results,
            "notice": "Internal search is a discovery aid; confirm candidate interest, availability and all qualifications directly."}


@router.post("/sourcing/assisted-plan")
def create_assisted_plan(payload: AssistedPlanIn):
    with connect() as c:
        job = c.execute("SELECT * FROM jobs WHERE id=?", (payload.job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "Job requirement not found.")
        if not c.execute("SELECT id FROM job_versions WHERE job_id=? LIMIT 1", (payload.job_id,)).fetchone():
            raise HTTPException(409, "Confirm the job requirement before sourcing.")
    unknown = sorted(set(payload.source_keys) - set(SOURCES))
    if unknown:
        raise HTTPException(400, "Unknown sources: " + ", ".join(unknown))
    role = str(job["title"] or "")
    skills = ", ".join(_tokens(job["skills"])[:6])
    locations = _tokens(job["location"]) or [""]
    plans = []
    for source_key in payload.source_keys:
        source = SOURCES[source_key]
        for location in locations:
            query = " ".join(x for x in (role, skills, location, "open to work") if x)
            q, loc = quote_plus(query), quote_plus(location)
            urls = {
                "linkedin": "https://www.linkedin.com/search/results/people/?keywords=" + q,
                "dice": "https://www.dice.com/jobs?q=" + q + ("&location=" + loc if loc else ""),
                "indeed": "https://www.indeed.com/jobs?q=" + q + ("&l=" + loc if loc else ""),
                "monster": "https://www.monster.com/jobs/search/?q=" + q + ("&where=" + loc if loc else ""),
            }
            plans.append({"source_key": source_key, "source": source["label"],
                          "mode": source["mode"], "location": location or "All locations",
                          "query": query, "url": urls.get(source_key),
                          "limit_per_source": payload.limit_per_source,
                          "policy": source["policy"]})
    return {"job_id": payload.job_id, "plans": plans,
            "notice": "External profiles are not scraped or imported. Recruiter must use an authorized platform account and record reviewed evidence."}


@router.get("/sourcing/connectors")
def list_connectors():
    return {"connectors": [{"key": k, **v, "enabled": k in {"linkedin", "dice", "indeed", "monster", "internal", "referral", "resume_submission"}} for k, v in SOURCES.items()],
            "notice": "Search links and manual intake only unless an approved provider integration is configured."}


@router.post("/sourcing/observations")
def create_observation(payload: SourceObservationIn):
    if payload.source_key not in SOURCES:
        raise HTTPException(400, "Unknown sourcing source.")
    if payload.source_key in {"linkedin", "dice", "indeed", "monster", "job_portal"} and not payload.profile_url:
        raise HTTPException(400, "A source/profile URL is required for portal-sourced observations.")
    if payload.profile_url and not payload.profile_url.startswith(("https://", "http://")):
        raise HTTPException(400, "Profile URL must be HTTP or HTTPS.")
    fingerprint = hashlib.sha256((payload.source_key + "|" + payload.external_id + "|" + payload.profile_url.lower() + "|" + payload.candidate_name.lower()).encode()).hexdigest()
    observation_id = str(uuid.uuid4())
    try:
        with connect() as c:
            c.execute("""INSERT INTO sourcing_observations
              (id,source_key,external_id,candidate_name,profile_url,observed_at,source_updated_at,evidence,consent_basis,fingerprint,created_at)
              VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
              (observation_id, payload.source_key, payload.external_id, payload.candidate_name,
               payload.profile_url, now(), payload.source_updated_at, payload.evidence,
               payload.consent_basis, fingerprint, now()))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Duplicate source observation. Review the existing candidate/source record.")
    return {"id": observation_id, "source_key": payload.source_key, "fingerprint": fingerprint,
            "status": "captured_for_recruiter_review", "identity_resolution": "not_automatically_merged"}


@router.post("/resumes/validate")
def validate_resume(payload: dict):
    import base64
    filename = str(payload.get("filename", ""))
    encoded = payload.get("content_base64")
    if not encoded:
        raise HTTPException(400, "content_base64 is required.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        result = validate_resume_payload(filename, raw)
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return result


@router.post("/matching/explain")
def explain_match(payload: MatchRequest):
    try:
        return match_explain(payload.job, payload.candidate, payload.weights)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/matching/feedback")
def record_match_feedback(payload: dict):
    required = {"job_id", "candidate_id", "score", "recruiter_decision"}
    if not required.issubset(payload):
        raise HTTPException(400, "job_id, candidate_id, score and recruiter_decision are required.")
    allowed = {"Pending", "Shortlist for Screening", "Hold", "Not a Match", "Needs More Information"}
    if payload["recruiter_decision"] not in allowed:
        raise HTTPException(400, "Invalid recruiter decision.")
    if not 0 <= float(payload["score"]) <= 100:
        raise HTTPException(400, "Score must be between 0 and 100.")
    record_id = str(uuid.uuid4())
    with connect() as c:
        c.execute("""INSERT INTO phase_match_feedback
          (id,job_id,candidate_id,algorithm_version,score,recruiter_decision,notes,created_at)
          VALUES(?,?,?,?,?,?,?,?)""",
          (record_id, int(payload["job_id"]), int(payload["candidate_id"]),
           str(payload.get("algorithm_version", "evidence-match-v2")), float(payload["score"]),
           payload["recruiter_decision"], str(payload.get("notes", ""))[:2000], now()))
    return {"id": record_id, "status": "recorded", "used_for_training": False,
            "notice": "Feedback is stored for evaluation only; it does not train or alter the ranking model."}
