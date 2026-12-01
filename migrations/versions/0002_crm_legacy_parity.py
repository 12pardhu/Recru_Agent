"""Add CRM fields required to preserve the legacy jobs/candidates schema.

The first migration creates from current metadata on a fresh install, so this
revision checks column presence and is safe both for fresh and already-migrated DBs.
This is a forward-only compatibility migration; downgrade intentionally does not
remove fields that may have been created by the initial metadata migration.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0002_crm_legacy_parity"
down_revision = "0001_data_platform_foundation"
branch_labels = None
depends_on = None

ADDITIONS = {
    "jobs": [
        sa.Column("source_mode", sa.String(30), nullable=False, server_default="both"),
    ],
    "candidates": [
        sa.Column("c2c_status", sa.String(50), nullable=False, server_default="Unknown"),
        sa.Column("c2c_confirmed", sa.String(50), nullable=False, server_default="Unknown"),
        sa.Column("open_to_work", sa.String(50), nullable=False, server_default="Unknown"),
        sa.Column("profile_updated", sa.String(100), nullable=False, server_default=""),
        sa.Column("phone", sa.String(50), nullable=False, server_default=""),
        sa.Column("education", sa.Text(), nullable=False, server_default=""),
        sa.Column("certifications", sa.Text(), nullable=False, server_default=""),
        sa.Column("work_history", sa.Text(), nullable=False, server_default=""),
        sa.Column("resume_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("resume_draft_id", sa.String(100), nullable=False, server_default=""),
        sa.Column("sourcing_task_id", sa.Integer(), nullable=True),
    ],
}

def upgrade():
    inspector = inspect(op.get_bind())
    for table, columns in ADDITIONS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        for column in columns:
            if column.name not in existing:
                op.add_column(table, column)

def downgrade():
    # Safe forward-only schema expansion: no destructive rollback of shared columns.
    pass
