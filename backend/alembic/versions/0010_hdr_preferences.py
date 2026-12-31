"""hdr preferences: whether an analysis also prepares a handoff for HDR

Revision ID: 0010_hdr_preferences
Revises: 0009_repository_depth
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_hdr_preferences"
down_revision = "0009_repository_depth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A local install may have created the table at startup already.
    if "hdr_preferences" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "hdr_preferences",
        sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id"), primary_key=True),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("hdr_preferences")
