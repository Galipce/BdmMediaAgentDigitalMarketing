"""outreach drafts and the daily draft count (spec 0013, ADR 0004)

Revision ID: 0006_outreach
Revises: 0005_brands
Create Date: 2026-12-09 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_outreach"
down_revision: str | None = "0005_brands"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outreach_drafts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False, server_default=""),
        sa.Column("subject", sa.String(150), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_email", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by_email", sa.String(255), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("channel IN ('email','dm')", name="ck_outreach_drafts_channel"),
        sa.CheckConstraint("language IN ('tr','en')", name="ck_outreach_drafts_language"),
        sa.CheckConstraint("status IN ('draft','approved')", name="ck_outreach_drafts_status"),
        sa.CheckConstraint("char_length(instruction) <= 500", name="ck_outreach_drafts_instruction"),
        sa.CheckConstraint("char_length(body) BETWEEN 1 AND 5000", name="ck_outreach_drafts_body"),
        sa.CheckConstraint("channel = 'email' OR (subject = '' AND char_length(body) <= 1000)", name="ck_outreach_drafts_dm"),
        sa.CheckConstraint(
            "(status = 'approved') = (approved_at IS NOT NULL AND approved_by_email IS NOT NULL)",
            name="ck_outreach_drafts_approval",
        ),
        sa.CheckConstraint("version >= 1", name="ck_outreach_drafts_version"),
    )
    op.create_index("ix_outreach_drafts_brand_created", "outreach_drafts", ["brand_id", "created_at"])

    op.create_table(
        "outreach_daily_usage",
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("used", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("used >= 0 AND used <= 30", name="ck_outreach_daily_usage_used"),
    )


def downgrade() -> None:
    op.drop_table("outreach_daily_usage")
    op.drop_table("outreach_drafts")
