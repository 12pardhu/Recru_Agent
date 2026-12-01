"""Create Recru Agent relational data-platform foundation."""
from alembic import op
from persistence.models import Base

revision = "0001_data_platform_foundation"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)

def downgrade():
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
