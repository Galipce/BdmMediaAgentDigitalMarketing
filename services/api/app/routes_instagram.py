"""Spec 0018 / ADR 0009: the creator company's Instagram connection.

Only a manager (the owner included) of a creator workspace connects and removes it; every member with a
role there sees its state (R-1, R-2, R-4). A local business or a workspace the member cannot see answers
as a missing workspace (0010).

Instagram's return carries no session cookie (`SameSite=Strict`): who started the consent comes from the
single-use, 10-minute `oauth_states` row of provider "instagram", and the role is read again then. A
personal account or a missing permission stores nothing (R-3). Reconnecting with another account deletes
the old analysis; the same account keeps it (G-8). Removing deletes the token and the analysis (R-5).
Spec 0019 R-7: the company's brand proposals go with the analysis in both cases.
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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .access import Member, current_member, load_workspace, require_manager_role, role_in, workspace_not_found
from .clock import now_utc
from .config import OAUTH_STATE_MINUTES, get_instagram_oauth, get_token_key
from .creator_rules import REQUIRED_PERMISSIONS, creator_error
from .db import get_db
from .instagram_client import NOT_PROFESSIONAL_CODE, InstagramClient, InstagramFailure, get_instagram_client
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

router = APIRouter(tags=["instagram"])
logger = logging.getLogger("bdm.api.instagram")


def creator_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    ws, role = load_workspace(db, member, workspace_id)
    if ws.kind != "creator":
        raise workspace_not_found()  # R-1: a local business has no Instagram connection here
    return ws, role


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
            "linkedBy": None,
            "linkedAt": None,
            "linkedByActive": False,
            "accessExpiresAt": None,
        }
    return {
        "status": conn.status,
        "username": conn.username,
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
    if conn is None:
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


@router.get("/api/workspaces/{workspace_id}/instagram")
def get_connection(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = creator_workspace(db, member, workspace_id)
    return {"connection": connection_view(db, db.get(InstagramConnection, ws.id))}


@router.post("/api/workspaces/{workspace_id}/instagram/connect")
def start_connect(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    ig: InstagramClient = Depends(get_instagram_client),
):
    ws, role = creator_workspace(db, member, workspace_id)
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
        f"<meta http-equiv=\"refresh\" content=\"0;url={safe}\"><title>Instagram bağlantısı</title></head>"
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
    if user is None or ws is None or ws.kind != "creator" or not is_active_member(db, user.id):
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
        if failure.code == "INSTAGRAM_MANY_ACCOUNTS":
            return back_to_panel("many_accounts", ws_id)  # R-3: one account per company
        return back_to_panel("failed", ws_id)
    if not REQUIRED_PERMISSIONS <= grant.permissions:
        logger.info("instagram connect outcome=missing_permission")  # R-3: nothing is stored
        return back_to_panel("missing_permission", ws_id)
    try:
        profile = ig.profile(grant.access_token, grant.user_id)
    except InstagramFailure as failure:
        if failure.graph_code == NOT_PROFESSIONAL_CODE:
            logger.info("instagram connect outcome=not_professional")  # ADR 0011 madde 2
            return back_to_panel("not_professional", ws_id)
        logger.info("instagram connect outcome=%s", failure.code)
        return back_to_panel("failed", ws_id)
    account_id = grant.user_id
    now = now_utc()
    old = db.query(InstagramConnection).filter(InstagramConnection.workspace_id == ws.id).with_for_update().one_or_none()
    if old is not None:
        if old.ig_user_id != account_id:
            # G-8: another account: the old analysis belongs to the old account
            db.query(CreatorAnalysis).filter(CreatorAnalysis.workspace_id == ws.id).delete(synchronize_session=False)
            drop_proposals(db, ws.id)
        db.delete(old)
        db.flush()
    db.add(
        InstagramConnection(
            workspace_id=ws.id,
            ig_user_id=account_id,
            username=profile.username[:30],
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
    except IntegrityError:
        db.rollback()  # two returns for the same company at once: the other one won
        logger.info("instagram connect outcome=concurrent")
        return back_to_panel("failed", ws_id)
    logger.info("instagram connect outcome=ok")
    return back_to_panel("connected", ws_id)


@router.delete("/api/workspaces/{workspace_id}/instagram")
def remove_connection(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, role = creator_workspace(db, member, workspace_id)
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
