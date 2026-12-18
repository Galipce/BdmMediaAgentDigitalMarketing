"""Spec 0018 / ADR 0009: the creator company's Instagram connection.

Only a manager (the owner included) of a creator workspace connects and removes it; every member with a
role there sees its state (R-1, R-2, R-4). A local business or a workspace the member cannot see answers
as a missing workspace (0010).

Instagram's return carries no session cookie (`SameSite=Strict`): who started the consent comes from the
single-use, 10-minute `oauth_states` row of provider "instagram", and the role is read again then. A
personal account or a missing permission stores nothing (R-3). Reconnecting with another account deletes
the old analysis; the same account keeps it (G-8). Removing deletes the token and the analysis (R-5).
Spec 0019 R-7: the company's brand proposals go with the analysis in both cases.

Spec 0022 / ADR 0014: the connection is a Meta connection of a company of any kind (creator or local
business): an Instagram account and/or a Facebook page. Only the read permissions are used; a permission
beyond them is accepted, never used, and logged by name only (Revision 2, R-5); an account or a page is
bound to one company only, and the other company is never named
(R-3a). The follower counts are read when a manager opens the screen and never stored (R-7): a token
Meta refuses turns the connection broken, a temporary failure only shows "—" (plan 0022 A-6). The
analysis and the proposals stay creator-only (`creator_workspace`, plan 0022 A-3); in a local business
only the manager reads the connection (A-8).
"""

from __future__ import annotations

import hashlib
import html
import logging
import secrets
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role, role_in, workspace_not_found
from .clock import now_utc
from .config import OAUTH_STATE_MINUTES, get_instagram_oauth, get_token_key
from .creator_rules import creator_error
from .db import get_db
from .instagram_client import (
    NOT_PROFESSIONAL_CODE,
    TOKEN_CODES,
    InstagramClient,
    InstagramFailure,
    get_instagram_client,
)
from .meta_rules import INSTAGRAM_PERMISSIONS, PAGE_PERMISSIONS, extra_permissions, permission_problem
from .models import (
    BrandProposal,
    BrandProposalRun,
    CreatorAnalysis,
    CreatorAnalysisRun,
    DiscoveryResult,
    DiscoveryRun,
    InstagramConnection,
    OAuthState,
    User,
    Workspace,
    WorkspaceMember,
)
from .org_state import is_active_member, is_owner
from .token_crypto import KEY_ID, TokenCryptoError, decrypt_token, encrypt_token

PROVIDER = "instagram"
COUNTS_TIMEOUT_SECONDS = 5.0
# the unique indexes of migration 0014: an account or a page in one company only (R-3a)
ASSET_ELSEWHERE_CONSTRAINTS = frozenset({"uq_instagram_connections_ig_user_id", "uq_instagram_connections_page_id"})

router = APIRouter(tags=["instagram"])
logger = logging.getLogger("bdm.api.instagram")


def creator_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    ws, role = load_workspace(db, member, workspace_id)
    if ws.kind != "creator":
        raise workspace_not_found()  # the analysis and the proposals are creator-only (spec 0022 R-10)
    return ws, role


def meta_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    """Spec 0022 R-1: a company of any kind has a Meta connection (plan 0022 A-3: a separate helper, so
    `creator_workspace` keeps the analysis routes creator-only)."""
    return load_workspace(db, member, workspace_id)


def drop_proposals(db: Session, ws_id: str) -> None:
    """Spec 0019 R-7, G-7: the proposals are built on the analysis; they go with it. A running proposal
    loses its run row and finds the connection changed when it tries to save. Spec 0020 R-7: the brand
    discovery results are built on the analysis's categories; they go with it too."""
    db.query(BrandProposal).filter(BrandProposal.workspace_id == ws_id).delete(synchronize_session=False)
    db.query(BrandProposalRun).filter(BrandProposalRun.workspace_id == ws_id).delete(synchronize_session=False)
    db.query(DiscoveryResult).filter(DiscoveryResult.workspace_id == ws_id).delete(synchronize_session=False)
    db.query(DiscoveryRun).filter(DiscoveryRun.workspace_id == ws_id).delete(synchronize_session=False)


def linked_by_active(db: Session, conn: InstagramConnection) -> bool:
    uid = conn.linked_by_user_id
    if uid is None or not is_active_member(db, uid):
        return False
    user = db.get(User, uid)
    if user is not None and is_owner(db, user):
        return True
    return (
        db.query(WorkspaceMember)
        .filter(WorkspaceMember.workspace_id == conn.workspace_id, WorkspaceMember.user_id == uid)
        .first()
        is not None
    )


