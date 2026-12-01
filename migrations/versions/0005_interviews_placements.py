"""Create canonical interview and offer/placement lifecycle tables."""
from alembic import op
from persistence.models import (CanonicalInterview, CanonicalInterviewEvent,
    CanonicalOffer, CanonicalOfferEvent)

revision = "0005_interviews_placements"
down_revision = "0004_canonical_submissions"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    for model in (CanonicalInterview, CanonicalInterviewEvent,
                  CanonicalOffer, CanonicalOfferEvent):
        model.__table__.create(bind=bind, checkfirst=True)

def downgrade():
    # Forward-only while interview and placement evidence is being established.
    pass
