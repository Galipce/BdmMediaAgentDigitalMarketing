"""a company's Meta connection: Instagram account and/or Facebook page (spec 0022, ADR 0014)

`instagram_connections` keeps its name (plan 0022 R-5) and now holds one Meta connection per company of
any kind: an Instagram account, a Facebook page, or both, at least one. An account or a page belongs to
one company only (R-3a): unique indexes on `ig_user_id` and `page_id` (NULLs do not clash). Existing rows
stay as they are, with no page (R-9). Downgrade first deletes page-only rows, which the old schema cannot
hold (plan 0022 A-4).

Revision ID: 0014_meta_pages
Revises: 0013_media_and_reply_drafts
Create Date: 2026-12-18 12:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_meta_pages"
down_revision: str | None = "0013_media_and_reply_drafts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("instagram_connections", "ig_user_id", existing_type=sa.String(64), nullable=True)
    op.alter_column("instagram_connections", "username", existing_type=sa.String(30), nullable=True)
    op.add_column("instagram_connections", sa.Column("page_id", sa.String(64), nullable=True))
    op.add_column("instagram_connections", sa.Column("page_name", sa.String(200), nullable=True))
    op.create_check_constraint(
        "ck_instagram_connections_account_or_page",
        "instagram_connections",
        "(ig_user_id IS NOT NULL AND username IS NOT NULL) OR (page_id IS NOT NULL AND page_name IS NOT NULL)",
    )
    op.create_index("uq_instagram_connections_ig_user_id", "instagram_connections", ["ig_user_id"], unique=True)
    op.create_index("uq_instagram_connections_page_id", "instagram_connections", ["page_id"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_instagram_connections_page_id", table_name="instagram_connections")
    op.drop_index("uq_instagram_connections_ig_user_id", table_name="instagram_connections")
    op.drop_constraint("ck_instagram_connections_account_or_page", "instagram_connections", type_="check")
    op.execute("DELETE FROM instagram_connections WHERE ig_user_id IS NULL OR username IS NULL")
    op.drop_column("instagram_connections", "page_name")
    op.drop_column("instagram_connections", "page_id")
    op.alter_column("instagram_connections", "username", existing_type=sa.String(30), nullable=False)
    op.alter_column("instagram_connections", "ig_user_id", existing_type=sa.String(64), nullable=False)
