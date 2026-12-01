"""Add durable scheduled placement follow-ups."""
from alembic import op
import sqlalchemy as sa

revision = "0007_placement_followups"
down_revision = "0006_outbox_worker_leases"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    if "placement_followups" in sa.inspect(bind).get_table_names():
        return
    op.create_table(
        "placement_followups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("offer_id", sa.Integer(), sa.ForeignKey("canonical_offers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone_name", sa.String(length=80), nullable=False),
        sa.Column("assigned_to", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="Open"),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False, unique=True),
        sa.Column("outbox_event_id", sa.Uuid(as_uuid=False), sa.ForeignKey("outbox_events.id", ondelete="SET NULL"), nullable=True, unique=True),
        sa.Column("created_by", sa.String(length=100), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('Open','Completed','Cancelled')", name="ck_placement_followup_status"),
    )
    op.create_index("ix_placement_followups_offer_id", "placement_followups", ["offer_id"])
    op.create_index("ix_placement_followups_due_at", "placement_followups", ["due_at"])
    op.create_index("ix_placement_followups_status", "placement_followups", ["status"])
    op.create_index("ix_placement_followup_due_status", "placement_followups", ["status", "due_at"])

def downgrade():
    bind = op.get_bind()
    if "placement_followups" not in sa.inspect(bind).get_table_names():
        return
    op.drop_index("ix_placement_followup_due_status", table_name="placement_followups")
    op.drop_index("ix_placement_followups_status", table_name="placement_followups")
    op.drop_index("ix_placement_followups_due_at", table_name="placement_followups")
    op.drop_index("ix_placement_followups_offer_id", table_name="placement_followups")
    op.drop_table("placement_followups")
