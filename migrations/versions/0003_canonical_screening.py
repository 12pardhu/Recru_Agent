"""Create canonical recruiter screening tables."""
from alembic import op
from persistence.models import ScreeningSession, ScreeningAnswer, ScreeningEvent

revision = "0003_canonical_screening"
down_revision = "0002_crm_legacy_parity"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    ScreeningSession.__table__.create(bind=bind, checkfirst=True)
    ScreeningAnswer.__table__.create(bind=bind, checkfirst=True)
    ScreeningEvent.__table__.create(bind=bind, checkfirst=True)

def downgrade():
    # Keep screening evidence during forward-only production development.
    pass
