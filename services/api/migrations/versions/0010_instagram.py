"""the creator's Instagram connection and the AI creator analysis (spec 0018, ADR 0009)

`instagram_connections` holds one professional account per creator company: the long-lived access
token AES-GCM encrypted and bound to the company, its end time and the account's id and username.
`creator_analyses` keeps only the latest analysis per company (R-10); `creator_analysis_runs` claims
the one running analysis (R-6); `creator_analysis_daily_usage` counts successful analyses per
Turkey-time day. `oauth_states` now names its provider, so a Gmail state is never used on the
Instagram return (and back); Instagram Login has no PKCE verifier.

Revision ID: 0010_instagram
Revises: 0009_gmail_replies
Create Date: 2026-12-15 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0010_instagram"
down_revision: str | None = "0009_gmail_replies"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _workspace_pk() -> sa.Column:
    return sa.Column(
        "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )


def upgrade() -> None:
    op.add_column(
        "oauth_states", sa.Column("provider", sa.String(16), nullable=False, server_default="gmail")
    )
    op.alter_column("oauth_states", "code_verifier", existing_type=sa.String(128), nullable=True)
    op.create_table(
        "instagram_connections",
        _workspace_pk(),
        sa.Column("ig_user_id", sa.String(64), nullable=False),
        sa.Column("username", sa.String(30), nullable=False),
        sa.Column("token_enc", sa.LargeBinary(), nullable=False),
        sa.Column("key_id", sa.String(16), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("token_refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column(
            "linked_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("linked_by_email", sa.String(255), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('linked', 'broken')", name="ck_instagram_connections_status"),
    )
    op.create_table(
        "creator_analyses",
        _workspace_pk(),
        sa.Column("ig_user_id", sa.String(64), nullable=False),
        sa.Column("body", JSONB(), nullable=False),
        sa.Column(
            "generated_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("generated_by_email", sa.String(255), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "creator_analysis_runs",
        _workspace_pk(),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "creator_analysis_daily_usage",
        sa.Column(
            "workspace_id", sa.String(36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("used", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("used >= 0 AND used <= 3", name="ck_creator_analysis_daily_usage_used"),
    )


def downgrade() -> None:
    op.drop_table("creator_analysis_daily_usage")
    op.drop_table("creator_analysis_runs")
    op.drop_table("creator_analyses")
    op.drop_table("instagram_connections")
    op.execute("DELETE FROM oauth_states WHERE provider <> 'gmail'")
    op.alter_column("oauth_states", "code_verifier", existing_type=sa.String(128), nullable=False)
    op.drop_column("oauth_states", "provider")
