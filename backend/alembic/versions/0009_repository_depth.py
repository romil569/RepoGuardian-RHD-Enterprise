"""repository depth: commits, PR files, source line references, audit hash chain

Every new column is nullable, so existing rows stay valid.

Revision ID: 0009_repository_depth
Revises: 0008_v51_architecture_artifacts
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_repository_depth"
down_revision = "0008_v51_architecture_artifacts"
branch_labels = None
depends_on = None

COLUMNS: dict[str, list[tuple[str, sa.types.TypeEngine]]] = {
    "repositories": [
        ("is_private", sa.Boolean()),
        ("is_archived", sa.Boolean()),
        ("pushed_at", sa.DateTime(timezone=True)),
        ("sync_state", sa.JSON()),
        ("profile", sa.JSON()),
    ],
    "pull_requests": [
        ("is_draft", sa.Boolean()),
        ("base_ref", sa.String(length=255)),
        ("labels", sa.JSON()),
        ("files", sa.JSON()),
        ("files_synced_at", sa.DateTime(timezone=True)),
    ],
    "indexed_documents": [
        ("file_path", sa.String(length=1024)),
        ("start_line", sa.Integer()),
        ("end_line", sa.Integer()),
    ],
    "audit_log_events": [
        ("previous_hash", sa.String(length=64)),
        ("event_hash", sa.String(length=64)),
    ],
}


# Lookup columns the models mark as indexed but earlier migrations never created.
INDEXES = {
    "agent_execution_steps": ("investigation_id",),
    "comments": ("github_id", "issue_id", "repository_id"),
    "escalation_decisions": ("investigation_id", "repository_id"),
    "human_feedback": ("investigation_id", "issue_id", "repository_id"),
    "indexed_documents": ("repository_id", "source_id", "source_type"),
    "investigation_evidence": ("investigation_id", "repository_id"),
    "investigations": ("issue_id", "repository_id"),
    "issues": ("github_issue_number", "repository_id", "state"),
    "pull_requests": ("github_pr_number", "repository_id", "state"),
    "releases": ("repository_id", "tag"),
    "repository_events": ("repository_id",),
}


def upgrade() -> None:
    # The local startup path may already have added these, so check first.
    inspector = sa.inspect(op.get_bind())
    for table, columns in COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        for name, column_type in columns:
            if name not in existing:
                op.add_column(table, sa.Column(name, column_type, nullable=True))
    if "commits" not in inspector.get_table_names():
        op.create_table(
            "commits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("repository_id", sa.Integer(), sa.ForeignKey("repositories.id"), nullable=False),
            sa.Column("sha", sa.String(length=64), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("author", sa.String(length=255), nullable=True),
            sa.Column("html_url", sa.String(length=1024), nullable=False),
            sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("repository_id", "sha", name="uq_commit_repository_sha"),
        )
        op.create_index("ix_commits_repository_id", "commits", ["repository_id"])
        op.create_index("ix_commits_sha", "commits", ["sha"])
        op.create_index("ix_commits_committed_at", "commits", ["committed_at"])
    for table, columns in INDEXES.items():
        existing = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes(table)}
        for column in columns:
            if f"ix_{table}_{column}" not in existing:
                op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table, columns in INDEXES.items():
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table, if_exists=True)
    op.drop_table("commits")
    for table, columns in COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for name, _ in columns:
                batch.drop_column(name)
