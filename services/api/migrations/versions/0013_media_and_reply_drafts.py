"""a company's media library and AI reply drafts (spec 0017, ADR 0007, ADR 0008)

`media_items`: one row per uploaded file; the file lives in the media store under `storage_key`
(unique, never reused). A reply draft records the sent draft it answers, the reply's Message-ID header
and time; never the reply's text, sender or subject (ADR 0007). A connection records whether
gmail.readonly was granted; every existing connection reads headers only until reconnected (R-12).

Revision ID: 0013_media_and_reply_drafts
Revises: 0012_brand_discovery
Create Date: 2026-12-11 22:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_media_and_reply_drafts"
down_revision: str | None = "0012_brand_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("mime", sa.String(32), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("search_key", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.String(120), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column(
            "uploaded_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("uploaded_by_email", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ready_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('uploading', 'ready', 'deleting')", name="ck_media_items_status"),
        sa.CheckConstraint("kind IN ('image', 'video')", name="ck_media_items_kind"),
        sa.CheckConstraint("size_bytes >= 0", name="ck_media_items_size"),
    )
    op.create_index("uq_media_items_storage_key", "media_items", ["storage_key"], unique=True)
    op.create_index("ix_media_items_workspace", "media_items", ["workspace_id", "status", "created_at"])
    op.add_column(
        "outreach_drafts",
        sa.Column(
            "reply_of_draft_id",
            sa.String(36),
            sa.ForeignKey("outreach_drafts.id", ondelete="SET NULL", name="fk_outreach_drafts_reply_of"),
            nullable=True,
        ),
    )
    op.add_column("outreach_drafts", sa.Column("reply_to_message_id", sa.String(255), nullable=True))
    op.add_column("outreach_drafts", sa.Column("reply_to_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "gmail_connections",
        sa.Column("text_read_granted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("gmail_connections", "text_read_granted")
    op.drop_column("outreach_drafts", "reply_to_at")
    op.drop_column("outreach_drafts", "reply_to_message_id")
    op.drop_constraint("fk_outreach_drafts_reply_of", "outreach_drafts", type_="foreignkey")
    op.drop_column("outreach_drafts", "reply_of_draft_id")
    op.drop_index("ix_media_items_workspace", table_name="media_items")
    op.drop_index("uq_media_items_storage_key", table_name="media_items")
    op.drop_table("media_items")
