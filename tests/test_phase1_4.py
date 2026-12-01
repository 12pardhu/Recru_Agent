import base64
import os
import tempfile
from pathlib import Path

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="recru-phase14-test-"))

from phase1_4 import jd_preview, validate_resume_payload, match_explain


def test_jd_preview_preserves_unknowns_and_requires_review():
    result = jd_preview("Senior Python Developer\nRequired skills: Python, FastAPI\nLocation: Dallas, TX\n5 years experience")
    assert result["schema_version"] == "jd-v1"
    assert result["review_required"] is True
    assert result["provider"] == "deterministic"
    assert "evidence" in result


def test_resume_validation_checks_signature_and_size():
    result = validate_resume_payload("candidate.pdf", b"%PDF-1.7 sample")
    assert result["status"] == "validated_pending_malware_scan"
    assert result["malware_scan"] == "not_configured"


def test_resume_validation_rejects_extension_spoofing():
    try:
        validate_resume_payload("fake.pdf", b"not a pdf")
        assert False, "expected signature mismatch"
    except ValueError as exc:
        assert "signature" in str(exc)


def test_matcher_explains_evidence_and_does_not_auto_reject():
    result = match_explain(
        {"skills": "Python, FastAPI", "min_experience": 5, "location": "Dallas, TX"},
        {"skills": "Python", "experience": 4, "location": "Dallas, TX"},
        {"mandatory_skills": 40, "experience": 15, "location": 10,
         "work_authorization": 0, "employment_type": 0,
         "preferred_skills": 0, "candidate_availability": 0},
    )
    assert result["score"] > 0
    assert result["missing_mandatory_skills"] == ["FastAPI"]
    assert result["review_required"] is True
    assert result["automatic_rejection"] is False


def test_matcher_rejects_protected_traits_as_features():
    try:
        match_explain({"skills": "Python"}, {"skills": "Python", "age": 28}, {
            "mandatory_skills": 100, "experience": 0, "location": 0,
            "work_authorization": 0, "employment_type": 0,
            "preferred_skills": 0, "candidate_availability": 0,
        })
        assert False, "expected protected feature rejection"
    except ValueError as exc:
        assert "Protected" in str(exc)


def test_source_connector_catalog_includes_assisted_and_manual_sources():
    from phase1_4 import list_connectors
    keys = {item['key'] for item in list_connectors()['connectors']}
    assert {'linkedin', 'internal', 'referral', 'resume_submission', 'job_portal'} <= keys
