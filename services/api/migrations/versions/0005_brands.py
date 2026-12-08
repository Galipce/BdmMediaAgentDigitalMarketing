"""brands and their stage history (spec 0012)

Revision ID: 0005_brands
Revises: 0004_drop_briefs
Create Date: 2026-12-08 13:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_brands"
down_revision: str | None = "0004_drop_briefs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STAGES = "('candidate','contacted','negotiating','agreed','completed','declined')"


def upgrade() -> None:
    op.create_table(
        "brands",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.String(80), nullable=False),
        sa.Column("instagram", sa.String(30), nullable=False, server_default=""),
        sa.Column("instagram_key", sa.String(30), nullable=True),
        sa.Column("email", sa.String(254), nullable=False, server_default=""),
        sa.Column("website", sa.Text(), nullable=False, server_default=""),
        sa.Column("category", sa.String(40), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("stage", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"stage IN {STAGES}", name="ck_brands_stage"),
        sa.CheckConstraint("char_length(note) <= 2000", name="ck_brands_note"),
        sa.CheckConstraint("char_length(website) <= 2048", name="ck_brands_website"),
    )
    op.create_index("uq_brands_workspace_name", "brands", ["workspace_id", "name_key"], unique=True)
    op.create_index(
        "uq_brands_workspace_instagram",
        "brands",
        ["workspace_id", "instagram_key"],
        unique=True,
        postgresql_where=sa.text("instagram_key IS NOT NULL"),
    )
    op.create_index("ix_brands_workspace_updated", "brands", ["workspace_id", "updated_at"])

    op.create_table(
        "brand_stage_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column(
            "brand_id",
            sa.String(36),
            sa.ForeignKey("brands.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_stage", sa.String(16), nullable=True),
        sa.Column("to_stage", sa.String(16), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_email", sa.String(255), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"to_stage IN {STAGES}", name="ck_brand_stage_events_to"),
        sa.CheckConstraint(f"from_stage IS NULL OR from_stage IN {STAGES}", name="ck_brand_stage_events_from"),
    )
    op.create_index("ix_brand_stage_events_brand_seq", "brand_stage_events", ["brand_id", "seq"])


def downgrade() -> None:
    op.drop_table("brand_stage_events")
    op.drop_table("brands")
