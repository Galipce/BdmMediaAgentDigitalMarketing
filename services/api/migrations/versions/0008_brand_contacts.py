"""a brand's contacts and the To/CC record of a send (spec 0015)

CB-3: every brand with a saved e-mail carries it afterwards as its only, unnamed, primary contact; a
brand with no e-mail has no contact. A sent draft's single recipient becomes its To list.

Revision ID: 0008_brand_contacts
Revises: 0007_gmail
Create Date: 2026-12-10 18:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_brand_contacts"
down_revision: str | None = "0007_gmail"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "brand_contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("brand_id", sa.String(36), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("email_key", sa.String(254), nullable=False),
        sa.Column("name", sa.String(60), nullable=False, server_default=""),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("uq_brand_contacts_key", "brand_contacts", ["brand_id", "email_key"], unique=True)
    op.create_index(
        "uq_brand_contacts_primary",
        "brand_contacts",
        ["brand_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )
    op.execute(
        """
        INSERT INTO brand_contacts (id, brand_id, email, email_key, name, is_primary, created_at)
        SELECT gen_random_uuid()::text, id, btrim(email), lower(btrim(email)), '', true, created_at
        FROM brands WHERE btrim(email) <> ''
        ORDER BY created_at, id
        """
    )
    op.drop_column("brands", "email")

    op.add_column(
        "outreach_drafts",
        sa.Column("recipients_to", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.add_column(
        "outreach_drafts",
        sa.Column("recipients_cc", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.execute("UPDATE outreach_drafts SET recipients_to = jsonb_build_array(sent_to) WHERE sent_to IS NOT NULL")
    op.drop_column("outreach_drafts", "sent_to")


def downgrade() -> None:
    op.add_column("outreach_drafts", sa.Column("sent_to", sa.String(254), nullable=True))
    op.execute(
        "UPDATE outreach_drafts SET sent_to = recipients_to->>0 WHERE jsonb_array_length(recipients_to) > 0"
    )
    op.drop_column("outreach_drafts", "recipients_cc")
    op.drop_column("outreach_drafts", "recipients_to")

    op.add_column("brands", sa.Column("email", sa.String(254), nullable=False, server_default=""))
    op.execute(
        """
        UPDATE brands SET email = c.email
        FROM brand_contacts c WHERE c.brand_id = brands.id AND c.is_primary
        """
    )
    op.drop_index("uq_brand_contacts_primary", table_name="brand_contacts")
    op.drop_index("uq_brand_contacts_key", table_name="brand_contacts")
    op.drop_table("brand_contacts")
