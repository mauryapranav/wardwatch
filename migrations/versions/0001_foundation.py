"""Private relational foundation and indexed geographic search."""

from pathlib import Path

from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / "sql" / "0001_foundation.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade():
    raise RuntimeError("Destructive downgrade is disabled; restore a verified backup instead")