def connection_view(db: Session, conn: InstagramConnection | None) -> dict[str, Any]:
    if conn is None:
        return {
            "status": "not_linked",
            "username": None,
            "pageName": None,
            "linkedBy": None,
            "linkedAt": None,
            "linkedByActive": False,
            "accessExpiresAt": None,
        }
    return {
        "status": conn.status,
        "username": conn.username,
        "pageName": conn.page_name,
        "linkedBy": conn.linked_by_email,
        "linkedAt": conn.linked_at.isoformat(),
        "linkedByActive": linked_by_active(db, conn),
        "accessExpiresAt": conn.token_expires_at.isoformat() if conn.token_expires_at else None,
    }


def state_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("ascii", "replace")).hexdigest()


def mark_broken(db: Session, ws_id: str, linked_at: Any) -> None:
    """Only the connection this request used turns broken; a newer one stays as it is."""
    db.rollback()
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws_id).with_for_update().one_or_none()
    if conn is not None and conn.linked_at == linked_at:
        conn.status = "broken"
    db.commit()


def usable_token(db: Session, ws_id: str, ig: InstagramClient) -> tuple[str, str, Any]:
    """The plain token for this request (and the account id and link time it belongs to). It is never
    renewed (ADR 0011 madde 3): ended, undecryptable or refused → broken; the manager reconnects.
    `ig` stays in the signature for the callers; no call is made here."""
    key = get_token_key()
    if key is None or get_instagram_oauth() is None:
        raise creator_error("INSTAGRAM_UNAVAILABLE")
    conn = db.get(InstagramConnection, ws_id)
    if conn is None or conn.ig_user_id is None:  # spec 0022: a page-only connection has no Instagram
        raise creator_error("INSTAGRAM_NOT_LINKED")
    if conn.status != "linked":
        raise creator_error("INSTAGRAM_BROKEN")
    linked_at, ig_user_id = conn.linked_at, conn.ig_user_id
    try:
        token = decrypt_token(key, PROVIDER, ws_id, conn.token_enc)
    except TokenCryptoError:
        mark_broken(db, ws_id, linked_at)
        raise creator_error("INSTAGRAM_BROKEN") from None
    if conn.token_expires_at is not None and conn.token_expires_at <= now_utc():
        mark_broken(db, ws_id, linked_at)
        raise creator_error("INSTAGRAM_BROKEN")
    return token, ig_user_id, linked_at


def read_counts(db: Session, ws_id: str, conn: InstagramConnection, ig: InstagramClient) -> tuple[dict[str, int | None], bool]:
    """Spec 0022 R-7: the follower counts, read now and never stored. Returns the counts and whether Meta
    could not be read. A token that cannot be used, has ended or that Meta refuses (code 190/102) turns
    this connection broken; a temporary or any other failure leaves the state as it is (plan 0022 A-6)."""
    counts: dict[str, int | None] = {"instagram": None, "page": None}
    key = get_token_key()
    if key is None or get_instagram_oauth() is None:
        return counts, True
    linked_at = conn.linked_at
    try:
        token = decrypt_token(key, PROVIDER, ws_id, conn.token_enc)
    except TokenCryptoError:
        mark_broken(db, ws_id, linked_at)
        return counts, False
    if conn.token_expires_at is not None and conn.token_expires_at <= now_utc():
        mark_broken(db, ws_id, linked_at)
        return counts, False
    unavailable = False
    reads = (("instagram", conn.ig_user_id), ("page", conn.page_id))
    for kind, asset_id in reads:
        if asset_id is None:
            continue
        try:
            if kind == "instagram":
                counts[kind] = ig.profile(token, asset_id, COUNTS_TIMEOUT_SECONDS).followers
            else:
                counts[kind] = ig.page_followers(token, asset_id, COUNTS_TIMEOUT_SECONDS)
                unavailable = unavailable or counts[kind] is None
        except InstagramFailure as failure:
            if failure.code == "INSTAGRAM_BROKEN" and failure.graph_code in TOKEN_CODES:
                mark_broken(db, ws_id, linked_at)
                return {"instagram": None, "page": None}, False
            logger.info("instagram counts outcome=%s", failure.code)
            unavailable = True
    return counts, unavailable


