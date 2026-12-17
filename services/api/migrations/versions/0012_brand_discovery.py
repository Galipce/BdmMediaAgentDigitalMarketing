"""brand discovery per category of the creator analysis (spec 0020, ADR 0012)

`discovery_results` keeps only the last search of a category of a company (R-7): the category as the
analysis named it, its key (spec 0012's Turkish fold, G-1), the account it was made for (`ig_user_id`),
the found brands (JSONB) and who/when. `discovery_runs` claims the one running search of a category
(R-4); `discovery_daily_usage` counts successful searches per company per Turkey-time day (at most 10).

Revision ID: 0012_brand_discovery
Revises: 0011_brand_proposals
Create Date: 2026-12-17 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0012_brand_discovery"
down_revision: str | None = "0011_brand_proposals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _workspace_pk() -> sa.Column:
    return sa.Column(
        "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )


def upgrade() -> None:
    op.create_table(
        "discovery_results",
        _workspace_pk(),
        sa.Column("category_key", sa.String(40), primary_key=True),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("ig_user_id", sa.String(64), nullable=False),
        sa.Column("brands", JSONB(), nullable=False),
        sa.Column(
            "generated_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("generated_by_email", sa.String(255), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "discovery_runs",
        _workspace_pk(),
        sa.Column("category_key", sa.String(40), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "discovery_daily_usage",
        _workspace_pk(),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("used", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("used >= 0 AND used <= 10", name="ck_discovery_daily_usage_used"),
    )


def downgrade() -> None:
    op.drop_table("discovery_daily_usage")
    op.drop_table("discovery_runs")
    op.drop_table("discovery_results")
