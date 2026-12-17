"""Spec 0014 / ADR 0005: the company's Gmail connection.

Only a manager (the owner included) of a creator workspace connects, replaces and removes it; every
member with a role there sees its state (R-1, R-2, R-10). A local business or a workspace the member
cannot see answers as a missing workspace (0010).

Google's return (the callback) carries no session cookie (`SameSite=Strict`): who started the
consent comes from the single-use, 10-minute `oauth_states` row, and the role is read again at that
moment. The callback answers with a page that moves to the panel from our own origin, so the
session cookie goes with that request.
"""

from __future__ import annotations

import base64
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
from .config import OAUTH_STATE_MINUTES, get_google_oauth, get_token_key
from .db import get_db
from .gmail_client import GmailClient, GmailFailure, get_gmail_client
from .mail_rules import mail_error
from .models import GmailConnection, OAuthState, ReplyCheck, User, Workspace, WorkspaceMember
from .org_state import is_active_member, is_owner
from .token_crypto import KEY_ID, TokenCryptoError, decrypt_token, encrypt_token

PROVIDER = "gmail"

router = APIRouter(tags=["gmail"])
logger = logging.getLogger("bdm.api.gmail")


def gmail_workspace(db: Session, member: Member, workspace_id: str) -> tuple[Workspace, str]:
    ws, role = load_workspace(db, member, workspace_id)
    if ws.kind != "creator":
        raise workspace_not_found()  # G-3: a local business has no Gmail connection
    return ws, role


def linked_by_active(db: Session, conn: GmailConnection) -> bool:
    """G-6: the record stays; this only says whether that member still has a role in the company."""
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


def replies_checked_at(db: Session, ws_id: str) -> str | None:
    """Spec 0016 R-4: the last complete reply check; kept after the connection is removed (G-8)."""
    check = db.get(ReplyCheck, ws_id)
    return check.checked_at.isoformat() if check is not None and check.checked_at is not None else None


def connection_view(db: Session, ws: Workspace, conn: GmailConnection | None) -> dict[str, Any]:
    if conn is None:
        return {
            "status": "not_linked",
            "address": None,
            "senderName": ws.name,
            "linkedBy": None,
            "linkedAt": None,
            "linkedByActive": False,
            "readGranted": False,
            "textReadGranted": False,
            "repliesCheckedAt": replies_checked_at(db, ws.id),
        }
    return {
        "status": conn.status,
        "address": conn.address,
        "senderName": ws.name,
        "linkedBy": conn.linked_by_email,
        "linkedAt": conn.linked_at.isoformat(),
        "linkedByActive": linked_by_active(db, conn),
        # spec 0016 R-7, G-5: what Google actually granted, from the token answer
        "readGranted": conn.read_granted,
        # spec 0017 R-12: gmail.readonly granted, so a reply draft may read the reply's text
        "textReadGranted": conn.text_read_granted,
        "repliesCheckedAt": replies_checked_at(db, ws.id),
    }


def state_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("ascii", "replace")).hexdigest()


def read_refresh_token(conn: GmailConnection) -> str:
    """The plain refresh token, for one call only; GMAIL_UNAVAILABLE when the key is missing, and a
    value that does not decrypt for THIS workspace counts as a broken connection (AC-9, AC-10)."""
    key = get_token_key()
    if key is None:
        raise mail_error("GMAIL_UNAVAILABLE")
    try:
        return decrypt_token(key, PROVIDER, conn.workspace_id, conn.refresh_token_enc)
    except TokenCryptoError:
        raise GmailFailure("GMAIL_BROKEN") from None


@router.get("/api/workspaces/{workspace_id}/gmail")
def get_connection(workspace_id: str, member: Member = Depends(current_member), db: Session = Depends(get_db)):
    ws, _ = gmail_workspace(db, member, workspace_id)
    return {"connection": connection_view(db, ws, db.get(GmailConnection, ws.id))}


@router.post("/api/workspaces/{workspace_id}/gmail/connect")
def start_connect(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    gmail: GmailClient = Depends(get_gmail_client),
):
    ws, role = gmail_workspace(db, member, workspace_id)
    require_manager_role(role)
    if get_google_oauth() is None or get_token_key() is None:
        raise mail_error("GMAIL_UNAVAILABLE")
    now = now_utc()
    db.query(OAuthState).filter(OAuthState.expires_at < now).delete(synchronize_session=False)
    raw_state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode()
    db.add(
        OAuthState(
            state_hash=state_hash(raw_state),
            workspace_id=ws.id,
            user_id=member.user.id,
            code_verifier=verifier,
            expires_at=now + timedelta(minutes=OAUTH_STATE_MINUTES),
            provider=PROVIDER,
        )
    )
    db.commit()
    return {"authorizationUrl": gmail.authorization_url(raw_state, challenge)}


