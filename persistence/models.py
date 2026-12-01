"""Canonical PostgreSQL schema for the first CRM/data-platform cutover domains."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

def utcnow():
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    pass

JSON_TYPE = JSON().with_variant(JSONB, "postgresql")

class User(Base):
    __tablename__ = "app_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_salt: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False, default="recruiter")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (CheckConstraint("role IN ('admin','recruiter','reviewer')", name="ck_app_users_role"),)

class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str] = mapped_column(Text, nullable=False, default="")
    min_experience: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skills: Mapped[str] = mapped_column(Text, nullable=False, default="")
    preferred_skills: Mapped[str] = mapped_column(Text, nullable=False, default="")
    domain: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    work_auth: Mapped[str] = mapped_column(String(100), nullable=False, default="Unknown")
    employment_type: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    source_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="both")
    jd_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, default="", index=True)
    location: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    experience: Mapped[float] = mapped_column(nullable=False, default=0)
    skills: Mapped[str] = mapped_column(Text, nullable=False, default="")
    work_auth: Mapped[str] = mapped_column(String(100), nullable=False, default="Unknown")
    c2c_status: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    c2c_confirmed: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    open_to_work: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    profile_updated: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    education: Mapped[str] = mapped_column(Text, nullable=False, default="")
    certifications: Mapped[str] = mapped_column(Text, nullable=False, default="")
    work_history: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resume_draft_id: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    sourcing_task_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_auth_confirmed: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    employment_preference: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    employment_preference_confirmed: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    linkedin_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_type: Mapped[str] = mapped_column(String(80), nullable=False, default="Manual")
    source_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    availability_signal: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    contact_preference: Mapped[str] = mapped_column(String(50), nullable=False, default="Unknown")
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        Index("ix_candidates_email_normalized", func.lower(email)),
        Index("ix_candidates_linkedin_url", linkedin_url),
    )

class SourceObservation(Base):
    __tablename__ = "source_observations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[int | None] = mapped_column(ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True, index=True)
    source_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    profile_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    consent_basis: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    __table_args__ = (Index("ix_source_observations_source_observed", "source_key", "observed_at"),)

class DocumentObject(Base):
    __tablename__ = "document_objects"
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_type: Mapped[str] = mapped_column(String(40), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(30), nullable=False, default="s3")
    object_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(150), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    retention_state: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    __table_args__ = (CheckConstraint("size_bytes >= 0", name="ck_document_objects_size"),)

class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    worker_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    __table_args__ = (CheckConstraint("status IN ('pending','processing','completed','failed')", name="ck_outbox_status"),)

class LegacyImportRow(Base):
    __tablename__ = "legacy_import_rows"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_table: Mapped[str] = mapped_column(String(120), nullable=False)
    legacy_pk: Mapped[str] = mapped_column(String(200), nullable=False)
    row_data: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    row_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    __table_args__ = (UniqueConstraint("source_table", "legacy_pk", name="uq_legacy_import_table_pk"),)


class AuthLoginAttempt(Base):
    __tablename__ = "auth_login_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    method: Mapped[str] = mapped_column(String(12), nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class CandidateContactPermission(Base):
    __tablename__ = "candidate_contact_permissions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    permission_status: Mapped[str] = mapped_column(String(30), nullable=False)
    basis: Mapped[str] = mapped_column(String(100), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(Text, nullable=False, default="")
    captured_by: Mapped[str] = mapped_column(String(100), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("permission_status IN ('granted','withdrawn','unknown')", name="ck_contact_permission_status"),
        Index("ix_contact_permission_candidate_channel", "candidate_id", "channel", "purpose"),
    )


class OutreachSuppression(Base):
    __tablename__ = "outreach_suppressions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False, default="all")
    reason: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="candidate_request")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class OutreachMessage(Base):
    __tablename__ = "outreach_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft", index=True)
    approval_user_id: Mapped[int | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"))
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("status IN ('draft','pending_approval','approved','queued','sent','failed','cancelled','suppressed')", name="ck_outreach_message_status"),)


class OutreachEvent(Base):
    __tablename__ = "outreach_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("outreach_messages.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ScreeningSession(Base):
    __tablename__ = "screening_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft", index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recruiter_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    submission_consent: Mapped[str] = mapped_column(String(20), nullable=False, default="Unknown")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rtr_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint("status IN ('Draft','Scheduled','In Progress','Completed','Cancelled')", name="ck_screening_session_status"),
        CheckConstraint("submission_consent IN ('Unknown','Yes','No')", name="ck_screening_submission_consent"),
    )


class ScreeningAnswer(Base):
    __tablename__ = "screening_answers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("screening_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    question_key: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confirmation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Unknown")
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    __table_args__ = (
        UniqueConstraint("session_id", "question_key", name="uq_screening_answer_question"),
        CheckConstraint("confirmation_status IN ('Unknown','Candidate confirmed','Not confirmed')", name="ck_screening_answer_confirmation"),
    )


class ScreeningEvent(Base):
    __tablename__ = "screening_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("screening_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)



class Client(Base):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    email: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    phone: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (CheckConstraint("status IN ('Active','Inactive')", name="ck_client_status"),)


class CandidateSubmissionConsent(Base):
    __tablename__ = "candidate_submission_consents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(Text, nullable=False)
    captured_by: Mapped[str] = mapped_column(String(100), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint("status IN ('granted','withdrawn')", name="ck_submission_consent_status"),)


class QualificationRecord(Base):
    __tablename__ = "qualification_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    screening_session_id: Mapped[int] = mapped_column(ForeignKey("screening_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    recruiter_decision: Mapped[str] = mapped_column(String(50), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CandidateRTRRecord(Base):
    __tablename__ = "candidate_rtr_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    screening_session_id: Mapped[int] = mapped_column(ForeignKey("screening_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Requested")
    client_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    vendor_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    role_title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    rate: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    consent_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_reference: Mapped[str] = mapped_column(Text, nullable=False, default="")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    __table_args__ = (CheckConstraint("status IN ('Requested','Signed','Expired','Withdrawn')", name="ck_rtr_status"),)


class ClientSubmission(Base):
    __tablename__ = "client_submissions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False, index=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="RESTRICT"), nullable=False, index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False, index=True)
    screening_session_id: Mapped[int] = mapped_column(ForeignKey("screening_sessions.id", ondelete="RESTRICT"), nullable=False)
    qualification_id: Mapped[int] = mapped_column(ForeignKey("qualification_records.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Draft", index=True)
    submitted_rate: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    recruiter_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    consent_snapshot: Mapped[str] = mapped_column(String(20), nullable=False, default="Yes")
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("app_users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (CheckConstraint("status IN ('Draft','Pending Approval','Approved','Manually Submitted','Withdrawn','Rejected')", name="ck_client_submission_status"),)


class SubmissionEvent(Base):
    __tablename__ = "submission_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("client_submissions.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)



class CanonicalInterview(Base):
    __tablename__ = "canonical_interviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("client_submissions.id", ondelete="RESTRICT"), nullable=False, index=True)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    round_name: Mapped[str] = mapped_column(String(100), nullable=False, default="Technical")
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    timezone_name: Mapped[str] = mapped_column(String(80), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    format: Mapped[str] = mapped_column(String(20), nullable=False, default="Video")
    meeting_link: Mapped[str] = mapped_column(Text, nullable=False, default="")
    meeting_location: Mapped[str] = mapped_column(Text, nullable=False, default="")
    interviewer_names: Mapped[str] = mapped_column(Text, nullable=False, default="")
    candidate_confirmation: Mapped[str] = mapped_column(String(20), nullable=False, default="Unknown")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Scheduled", index=True)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False, default="Pending")
    feedback: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        UniqueConstraint("submission_id", "round_number", name="uq_canonical_interview_submission_round"),
        CheckConstraint("round_number BETWEEN 1 AND 20", name="ck_canonical_interview_round"),
        CheckConstraint("duration_minutes BETWEEN 15 AND 480", name="ck_canonical_interview_duration"),
        CheckConstraint("format IN ('Video','Phone','Onsite')", name="ck_canonical_interview_format"),
        CheckConstraint("candidate_confirmation IN ('Unknown','Confirmed','Declined')", name="ck_canonical_interview_confirmation"),
        CheckConstraint("status IN ('Scheduled','Rescheduled','Completed','Cancelled','No Show')", name="ck_canonical_interview_status"),
        CheckConstraint("outcome IN ('Pending','Strong Hire','Hire','No Hire','Maybe','Additional Round')", name="ck_canonical_interview_outcome"),
    )


class CanonicalInterviewEvent(Base):
    __tablename__ = "canonical_interview_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    interview_id: Mapped[int] = mapped_column(ForeignKey("canonical_interviews.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CanonicalOffer(Base):
    __tablename__ = "canonical_offers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("client_submissions.id", ondelete="RESTRICT"), nullable=False, unique=True)
    offer_type: Mapped[str] = mapped_column(String(30), nullable=False, default="Contract")
    offered_rate: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    pay_frequency: Mapped[str] = mapped_column(String(30), nullable=False, default="Hourly")
    work_arrangement: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    offer_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offer_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Received", index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acceptance_evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    declined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    joining_status: Mapped[str] = mapped_column(String(30), nullable=False, default="Not Started", index=True)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onboarding_checklist: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    recruiter_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint("offer_status IN ('Received','Presented to Candidate','Accepted','Declined','Withdrawn','Expired')", name="ck_canonical_offer_status"),
        CheckConstraint("joining_status IN ('Not Started','Preparing','Ready','Joined','Did Not Join')", name="ck_canonical_offer_joining_status"),
    )


class CanonicalOfferEvent(Base):
    __tablename__ = "canonical_offer_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("canonical_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class PlacementFollowup(Base):
    __tablename__ = "placement_followups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("canonical_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    timezone_name: Mapped[str] = mapped_column(String(80), nullable=False)
    assigned_to: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Open", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    outbox_event_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("outbox_events.id", ondelete="SET NULL"), nullable=True, unique=True)
    created_by: Mapped[str] = mapped_column(String(100), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint("status IN ('Open','Completed','Cancelled')", name="ck_placement_followup_status"),
        Index("ix_placement_followup_due_status", "status", "due_at"),
    )