@router.get("/api/workspaces/{workspace_id}/instagram")
def get_connection(
    workspace_id: str,
    counts: bool = False,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ig: InstagramClient = Depends(get_instagram_client),
):
    ws, role = meta_workspace(db, member, workspace_id)
    if ws.kind != "creator" and role != "manager":
        raise workspace_not_found()  # plan 0022 A-8: in a local business only the manager reads it
    ws_id = ws.id
    conn = db.get(InstagramConnection, ws_id)
    followers: dict[str, int | None] | None = None
    unavailable = False
    if counts and role == "manager" and conn is not None and conn.status == "linked":
        followers, unavailable = read_counts(db, ws_id, conn, ig)  # M-4: only the manager, never stored
        conn = db.get(InstagramConnection, ws_id)
        if conn is not None and conn.status != "linked":
            followers, unavailable = None, False
    view = connection_view(db, conn)
    return {"connection": {**view, "followers": followers, "countsUnavailable": unavailable}}


@router.post("/api/workspaces/{workspace_id}/instagram/connect")
def start_connect(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ig: InstagramClient = Depends(get_instagram_client),
):
    ws, role = meta_workspace(db, member, workspace_id)
    require_manager_role(role)
    if get_instagram_oauth() is None or get_token_key() is None:
        raise creator_error("INSTAGRAM_UNAVAILABLE")
    now = now_utc()
    db.query(OAuthState).filter(OAuthState.expires_at < now).delete(synchronize_session=False)
    raw_state = secrets.token_urlsafe(32)
    db.add(
        OAuthState(
            state_hash=state_hash(raw_state),
            workspace_id=ws.id,
            user_id=member.user.id,
            code_verifier=None,
            expires_at=now + timedelta(minutes=OAUTH_STATE_MINUTES),
            provider=PROVIDER,
        )
    )
    db.commit()
    return {"authorizationUrl": ig.authorization_url(raw_state)}