def back_to_panel(result: str, workspace_id: str | None) -> HTMLResponse:
    """A page from our own origin that moves on to the panel (the cookie goes with that request)."""
    target = f"/?gmail={result}" + (f"&workspace={workspace_id}" if workspace_id else "")
    safe = html.escape(target, quote=True)
    page = (
        "<!doctype html><html lang=\"tr\"><head><meta charset=\"utf-8\">"
        f"<meta http-equiv=\"refresh\" content=\"0;url={safe}\"><title>Gmail bağlantısı</title></head>"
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


@router.get("/api/oauth/google/callback")
def oauth_callback(
    state: str = "",
    code: str = "",
    error: str = "",
    db: Session = Depends(get_db),
    gmail: GmailClient = Depends(get_gmail_client),
):
    pending = (
        db.query(OAuthState)
        .filter(OAuthState.state_hash == state_hash(state), OAuthState.provider == PROVIDER)
        .with_for_update()
        .one_or_none()
        if state
        else None
    )
    if pending is None or not pending.code_verifier:
        # spec 0018 / ADR 0009: an Instagram state is never taken here (nor deleted)
        logger.info("gmail connect outcome=state_invalid")
        return back_to_panel("failed", None)
    ws_id, user_id, verifier, expires = pending.workspace_id, pending.user_id, pending.code_verifier, pending.expires_at
    db.delete(pending)  # single use, whatever happens next
    db.commit()
    if expires < now_utc():
        logger.info("gmail connect outcome=state_expired")
        return back_to_panel("failed", ws_id)
    if error or not code:
        logger.info("gmail connect outcome=denied")  # Google's own error text is not logged
        return back_to_panel("denied", ws_id)
    # the role and the company kind are read again now (AC-9)
    user = db.get(User, user_id)
    ws = db.get(Workspace, ws_id)
    if user is None or ws is None or ws.kind != "creator" or not is_active_member(db, user.id):
        logger.info("gmail connect outcome=no_access")
        return back_to_panel("failed", None)
    if role_in(db, Member(user=user, owner=is_owner(db, user)), ws.id) != "manager":
        logger.info("gmail connect outcome=role_forbidden")
        return back_to_panel("failed", None)
    key = get_token_key()
    if key is None:
        logger.info("gmail connect outcome=GMAIL_UNAVAILABLE")
        return back_to_panel("failed", ws_id)
    try:
        grant = gmail.exchange_code(code, verifier)
    except GmailFailure as failure:
        logger.info("gmail connect outcome=%s", failure.code)
        return back_to_panel("failed", ws_id)
    old = db.query(GmailConnection).filter(GmailConnection.workspace_id == ws.id).with_for_update().one_or_none()
    old_token: str | None = None
    if old is not None:
        try:
            old_token = decrypt_token(key, PROVIDER, ws.id, old.refresh_token_enc)
        except TokenCryptoError:
            old_token = None
        db.delete(old)
        db.flush()
    db.add(
        GmailConnection(
            workspace_id=ws.id,
            address=grant.address,
            refresh_token_enc=encrypt_token(key, PROVIDER, ws.id, grant.refresh_token),
            key_id=KEY_ID,
            status="linked",
            linked_by_user_id=user.id,
            linked_by_email=user.email,
            linked_at=now_utc(),
            read_granted=grant.read_granted,
            text_read_granted=grant.text_read_granted,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        # two returns for the same company at once: the other one won (review round 1 I-1); this
        # grant is withdrawn so no permission is left behind without a stored connection
        db.rollback()
        gmail.revoke(grant.refresh_token)
        logger.info("gmail connect outcome=concurrent")
        return back_to_panel("failed", ws_id)
    if old_token is not None:
        gmail.revoke(old_token)  # R-2: the replaced account's permission, best effort
    logger.info("gmail connect outcome=ok")
    return back_to_panel("connected", ws_id)


@router.delete("/api/workspaces/{workspace_id}/gmail")
def remove_connection(
    workspace_id: str,
    member: Member = Depends(current_member),
    db: Session = Depends(get_db),
    gmail: GmailClient = Depends(get_gmail_client),
):
    ws, role = gmail_workspace(db, member, workspace_id)
    require_manager_role(role)
    conn = db.query(GmailConnection).filter(GmailConnection.workspace_id == ws.id).with_for_update().one_or_none()
    if conn is None:
        db.rollback()
        return {"connection": connection_view(db, ws, None), "revokeFailed": False}
    token: str | None = None
    key = get_token_key()
    if key is not None:
        try:
            token = decrypt_token(key, PROVIDER, ws.id, conn.refresh_token_enc)
        except TokenCryptoError:
            token = None
    db.delete(conn)
    db.commit()  # R-2: the panel side is gone first, whatever Google answers
    revoked = gmail.revoke(token) if token is not None else False
    logger.info("gmail remove outcome=%s", "ok" if revoked else "revoke_failed")
    return {"connection": connection_view(db, ws, None), "revokeFailed": not revoked}
