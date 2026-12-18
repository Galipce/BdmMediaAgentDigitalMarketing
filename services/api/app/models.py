import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Identity,
    Text,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .clock import now_utc
from .db import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # 0008/0009 brand/creator role: no permission meaning since spec 0010 (R-9); still in the session
    # payload, its removal is B-022 (spec 0012 Revision 1)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="creator")
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=now_utc,
        onupdate=now_utc,
        nullable=False,
    )

    sessions: Mapped[list["SessionModel"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class SessionModel(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="sessions")


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False, index=True
    )
    is_successful: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RegisterAttempt(Base):
    __tablename__ = "register_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ip_address: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, nullable=False, index=True
    )


def generate_uuid7() -> str:
    """UUIDv7 (time-ordered) id, as docs/conventions.md requires for new records."""
    import os
    import time

    unix_ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")
    value = (unix_ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= ((rand >> 62) & 0xFFF) << 64
    value |= 0b10 << 62
    value |= rand & ((1 << 62) - 1)
    return str(uuid.UUID(int=value))


# --- Spec 0010: one organization, its workspaces and per-workspace roles -----------------------------


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    singleton: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OrgMember(Base):
    __tablename__ = "org_members"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    name_key: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# --- Spec 0012: the brand pipeline of a creator workspace --------------------------------------------


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # unique per workspace with workspace_id (R-5); Turkish case folding as the workspace names
    name_key: Mapped[str] = mapped_column(String(80), nullable=False)
    instagram: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    # null when no handle, so the partial unique index only covers brands that have one
    instagram_key: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # spec 0015: the brand's e-mail addresses are its contacts (BrandContact), not a column here
    website: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # spec 0019 R-1: product/service, target audience, tone and values; they feed the proposal only
    product: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    audience: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    tone: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BrandContact(Base):
    """Spec 0015: one contact of a brand (C-1). Contact data (sensitive area: contact-data): never
    logged, never echoed in a rejection, never sent to the AI (CB-8). Goes with the brand (G-7).

    At most five per brand and one address once (C-4): the brand row is locked while contacts
    change, and `uq_brand_contacts_key` backs it. One primary at most (`uq_brand_contacts_primary`);
    the list reads primary first, then in the order added (G-8)."""

    __tablename__ = "brand_contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    # the duplicate key: lower case, no surrounding spaces (CB-2)
    email_key: Mapped[str] = mapped_column(String(254), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BrandStageEvent(Base):
    """One line of a brand's stage history (R-4); goes with the brand (R-7, ON DELETE CASCADE)."""

    __tablename__ = "brand_stage_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    # insertion order: events written in the same instant still read newest first
    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False)
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    from_stage: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # kept when the member later leaves the organization (G-2)
    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# --- Spec 0013: AI outreach drafts (ADR 0004) --------------------------------------------------------


class OutreachDraft(Base):
    """An e-mail or Instagram DM draft for a brand; goes with the brand (R-7, ON DELETE CASCADE).

    `version` grows on every saved change: an approval names the version it saw (R-5, AC-6).
    The text and the instruction are never logged (R-10)."""

    __tablename__ = "outreach_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    brand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(8), nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False, default="")
    subject: Mapped[str] = mapped_column(String(150), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # spec 0014: the Gmail send record. send_state: None | sending | sent | unknown (R-6, R-7a)
    send_state: Mapped[str | None] = mapped_column(String(8), nullable=True)
    send_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sent_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # spec 0015 C-6: the To and CC addresses of the latest attempt; once sent, the record as it went
    recipients_to: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    recipients_cc: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    sent_manually: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # spec 0016 (ADR 0006): the Gmail thread of the successful send and the account it went from;
    # null = not tracked (sent before 0016, or marked sent by hand, G-2)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sent_from_address: Mapped[str | None] = mapped_column(String(254), nullable=True)
    # R-3: only a count, the latest reply's sender address and time, two flags; never text or a name
    reply_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reply_last_from: Mapped[str | None] = mapped_column(String(254), nullable=True)
    reply_last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reply_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reply_bounced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    replies_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # spec 0017 R-10 (ADR 0007): a reply draft answers one reply of the sent draft `reply_of_draft_id`;
    # only the reply's Message-ID header and time are kept, never its text, sender or subject
    reply_of_draft_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("outreach_drafts.id", ondelete="SET NULL"), nullable=True
    )
    reply_to_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reply_to_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # spec 0019 R-12: the generation time of the proposal this draft was based on; null = not based
    # on one. A record: a later proposal or its deletion never changes it
    proposal_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OutreachDailyUsage(Base):
    """Drafts generated per workspace per Turkey-time day (R-8); the row is locked to take a slot."""

    __tablename__ = "outreach_daily_usage"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# --- Spec 0014 / ADR 0005: the company's Gmail connection --------------------------------------------


class GmailConnection(Base):
    """At most one per workspace (C-2). It belongs to the workspace: the member who linked it is only a
    record (G-6). `refresh_token_enc` is AES-GCM bound to the workspace (token_crypto); never logged."""

    __tablename__ = "gmail_connections"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    address: Mapped[str] = mapped_column(String(254), nullable=False)
    refresh_token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    key_id: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # linked | broken
    linked_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    linked_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # spec 0016 R-7 / ADR 0006: Google granted the header-reading permission too
    read_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # spec 0017 R-12 / ADR 0007: Google granted gmail.readonly, so a reply's text may be read
    text_read_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ReplyCheck(Base):
    """Spec 0016 R-4: one row per company. `started_at` claims a check (at most one a minute, G-6);
    `checked_at` is the last complete one. Kept when the Gmail connection is removed (G-8)."""

    __tablename__ = "reply_checks"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OAuthState(Base):
    """One pending consent: single use, 10 minutes (ADR 0005). Only the hash of the state is kept. Spec
    0018 / ADR 0009: `provider` (gmail | instagram) ties it to one return path; Instagram has no PKCE."""

    __tablename__ = "oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_verifier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False, default="gmail")


# --- Spec 0017 / ADR 0008: a company's media library ---------------------------------------------------


class MediaItem(Base):
    """One uploaded file of a workspace; goes with the workspace (ON DELETE CASCADE).

    The file itself lives in the media store under `storage_key` (workspace id + UUIDv7, never
    reused, never overwritten, R-4). `status`: uploading (the size is reserved, not listed, R-6a) →
    ready (type read from the content, size from the store) · deleting (the record is gone for
    everyone; the stored file is still being removed, no link is ever made)."""

    __tablename__ = "media_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    mime: Mapped[str] = mapped_column(String(32), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    # the folded name and tags, one per line (docs/conventions.md, Turkish letters); search only
    search_key: Mapped[str] = mapped_column(Text, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# --- Spec 0018 / ADR 0009: the creator's Instagram connection and creator analysis -------------------


class InstagramConnection(Base):
    """At most one Meta connection per workspace of any kind (spec 0022 R-1, ADR 0014): an Instagram account,
    a Facebook page, or both; at least one (check constraint). An account or a page is bound to one workspace
    only (unique indexes, R-3a). The table keeps its 0018 name (plan 0022 R-5). `token_enc` is Meta's business
    system-user token (ADR 0011), AES-GCM bound to the workspace (token_crypto, provider "instagram");
    never logged, never renewed. `token_expires_at` is None when the configuration gives a token that
    does not end (R-4a)."""

    __tablename__ = "instagram_connections"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    ig_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    username: Mapped[str | None] = mapped_column(String(30), nullable=True)
    page_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    page_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    token_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    key_id: Mapped[str] = mapped_column(String(16), nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # linked | broken
    linked_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    linked_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CreatorAnalysis(Base):
    """Only the latest analysis of a workspace (R-10): the model's texts, the panel's numbers and the top
    5 posts' links, as the shared `CreatorAnalysis` view minus who/when. No caption, no post id."""

    __tablename__ = "creator_analyses"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    ig_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    generated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    generated_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CreatorAnalysisRun(Base):
    """The one running analysis of a workspace (R-6); stale after the analysis time limit."""

    __tablename__ = "creator_analysis_runs"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CreatorAnalysisDailyUsage(Base):
    """Successful analyses per workspace per Turkey-time day (R-6)."""

    __tablename__ = "creator_analysis_daily_usage"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# --- Spec 0019: the collaboration proposal of a brand ------------------------------------------------

class BrandProposal(Base):
    """Only the latest proposal of a brand (R-7); goes with the brand. `body` is the four sections as
    the shared `BrandProposal` view minus who/when. `ig_user_id` and `analysis_generated_at` name the
    analysis it was built from: a different account deletes it (with the analysis, BR-9), a newer
    analysis of the same account only marks it "önceki analize dayanıyor" (G-2)."""

    __tablename__ = "brand_proposals"

    brand_id: Mapped[str] = mapped_column(String(36), ForeignKey("brands.id", ondelete="CASCADE"), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    ig_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    analysis_generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    body: Mapped[dict] = mapped_column(JSONB, nullable=False)
    generated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    generated_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BrandProposalRun(Base):
    """The one running proposal of a brand (R-8); stale after the proposal time limit."""

    __tablename__ = "brand_proposal_runs"

    brand_id: Mapped[str] = mapped_column(String(36), ForeignKey("brands.id", ondelete="CASCADE"), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProposalDailyUsage(Base):
    """Successful proposals per workspace per Turkey-time day (R-8, at most 10)."""

    __tablename__ = "proposal_daily_usage"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class DiscoveryResult(Base):
    """Spec 0020 R-7: only the last search of a category of a company. `category_key` is the category
    folded like a brand name (G-1); `brands` is the found brands as the shared `DiscoveredBrand` view
    minus `existingBrandId` (computed when read, G-6). `ig_user_id` names the account the analysis came
    from: another account deletes it with the analysis (BR-9)."""

    __tablename__ = "discovery_results"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    category_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    ig_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    brands: Mapped[list] = mapped_column(JSONB, nullable=False)
    generated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    generated_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DiscoveryRun(Base):
    """The one running search of a category of a company (R-4); stale after the search time limit."""

    __tablename__ = "discovery_runs"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    category_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DiscoveryDailyUsage(Base):
    """Successful searches per workspace per Turkey-time day (R-4, at most 10)."""

    __tablename__ = "discovery_daily_usage"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


# --- spec 0023 / ADR 0015: content (brand voice, drafts, approvals, per-channel publications) ---


class BrandVoice(Base):
    """A company's brand voice (R-1): tone, words/topics to avoid, at most 3 example posts. Only the
    manager edits it; an empty voice still lets the AI prepare a draft."""

    __tablename__ = "brand_voices"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    tone: Mapped[str] = mapped_column(Text, nullable=False, default="")
    avoid: Mapped[str] = mapped_column(Text, nullable=False, default="")
    examples: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    updated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now_utc)


class ContentItem(Base):
    """One piece of content of a company (R-2…R-11). `version` grows on every draft write (plan 0023
    N-12); sharing carries it (H-1). Once approved, `approved_*` hold the frozen text, media order and
    channels that go to Meta, and nothing on the draft changes any more (AC-6)."""

    __tablename__ = "content_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    media_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    caption: Mapped[str] = mapped_column(Text, nullable=False, default="")
    hashtags: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    channels: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    caption_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="draft")
    approved_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_media: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    approved_channels: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_email: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now_utc)


class ContentPublication(Base):
    """One channel's publication of an approved content (R-8, ADR 0015). `attempt_at` is set only while a
    publishing call is out (H-2/N-3); `lease_*` is the single flight over every Meta step (N-2); the
    30-minute window counts from `window_started_at` (N-1). `target_id`/`linked_at` copy the connection
    the share started with (L-6). `reason` is a fixed code, never Meta's text."""

    __tablename__ = "content_publications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid7)
    content_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(2), nullable=False)
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    phase: Mapped[str] = mapped_column(String(20), nullable=False, default="start")
    container_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    child_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    remote_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    permalink: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_attempt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=now_utc)


class ContentAIRun(Base):
    """The one running AI preparation of a draft (R-6); stale after the time limit."""

    __tablename__ = "content_ai_runs"

    content_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("content_items.id", ondelete="CASCADE"), primary_key=True
    )
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ContentDailyUsage(Base):
    """Successful AI preparations per workspace per Turkey-time day (R-6, at most 30)."""

    __tablename__ = "content_daily_usage"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
