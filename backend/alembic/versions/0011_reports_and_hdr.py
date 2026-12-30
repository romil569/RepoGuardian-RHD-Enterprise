"""saved reports, so that every finished analysis can be reopened, exported and imported

Revision ID: 0011_reports_and_hdr
Revises: 0010_hdr_preferences
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_reports_and_hdr"
down_revision = "0010_hdr_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A local install may have created the table at startup already.
    if "saved_reports" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "saved_reports",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id"), nullable=True),
        sa.Column("full_name", sa.String(length=511), nullable=False),
        sa.Column("origin", sa.String(length=16), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("repository_id", "full_name", "created_at"):
        op.create_index(f"ix_saved_reports_{column}", "saved_reports", [column])


def downgrade() -> None:
    op.drop_table("saved_reports")
