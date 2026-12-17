"""brand fields, the per-brand collaboration proposal and proposal-based drafts (spec 0019)

`brands` gains three optional fields (product/service, target audience, tone and values; 300 each).
`brand_proposals` keeps only the latest proposal of a brand (R-7) with the analysis it was built from
(`analysis_generated_at`, `ig_user_id`); it goes with the brand. `brand_proposal_runs` claims the one
running proposal of a brand (R-8); `proposal_daily_usage` counts successful proposals per company per
Turkey-time day (at most 10). `outreach_drafts.proposal_generated_at` records which proposal a draft
was based on (R-12); null = not based on one.

Revision ID: 0011_brand_proposals
Revises: 0010_instagram
Create Date: 2026-12-16 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0011_brand_proposals"
down_revision: str | None = "0010_instagram"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BRAND_FIELDS = ("product", "audience", "tone")


def _brand_pk() -> sa.Column:
    return sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), primary_key=True)


def _workspace_fk() -> sa.Column:
    return sa.Column(
        "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    for field in BRAND_FIELDS:
        op.add_column("brands", sa.Column(field, sa.String(300), nullable=False, server_default=""))
    op.create_table(
        "brand_proposals",
        _brand_pk(),
        _workspace_fk(),
        sa.Column("ig_user_id", sa.String(64), nullable=False),
        sa.Column("analysis_generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("body", JSONB(), nullable=False),
        sa.Column(
            "generated_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("generated_by_email", sa.String(255), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_brand_proposals_workspace", "brand_proposals", ["workspace_id"])
    op.create_table(
        "brand_proposal_runs",
        _brand_pk(),
        _workspace_fk(),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "proposal_daily_usage",
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("used", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("used >= 0 AND used <= 10", name="ck_proposal_daily_usage_used"),
    )
    op.add_column("outreach_drafts", sa.Column("proposal_generated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("outreach_drafts", "proposal_generated_at")
    op.drop_table("proposal_daily_usage")
    op.drop_table("brand_proposal_runs")
    op.drop_index("ix_brand_proposals_workspace", table_name="brand_proposals")
    op.drop_table("brand_proposals")
    for field in reversed(BRAND_FIELDS):
        op.drop_column("brands", field)
