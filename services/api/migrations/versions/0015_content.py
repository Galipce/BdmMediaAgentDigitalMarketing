"""content: brand voice, drafts, approvals and per-channel publications (spec 0023, ADR 0015)

New tables only (plan 0023 step 1); every row goes with its company (ON DELETE CASCADE). The previous
release's code runs on this schema unchanged (docs/architecture.md, migrations).

Revision ID: 0015_content
Revises: 0014_meta_pages
Create Date: 2026-12-19 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0015_content"
down_revision: str | None = "0014_meta_pages"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def WS() -> sa.ForeignKey:
    return sa.ForeignKey("workspaces.id", ondelete="CASCADE")


def USER() -> sa.ForeignKey:
    return sa.ForeignKey("users.id", ondelete="SET NULL")


TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "brand_voices",
        sa.Column("workspace_id", sa.String(36), WS(), primary_key=True),
        sa.Column("tone", sa.Text, nullable=False, server_default=""),
        sa.Column("avoid", sa.Text, nullable=False, server_default=""),
        sa.Column("examples", JSONB, nullable=False, server_default="[]"),
        sa.Column("updated_by_user_id", sa.String(36), USER(), nullable=True),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("char_length(tone) <= 1000", name="ck_brand_voices_tone"),
        sa.CheckConstraint("char_length(avoid) <= 500", name="ck_brand_voices_avoid"),
        sa.CheckConstraint("jsonb_array_length(examples) <= 3", name="ck_brand_voices_examples"),
    )
    op.create_table(
        "content_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36), WS(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("media_ids", JSONB, nullable=False),
        sa.Column("note", sa.Text, nullable=False, server_default=""),
        sa.Column("caption", sa.Text, nullable=False, server_default=""),
        sa.Column("hashtags", JSONB, nullable=False, server_default="[]"),
        sa.Column("channels", JSONB, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("caption_edited", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("approved_text", sa.Text, nullable=True),
        sa.Column("approved_media", JSONB, nullable=True),
        sa.Column("approved_channels", JSONB, nullable=True),
        sa.Column("approved_by_user_id", sa.String(36), USER(), nullable=True),
        sa.Column("approved_by_email", sa.String(255), nullable=True),
        sa.Column("approved_at", TS, nullable=True),
        sa.Column("created_by_user_id", sa.String(36), USER(), nullable=True),
        sa.Column("created_by_email", sa.String(255), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("kind IN ('post','carousel','reels','story')", name="ck_content_items_kind"),
        sa.CheckConstraint("status IN ('draft','approved')", name="ck_content_items_status"),
        sa.CheckConstraint("char_length(note) <= 500", name="ck_content_items_note"),
        sa.CheckConstraint(
            "status = 'draft' OR (approved_text IS NOT NULL AND approved_at IS NOT NULL)",
            name="ck_content_items_approved",
        ),
    )
    op.create_index("ix_content_items_workspace_created", "content_items", ["workspace_id", "created_at"])
    op.create_table(
        "content_publications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("content_item_id", sa.String(36), sa.ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(2), nullable=False),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("phase", sa.String(20), nullable=False, server_default="start"),
        sa.Column("container_id", sa.String(64), nullable=True),
        sa.Column("child_ids", JSONB, nullable=False, server_default="[]"),
        sa.Column("remote_id", sa.String(64), nullable=True),
        sa.Column("permalink", sa.String(500), nullable=True),
        sa.Column("reason", sa.String(40), nullable=True),
        sa.Column("attempt", sa.Integer, nullable=False, server_default="1"),
        sa.Column("attempt_at", TS, nullable=True),
        sa.Column("window_started_at", TS, nullable=False),
        sa.Column("lease_until", TS, nullable=True),
        sa.Column("lease_attempt", sa.Integer, nullable=True),
        sa.Column("last_polled_at", TS, nullable=True),
        sa.Column("target_id", sa.String(64), nullable=False),
        sa.Column("linked_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.CheckConstraint("channel IN ('ig','fb')", name="ck_content_publications_channel"),
        sa.CheckConstraint(
            "state IN ('publishing','published','failed','unknown','expired')", name="ck_content_publications_state"
        ),
        sa.UniqueConstraint("content_item_id", "channel", name="uq_content_publications_item_channel"),
    )
    op.create_table(
        "content_ai_runs",
        sa.Column("content_item_id", sa.String(36), sa.ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("workspace_id", sa.String(36), WS(), nullable=False),
        sa.Column("started_at", TS, nullable=False),
    )
    op.create_table(
        "content_daily_usage",
        sa.Column("workspace_id", sa.String(36), WS(), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("used", sa.Integer, nullable=False, server_default="0"),
        sa.CheckConstraint("used >= 0 AND used <= 30", name="ck_content_daily_usage_used"),
    )


def downgrade() -> None:
    op.drop_table("content_daily_usage")
    op.drop_table("content_ai_runs")
    op.drop_table("content_publications")
    op.drop_index("ix_content_items_workspace_created", table_name="content_items")
    op.drop_table("content_items")
    op.drop_table("brand_voices")
