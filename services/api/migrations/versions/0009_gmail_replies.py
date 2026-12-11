"""replies to sent e-mails, read from Gmail thread headers only (spec 0016, ADR 0006)

A connection records whether header reading was granted (0014 connections: false, R-7). A sent draft
records its Gmail thread and the account it went from; what the panel keeps of the replies is a count,
the latest reply's sender address and time and two flags (R-3). `reply_checks` holds each company's
last check, kept when the connection is removed (G-8).

Revision ID: 0009_gmail_replies
Revises: 0008_brand_contacts
Create Date: 2026-12-11 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_gmail_replies"
down_revision: str | None = "0008_brand_contacts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DRAFT_COLUMNS = (
    "replies_checked_at", "reply_bounced", "reply_auto", "reply_last_at", "reply_last_from", "reply_count",
    "sent_from_address", "gmail_thread_id",
)


def upgrade() -> None:
    op.add_column(
        "gmail_connections", sa.Column("read_granted", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("outreach_drafts", sa.Column("gmail_thread_id", sa.String(64), nullable=True))
    op.add_column("outreach_drafts", sa.Column("sent_from_address", sa.String(254), nullable=True))
    op.add_column(
        "outreach_drafts", sa.Column("reply_count", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("outreach_drafts", sa.Column("reply_last_from", sa.String(254), nullable=True))
    op.add_column("outreach_drafts", sa.Column("reply_last_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "outreach_drafts", sa.Column("reply_auto", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column(
        "outreach_drafts", sa.Column("reply_bounced", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("outreach_drafts", sa.Column("replies_checked_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_outreach_drafts_reply_count", "outreach_drafts", "reply_count >= 0")
    op.create_table(
        "reply_checks",
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("reply_checks")
    op.drop_constraint("ck_outreach_drafts_reply_count", "outreach_drafts", type_="check")
    for col in DRAFT_COLUMNS:
        op.drop_column("outreach_drafts", col)
    op.drop_column("gmail_connections", "read_granted")
