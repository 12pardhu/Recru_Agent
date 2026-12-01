"""Add lease and retry metadata to the transactional outbox."""
from alembic import op
import sqlalchemy as sa

revision = "0006_outbox_worker_leases"
down_revision = "0005_interviews_placements"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("outbox_events", sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outbox_events", sa.Column("worker_id", sa.String(length=120), nullable=False, server_default=""))
    op.add_column("outbox_events", sa.Column("last_error", sa.Text(), nullable=False, server_default=""))
    op.add_column("outbox_events", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"))
    op.create_index("ix_outbox_events_locked_at", "outbox_events", ["locked_at"])

def downgrade():
    op.drop_index("ix_outbox_events_locked_at", table_name="outbox_events")
    op.drop_column("outbox_events", "max_attempts")
    op.drop_column("outbox_events", "last_error")
    op.drop_column("outbox_events", "worker_id")
    op.drop_column("outbox_events", "locked_at")
