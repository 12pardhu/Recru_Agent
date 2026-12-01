"""Add lease and retry metadata to the transactional outbox."""
from alembic import op
import sqlalchemy as sa

revision = "0006_outbox_worker_leases"
down_revision = "0005_interviews_placements"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns("outbox_events")}
    columns = [
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("worker_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
    ]
    for column in columns:
        if column.name not in existing:
            op.add_column("outbox_events", column)
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("outbox_events")}
    if "ix_outbox_events_locked_at" not in indexes:
        op.create_index("ix_outbox_events_locked_at", "outbox_events", ["locked_at"])

def downgrade():
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns("outbox_events")}
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("outbox_events")}
    if "ix_outbox_events_locked_at" in indexes:
        op.drop_index("ix_outbox_events_locked_at", table_name="outbox_events")
    for name in ("max_attempts","last_error","worker_id","locked_at"):
        if name in existing:
            op.drop_column("outbox_events", name)
