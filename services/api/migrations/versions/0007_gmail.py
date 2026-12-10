"""the company's Gmail connection, pending consents, the draft send record (spec 0014, ADR 0005)

Revision ID: 0007_gmail
Revises: 0006_outreach
Create Date: 2026-12-10 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_gmail"
down_revision: str | None = "0006_outreach"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "gmail_connections",
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("address", sa.String(254), nullable=False),
        sa.Column("refresh_token_enc", sa.LargeBinary(), nullable=False),
        sa.Column("key_id", sa.String(16), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("linked_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("linked_by_email", sa.String(255), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('linked', 'broken')", name="ck_gmail_connections_status"),
    )
    op.create_table(
        "oauth_states",
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_verifier", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("outreach_drafts", sa.Column("send_state", sa.String(8), nullable=True))
    op.add_column("outreach_drafts", sa.Column("send_started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("outreach_drafts", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "outreach_drafts",
        sa.Column("sent_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("outreach_drafts", sa.Column("sent_by_email", sa.String(255), nullable=True))
    op.add_column("outreach_drafts", sa.Column("sent_to", sa.String(254), nullable=True))
    op.add_column(
        "outreach_drafts", sa.Column("sent_manually", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("outreach_drafts", sa.Column("message_id", sa.String(255), nullable=True))
    op.create_check_constraint(
        "ck_outreach_drafts_send_state",
        "outreach_drafts",
        "send_state IS NULL OR (send_state IN ('sending', 'sent', 'unknown') AND status = 'approved')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_outreach_drafts_send_state", "outreach_drafts", type_="check")
    for col in (
        "message_id", "sent_manually", "sent_to", "sent_by_email", "sent_by_user_id", "sent_at",
        "send_started_at", "send_state",
    ):
        op.drop_column("outreach_drafts", col)
    op.drop_table("oauth_states")
    op.drop_table("gmail_connections")