def back_to_panel(result: str, workspace_id: str | None) -> HTMLResponse:
    """A page from our own origin that moves on to the panel (the cookie goes with that request)."""
    target = f"/?instagram={result}" + (f"&workspace={workspace_id}" if workspace_id else "")
    safe = html.escape(target, quote=True)
    page = (
        "<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\">"
        f"<meta http-equiv=\"refresh\" content=\"0;url={safe}\"><title>Meta bağlantısı</title></head>"
        f"<body><p><a href=\"{safe}\">Panele dön</a></p></body></html>"
    )
    return HTMLResponse(
        page,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


@router.get("/api/oauth/instagram/callback")
def oauth_callback(
    state: str = "",
    code: str = "",
    error: str = "",
    db: Session = Depends(get_db),
    ig: InstagramClient = Depends(get_instagram_client),
):
    pending = (
        db.query(OAuthState)
        .filter(OAuthState.state_hash == state_hash(state), OAuthState.provider == PROVIDER)
        .with_for_update()
        .one_or_none()
        if state
        else None
    )
    if pending is None:
        logger.info("instagram connect outcome=state_invalid")
        return back_to_panel("failed", None)
    ws_id, user_id, expires = pending.workspace_id, pending.user_id, pending.expires_at
    db.delete(pending)  # single use, whatever happens next
    db.commit()
    if expires < now_utc():
        logger.info("instagram connect outcome=state_expired")
        return back_to_panel("failed", ws_id)
    if error or not code:
        logger.info("instagram connect outcome=denied")  # Instagram's own error text is not logged
        return back_to_panel("denied", ws_id)
    user = db.get(User, user_id)
    ws = db.get(Workspace, ws_id)
    if user is None or ws is None or not is_active_member(db, user.id):  # spec 0022: any kind of company
        logger.info("instagram connect outcome=no_access")
        return back_to_panel("failed", None)
    if role_in(db, Member(user=user, owner=is_owner(db, user)), ws.id) != "manager":
        logger.info("instagram connect outcome=role_forbidden")
        return back_to_panel("failed", None)
    key = get_token_key()
    if key is None:
        logger.info("instagram connect outcome=INSTAGRAM_UNAVAILABLE")
        return back_to_panel("failed", ws_id)
    try:
        grant = ig.exchange_code(code)
    except InstagramFailure as failure:
        logger.info("instagram connect outcome=%s", failure.code)
        if failure.code in ("INSTAGRAM_MANY_ACCOUNTS", "INSTAGRAM_MANY_PAGES"):
            return back_to_panel("many_accounts", ws_id)  # R-3: one account and one page per company
        if failure.code == "INSTAGRAM_BUSY":
            return back_to_panel("busy", ws_id)  # R-12: Meta's temporary error
        return back_to_panel("failed", ws_id)
    problem = permission_problem(grant.permissions)  # R-5 (Revision 2): a needed permission missing; nothing is stored
    if problem is not None:
        logger.info("instagram connect outcome=%s", problem)
        return back_to_panel(problem, ws_id)
    account_id, page_id = grant.user_id, grant.page_id
    if account_id is None and page_id is None:
        logger.info("instagram connect outcome=none_selected")  # R-3
        return back_to_panel("none_selected", ws_id)
    if (account_id is not None and not INSTAGRAM_PERMISSIONS <= grant.permissions) or (
        page_id is not None and not PAGE_PERMISSIONS <= grant.permissions
    ):
        logger.info("instagram connect outcome=missing_permission")
        return back_to_panel("missing_permission", ws_id)
    username: str | None = None
    if account_id is not None:
        try:
            username = ig.profile(grant.access_token, account_id).username[:30]
        except InstagramFailure as failure:
            if failure.graph_code == NOT_PROFESSIONAL_CODE:
                logger.info("instagram connect outcome=not_professional")  # ADR 0011 madde 2
                return back_to_panel("not_professional", ws_id)
            logger.info("instagram connect outcome=%s", failure.code)
            return back_to_panel("busy" if failure.code == "INSTAGRAM_BUSY" else "failed", ws_id)
    if bound_elsewhere(db, ws.id, account_id, page_id):
        logger.info("instagram connect outcome=account_elsewhere")  # R-3a: the other company is not named
        return back_to_panel("account_elsewhere", ws_id)
    now = now_utc()
    old = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).with_for_update().one_or_none()
    if old is not None:
        if old.ig_user_id != account_id:
            # G-8: another account (or none): the old analysis belongs to the old account
            db.query(CreatorAnalysis).filter(CreatorAnalysis.workspace_id == ws.id).delete(synchronize_session=False)
            drop_proposals(db, ws.id)
        db.delete(old)
        db.flush()
    db.add(
        InstagramConnection(
            workspace_id=ws.id,
            ig_user_id=account_id,
            username=username,
            page_id=page_id,
            page_name=grant.page_name[:200] if grant.page_name else None,
            token_enc=encrypt_token(key, PROVIDER, ws.id, grant.access_token),
            key_id=KEY_ID,
            token_expires_at=grant.expires_at,
            status="linked",
            linked_by_user_id=user.id,
            linked_by_email=user.email,
            linked_at=now,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if constraint_of(exc) in ASSET_ELSEWHERE_CONSTRAINTS:
            # another company took this account or page at the same moment (R-3a, plan 0022 A-7)
            logger.info("instagram connect outcome=account_elsewhere")
            return back_to_panel("account_elsewhere", ws_id)
        logger.info("instagram connect outcome=concurrent")  # two returns for this company: the other won
        return back_to_panel("failed", ws_id)
    logger.info(
        "instagram connect outcome=ok extra_permissions=%s", extra_permissions(grant.permissions)
    )  # Revision 2 R-5: names only, never used
    return back_to_panel("connected", ws_id)


def bound_elsewhere(db: Session, ws_id: str, account_id: str | None, page_id: str | None) -> bool:
    """R-3a: is this account or this page already another company's?"""
    clauses = []
    if account_id is not None:
        clauses.append(InstagramConnection.ig_user_id == account_id)
    if page_id is not None:
        clauses.append(InstagramConnection.page_id == page_id)
    return (
        db.query(InstagramConnection.workspace_id)
        .filter(InstagramConnection.workspace_id != ws_id, or_(*clauses))
        .first()
        is not None
    )


def constraint_of(exc: IntegrityError) -> str | None:
    diag = getattr(exc.orig, "diag", None)
    name = getattr(diag, "constraint_name", None)
    return name if isinstance(name, str) else None


@router.delete("/api/workspaces/{workspace_id}/instagram")
def remove_connection(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, role = meta_workspace(db, member, workspace_id)
    require_manager_role(role)
    conn = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).with_for_update().one_or_none()
    if conn is not None:
        db.delete(conn)
    # R-5: the token and the analysis go together; a running analysis finds its connection gone (G-8)
    db.query(CreatorAnalysis).filter(CreatorAnalysis.workspace_id == ws.id).delete(synchronize_session=False)
    db.query(CreatorAnalysisRun).filter(CreatorAnalysisRun.workspace_id == ws.id).delete(synchronize_session=False)
    drop_proposals(db, ws.id)
    db.commit()
    logger.info("instagram remove outcome=ok")
    return {"connection": connection_view(db, None)}
