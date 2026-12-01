"""Create canonical client, consent, RTR, qualification and submission tables."""
from alembic import op
from persistence.models import (Client, CandidateSubmissionConsent, QualificationRecord,
    CandidateRTRRecord, ClientSubmission, SubmissionEvent)

revision = "0004_canonical_submissions"
down_revision = "0003_canonical_screening"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    for model in (Client, CandidateSubmissionConsent, QualificationRecord,
                  CandidateRTRRecord, ClientSubmission, SubmissionEvent):
        model.__table__.create(bind=bind, checkfirst=True)

def downgrade():
    # Keep candidate submission and consent evidence during forward-only development.
    pass
