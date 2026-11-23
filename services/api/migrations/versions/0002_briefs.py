"""create briefs and brief applications tables (spec 0009)

Revision ID: 0002_briefs
Revises: 0001_accounts
Create Date: 2026-11-23 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_briefs"
down_revision: str | None = "0001_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = "('draft','published','assigned','submitted','approved','completed','cancelled')"
CATEGORIES = "('fashion','tech','fitness','saas','beauty','food','lifestyle','other')"


def upgrade() -> None:
    op.create_table(
        "briefs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "brand_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("budget_cents", sa.BigInteger(), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column(
            "assigned_creator_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("deliverable_url", sa.Text(), nullable=True),
        sa.Column(
            "guidelines",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "budget_cents BETWEEN 100 AND 1000000000", name="ck_briefs_budget_range"
        ),
        sa.CheckConstraint(f"status IN {STATUSES}", name="ck_briefs_status"),
        sa.CheckConstraint(f"category IN {CATEGORIES}", name="ck_briefs_category"),
        sa.CheckConstraint(
            "coalesce(array_length(guidelines, 1), 0) <= 10", name="ck_briefs_guidelines"
        ),
    )
    op.create_index("ix_briefs_brand_id", "briefs", ["brand_id"])
    op.create_index("ix_briefs_assigned_creator_id", "briefs", ["assigned_creator_id"])
    op.create_index("ix_briefs_status_updated", "briefs", ["status", "updated_at"])

    op.create_table(
        "brief_applications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "brief_id",
            sa.String(36),
            sa.ForeignKey("briefs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "creator_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active','withdrawn')", name="ck_brief_applications_status"
        ),
    )
    op.create_index("ix_brief_applications_brief_id", "brief_applications", ["brief_id"])
    op.create_index(
        "ix_brief_applications_creator_id", "brief_applications", ["creator_id"]
    )
    op.create_index(
        "uq_brief_applications_active",
        "brief_applications",
        ["brief_id", "creator_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )


def downgrade() -> None:
    op.drop_table("brief_applications")
    op.drop_table("briefs")
